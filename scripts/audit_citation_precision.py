#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audit inline-citation highlights against the live local WeKnora instance.

The input contexts are produced from real answer text (citation number plus
the sentence it supports).  This script never calls an LLM and writes no
credentials: it only records the deterministic evidence spans returned by the
reading page's own API.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import document_preview  # noqa: E402
import rag  # noqa: E402


def _marked(value: Any, path: str = "") -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        marks = value.get("marks") or []
        if marks:
            text = str(value.get("text") or value.get("content") or "")
            found.append(
                {
                    "where": path.split("/")[-1],
                    "text": text,
                    "marks": marks,
                    "highlight": "".join(text[start:end] for start, end in marks),
                }
            )
        for key, child in value.items():
            if key != "marks":
                found.extend(_marked(child, f"{path}/{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_marked(child, f"{path}[{index}]"))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--answers",
        type=Path,
        default=ROOT / "evaluation/retest/results.json",
    )
    parser.add_argument(
        "--contexts",
        type=Path,
        default=ROOT / "evaluation/evidence-precision/citation-contexts-v2.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "evaluation/evidence-precision/live-verification.json",
    )
    args = parser.parse_args()

    answers = {
        item["id"]: item
        for item in json.loads(args.answers.read_text(encoding="utf-8"))["questions"]
    }
    contexts = json.loads(args.contexts.read_text(encoding="utf-8"))
    report: dict[str, Any] = {"questions": [], "totals": {"citations": 0, "none": 0}}
    for question_id, citations in contexts.items():
        item = answers[question_id]
        question = item["question"]
        hits = rag.retrieve(question)
        sources = {str(source["id"]): source["title"] for source in item["response"].get("sources", [])}
        for citation in citations:
            title = sources[citation["number"]]
            hit = next((value for value in hits if value["title"] == title), None)
            entry: dict[str, Any] = {
                "question_id": question_id,
                "number": citation["number"],
                "title": title,
                "claim": citation["claim"],
            }
            if hit is None:
                entry["error"] = "source title not in live retrieval hits"
            else:
                response = document_preview.fetch_preview(
                    hit["knowledge_id"],
                    hit["chunk_id"],
                    claim=citation["claim"],
                    question=question,
                    context=citation["context"],
                )
                view = response["view"]
                entry.update(
                    {
                        "kind": view["kind"],
                        "mode": view.get("evidence_mode"),
                        "count": view.get("evidence_count"),
                        "location": view.get("location"),
                        "highlights": _marked(view),
                    }
                )
                report["totals"]["citations"] += 1
                if not view.get("evidence_count"):
                    report["totals"]["none"] += 1
            report["questions"].append(entry)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for entry in report["questions"]:
        print(
            f"{entry['question_id']} [{entry['number']}] "
            f"{entry.get('mode', entry.get('error'))} "
            f"({entry.get('count', '')}) {entry['claim']}"
        )
        for span in entry.get("highlights", []):
            print(f"    → {span['highlight']}")
    print(json.dumps(report["totals"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
