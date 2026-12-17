#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the 10-question acceptance set against the custom Web API.

This records raw answers, the API's cited sources, latency and an automated
rubric screen.  The screen is deliberately not presented as a substitute for
the manual semantic review stored alongside the results.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from phase2_common import group_hits  # noqa: E402

QUESTION_FILE = ROOT / "tests" / "phase2" / "questions.json"
CITATION_RE = re.compile(r"\[(\d{1,2})\]")
REFUSAL_RE = re.compile(
    r"(现有资料未提及|资料未提及|资料中没有|资料中未找到|资料未包含|无法确定|无法回答|没有相关(?:信息|依据|规定)|未找到.{0,12}(?:依据|信息|记录))"
)
THINK_RE = re.compile(r"</?think>|思考过程[:：]?\s*$", re.I)
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call_api(endpoint: str, question: str, timeout: float = 300.0) -> dict:
    payload = json.dumps({"question": question}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        endpoint.rstrip("/") + "/api/ask",
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    started = time.time()
    try:
        with OPENER.open(request, timeout=timeout) as response:
            return {
                "http_status": response.status,
                "response": json.loads(response.read().decode("utf-8")),
                "wall_seconds": round(time.time() - started, 3),
            }
    except urllib.error.HTTPError as exc:
        return {
            "http_status": exc.code,
            "response": {"error": f"HTTP {exc.code}"},
            "wall_seconds": round(time.time() - started, 3),
        }
    except Exception as exc:  # noqa: BLE001 - record the failure for the report
        return {
            "http_status": None,
            "response": {"error": f"{type(exc).__name__}: {exc}"},
            "wall_seconds": round(time.time() - started, 3),
        }


def screen(question: dict, response: dict) -> dict:
    answer = str(response.get("answer") or "")
    sources = response.get("sources") or []
    cited_numbers = sorted({int(n) for n in CITATION_RE.findall(answer)})
    source_titles = [str(s.get("title") or "") for s in sources if isinstance(s, dict)]
    expected_docs = list(question.get("expected_documents") or [])
    refused = bool(REFUSAL_RE.search(answer))
    invalid_numbers = sorted(
        set(int(n) for n in response.get("invalid_citation_numbers") or [])
        | {n for n in cited_numbers if not 1 <= n <= len(sources)}
    )
    has_think = bool(THINK_RE.search(answer))
    groups = group_hits(answer, question.get("required_groups") or [])
    unanswerable = bool(question.get("unanswerable"))
    required_docs_present = all(doc in source_titles for doc in expected_docs)
    if expected_docs:
        citation_support_ok = required_docs_present
    else:
        citation_support_ok = not cited_numbers and not sources
    citation_screen = bool(not invalid_numbers and not has_think and citation_support_ok)
    if unanswerable:
        answer_screen = refused and not cited_numbers and not invalid_numbers and not has_think
        refusal_screen = refused
    else:
        answer_screen = bool(groups["total_groups"] and groups["matched_groups"] == groups["total_groups"] and not invalid_numbers and not has_think)
        refusal_screen = None
    return {
        "answerable": not unanswerable,
        "rubric": groups,
        "cited_numbers_raw": cited_numbers,
        "invalid_citation_numbers": invalid_numbers,
        "source_titles": source_titles,
        "expected_documents": expected_docs,
        "missing_expected_documents": [d for d in expected_docs if d not in source_titles],
        "unexpected_source_titles": [d for d in source_titles if d not in expected_docs],
        "required_documents_present": required_docs_present,
        "refusal_phrase_detected": refused,
        "thinking_leak_suspected": has_think,
        "answer_screen_correct": answer_screen,
        "refusal_screen_correct": refusal_screen,
        "citation_screen_correct": citation_screen,
        "api_warnings": response.get("warnings") or [],
        "api_grounded_refusal": response.get("grounded_refusal"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--endpoint", default="http://127.0.0.1:8090")
    parser.add_argument("--label", default="retest")
    parser.add_argument("--output", default=str(ROOT / "evaluation" / "retest" / "results.json"))
    parser.add_argument("--only", default="", help="comma-separated question ids for a diagnostic partial run")
    args = parser.parse_args()
    questions = json.loads(QUESTION_FILE.read_text(encoding="utf-8"))["questions"]
    if args.only:
        wanted = {x.strip().upper() for x in args.only.split(",") if x.strip()}
        questions = [q for q in questions if q["id"].upper() in wanted]
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    started = datetime.now().astimezone().isoformat(timespec="seconds")
    data = {
        "label": args.label,
        "started_at": started,
        "endpoint": args.endpoint,
        "questions": [],
    }
    for question in questions:
        print(f"[{question['id']}] asking...", flush=True)
        call = call_api(args.endpoint, question["question"])
        response = call["response"]
        answer = str(response.get("answer") or "")
        item = {
            "id": question["id"],
            "category": question["category"],
            "question": question["question"],
            "reference_answer": question["reference_answer"],
            "answer": answer,
            "http_status": call["http_status"],
            "wall_seconds": call["wall_seconds"],
            "complete": call["http_status"] == 200 and bool(answer) and not response.get("error"),
            "response": response,
            "errors": [] if call["http_status"] == 200 else [response.get("error", "unknown error")],
            "auto_screen": screen(question, response),
        }
        data["questions"].append(item)
        # Persist after every question so a long run is not lost on interruption.
        output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        s = item["auto_screen"]
        print(
            f"  complete={item['complete']} wall={item['wall_seconds']}s "
            f"groups={s['rubric']['matched_groups']}/{s['rubric']['total_groups']} "
            f"refusal={s['refusal_phrase_detected']} invalid={s['invalid_citation_numbers']}",
            flush=True,
        )
    # Final summary is computed from all persisted items, including prior partial runs.
    items = data["questions"]
    answerable = [x for x in items if x["auto_screen"]["answerable"]]
    unanswerable = [x for x in items if not x["auto_screen"]["answerable"]]
    summary = {
        "label": args.label,
        "questions": len(items),
        "answerable_questions": len(answerable),
        "unanswerable_questions": len(unanswerable),
        "all_complete": all(x["complete"] for x in items),
        "answerable_screen_correct": sum(x["auto_screen"]["answer_screen_correct"] for x in answerable),
        "refusal_screen_correct": sum(x["auto_screen"]["refusal_screen_correct"] for x in unanswerable),
        "citation_screen_correct": sum(x["auto_screen"]["citation_screen_correct"] for x in answerable),
        "answer_accuracy_screen": (sum(x["auto_screen"]["answer_screen_correct"] for x in answerable) / len(answerable)) if answerable else None,
        "refusal_accuracy_screen": (sum(x["auto_screen"]["refusal_screen_correct"] for x in unanswerable) / len(unanswerable)) if unanswerable else None,
        "citation_accuracy_screen": (sum(x["auto_screen"]["citation_screen_correct"] for x in answerable) / len(answerable)) if answerable else None,
        "average_wall_seconds": round(sum(x["wall_seconds"] for x in items) / len(items), 2) if items else None,
        "note": "Automated screen based on expected key-point groups and API source references. The citation denominator is the 8 answerable questions per the scoring rules; refusals are checked separately for fabricated citations. Requires manual semantic review before final use; unexpected source titles are recorded rather than automatically failed.",
    }
    data["summary_screen"] = summary
    data["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    csv_path = output.with_name("answers-review.csv")
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "category", "question", "model_answer", "sources", "wall_seconds", "auto_screen", "manual_verdict", "manual_notes"])
        for item in items:
            s = item["auto_screen"]
            writer.writerow([
                item["id"], item["category"], item["question"], item["answer"],
                " | ".join(f"[{x.get('id')}] {x.get('title')}" for x in item["response"].get("sources", [])),
                item["wall_seconds"],
                json.dumps({"groups": f"{s['rubric']['matched_groups']}/{s['rubric']['total_groups']}", "invalid_citations": s["invalid_citation_numbers"], "missing_docs": s["missing_expected_documents"], "refusal": s["refusal_phrase_detected"]}, ensure_ascii=False),
                "", "",
            ])
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return 0 if summary["all_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
