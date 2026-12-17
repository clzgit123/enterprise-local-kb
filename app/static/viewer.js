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
      if (line.focus) classes.push("is-focus");
      const block = make(tag, classes.join(" "));
      block.dataset.line = String(line.number || "");
      block.innerHTML = inlineMarkup(line.text);
      article.append(block);
    }
    return article;
  }

  function renderDocx(view) {
    const fragment = document.createDocumentFragment();
    for (const block of view.blocks || []) {
      if (block.kind === "paragraph") {
        const level = Number(block.level || 0);
        const tag = level ? "h" + Math.min(6, level + 1) : "p";
        const classes = ["doc-paragraph"];
        if (level) classes.push("doc-heading", "heading-" + level);
        if (block.focus) classes.push("is-focus");
        const paragraph = make(tag, classes.join(" "));
        paragraph.dataset.block = String(block.id || "");
        paragraph.innerHTML = inlineMarkup(block.text || "");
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
        if (row.focus) tr.className = "is-focus";
        const cells = Array.isArray(row.cells) ? row.cells : [];
        cells.forEach(cell => {
          const el = document.createElement(index === 0 ? "th" : "td");
          el.textContent = cell.text || " ";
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
    pages.forEach(page => {
      const article = make("article", "pdf-page");
      article.dataset.page = String(page.number);
      const head = make("div", "pdf-page-head");
      head.append(make("span", "", `原文第 ${page.number} 页`), make("span", "", `共 ${pages.length} 页`));
      const paper = make("div", "pdf-paper");
      for (const line of page.lines || []) {
        const p = make("p", "pdf-line" + (line.focus ? " is-focus" : ""), line.text);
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
        if (row.focus) tr.className = "is-focus";
        tr.dataset.row = String(row.number);
        for (const cell of row.cells || []) {
          const td = document.createElement("td");
          const text = cell.text == null ? "" : String(cell.text);
          if (!text) td.className = "xlsx-empty";
          else if (/^-?[\d,]+(?:\.\d+)?%?$/.test(text.trim())) td.className = "xlsx-numeric";
          if (Number(cell.colspan) > 1) td.colSpan = Number(cell.colspan);
          if (Number(cell.rowspan) > 1) td.rowSpan = Number(cell.rowspan);
          td.textContent = text || "\u00a0";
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
    const target = viewEl.querySelector(".is-focus");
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
    titleEl.textContent = title;
    document.title = title + " · 原文定位";
    typeEl.textContent = kind === "text" ? (view.format === "markdown" ? "MARKDOWN" : "TEXT") : kind.toUpperCase();
    typeEl.hidden = false;
    fileEl.textContent = doc.file_name || title;
    locationEl.textContent = view.location || "";
    metaEl.hidden = false;
    loadingEl.hidden = true;

    focusEl.hidden = false;
    focusTitleEl.textContent = view.matched ? "已定位到引用片段" : "已打开原文 · 未找到精确位置";
    focusLocationEl.textContent = view.matched
      ? "已自动滚动并高亮：" + (view.location || "对应原文位置")
      : "本次没有可匹配的定位信息，下面仍展示完整原文供人工核对。";
    focusExcerptEl.textContent = chunk.excerpt ? "引用片段：" + chunk.excerpt : "";
    focusExcerptEl.hidden = !chunk.excerpt;

    const notes = [];
    if (!view.matched) notes.push("提示：WeKnora 没有返回可匹配到原文的定位信息，本页不作猜测性高亮。");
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
    legendEl.textContent = view.matched ? "浅金色底纹为引用定位位置" : "完整原文预览 · 无可匹配高亮";
    cardEl.hidden = false;
    highlightTarget(view);
  }

  async function start() {
    if (!/^[0-9a-fA-F-]{32,40}$/.test(knowledgeId) || !/^[0-9a-zA-Z_-]{8,80}$/.test(chunkId)) {
      showError("链接参数不完整或格式不正确。请返回问答页，重新点击答案中的引用编号或参考来源。");
      return;
    }
    const query = new URLSearchParams({knowledge_id: knowledgeId, chunk_id: chunkId});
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
