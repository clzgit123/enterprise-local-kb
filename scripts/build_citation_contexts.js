#!/usr/bin/env node
/* Rebuild citation claims + their local sentence context from final answers.
 * The context is used only to disambiguate repeated rows/clauses; the claim
 * itself is what the reader tries to highlight in the original document.
 */
const fs = require("fs");
const path = require("path");
const root = path.resolve(__dirname, "..");
const C = require(path.join(root, "app", "static", "citations.js"));
const results = JSON.parse(
  fs.readFileSync(path.join(root, "evaluation", "retest", "results.json"), "utf8")
);
const out = {};
for (const item of results.questions) {
  const contexts = C.citationContexts(item.answer || "");
  if (contexts.length) {
    out[item.id] = contexts.map((value) => ({
      number: value.number,
      claim: value.claim,
      context: value.context,
      start: value.start,
      end: value.end,
    }));
  }
}
const destination = path.join(
  root, "evaluation", "evidence-precision", "citation-contexts-v2.json"
);
fs.writeFileSync(destination, JSON.stringify(out, null, 2) + "\n", "utf8");
const count = Object.values(out).reduce((sum, values) => sum + values.length, 0);
console.log(`${Object.keys(out).length} answered questions, ${count} citations -> ${destination}`);
