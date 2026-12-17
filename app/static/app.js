(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const form = $("#ask-form");
  const input = $("#question");
  const send = $("#send-btn");
  const charCount = $("#char-count");
  const result = $("#result");
  const empty = $("#empty-state");
  const loading = $("#loading");
  const errorBox = $("#error-box");
  const meta = $("#answer-meta");
  const modelName = $("#model-name");
  const Citations = window.KBCitations;
  let busy = false;
  let lastAnswer = "";
  let lastQuestion = "";

  function esc(text) {
    return String(text).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  }
  function sourceHref(source, options) {
    return Citations.documentHref(source, options || {});
  }
  function formatAnswer(text, sources) {
    // Escape first; only whitelisted cosmetic Markdown and safe links are added.
    let html = esc(text);
    html = html.replace(/\*\*([^*]{1,80})\*\*/g, "<strong>$1</strong>");
    html = html.replace(/^#{1,4}\s+(.+)$/gm, "<strong>$1</strong>");
    const byNumber = new Map((sources || []).map(source => [String(source.id), source]));
    const contexts = Citations.citationContexts(text);
    let occurrence = 0;
    html = html.replace(/\[(\d{1,2})\]/g, (match, number) => {
      const context = contexts[occurrence++] || {};
      const href = sourceHref(byNumber.get(number), {
        claim: context.claim || "",
        context: context.context || ""
      });
      if (!href) return `<span class="citation-missing" title="此编号没有可核验的来源">[${number}]</span>`;
      return `<a class="inline-citation" data-cite="${number}" href="${esc(href)}" target="_blank" rel="noopener noreferrer" title="打开原文并高亮出处 ${number}" aria-label="打开来源 ${number} 的原文并高亮对应片段">[${number}]</a>`;
    });
    return html;
  }
  function showLoading() {
    empty.hidden = true; result.hidden = true; errorBox.hidden = true; loading.hidden = false;
    meta.textContent = "正在回答…"; send.disabled = true; busy = true;
  }
  function showError(message) {
    loading.hidden = true; empty.hidden = true; result.hidden = true; errorBox.hidden = false;
    errorBox.textContent = message || "服务暂时不可用，请稍后重试。";
    meta.textContent = "本次未获得答案"; send.disabled = false; busy = false;
  }
  function showResult(data) {
    loading.hidden = true; errorBox.hidden = true; empty.hidden = true; result.hidden = false;
    lastAnswer = data.answer || "";
    lastQuestion = data.question || input.value || "";
    const body = $("#answer-body");
    const sources = Array.isArray(data.sources) ? data.sources : [];
    body.innerHTML = formatAnswer(lastAnswer, sources);
    const warnings = $("#warnings");
    if (data.warnings && data.warnings.length) { warnings.hidden = false; warnings.textContent = data.warnings.join(" "); }
    else warnings.hidden = true;
    const list = $("#sources");
    list.innerHTML = "";
    $("#sources-head").hidden = sources.length === 0;
    $("#sources-count").textContent = sources.length ? `${sources.length} 条资料片段` : "";
    const contexts = Citations.citationContexts(lastAnswer);
    sources.forEach((s, index) => {
      const article = document.createElement("article");
      article.className = "source"; article.id = "source-" + s.id;
      const head = document.createElement("div");
      head.className = "source-head";
      // A source card may back several inline citations. Use its first
      // supporting sentence so opening the card is just as precise as the
      // inline [n]; the other claims remain one click away via their own [n].
      const ownClaim = contexts.find(context => String(context.number) === String(s.id));
      const href = sourceHref(s, {
        question: lastQuestion,
        claim: ownClaim ? ownClaim.claim : "",
        context: ownClaim ? ownClaim.context : ""
      });
      const opener = document.createElement(href ? "a" : "div");
      opener.className = "source-open" + (href ? "" : " source-open-disabled");
      if (href) {
        opener.href = href;
        opener.target = "_blank";
        opener.rel = "noopener noreferrer";
        opener.title = "在新标签页打开原文，并定位该来源所支持的首个引用证据";
      }
      opener.innerHTML = `<span class="source-num">[${esc(s.id)}]</span><span class="source-title">${esc(s.title)}</span><span class="source-score">匹配 ${Math.round(Number(s.score) * 100)}%</span><span class="source-open-hint" aria-hidden="true">原文 ↗</span>`;
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "source-toggle";
      const excerptId = "source-excerpt-" + (Number.isFinite(Number(s.id)) ? Number(s.id) : index);
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-controls", excerptId);
      toggle.innerHTML = '<span>摘录</span><span class="source-toggle-sign" aria-hidden="true">+</span>';
      const excerpt = document.createElement("div");
      excerpt.className = "source-excerpt"; excerpt.id = excerptId; excerpt.hidden = true;
      excerpt.textContent = s.excerpt || "";
      toggle.addEventListener("click", () => {
        const show = excerpt.hidden;
        excerpt.hidden = !show;
        toggle.setAttribute("aria-expanded", String(show));
        toggle.querySelector(".source-toggle-sign").textContent = show ? "−" : "+";
      });
      head.append(opener, toggle);
      article.append(head, excerpt); list.append(article);
    });
    const elapsed = ((Number(data.elapsed_ms) || 0) / 1000).toFixed(1);
    const refused = data.grounded_refusal || sources.length === 0;
    $("#answer-foot").innerHTML = `<span>${refused ? "未找到足够的回答依据 · 不做无依据猜测" : "点击文内编号定位该句证据；点击参考来源定位对应原文"}</span><span>耗时 ${esc(elapsed)} 秒 · ${esc(data.model || "本地模型")}</span>`;
    meta.textContent = refused ? "资料边界" : "已回答 · 可核验";
    send.disabled = false; busy = false;
  }

  async function ask(question) {
    if (busy) return;
    const q = (question || "").trim();
    if (!q) { input.focus(); return; }
    showLoading();
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 330000);
    try {
      const response = await fetch("/api/ask", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({question: q}), signal: controller.signal
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || `请求失败（HTTP ${response.status}）`);
      showResult(data);
    } catch (err) {
      if (err.name === "AbortError") showError("等待响应超时，请稍后重试。");
      else showError(err.message || "网络请求失败，请确认本地服务正在运行。");
    } finally {
      window.clearTimeout(timer);
      send.disabled = false; busy = false;
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!busy) ask(input.value);
  });
  input.addEventListener("input", () => { charCount.textContent = String(input.value.length); });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      if (!busy) form.requestSubmit();
    }
  });
  document.querySelectorAll(".example").forEach(btn => btn.addEventListener("click", () => {
    input.value = btn.dataset.q || "";
    charCount.textContent = String(input.value.length);
    input.focus();
    window.scrollTo({top: 0, behavior: "smooth"});
    if (!busy) ask(input.value);
  }));

  fetch("/api/health").then(r => r.json()).then(h => {
    const status = $("#status"), text = $("#status-text");
    if (h.model) modelName.textContent = h.model;
    if (h.ok) { status.classList.add("ok"); text.textContent = "本地服务已就绪"; }
    else { status.classList.add("bad"); text.textContent = h.model_ready ? "知识库服务未就绪" : "本地模型未就绪"; }
  }).catch(() => {
    $("#status").classList.add("bad");
    $("#status-text").textContent = "本地服务未连接";
  });
})();
