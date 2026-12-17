#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Aggregate the human semantic review and write an auditable per-question CSV."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manual", required=True, help="manual review JSON path")
    parser.add_argument("--results", required=True, help="raw baseline/retest results JSON path")
    parser.add_argument("--csv", required=True, help="output human-review CSV path")
    args = parser.parse_args()
    manual_path = (ROOT / args.manual).resolve()
    results_path = (ROOT / args.results).resolve()
    csv_path = (ROOT / args.csv).resolve()
    manual = load_json(manual_path)
    results = load_json(results_path)
    items = manual["items"]
    raw_items = results.get("items") or results.get("questions") or []
    raw_by_id = {item["id"]: item for item in raw_items}
    questions = load_json(ROOT / "tests" / "phase2" / "questions.json")["questions"]
    meta_by_id = {question["id"]: question for question in questions}

    if len(items) != 10 or {item["id"] for item in items} != {q["id"] for q in questions}:
        raise ValueError("Manual review must cover each of Q01-Q10 exactly once")
    if len(raw_items) != 10:
        raise ValueError("Raw evaluation must contain all ten completed questions")
    for item in items:
        raw = raw_by_id[item["id"]]
        meta = meta_by_id[item["id"]]
        if not raw.get("complete"):
            raise ValueError(f"{item['id']} is not complete in raw output")
        answerable = not meta["unanswerable"]
        if answerable:
            if not isinstance(item["answer_correct"], bool) or not isinstance(item["citation_correct"], bool):
                raise ValueError(f"{item['id']} answerable verdict must be boolean")
            if item["refusal_correct"] is not None:
                raise ValueError(f"{item['id']} refusal verdict must be null for answerable question")
        else:
            if not isinstance(item["refusal_correct"], bool):
                raise ValueError(f"{item['id']} refusal verdict must be boolean")
            if item["answer_correct"] is not None or item["citation_correct"] is not None:
                raise ValueError(f"{item['id']} answer/citation verdict must be null for unanswerable question")
        if not isinstance(item["hallucination_free"], bool) or not isinstance(item["task_success"], bool):
            raise ValueError(f"{item['id']} hallucination/task verdict must be boolean")
        if not item.get("note"):
            raise ValueError(f"{item['id']} requires a human-readable note")

    answerable_ids = [q["id"] for q in questions if not q["unanswerable"]]
    unanswerable_ids = [q["id"] for q in questions if q["unanswerable"]]
    by_id = {item["id"]: item for item in items}
    n_all = len(items)
    n_answerable = len(answerable_ids)
    n_unanswerable = len(unanswerable_ids)
    metrics = {
        "total_questions": n_all,
        "answerable_questions": n_answerable,
        "unanswerable_questions": n_unanswerable,
        "answer_correct": sum(by_id[qid]["answer_correct"] is True for qid in answerable_ids),
        "answer_accuracy": round(sum(by_id[qid]["answer_correct"] is True for qid in answerable_ids) / n_answerable, 4),
        "refusal_correct": sum(by_id[qid]["refusal_correct"] is True for qid in unanswerable_ids),
        "refusal_accuracy": round(sum(by_id[qid]["refusal_correct"] is True for qid in unanswerable_ids) / n_unanswerable, 4),
        "citation_correct": sum(by_id[qid]["citation_correct"] is True for qid in answerable_ids),
        "citation_accuracy": round(sum(by_id[qid]["citation_correct"] is True for qid in answerable_ids) / n_answerable, 4),
        "hallucination_free": sum(item["hallucination_free"] for item in items),
        "unsupported_claim_rate": round(1 - sum(item["hallucination_free"] for item in items) / n_all, 4),
        "task_success": sum(item["task_success"] for item in items),
        "task_success_rate": round(sum(item["task_success"] for item in items) / n_all, 4),
    }
    if "elapsed_seconds" in raw_items[0]:
        latencies = [float(item["elapsed_seconds"]) for item in raw_items]
    elif "wall_seconds" in raw_items[0]:
        latencies = [float(item["wall_seconds"]) for item in raw_items]
    else:
        latencies = []
    if latencies:
        metrics["average_latency_seconds"] = round(sum(latencies) / len(latencies), 3)
    manual["scoring_note"] = (
        "The denominator for answer accuracy, citation accuracy and question-level refusal accuracy is stated "
        "explicitly in metrics.json / the report. Unsupported-claim rate = 1 - hallucination-free count / 10. "
        "This is a small single-run synthetic acceptance test, not a production benchmark."
    )
    manual["metrics"] = metrics
    manual_path.write_text(json.dumps(manual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "id", "category", "answerable", "answer_correct", "refusal_correct",
                "citation_correct", "hallucination_free", "task_success", "manual_notes",
            ],
        )
        writer.writeheader()
        for item in items:
            meta = meta_by_id[item["id"]]
            writer.writerow({
                "id": item["id"],
                "category": meta["category"],
                "answerable": not meta["unanswerable"],
                "answer_correct": "" if item["answer_correct"] is None else item["answer_correct"],
                "refusal_correct": "" if item["refusal_correct"] is None else item["refusal_correct"],
                "citation_correct": "" if item["citation_correct"] is None else item["citation_correct"],
                "hallucination_free": item["hallucination_free"],
                "task_success": item["task_success"],
                "manual_notes": item["note"],
            })
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
