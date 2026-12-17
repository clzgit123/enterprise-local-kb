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
  let busy = false;
  let lastAnswer = "";

  function esc(text) {
    return String(text).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  }
  function formatAnswer(text) {
    // Escape first; only whitelisted cosmetic Markdown and citations are added.
    let html = esc(text);
    html = html.replace(/\*\*([^*]{1,80})\*\*/g, "<strong>$1</strong>");
    html = html.replace(/^#{1,4}\s+(.+)$/gm, "<strong>$1</strong>");
    html = html.replace(/\[(\d{1,2})\]/g, '<button type="button" class="inline-citation" data-cite="$1" title="查看出处 $1">[$1]</button>');
    return html;
  }
  function revealSource(n) {
    const el = document.getElementById("source-" + n);
    if (!el) return;
    el.open = true;
    el.scrollIntoView({behavior: "smooth", block: "center"});
    el.classList.remove("flash");
    window.setTimeout(() => el.classList.remove("flash"), 1200);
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
    const body = $("#answer-body");
    body.innerHTML = formatAnswer(lastAnswer);
    body.querySelectorAll(".inline-citation").forEach(btn => btn.addEventListener("click", () => revealSource(btn.dataset.cite)));
    const warnings = $("#warnings");
    if (data.warnings && data.warnings.length) { warnings.hidden = false; warnings.textContent = data.warnings.join(" "); }
    else warnings.hidden = true;
    const sources = Array.isArray(data.sources) ? data.sources : [];
    const list = $("#sources");
    list.innerHTML = "";
    $("#sources-head").hidden = sources.length === 0;
    $("#sources-count").textContent = sources.length ? `${sources.length} 条资料片段` : "";
    sources.forEach(s => {
      const details = document.createElement("details");
      details.className = "source"; details.id = "source-" + s.id;
      const summary = document.createElement("summary");
      summary.innerHTML = `<span class="source-num">[${esc(s.id)}]</span><span class="source-title">${esc(s.title)}</span><span class="source-score">匹配 ${Math.round(Number(s.score) * 100)}%</span>`;
      const excerpt = document.createElement("div");
      excerpt.className = "source-excerpt"; excerpt.textContent = s.excerpt || "";
      details.append(summary, excerpt); list.append(details);
    });
    const elapsed = ((Number(data.elapsed_ms) || 0) / 1000).toFixed(1);
    const refused = data.grounded_refusal || sources.length === 0;
    $("#answer-foot").innerHTML = `<span>${refused ? "未找到足够的回答依据 · 不做无依据猜测" : "结论已标注出处 · 点击文内编号可定位原文"}</span><span>耗时 ${esc(elapsed)} 秒 · ${esc(data.model || "本地模型")}</span>`;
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
