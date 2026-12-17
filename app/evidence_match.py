#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Small, deterministic evidence matcher for citation -> original highlights.

The retriever returns a chunk and its source locators.  That identifies a
source range, but a chunk can contain many unrelated sentences or rows.  The
functions here rank the original document's *own* clauses/cells against the
question and the claim attached to one citation.  No model call, network
request, or generated text is involved.
"""
from __future__ import annotations

import difflib
import math
import re
import unicodedata
from collections import Counter
from typing import Any


_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]+")
_STOP_UNITS = {
    "什么", "哪些", "哪个", "多少", "怎样", "怎么", "如何", "是否", "能否",
    "请问", "一下", "这个", "这些", "那些", "其中", "进行", "相关", "有关",
    "情况", "方面", "内容", "以及", "或者", "如果", "那么", "就是", "一个",
    "哪些", "要看", "需要", "应当", "应该", "可以", "必须", "分别", "要求",
}


def _normalize(text: Any) -> str:
    """Normalize width/case and join thousands separators for comparison."""
    normalized = unicodedata.normalize("NFKC", str(text or "")).lower()
    while True:
        joined = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", normalized)
        if joined == normalized:
            break
        normalized = joined
    return normalized


def squash(text: Any) -> str:
    """Remove layout/punctuation noise while keeping CJK and ASCII values."""
    return re.sub(r"[^a-z0-9\u3400-\u9fff]+", "", _normalize(text))


def _numeric_tokens(text: Any) -> set[str]:
    """Concrete numeric/role anchors (P6, 650, 12000) that must survive a match."""
    return {
        token
        for token in re.findall(r"[a-z0-9]+", _normalize(text))
        if any(character.isdigit() for character in token)
    }


def units(text: Any) -> set[str]:
    """CJK character bigrams plus ASCII words/numbers (P6, 650, 12000)."""
    out: set[str] = set()
    # Tokenize *before* removing punctuation/whitespace.  Otherwise a claim
    # such as "650元…3晚…650×3=1950" is squashed into one numeric token
    # ("65031950") and the concrete number that proves the claim disappears.
    normalized = _normalize(text)
    for run in _TOKEN_RE.findall(normalized):
        if run[0].isascii():
            out.add(run)
        elif len(run) >= 2:
            out.update(run[index:index + 2] for index in range(len(run) - 1))
    return out - _STOP_UNITS


def _base_weight(unit: str) -> float:
    # A concrete role/number such as P6 or 12000 is much stronger evidence
    # than one generic two-character Chinese word.
    if any(character.isdigit() for character in unit):
        return 4.0
    return 2.0 if unit[0].isascii() else 1.0


def _lcs_length(left: str, right: str) -> int:
    if not left or not right:
        return 0
    match = difflib.SequenceMatcher(None, left, right, autojunk=False).find_longest_match(
        0, len(left), 0, len(right)
    )
    return int(match.size)


def clause_spans(text: str, *, split_on_comma: bool = True) -> list[tuple[int, int]]:
    """Return non-empty clause spans in ``text`` (indices into ``text``).

    Full stops, semicolons, and (optionally) commas/enumeration commas make
    small evidence units.  Whitespace is kept inside a span so the caller can
    faithfully apply marks to the original display text.
    """
    if not text:
        return []
    # Keep enumeration commas inside a clause.  A fact such as
    # “产品/服务质量40分、交付30分” spans two adjacent list items; splitting
    # on “、” would make neither item contain both the label and its value.
    punctuation = "。；;！？!?：:" + ("，," if split_on_comma else "")
    found: list[tuple[int, int]] = []
    start = 0
    for index, character in enumerate(text):
        # Do not split inside a thousands separator such as 12,000 or
        # 1,250,000: the comma is part of a numeric literal, not a clause end.
        if (
            character == ","
            and index > start
            and index + 1 < len(text)
            and text[index - 1].isdigit()
            and text[index + 1].isdigit()
        ):
            continue
        if character in punctuation:
            end = index + 1
            if text[start:end].strip():
                found.append((start, end))
            start = end
    if start < len(text) and text[start:].strip():
        found.append((start, len(text)))
    # Strip layout padding only at the edges, never inside the clause.
    cleaned: list[tuple[int, int]] = []
    for begin, end in found:
        while begin < end and text[begin].isspace():
            begin += 1
        while end > begin and text[end - 1].isspace():
            end -= 1
        # Markdown bullet/blockquote markers are layout, not evidence text.
        marker = re.match(r"^(?:[-*+>]\s+|#{1,6}\s+)", text[begin:end])
        if marker:
            begin += marker.end()
        if begin < end and squash(text[begin:end]):
            cleaned.append((begin, end))
    return cleaned


_ATOM_BREAK_RE = re.compile(
    r"→|->|并且|而且|(?<![而])且(?=[需应须要可还也经由])|并(?=[需应须要可提交完成列入暂停执行])"
)
_LEADING_CONNECTOR_RE = re.compile(
    r"^(?:此外|另外|同时|并且|而且|以及|以及|和|与|及|或)\s*[，,、；;：:]?\s*"
)


def _claim_atoms(text: str) -> list[str]:
    """Split a long claim into fact-sized pieces without losing its wording.

    The split is deliberately punctuation driven (the same convention as the
    source candidates).  It has no model or word-segmentation dependency.
    """
    atoms: list[str] = []
    for start, end in clause_spans(text, split_on_comma=True):
        span = text[start:end]
        cursor = 0
        pieces: list[str] = []
        for match in _ATOM_BREAK_RE.finditer(span):
            piece = span[cursor:match.start()]
            if squash(piece):
                pieces.append(piece)
            cursor = match.end()
        piece = span[cursor:]
        if squash(piece):
            pieces.append(piece)
        for piece in pieces:
            # “住宿费：650元…”“响应与确认：15分钟内…” — the leading label is
            # not itself evidence. Matching it would paint a header/title in
            # addition to the substantive clause that follows the colon.
            if piece.rstrip().endswith(("：", ":")):
                continue
            cleaned = _LEADING_CONNECTOR_RE.sub("", piece).strip()
            cleaned = cleaned.strip(" \t\r\n，,、；;：:。")
            # A lone label (for example “质量”) is too ambiguous to highlight.
            if len(squash(cleaned)) >= 3 and units(cleaned):
                atoms.append(cleaned)
    return atoms


def _weights_for(candidate_units: list[set[str]]):
    """Return an idf-like weight function fitted to the current candidates."""
    frequencies = Counter(unit for values in candidate_units for unit in values)
    total = len(candidate_units)

    def weight(unit: str) -> float:
        return _base_weight(unit) * (
            1.0 + math.log((total + 1.0) / (frequencies.get(unit, 0) + 1.0))
        )

    return weight


def select_evidence(
    candidates: list[dict[str, Any]],
    *,
    claim: str,
    question: str,
    context: str = "",
    max_claim: int = 9,
    max_question: int = 5,
) -> list[int]:
    """Select the smallest original clauses/cells that support the claim.

    Each factual piece of an inline claim is aligned separately.  A concrete
    figure or role (650, 12000, P6) must exist in the chosen source candidate,
    which prevents selecting a different row merely because it repeats the
    surrounding wording.  When no piece clears the precision threshold the
    result is empty: an honest miss is preferred to an unrelated highlight.

    A whole-source-card link has no inline claim and falls back to ranking by
    the question.  ``context`` is an optional surrounding sentence used only
    to break ties (for example the antecedent of “该采购方式”).
    """
    if not candidates:
        return []
    claim_text = str(claim or "").strip()
    question_text = str(question or "").strip()
    context_text = str(context or "").strip()
    if not claim_text and not question_text:
        return []

    candidate_texts = [str(item.get("text", "")) for item in candidates]
    candidate_units = [units(value) for value in candidate_texts]
    candidate_numbers = [_numeric_tokens(value) for value in candidate_texts]
    weight = _weights_for(candidate_units)
    context_units = units(context_text) | units(question_text)

    if claim_text:
        atoms = _claim_atoms(claim_text)
        if not atoms:
            return []
        chosen: set[int] = set()
        for atom in atoms:
            atom_units = units(atom)
            required_numbers = _numeric_tokens(atom)
            if not atom_units:
                continue
            atom_total = sum(weight(unit) for unit in atom_units)
            normalized_atom = squash(atom)
            short_atom = len(squash(atom)) <= 4 and not required_numbers
            small_unit_set = len(atom_units) <= 4 and bool(context_units)
            scored_atoms: list[dict[str, Any]] = []
            for index, values in enumerate(candidate_units):
                if required_numbers and not required_numbers <= candidate_numbers[index]:
                    continue
                hits = atom_units & values
                if not hits:
                    continue
                hit_weight = sum(weight(unit) for unit in hits)
                coverage = hit_weight / atom_total if atom_total else 0.0
                # Require actual overlap, not a numerical coincidence alone.
                # A digit/role is highly specific, so its longer weight can
                # carry a short factual phrase with slightly lower lexical
                # coverage, but never an unrelated candidate with a lone word.
                lcs = _lcs_length(normalized_atom, squash(candidate_texts[index]))
                lcs_ratio = lcs / max(1, len(normalized_atom))
                contextual = context_units & values
                context_weight = sum(weight(unit) for unit in contextual - hits)
                # Context is a disambiguator, not a blind boost: allow it to
                # break ties between structurally similar rows/clauses, but
                # still require the atom itself to clear coverage thresholds.
                context_bonus = min(1.20, 0.018 * context_weight)
                score = coverage + 0.055 * lcs_ratio + context_bonus
                scored_atoms.append(
                    {
                        "index": index,
                        "score": score,
                        "coverage": coverage,
                        "lcs_ratio": lcs_ratio,
                        "hit_weight": hit_weight,
                        "context_bonus": context_bonus,
                    }
                )
            if not scored_atoms:
                continue
            # Context may select between rows/clauses whose wording supports
            # the atom about equally well.  It must not promote a loosely
            # related sentence over a near-verbatim one, so retain only the
            # strongest lexical tier before using context as a tie-breaker.
            best_coverage = max(row["coverage"] for row in scored_atoms)
            scored_atoms = [
                row for row in scored_atoms
                if row["coverage"] >= best_coverage - 0.12
            ]
            filtered: list[dict[str, Any]] = []
            for row in scored_atoms:
                required_coverage = 0.34
                if required_numbers and not row["context_bonus"]:
                    required_coverage = 0.42
                if small_unit_set:
                    required_coverage = 0.30
                if row["coverage"] < required_coverage:
                    continue
                if not required_numbers and row["hit_weight"] < 2.3:
                    continue
                if short_atom and row["context_bonus"] < 0.035 and row["lcs_ratio"] < 0.65:
                    # Very short generic words (“仍为C级”) need contextual or
                    # exact-clause support rather than accidental overlap.
                    continue
                filtered.append(row)
            if not filtered:
                continue
            scored_atoms = filtered
            best = max(scored_atoms, key=lambda row: (row["score"], -row["index"]))
            chosen.add(best["index"])
            if len(chosen) >= max_claim:
                break
        return sorted(chosen)

    # Whole-source-card mode: no quoted sentence exists, so use the question
    # as the ranking context.  Keep the selection conservative as well.
    question_units = units(question_text)
    if not question_units:
        return []
    question_total = sum(weight(unit) for unit in question_units)
    scored_questions: list[dict[str, Any]] = []
    for index, values in enumerate(candidate_units):
        hits = question_units & values
        if not hits:
            continue
        score = sum(weight(unit) for unit in hits) / question_total if question_total else 0.0
        scored_questions.append({"index": index, "score": score})
    scored_questions.sort(key=lambda row: (-row["score"], row["index"]))
    if not scored_questions or scored_questions[0]["score"] < 0.17:
        return []
    top_score = scored_questions[0]["score"]
    selected_questions = [
        row["index"]
        for row in scored_questions[:max_question]
        if row["score"] >= max(0.17, 0.62 * top_score)
    ]
    return sorted(selected_questions)


def merge_marks(marks: list[list[int]] | list[tuple[int, int]], length: int | None = None) -> list[list[int]]:
    """Clip, sort and merge overlapping/adjacent character ranges."""
    cleaned: list[tuple[int, int]] = []
    for pair in marks:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        start, end = int(pair[0]), int(pair[1])
        if length is not None:
            start, end = max(0, start), min(length, end)
        if end > start:
            cleaned.append((start, end))
    cleaned.sort()
    merged: list[list[int]] = []
    for start, end in cleaned:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def choose_evidence(
    candidates: list[dict[str, Any]],
    *,
    claim: str,
    question: str,
    context: str = "",
) -> tuple[list[int], str]:
    """Choose evidence by the narrowest available context.

    An inline citation carries the sentence it supports.  If that sentence is
    a calculation or paraphrase with no reliable lexical link to the original,
    returning no highlight is safer than marking an unrelated row selected by
    question overlap.  A whole-source card carries no inline claim and has the
    question available as its only contextual hint.
    """
    if str(claim or "").strip():
        selected = select_evidence(candidates, claim=claim, question=question, context=context)
        return (selected, "claim") if selected else ([], "none")
    if str(question or "").strip():
        selected = select_evidence(candidates, claim="", question=question, context=context)
        if selected:
            return selected, "question"
    return [], "none"
