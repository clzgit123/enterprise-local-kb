(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(window.location.search);
  const knowledgeId = params.get("knowledge_id") || "";
  const chunkId = params.get("chunk_id") || "";
  const titleEl = $("doc-title");
  const typeEl = $("doc-type");
  const metaEl = $("doc-meta");
  const fileEl = $("doc-file");
  const locationEl = $("doc-location");
  const loadingEl = $("loading-panel");
  const errorEl = $("error-panel");
  const errorTextEl = $("error-text");
  const focusEl = $("focus-banner");
  const focusTitleEl = $("focus-title");
  const focusLocationEl = $("focus-location");
  const focusExcerptEl = $("focus-excerpt");
  const noteEl = $("fallback-note");
  const cardEl = $("document-card");
  const viewEl = $("document-view");
  const legendEl = $("highlight-legend");

  function esc(text) {
    return String(text == null ? "" : text).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  }
  function inlineMarkup(text) {
    // Escape first; add only two safe, cosmetic inline Markdown styles.
    let html = esc(text);
    html = html.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    return html;
  }
  function evidenceMode(view) {
    return view.evidence_mode === "claim" || view.evidence_mode === "question";
  }
  function markedMarkup(text, marks) {
    // Character offsets always refer to the original displayed plain text.
    // Escape every slice and add only our own <mark> elements around evidence.
    const value = String(text == null ? "" : text);
    const ranges = (Array.isArray(marks) ? marks : [])
      .filter(pair => Array.isArray(pair) && pair.length === 2)
      .map(pair => [Math.max(0, Number(pair[0]) || 0), Math.min(value.length, Number(pair[1]) || 0)])
      .filter(pair => pair[1] > pair[0])
      .sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    let cursor = 0;
    let html = "";
    for (const [start, end] of ranges) {
      if (end <= cursor) continue;
      const clippedStart = Math.max(start, cursor);
      if (clippedStart > cursor) html += esc(value.slice(cursor, clippedStart));
      html += '<mark class="evidence-mark">' + esc(value.slice(clippedStart, end)) + "</mark>";
      cursor = end;
    }
    return html + esc(value.slice(cursor));
  }
  function make(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }
  function showError(message) {
    loadingEl.hidden = true;
    errorEl.hidden = false;
    errorTextEl.textContent = message || "原文暂时无法读取，请返回问答页重试。";
    titleEl.textContent = "未能打开原文";
    focusEl.hidden = true;
    cardEl.hidden = true;
  }

  function renderText(view) {
    const article = make("article", "doc-text");
    const fine = evidenceMode(view);
    for (const line of view.lines || []) {
      if (!String(line.text || "").length) {
        article.append(make("div", "text-space", " "));
        continue;
      }
      const classes = ["text-line"];
      let tag = "p";
      if (line.level) {
        classes.push("is-heading", "level-" + line.level);
        tag = "h" + Math.min(6, Math.max(2, Number(line.level) + 1));
      }
      if (line.focus && !fine) classes.push("is-focus");
      const block = make(tag, classes.join(" "));
      block.dataset.line = String(line.number || "");
      if (fine && Array.isArray(line.marks) && line.marks.length) {
        block.classList.add("has-evidence");
        block.innerHTML = markedMarkup(line.text, line.marks);
      } else {
        block.innerHTML = inlineMarkup(line.text);
      }
      article.append(block);
    }
    return article;
  }

  function renderDocx(view) {
    const fragment = document.createDocumentFragment();
    const fine = evidenceMode(view);
    for (const block of view.blocks || []) {
      if (block.kind === "paragraph") {
        const level = Number(block.level || 0);
        const tag = level ? "h" + Math.min(6, level + 1) : "p";
        const classes = ["doc-paragraph"];
        if (level) classes.push("doc-heading", "heading-" + level);
        if (block.focus && !fine) classes.push("is-focus");
        const paragraph = make(tag, classes.join(" "));
        paragraph.dataset.block = String(block.id || "");
        if (fine && Array.isArray(block.marks) && block.marks.length) {
          paragraph.classList.add("has-evidence");
          paragraph.innerHTML = markedMarkup(block.text || "", block.marks);
        } else {
          paragraph.innerHTML = inlineMarkup(block.text || "");
        }
        fragment.append(paragraph);
        continue;
      }
      const rows = Array.isArray(block.rows) ? block.rows : [];
      const wrap = make("div", "table-scroll");
      const table = make("table", "doc-table");
      const head = document.createElement("thead");
      const body = document.createElement("tbody");
      rows.forEach((row, index) => {
        const tr = document.createElement("tr");
        if (row.focus && !fine) tr.className = "is-focus";
        const cells = Array.isArray(row.cells) ? row.cells : [];
        cells.forEach(cell => {
          const el = document.createElement(index === 0 ? "th" : "td");
          if (fine && cell.focus && Array.isArray(cell.marks) && cell.marks.length) {
            el.classList.add("is-evidence");
            el.innerHTML = markedMarkup(cell.text || " ", cell.marks);
          } else {
            el.textContent = cell.text || " ";
          }
          tr.append(el);
        });
        (index === 0 ? head : body).append(tr);
      });
      if (head.childElementCount) table.append(head);
      if (body.childElementCount) table.append(body);
      if (!table.childElementCount) table.append(body);
      wrap.append(table);
      fragment.append(wrap);
    }
    return fragment;
  }

  function renderPdf(view) {
    const wrapper = make("div", "pdf-pages");
    const pages = Array.isArray(view.pages) ? view.pages : [];
    const fine = evidenceMode(view);
    pages.forEach(page => {
      const article = make("article", "pdf-page");
      article.dataset.page = String(page.number);
      const head = make("div", "pdf-page-head");
      head.append(make("span", "", `原文第 ${page.number} 页`), make("span", "", `共 ${pages.length} 页`));
      const paper = make("div", "pdf-paper");
      for (const line of page.lines || []) {
        const hasMarks = fine && Array.isArray(line.marks) && line.marks.length;
        const p = make("p", "pdf-line" + (line.focus && !fine ? " is-focus" : "") + (hasMarks ? " has-evidence" : ""));
        if (hasMarks) p.innerHTML = markedMarkup(line.text, line.marks);
        else p.textContent = line.text;
        paper.append(p);
      }
      article.append(head, paper);
      wrapper.append(article);
    });
    return wrapper;
  }

  function renderXlsx(view) {
    const wrapper = make("div", "xlsx-view");
    const sheets = Array.isArray(view.sheets) ? view.sheets : [];
    const fine = evidenceMode(view);
    for (const sheet of sheets) {
      const section = make("section", "sheet-section");
      const heading = make("div", "sheet-heading");
      heading.append(
        make("h2", "", sheet.name || "工作表"),
        make("small", "", `${sheet.row_count || 0} 行 · ${sheet.column_count || 0} 列`)
      );
      section.append(heading);
      const scroll = make("div", "table-scroll");
      const table = make("table", "xlsx-table");
      table.setAttribute("aria-label", `工作表 ${sheet.name || ""}`);
      const body = document.createElement("tbody");
      for (const row of sheet.rows || []) {
        const tr = document.createElement("tr");
        if (row.focus && !fine) tr.className = "is-focus";
        tr.dataset.row = String(row.number);
        for (const cell of row.cells || []) {
          const td = document.createElement("td");
          const text = cell.text == null ? "" : String(cell.text);
          if (!text) td.classList.add("xlsx-empty");
          else if (/^-?[\d,]+(?:\.\d+)?%?$/.test(text.trim())) td.classList.add("xlsx-numeric");
          if (Number(cell.colspan) > 1) td.colSpan = Number(cell.colspan);
          if (Number(cell.rowspan) > 1) td.rowSpan = Number(cell.rowspan);
          if (fine && cell.focus && Array.isArray(cell.marks) && cell.marks.length) {
            td.classList.add("is-evidence");
            td.innerHTML = markedMarkup(text || "\u00a0", cell.marks);
          } else {
            td.textContent = text || "\u00a0";
          }
          tr.append(td);
        }
        body.append(tr);
      }
      table.append(body);
      scroll.append(table);
      section.append(scroll);
      wrapper.append(section);
    }
    return wrapper;
  }

  function highlightTarget(view) {
    if (!view.matched) return;
    const target = evidenceMode(view)
      ? viewEl.querySelector(".evidence-mark, .is-evidence, .is-focus")
      : viewEl.querySelector(".is-focus");
    if (!target) return;
    window.requestAnimationFrame(() => window.requestAnimationFrame(() => {
      target.scrollIntoView({behavior: "smooth", block: "center"});
      target.classList.add("focus-arrival");
      window.setTimeout(() => target.classList.remove("focus-arrival"), 1700);
    }));
  }

  function render(data) {
    const view = data.view || {};
    const doc = data.document || {};
    const chunk = data.chunk || {};
    const kind = String(view.kind || "");
    if (!["text", "docx", "pdf", "xlsx"].includes(kind)) throw new Error("原文档格式暂不支持在线定位。");
    const title = doc.title || doc.file_name || "未命名文档";
    const fine = evidenceMode(view);
    const matchingMode = String(view.evidence_mode || "");
    titleEl.textContent = title;
    document.title = title + " · 原文定位";
    typeEl.textContent = kind === "text" ? (view.format === "markdown" ? "MARKDOWN" : "TEXT") : kind.toUpperCase();
    typeEl.hidden = false;
    fileEl.textContent = doc.file_name || title;
    locationEl.textContent = view.location || "";
    metaEl.hidden = false;
    loadingEl.hidden = true;

    focusEl.hidden = false;
    if (view.matched && matchingMode === "claim") {
      focusTitleEl.textContent = "已定位到该句话对应的原文证据";
      focusLocationEl.textContent = "已自动滚动并高亮：" + (view.location || "对应原文词句");
    } else if (view.matched && matchingMode === "question") {
      focusTitleEl.textContent = "已按整条问题定位相关原文证据";
      focusLocationEl.textContent = "已自动滚动并高亮：" + (view.location || "对应原文词句");
    } else if (view.matched) {
      focusTitleEl.textContent = "已定位到引用片段";
      focusLocationEl.textContent = "已自动滚动并高亮：" + (view.location || "对应原文位置");
    } else {
      focusTitleEl.textContent = "已打开原文 · 未能精确定位";
      focusLocationEl.textContent = fine
        ? "未在原文中可靠匹配到这句话或问题所对应的词句；完整原文仍可人工核对，本页不作猜测性高亮。"
        : "本次没有可匹配的定位信息，下面仍展示完整原文供人工核对。";
    }
    focusExcerptEl.textContent = chunk.excerpt ? "检索返回的来源片段：" + chunk.excerpt : "";
    focusExcerptEl.hidden = !chunk.excerpt;

    const notes = [];
    if (!view.matched) {
      notes.push(fine
        ? "提示：没有找到足以可靠高亮的原文词句或表格单元格，本页不作整段、整行或整页猜测性高亮。"
        : "提示：WeKnora 没有返回可匹配到原文的定位信息，本页不作猜测性高亮。");
    }
    if (matchingMode === "question" && view.matched) {
      notes.push("说明：本链接来自参考来源卡片，高亮依据整条问题与原文词句的匹配，不等同于某个 [n] 的单句精确出处。");
    }
    if (Array.isArray(view.page_level_fallback) && view.page_level_fallback.length) {
      notes.push(`该引用在当前解析版本中只能定位到 PDF 第 ${view.page_level_fallback.join("、")} 页，已高亮整页供人工逐行核对。`);
    }
    if (view.truncated) notes.push("表格较大，本页仅展示前 1000 行、80 列。");
    noteEl.textContent = notes.join(" ");
    noteEl.hidden = notes.length === 0;

    let rendered;
    if (kind === "text") rendered = renderText(view);
    else if (kind === "docx") rendered = renderDocx(view);
    else if (kind === "pdf") rendered = renderPdf(view);
    else rendered = renderXlsx(view);
    viewEl.replaceChildren(rendered);
    legendEl.textContent = view.matched
      ? (fine ? "金色文字为匹配到的引用证据词句或表格单元格" : "浅金色底纹为引用定位位置")
      : "完整原文预览 · 无可匹配高亮";
    cardEl.hidden = false;
    highlightTarget(view);
  }

  async function start() {
    if (!/^[0-9a-fA-F-]{32,40}$/.test(knowledgeId) || !/^[0-9a-zA-Z_-]{8,80}$/.test(chunkId)) {
      showError("链接参数不完整或格式不正确。请返回问答页，重新点击答案中的引用编号或参考来源。");
      return;
    }
    const query = new URLSearchParams({knowledge_id: knowledgeId, chunk_id: chunkId});
    const claim = params.get("claim") || "";
    const question = params.get("question") || "";
    const context = params.get("context") || "";
    if (claim.trim()) query.set("claim", claim.trim());
    if (question.trim()) query.set("question", question.trim());
    // The surrounding answer sentence is only a disambiguator between
    // identically worded rows/clauses; pass it through without making it the
    // citation claim itself.
    if (context.trim()) query.set("context", context.trim());
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 45000);
    try {
      const response = await fetch("/api/document?" + query.toString(), {signal: controller.signal, cache: "no-store"});
      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data.success) throw new Error(data.error || `原文读取失败（HTTP ${response.status}）`);
      render(data);
    } catch (error) {
      if (error && error.name === "AbortError") showError("读取原文超时，请稍后重试。");
      else showError((error && error.message) || "网络请求失败，请确认本地服务正在运行。");
    } finally {
      window.clearTimeout(timer);
    }
  }

  start();
})();
