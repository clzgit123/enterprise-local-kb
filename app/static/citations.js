/* Citation context extraction shared by the browser and offline tests. */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.KBCitations = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";
  const CITATION_RE = /\[(\d{1,2})\]/g;
  const BOUNDARY = /[\n。！？!?；;]/;
  const MAX_CLAIM = 360;
  const MAX_CONTEXT = 720;

  function cleanSnippet(raw, limit) {
    let text = String(raw || "")
      .replace(/\[(\d{1,2})\]/g, "")
      .replace(/^\s*(?:[-*+]\s+|\d+[.)、]\s+|#{1,6}\s+|>\s*)/, "")
      .replace(/[*_`]/g, "")
      .replace(/\s+/g, " ")
      .replace(/\s+([，。；：！？、])/g, "$1")
      .trim();
    if (text.length > limit) text = text.slice(-limit).trim();
    return text;
  }

  function cleanClaim(raw) {
    return cleanSnippet(raw, MAX_CLAIM);
  }

  /**
   * Return the statement attached to every [n] occurrence, in reading order.
   * A statement is the punctuation-bounded span around that exact occurrence;
   * this matters when one answer cites several different sentences from the
   * same retrieved chunk.
   */
  function citationContexts(answer) {
    const text = String(answer || "");
    const out = [];
    const matches = Array.from(text.matchAll(/\[(\d{1,2})\]/g));
    for (let index = 0; index < matches.length; index += 1) {
      const match = matches[index];
      const previous = matches[index - 1];
      const next = matches[index + 1];
      const floor = previous ? previous.index + previous[0].length : 0;
      const ceiling = next ? next.index : text.length;
      let left = match.index;
      while (left > floor && !BOUNDARY.test(text[left - 1])) left -= 1;
      let right = match.index + match[0].length;
      let sentenceEnd = right;
      while (sentenceEnd < ceiling && !/[。；;！？!?\n]/.test(text[sentenceEnd])) sentenceEnd += 1;
      if (next && sentenceEnd >= ceiling) {
        // A following citation in the same sentence usually introduces the
        // next figure or clause. Do not make this citation own that text.
        right = match.index;
      } else {
        right = Math.min(sentenceEnd + 1, text.length);
      }
      let claim = cleanClaim(text.slice(left, right));
      if (!claim && previous) claim = out[out.length - 1].claim;
      // A local context (the whole sentence and, when present, the preceding
      // sentence) resolves only ambiguities such as “该采购方式” or “30分”.
      // The backward window is never allowed to replace the narrower claim.
      let fullStart = match.index;
      while (fullStart > 0 && !BOUNDARY.test(text[fullStart - 1])) fullStart -= 1;
      let fullEnd = right;
      while (fullEnd < text.length && !BOUNDARY.test(text[fullEnd])) fullEnd += 1;
      if (fullEnd < text.length) fullEnd += 1;
      // Slice by a raw character budget rather than counting sentence marks:
      // a [n] marker sits outside the full stop, so citation-aware backward
      // sentence scanning can otherwise skip the sentence that defines the
      // antecedent. Removing markers below leaves clean surrounding prose.
      const context = cleanSnippet(text.slice(Math.max(0, fullStart - 420), fullEnd), MAX_CONTEXT);
      out.push({
        number: match[1],
        claim,
        context,
        start: match.index,
        end: match.index + match[0].length
      });
    }
    return out;
  }

  function documentHref(source, options) {
    if (!source) return "";
    const knowledgeId = String(source.knowledge_id || "");
    const chunkId = String((options && options.chunkId) || source.chunk_id || "");
    if (!knowledgeId || !chunkId) return "";
    const query = new URLSearchParams({knowledge_id: knowledgeId, chunk_id: chunkId});
    const claim = String((options && options.claim) || "").trim();
    const question = String((options && options.question) || "").replace(/\s+/g, " ").trim();
    const context = String((options && options.context) || "").replace(/\s+/g, " ").trim();
    if (claim) query.set("claim", claim);
    if (question) query.set("question", question);
    if (context) query.set("context", context.slice(-MAX_CONTEXT));
    return "/document?" + query.toString();
  }

  return {cleanClaim, citationContexts, documentHref, MAX_CLAIM, MAX_CONTEXT};
});
