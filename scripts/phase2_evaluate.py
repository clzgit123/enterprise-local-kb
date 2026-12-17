#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the 10-question evaluation and persist raw evidence + automatic screening."""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from phase2_common import (  # noqa: E402
    EVALUATION, PHASE2_STATE, REFUSAL_RE, TESTS, THINK_RE, ApiError, api_json,
    create_session, group_hits, login_phase1, norm, now, read_json, search, sse_chat, write_json,
)


def compact_hit(x: dict) -> dict:
    return {
        "knowledge_id": x.get("knowledge_id"), "knowledge_title": x.get("knowledge_title") or x.get("knowledge_filename"),
        "chunk_id": x.get("chunk_id") or x.get("id"), "score": x.get("score"), "match_type": x.get("match_type"),
        "content_excerpt": str(x.get("content") or x.get("matched_content") or "")[:520],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", choices=["baseline", "retest"], required=True)
    ap.add_argument("--only", default="", help="comma-separated question ids for a rerun subset")
    args = ap.parse_args()
    label = args.label
    outdir = EVALUATION / label
    (outdir / "sse").mkdir(parents=True, exist_ok=True)
    state = read_json(PHASE2_STATE)
    token, p1 = login_phase1()
    data = read_json(TESTS / "questions.json")
    questions = data["questions"]
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    if only:
        questions = [q for q in questions if q["id"] in only]
    results_path = outdir / "results.json"
    results = read_json(results_path) if results_path.exists() else {"label": label, "started_at": now(), "kb_id": state["KbId"], "model": "qwen2.5:3b", "items": []}
    byid = {x["id"]: x for x in results["items"]}

    for q in questions:
        qid = q["id"]
        print(f"RUN {qid} {q['category']}", flush=True)
        t0 = time.time()
        # Independent search trace for diagnosis; chat itself performs retrieval again.
        search_r = {}
        try:
            sr = search(state["ApiKey"], state["KbId"], q["question"], match_count=8)
            rows = sr.get("data") or []
            search_r = {"success": bool(sr.get("success")), "count": len(rows), "top_hits": [compact_hit(x) for x in rows[:5]]}
        except Exception as e:  # noqa: BLE001
            search_r = {"error": str(e)[:500]}
        session_id = create_session(state["ApiKey"], f"Phase2 {label} {qid}")
        try:
            chat = sse_chat(state["ApiKey"], session_id, {
                "query": q["question"], "knowledge_base_ids": [state["KbId"]], "reasoning_effort": "off", "disable_title": True,
            }, raw_sink=outdir / "sse" / f"{qid}.txt")
        except Exception as e:  # noqa: BLE001
            chat = {"answer": "", "complete": False, "errors": [str(e)], "references": [], "reference_documents": [], "event_summary": [], "elapsed_seconds": round(time.time() - t0, 2)}
        ans = chat.get("answer", "")
        ref_docs = chat.get("reference_documents") or []
        expected = q.get("expected_documents") or []
        gh = group_hits(ans, q.get("required_groups") or [])
        refusal = bool(REFUSAL_RE.search(ans))
        auto = {
            "group_screen": gh if not q.get("unanswerable") else None,
            "all_groups_matched_screen": bool(gh["total_groups"] and gh["matched_groups"] == gh["total_groups"]) if not q.get("unanswerable") else None,
            "expected_docs_cited_screen": all(d in ref_docs for d in expected) if expected else None,
            "refusal_phrase_detected": refusal if q.get("unanswerable") else None,
            "thinking_leak_suspected": bool(THINK_RE.search(ans)),
            "answer_chars": len(ans), "reference_chunks": len(chat.get("references") or []),
            "refusal_correct_screen": (refusal and len(ans) >= 12) if q.get("unanswerable") else None,
            "answer_correct_screen": auto_value if (auto_value := (refusal if q.get("unanswerable") else (bool(gh["total_groups"]) and gh["matched_groups"] == gh["total_groups"] and not THINK_RE.search(ans) and not chat.get("errors")))) is not None else None,
        }
        compact_refs = []
        for r in chat.get("references") or []:
            compact_refs.append({**{k: r.get(k) for k in ("knowledge_id", "knowledge_title", "chunk_id", "chunk_index", "score", "match_type")}, "content_excerpt": str(r.get("content") or "")[:500]})
        item = {
            "id": qid, "category": q["category"], "question": q["question"], "answer": ans,
            "reference_answer": q["reference_answer"], "key_points": q["key_points"], "expected_documents": expected,
            "session_id": session_id, "complete": chat.get("complete"), "errors": chat.get("errors"),
            "elapsed_seconds": chat.get("elapsed_seconds"), "reference_documents": ref_docs, "references": compact_refs,
            "search_trace": search_r, "sse_events": chat.get("event_summary"), "auto_screen": auto,
            "manual_review": None, "created_at": now(), "total_seconds": round(time.time() - t0, 2),
        }
        byid[qid] = item
        results["items"] = [byid[q["id"]] for q in data["questions"] if q["id"] in byid]
        results["updated_at"] = now()
        write_json(results_path, results)
        print("DONE", qid, f"elapsed={item['elapsed_seconds']}s", "complete=" + str(item["complete"]), "errors=" + str(item["errors"]), "groups=" + str(gh["matched_groups"]) + "/" + str(gh["total_groups"]), "refs=" + ",".join(ref_docs), "chars=" + str(len(ans)), flush=True)
        print("ANSWER_PREVIEW", ans[:360].replace("\n", " "), flush=True)

    # Auto-screened summary (manual semantic review remains authoritative).
    items = results["items"]
    answerable = [x for x in items if x["id"] not in {q["id"] for q in data["questions"] if q["unanswerable"]}]
    refusal = [x for x in items if x not in answerable]
    def frac(num: int, den: int) -> float | None:
        return round(num / den, 4) if den else None
    summary = {
        "label": label, "kb_id": state["KbId"], "questions": len(items),
        "answerable_screen_correct": sum(bool(x["auto_screen"]["answer_correct_screen"]) for x in answerable),
        "refusal_screen_correct": sum(bool(x["auto_screen"]["refusal_correct_screen"]) for x in refusal),
        "citation_screen_correct": sum(bool(x["auto_screen"]["expected_docs_cited_screen"]) for x in answerable),
        "answer_accuracy_screen": frac(sum(bool(x["auto_screen"]["answer_correct_screen"]) for x in answerable), len(answerable)),
        "refusal_accuracy_screen": frac(sum(bool(x["auto_screen"]["refusal_correct_screen"]) for x in refusal), len(refusal)),
        "citation_accuracy_screen": frac(sum(bool(x["auto_screen"]["expected_docs_cited_screen"]) for x in answerable), len(answerable)),
        "all_complete": sum(bool(x["complete"]) for x in items), "all_errors": sum(bool(x["errors"]) for x in items),
        "average_elapsed_seconds": round(sum(float(x["elapsed_seconds"] or 0) for x in items) / len(items), 2) if items else None,
        "note": "Screen counts require manual semantic review before using as final metrics; citation screen only checks required-document coverage.",
    }
    results["summary_screen"] = summary
    write_json(results_path, results)
    write_json(outdir / "summary-screen.json", summary)
    with (outdir / "answers-review.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "category", "question", "answer", "reference_answer", "refs", "auto_group_screen"])
        for x in items:
            g = x["auto_screen"]["group_screen"]
            w.writerow([x["id"], x["category"], x["question"], x["answer"], x["reference_answer"], ";".join(x["reference_documents"]), "" if not g else f"{g['matched_groups']}/{g['total_groups']}"])
    print("SCREEN_SUMMARY", summary, flush=True)


if __name__ == "__main__":
    main()
