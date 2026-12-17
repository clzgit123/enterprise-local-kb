#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only original-document previews for citation tracing.

WeKnora stores both the source bytes and the parsed Markdown chunks.  A chunk
also records its ``source_locators``.  This module turns those locators into
stable highlights in a human-readable rendering of the *original* file:

* TXT / Markdown -> original line ranges;
* DOCX           -> OOXML paragraphs and real tables, in body order;
* PDF            -> extracted text grouped by page (no page bitmap is needed);
* XLSX           -> real rows / columns / merged cells, grouped by worksheet.

Only local, read-only WeKnora API calls are made.  No API key is ever returned
to the browser or included in error messages.
"""
from __future__ import annotations

import io
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, time as datetime_time
from pathlib import Path
from typing import Any
from urllib.parse import quote

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import evidence_match  # type: ignore  # noqa: E402
    import rag  # type: ignore  # noqa: E402
else:
    from . import evidence_match  # type: ignore  # noqa: E402
    from . import rag  # type: ignore  # noqa: E402


class PreviewError(RuntimeError):
    """An error safe to show to the browser."""


MAX_DOCUMENT_BYTES = 30 * 1024 * 1024
MAX_CHUNK_PAGES = 50
MAX_XLSX_ROWS = 1000
MAX_XLSX_COLUMNS = 80
MAX_CLAIM_CHARS = 500
MAX_QUESTION_CHARS = 600
MAX_CONTEXT_CHARS = 1000
EXTENSIONS = {".txt", ".md", ".markdown", ".docx", ".pdf", ".xlsx"}


def _context_text(value: Any, limit: int) -> str:
    """Keep URL-provided matching context bounded and never echo it in errors."""
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _api_base(settings: rag.Settings) -> str:
    return settings.weknora_url if settings.weknora_url.endswith("/api/v1") else settings.weknora_url + "/api/v1"


def _compact(text: Any) -> str:
    """Normalize text only for locator matching; never alter display content."""
    return re.sub(r"\s+", "", str(text or ""))


def _squash(text: Any) -> str:
    """Remove Markdown/punctuation noise so table quotes match real cell text."""
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", str(text or ""))


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return []
    return []


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _ranges_label(numbers: list[int]) -> str:
    """Compact sorted integers: [1,2,3,5] -> '1–3、5'."""
    values = sorted(set(numbers))
    if not values:
        return ""
    groups: list[str] = []
    start = previous = values[0]
    for value in values[1:] + [values[-1] + 2]:
        if value == previous + 1:
            previous = value
            continue
        groups.append(str(start) if start == previous else f"{start}–{previous}")
        start = previous = value
    return "、".join(groups)


def _locators_for(chunk: dict[str, Any]) -> list[dict[str, Any]]:
    raw = chunk.get("source_locators")
    if raw is None:
        raw = chunk.get("sourceLocators")
    return [item for item in _as_list(raw) if isinstance(item, dict)]


# ---------------------------------------------------------------------------
# Plain text and Markdown
# ---------------------------------------------------------------------------
def _text_view(
    text: str,
    locators: list[dict[str, Any]],
    content: str,
    *,
    claim: str = "",
    question: str = "",
    context: str = "",
) -> dict[str, Any]:
    has_context = bool(claim or question)
    ranges: list[tuple[int, int]] = []
    for loc in locators:
        if str(loc.get("type") or "") != "text":
            continue
        start = max(0, _int(loc.get("start"), 0))
        end = min(len(text), _int(loc.get("end"), len(text)))
        if end > start:
            ranges.append((start, end))
    # Fallback for parsers/WeKnora versions that omitted offsets: locate the
    # chunk's exact text, or if only whitespace differs, match a compact form.
    if not ranges and content:
        index = text.find(content)
        if index >= 0:
            ranges.append((index, index + len(content)))
        else:
            stripped_chars: list[str] = []
            positions: list[int] = []
            for position, character in enumerate(text):
                if not character.isspace():
                    stripped_chars.append(character)
                    positions.append(position)
            haystack = "".join(stripped_chars)
            needle = _compact(content)
            at = haystack.find(needle) if needle else -1
            if at >= 0 and needle:
                ranges.append((positions[at], positions[at + len(needle) - 1] + 1))

    looks_markdown = bool(re.search(r"^#{1,6}\s+", text, re.M))
    lines: list[dict[str, Any]] = []
    offset = 0
    saw_heading = False
    for number, raw_line in enumerate(text.splitlines(keepends=True), 1):
        line = raw_line.rstrip("\r\n")
        start = offset
        end = start + len(line)
        offset += len(raw_line)
        focus = bool(line.strip()) and any(start < e and end > s for s, e in ranges)
        level = 0
        display = line
        match = re.match(r"^(#{1,6})\s+(.*)$", line)
        if match:
            level = len(match.group(1))
            display = match.group(2).rstrip("#").rstrip()
            saw_heading = True
        elif not looks_markdown and line.strip():
            if re.match(r"^第[一二三四五六七八九十百零〇0-9]+[章节篇](\s|$)", line.strip()):
                level = 1
                saw_heading = True
            elif number == 1 or (not saw_heading and number <= 2):
                level = 1
                saw_heading = True
        lines.append({"number": number, "text": display, "level": level, "focus": focus})
    evidence_mode = "locator"
    evidence_count = 0
    if has_context:
        candidates: list[dict[str, Any]] = []
        refs: list[tuple[int, int, int]] = []
        for line_index, line in enumerate(lines):
            # Document/file titles and section headings label the evidence;
            # they rarely contain the fact itself.  Letting a title match a
            # question that names the policy produces a confident-looking
            # highlight with no supporting fact.
            if line["level"]:
                continue
            for start, end in evidence_match.clause_spans(line["text"], split_on_comma=True):
                candidates.append({"text": line["text"][start:end]})
                refs.append((line_index, start, end))
        selected, evidence_mode = evidence_match.choose_evidence(
            candidates, claim=claim, question=question, context=context
        )
        marks_by_line: dict[int, list[list[int]]] = {}
        for candidate_index in selected:
            line_index, start, end = refs[candidate_index]
            marks_by_line.setdefault(line_index, []).append([start, end])
        for line_index, line in enumerate(lines):
            marks = evidence_match.merge_marks(marks_by_line.get(line_index, []), len(line["text"]))
            line["marks"] = marks
            line["focus"] = bool(marks)
            evidence_count += len(marks)
        if not evidence_count:
            evidence_mode = "none"
    focused = [line["number"] for line in lines if line["focus"]]
    if focused:
        location = f"原文第 {focused[0]}–{focused[-1]} 行" if focused[0] != focused[-1] else f"原文第 {focused[0]} 行"
    else:
        location = "原文"
    return {
        "kind": "text",
        "format": "markdown" if looks_markdown else "plain",
        "line_count": len(lines),
        "lines": lines,
        "location": location,
        "matched": bool(focused),
        "evidence_mode": evidence_mode,
        "evidence_count": evidence_count,
    }


# ---------------------------------------------------------------------------
# DOCX: retain real document order (paragraphs and tables)
# ---------------------------------------------------------------------------
def _docx_heading_level(style_name: str) -> int:
    name = style_name or ""
    lowered = name.lower().strip()
    if lowered in ("title", "标题"):
        return 1
    match = re.search(r"(?:heading|标题)\s*(\d)", lowered)
    return min(6, max(1, int(match.group(1)))) if match else 0


def _docx_blocks(data: bytes) -> list[dict[str, Any]]:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = Document(io.BytesIO(data))
    blocks: list[dict[str, Any]] = []
    for child in document.element.body.iterchildren():
        local = str(child.tag).rsplit("}", 1)[-1]
        if local == "p":
            paragraph = Paragraph(child, document)
            style_name = ""
            try:
                style_name = paragraph.style.name if paragraph.style is not None else ""
            except (AttributeError, ValueError):
                pass
            blocks.append(
                {
                    "kind": "paragraph",
                    "text": paragraph.text,
                    "style": style_name,
                    "level": _docx_heading_level(style_name),
                    "rows": [],
                }
            )
        elif local == "tbl":
            table = Table(child, document)
            rows = [[cell.text for cell in row.cells] for row in table.rows]
            blocks.append({"kind": "table", "text": "", "style": "", "level": 0, "rows": rows})
    return blocks


def _docx_offset(blocks: list[dict[str, Any]], locators: list[dict[str, Any]]) -> int:
    """Map WeKnora's 1-based body locator to python-docx's 0-based body index."""
    best_offset, best_score = -1, -1
    for offset in (-2, -1, 0, 1, 2):
        score = 0
        for loc in locators:
            if str(loc.get("type") or "") != "docx":
                continue
            index = _int(loc.get("block"), 0) + offset
            quote = _squash(loc.get("quote"))
            if not 0 <= index < len(blocks) or not quote:
                continue
            block = blocks[index]
            haystack = _squash(block["text"] if block["kind"] == "paragraph" else "".join(
                "".join(row) for row in block["rows"]
            ))
            if haystack and (quote in haystack or haystack in quote):
                score += 1
        if score > best_score:
            best_offset, best_score = offset, score
    return best_offset


def _docx_view(
    data: bytes,
    locators: list[dict[str, Any]],
    *,
    claim: str = "",
    question: str = "",
    context: str = "",
) -> dict[str, Any]:
    has_context = bool(claim or question)
    blocks = _docx_blocks(data)
    offset = _docx_offset(blocks, locators)
    by_index: dict[int, list[dict[str, Any]]] = {}
    for loc in locators:
        if str(loc.get("type") or "") == "docx" and loc.get("quote"):
            by_index.setdefault(_int(loc.get("block"), 0) + offset, []).append(loc)
    candidates: list[dict[str, Any]] = []
    refs: list[tuple[Any, ...]] = []
    for index, block in enumerate(blocks):
        if block["kind"] == "paragraph":
            text = block["text"]
            if not text.strip():
                continue
            for start, end in evidence_match.clause_spans(text, split_on_comma=True):
                candidates.append({"text": text[start:end]})
                refs.append(("paragraph", index, start, end))
        else:
            rows = block["rows"]
            if not rows:
                continue
            header = rows[0] if len(rows) > 1 else []
            for row_index, row in enumerate(rows):
                row_label = next((value.strip() for value in row if value.strip()), "")
                for column_index, cell_text in enumerate(row):
                    if not cell_text.strip():
                        continue
                    column_label = header[column_index] if row_index > 0 and column_index < len(header) else ""
                    context = " ".join(
                        part for part in (cell_text, row_label if row_index > 0 else "", column_label) if part
                    )
                    candidates.append({"text": context})
                    refs.append(("cell", index, row_index, column_index, len(cell_text)))

    paragraph_marks: dict[int, list[list[int]]] = {}
    selected_cells: set[tuple[int, int, int]] = set()
    evidence_mode = "locator"
    evidence_count = 0
    if has_context:
        selected, evidence_mode = evidence_match.choose_evidence(
            candidates, claim=claim, question=question, context=context
        )
        for candidate_index in selected:
            ref = refs[candidate_index]
            if ref[0] == "paragraph":
                _, index, start, end = ref
                paragraph_marks.setdefault(index, []).append([start, end])
            else:
                selected_cells.add((ref[1], ref[2], ref[3]))
        for index, marks in paragraph_marks.items():
            paragraph_marks[index] = evidence_match.merge_marks(marks, len(blocks[index]["text"]))
            evidence_count += len(paragraph_marks[index])
        evidence_count += len(selected_cells)
        if not evidence_count:
            evidence_mode = "none"

    rendered: list[dict[str, Any]] = []
    focused_indices: list[int] = []
    for index, block in enumerate(blocks):
        if block["kind"] == "paragraph":
            if not block["text"].strip():
                continue
            marks = paragraph_marks.get(index, []) if has_context else []
            focus = bool(marks) if has_context else index in by_index
            if focus:
                focused_indices.append(index)
            paragraph = {
                "id": f"block-{index}",
                "kind": "paragraph",
                "level": block["level"],
                "style": block["style"],
                "text": block["text"],
                "focus": focus,
            }
            if has_context:
                paragraph["marks"] = marks
            rendered.append(paragraph)
        else:
            if has_context:
                rendered_rows: list[dict[str, Any]] = []
                row_focus: list[bool] = []
                for row_index, row in enumerate(block["rows"]):
                    rendered_cells: list[dict[str, Any]] = []
                    any_cell = False
                    for column_index, cell_text in enumerate(row):
                        cell_focus = (index, row_index, column_index) in selected_cells
                        any_cell = any_cell or cell_focus
                        cell: dict[str, Any] = {"text": cell_text}
                        if cell_focus:
                            cell["focus"] = True
                            cell["marks"] = [[0, len(cell_text)]] if cell_text else []
                        rendered_cells.append(cell)
                    row_focus.append(any_cell)
                    rendered_rows.append({"cells": rendered_cells, "focus": any_cell})
                focus = any(row_focus)
            else:
                relevant = by_index.get(index, [])
                quotes = [_squash(loc.get("quote")) for loc in relevant if _squash(loc.get("quote"))]
                row_focus = []
                for row in block["rows"]:
                    row_value = _squash("".join(row))
                    if not relevant or not row_value:
                        row_focus.append(False)
                    else:
                        row_focus.append(any(row_value in q or q in row_value for q in quotes))
                if relevant and not any(row_focus):
                    row_focus = [True for _ in block["rows"]]
                focus = any(row_focus)
                rendered_rows = [
                    {"cells": [{"text": cell} for cell in row], "focus": bool(row_focus[i])}
                    for i, row in enumerate(block["rows"])
                ]
            if focus:
                focused_indices.append(index)
            table = {
                "id": f"block-{index}",
                "kind": "table",
                "rows": rendered_rows,
                "focus": focus,
            }
            rendered.append(table)
    if focused_indices:
        location = "Word 正文第 " + _ranges_label([index + 1 for index in focused_indices]) + " 个内容块"
    else:
        location = "Word 原文"
    return {
        "kind": "docx",
        "blocks": rendered,
        "location": location,
        "matched": bool(focused_indices),
        "evidence_mode": evidence_mode,
        "evidence_count": evidence_count,
    }


# ---------------------------------------------------------------------------
# PDF: page text rendering with line-level highlights (no rasterization)
# ---------------------------------------------------------------------------
def _pdf_heading(line: str) -> bool:
    value = line.strip()
    return bool(
        re.match(r"^第[一二三四五六七八九十百零〇0-9]+章(?:\s|$)", value)
        or re.match(r"^\d+(?:\.\d+)+\s+\S.{0,30}$", value)
        or re.match(r"^\d+\s+\S.{0,22}$", value)
    )


def _pdf_blocks(lines: list[str]) -> list[dict[str, Any]]:
    """Rejoin hard-wrapped PDF lines into readable evidence-sized blocks.

    ``pypdf`` breaks a Chinese sentence at the page's physical line width.
    Comparing a citation claim with one such line loses half the evidence.
    Paragraphs are rebuilt only for matching; the display keeps its original
    line geometry and maps selected clauses back to those lines.
    """
    blocks: list[dict[str, Any]] = []
    buffer: list[tuple[int, str]] = []

    def flush() -> None:
        if not buffer:
            return
        text = "".join(part for _, part in buffer)
        blocks.append(
            {
                "text": text,
                "line_slots": [{"line": line_index, "length": len(part)} for line_index, part in buffer],
            }
        )
        buffer.clear()

    for line_index, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            flush()
            continue
        table_header = ("季度综合得分" in line or "综合得分" in line) and "管理动作" in line
        table_row = bool(re.match(r"^[A-ZＡ-Ｚ]\s*级\s+", line))
        metadata = "文件编号" in line and ("版本" in line or "生效日期" in line)
        if _pdf_heading(line) or table_header or table_row or metadata:
            flush()
            buffer.append((line_index, line))
            flush()
            continue
        if buffer and buffer[-1][1].endswith(("。", "！", "？", "；", "!", "?", ";")):
            flush()
        buffer.append((line_index, line))
        if line.endswith(("。", "！", "？", "；", "!", "?", ";")):
            flush()
    flush()
    return blocks


def _block_span_to_line_marks(
    block: dict[str, Any],
    start: int,
    end: int,
    marks_by_line: dict[int, list[list[int]]],
) -> None:
    cursor = 0
    for slot in block["line_slots"]:
        length = _int(slot.get("length"), 0)
        slot_end = cursor + length
        overlap_start, overlap_end = max(start, cursor), min(end, slot_end)
        if overlap_end > overlap_start:
            marks_by_line.setdefault(_int(slot.get("line"), 0), []).append(
                [overlap_start - cursor, overlap_end - cursor]
            )
        if slot_end >= end:
            break
        cursor = slot_end


def _pdf_view(
    data: bytes,
    locators: list[dict[str, Any]],
    *,
    claim: str = "",
    question: str = "",
    context: str = "",
) -> dict[str, Any]:
    has_context = bool(claim or question)
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    page_lines: list[list[str]] = []
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception:  # noqa: BLE001 - a damaged page should not hide the others
            text = ""
        page_lines.append([line.strip() for line in text.splitlines() if line.strip()])

    evidence_mode = "locator"
    evidence_count = 0
    all_selected_marks: dict[int, dict[int, list[list[int]]]] = {}
    if has_context:
        candidates: list[dict[str, Any]] = []
        refs: list[tuple[int, int, int, int]] = []
        page_blocks: list[list[dict[str, Any]]] = []
        for page_index, lines in enumerate(page_lines):
            blocks = _pdf_blocks(lines)
            page_blocks.append(blocks)
            for block_index, block in enumerate(blocks):
                for start, end in evidence_match.clause_spans(block["text"], split_on_comma=True):
                    candidates.append({"text": block["text"][start:end]})
                    refs.append((page_index, block_index, start, end))
        selected, evidence_mode = evidence_match.choose_evidence(
            candidates, claim=claim, question=question, context=context
        )
        marks_by_page: dict[int, dict[int, list[list[int]]]] = {}
        for candidate_index in selected:
            page_index, block_index, start, end = refs[candidate_index]
            page_marks = marks_by_page.setdefault(page_index, {})
            _block_span_to_line_marks(page_blocks[page_index][block_index], start, end, page_marks)
        for page_index, marks in marks_by_page.items():
            merged = {
                line_index: evidence_match.merge_marks(parts, len(page_lines[page_index][line_index]))
                for line_index, parts in marks.items()
            }
            all_selected_marks[page_index] = {line: parts for line, parts in merged.items() if parts}
            evidence_count += sum(len(parts) for parts in merged.values())
        if not evidence_count:
            evidence_mode = "none"

    page_counts: dict[int, list[dict[str, Any]]] = {}
    for loc in locators:
        if str(loc.get("type") or "") == "pdf":
            try:
                number = int(loc.get("page"))
            except (TypeError, ValueError):
                continue
            page_counts.setdefault(number, []).append(loc)
    pages: list[dict[str, Any]] = []
    focused_pages: list[int] = []
    for number, lines in enumerate(page_lines, 1):
        relevant = page_counts.get(number, [])
        quotes = [_compact(loc.get("quote")) for loc in relevant if _compact(loc.get("quote"))]
        rendered: list[dict[str, Any]] = []
        if has_context:
            marks_for_page = all_selected_marks.get(number - 1, {})
            for line_index, cleaned in enumerate(lines):
                marks = marks_for_page.get(line_index, [])
                rendered.append({"text": cleaned, "focus": bool(marks), "marks": marks})
            matched = any(line["focus"] for line in rendered)
            fallback = False
            page_rendered = rendered
        else:
            for cleaned in lines:
                normalized = _compact(cleaned)
                focus = bool(normalized) and any(normalized in quote for quote in quotes)
                if focus:
                    # Tiny punctuation-only lines can trivially match; do not treat
                    # them as a meaningful quote match.
                    if len(_squash(cleaned)) < 2:
                        focus = False
                rendered.append({"text": cleaned, "focus": focus})
            matched = any(line["focus"] for line in rendered)
            fallback = bool(relevant and rendered and not matched)
            if fallback:
                # No citation context was supplied (legacy locator-only link).
                for line in rendered:
                    line["focus"] = True
            page_rendered = rendered
        if any(line["focus"] for line in page_rendered):
            focused_pages.append(number)
        pages.append(
            {
                "number": number,
                "lines": page_rendered,
                "has_locator": bool(relevant),
                "fallback": fallback,
            }
        )
    location = f"PDF 第 {_ranges_label(focused_pages)} 页" if focused_pages else "PDF 原文"
    fallback_pages = [page["number"] for page in pages if page["fallback"]]
    return {
        "kind": "pdf",
        "pages": pages,
        "location": location,
        "matched": bool(focused_pages),
        "page_level_fallback": fallback_pages,
        "evidence_mode": evidence_mode,
        "evidence_count": evidence_count,
    }


# ---------------------------------------------------------------------------
# XLSX: real worksheets, row spans, merged cells
# ---------------------------------------------------------------------------
def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (datetime, date, datetime_time)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    return str(value)


def _xlsx_effective_values(sheet: Any, row_count: int, column_count: int) -> list[list[str]]:
    """Cell texts with merged-range values copied for header/row context only.

    The rendering path below still omits cells covered by a merge, so copying
    these values does not repeat or invent displayed cells.
    """
    values = [
        [""] * (column_count + 1)
        for _ in range(row_count + 1)
    ]
    for row in range(1, row_count + 1):
        for column in range(1, column_count + 1):
            values[row][column] = _cell_text(sheet.cell(row, column).value).strip()
    for merged in sheet.merged_cells.ranges:
        min_col, min_row, max_col, max_row = merged.bounds
        min_row, min_col = max(1, min_row), max(1, min_col)
        max_row, max_col = min(row_count, max_row), min(column_count, max_col)
        if min_row > max_row or min_col > max_col:
            continue
        anchor = values[min_row][min_col]
        if not anchor:
            continue
        for row in range(min_row, max_row + 1):
            for column in range(min_col, max_col + 1):
                values[row][column] = anchor
    return values


def _xlsx_first_data_row(values: list[list[str]], row_count: int) -> int:
    """Find the first table row using a conservative spreadsheet heuristic.

    Headers are short labels above data.  A data row typically contains a code
    such as P6, at least one numeric/percentage value, arrows, or an amount
    range.  The first such row starts the table; title and header rows above
    it become header context rather than evidence candidates themselves.
    """
    for row in range(1, min(row_count, 15) + 1):
        nonempty = [value for value in values[row][1:] if value]
        if len(nonempty) < 3:
            continue
        if any(re.fullmatch(r"[A-ZＡ-Ｚ]{1,2}\d{1,3}", value) for value in nonempty[:3]):
            return row
        numeric = sum(
            bool(re.fullmatch(r"[+-]?[\d,]+(?:\.\d+)?%?", value.replace(" ", "")))
            for value in nonempty[1:]
        )
        if numeric >= 1:
            return row
        if any("→" in value for value in nonempty):
            return row
        if any(re.search(r"(?:小于|大于|不超过|不低于|以上|以下|至).*\d", value) for value in nonempty[:2]):
            return row
    return max(1, row_count + 1)


def _xlsx_header_rows(
    values: list[list[str]], first_data: int, column_count: int
) -> list[int]:
    """Use only the contiguous header band directly above the table body.

    Title banners and footnotes are often merged across every column.  Treating
    those full-width values as a column header would make every numeric cell
    in that column look relevant to every claim on the worksheet.
    """
    rows: list[int] = []
    row = first_data - 1
    while row >= 1:
        nonempty = [values[row][column] for column in range(1, column_count + 1) if values[row][column]]
        distinct = set(nonempty)
        if len(nonempty) < 2 or len(distinct) < 2 or max((len(value) for value in distinct), default=0) > 60:
            break
        rows.append(row)
        row -= 1
    return sorted(rows)


def _xlsx_data_rows(
    values: list[list[str]], first_data: int, row_count: int, column_count: int
) -> list[int]:
    """Return the contiguous real table rows, stopping at a blank/footnote band."""
    rows: list[int] = []
    for row in range(first_data, row_count + 1):
        nonempty = [values[row][column] for column in range(1, column_count + 1) if values[row][column]]
        # Real records have a row key in the first column and several distinct
        # values.  A merged footnote is repeated in every column, so it fails
        # the distinct-value test and ends the data band.
        if not values[row][1] or len(nonempty) < 3 or len(set(nonempty)) < 3:
            break
        rows.append(row)
    return rows


def _xlsx_view(
    data: bytes,
    locators: list[dict[str, Any]],
    *,
    claim: str = "",
    question: str = "",
    context: str = "",
) -> dict[str, Any]:
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter

    workbook = load_workbook(io.BytesIO(data), data_only=True, read_only=False)
    has_context = bool(claim or question)
    selected_cells: dict[str, set[tuple[int, int]]] = {}
    evidence_mode = "locator"
    evidence_count = 0
    if has_context:
        candidates: list[dict[str, Any]] = []
        refs: list[tuple[str, int, int]] = []
        for sheet in workbook.worksheets:
            row_count = min(_int(sheet.max_row, 0), MAX_XLSX_ROWS)
            column_count = min(_int(sheet.max_column, 0), MAX_XLSX_COLUMNS)
            values = _xlsx_effective_values(sheet, row_count, column_count)
            first_data = _xlsx_first_data_row(values, row_count)
            header_rows = _xlsx_header_rows(values, first_data, column_count)
            for row in _xlsx_data_rows(values, first_data, row_count, column_count):
                row_parts: list[str] = []
                for column in range(1, min(column_count, 2) + 1):
                    value = values[row][column]
                    if value and value not in row_parts:
                        row_parts.append(value)
                if not row_parts:
                    continue
                row_context = " ".join(row_parts)
                # The first columns are the row's key (for example the method
                # “竞争性谈判”). Include their real headers as ranking context
                # too, so “该采购方式需签书面合同” can resolve the antecedent.
                row_headers: list[str] = []
                for header_row in header_rows:
                    for header_column in range(1, min(column_count, 2) + 1):
                        label = values[header_row][header_column]
                        if label and label not in row_headers:
                            row_headers.append(label)
                for column in range(1, column_count + 1):
                    cell_value = values[row][column]
                    if not cell_value or not _cell_text(sheet.cell(row, column).value).strip():
                        continue
                    headers: list[str] = []
                    for header_row in header_rows:
                        label = values[header_row][column]
                        if label and label not in headers:
                            headers.append(label)
                    # A cell is scored with its row key and real column headers.
                    # Other numeric cells on the same row are deliberately not
                    # added: they would make 650 also "support" the 120 claim.
                    candidate_context = " ".join(
                        [cell_value, row_context, *row_headers, *headers, sheet.title]
                    )
                    candidates.append({"text": candidate_context})
                    refs.append((sheet.title, row, column))
        selected, evidence_mode = evidence_match.choose_evidence(
            candidates, claim=claim, question=question, context=context
        )
        for candidate_index in selected:
            sheet_title, row, column = refs[candidate_index]
            selected_cells.setdefault(sheet_title, set()).add((row, column))
        evidence_count = sum(len(items) for items in selected_cells.values())
        if not evidence_count:
            evidence_mode = "none"

    sheets: list[dict[str, Any]] = []
    focus_labels: list[str] = []
    matched_any = False
    truncated = False
    for sheet in workbook.worksheets:
        row_count = min(_int(sheet.max_row, 0), MAX_XLSX_ROWS)
        column_count = min(_int(sheet.max_column, 0), MAX_XLSX_COLUMNS)
        if _int(sheet.max_row, 0) > MAX_XLSX_ROWS or _int(sheet.max_column, 0) > MAX_XLSX_COLUMNS:
            truncated = True
        focus_rows: set[int] = set()
        chosen_cells = selected_cells.get(sheet.title, set())
        if has_context:
            focus_rows.update(row for row, _ in chosen_cells)
        else:
            for loc in locators:
                if str(loc.get("type") or "") != "sheet" or str(loc.get("sheet") or "") != sheet.title:
                    continue
                first = max(1, _int(loc.get("row_start"), 1))
                last = min(row_count, _int(loc.get("row_end"), first))
                if last >= first:
                    focus_rows.update(range(first, last + 1))
        if focus_rows and has_context:
            addresses = [f"{get_column_letter(column)}{row}" for row, column in sorted(chosen_cells)]
            focus_labels.append(f"工作表「{sheet.title}」{'、'.join(addresses)}")
        elif focus_rows:
            focus_labels.append(f"工作表「{sheet.title}」第 {_ranges_label(sorted(focus_rows))} 行")

        merged_anchor: dict[tuple[int, int], tuple[int, int]] = {}
        covered: set[tuple[int, int]] = set()
        for merged in sheet.merged_cells.ranges:
            min_col, min_row, max_col, max_row = merged.bounds
            if min_row > row_count or min_col > column_count:
                continue
            merged_anchor[(min_row, min_col)] = (
                min(max_row, row_count) - min_row + 1,
                min(max_col, column_count) - min_col + 1,
            )
            for row in range(min_row, min(max_row, row_count) + 1):
                for col in range(min_col, min(max_col, column_count) + 1):
                    if (row, col) != (min_row, min_col):
                        covered.add((row, col))
        rows: list[dict[str, Any]] = []
        for row in range(1, row_count + 1):
            cells: list[dict[str, Any]] = []
            for col in range(1, column_count + 1):
                if (row, col) in covered:
                    continue
                rowspan, colspan = merged_anchor.get((row, col), (1, 1))
                value = sheet.cell(row, col).value
                cell = {
                    "column": col,
                    "text": _cell_text(value),
                    "rowspan": rowspan,
                    "colspan": colspan,
                }
                if (row, col) in chosen_cells:
                    cell["focus"] = True
                    cell["marks"] = [[0, len(cell["text"])]] if cell["text"] else []
                cells.append(cell)
            rows.append({"number": row, "focus": row in focus_rows, "cells": cells})
        if focus_rows:
            matched_any = True
        sheets.append(
            {
                "name": sheet.title,
                "row_count": row_count,
                "column_count": column_count,
                "rows": rows,
                "focus_rows": sorted(focus_rows),
            }
        )
    try:
        workbook.close()
    except Exception:  # noqa: BLE001
        pass
    return {
        "kind": "xlsx",
        "sheets": sheets,
        "location": "；".join(focus_labels) if focus_labels else "Excel 原文",
        "matched": matched_any,
        "truncated": truncated,
        "evidence_mode": evidence_mode,
        "evidence_count": evidence_count,
    }


def build_preview(
    data: bytes,
    file_name: str,
    file_type: str,
    locators: list[dict[str, Any]],
    chunk_content: str,
    *,
    claim: str = "",
    question: str = "",
    context: str = "",
) -> dict[str, Any]:
    """Pure function: original bytes + locators -> readable view."""
    claim = _context_text(claim, MAX_CLAIM_CHARS)
    question = _context_text(question, MAX_QUESTION_CHARS)
    context = _context_text(context, MAX_CONTEXT_CHARS)
    suffix = Path(file_name or "").suffix.lower()
    if not suffix:
        hint = str(file_type or "").lower().lstrip(".")
        suffix = "." + {"markdown": "md", "plain": "txt", "word": "docx", "excel": "xlsx"}.get(hint, hint)
    if suffix in (".txt", ".md", ".markdown"):
        text = data.decode("utf-8-sig", errors="replace")
        return _text_view(text, locators, chunk_content, claim=claim, question=question, context=context)
    if suffix == ".docx":
        return _docx_view(data, locators, claim=claim, question=question, context=context)
    if suffix == ".pdf":
        return _pdf_view(data, locators, claim=claim, question=question, context=context)
    if suffix == ".xlsx":
        return _xlsx_view(data, locators, claim=claim, question=question, context=context)
    raise PreviewError("暂不支持预览该文件类型。")


def _download(settings: rag.Settings, knowledge_id: str) -> bytes:
    url = _api_base(settings) + "/knowledge/" + quote(knowledge_id, safe="") + "/download"
    request = urllib.request.Request(url, headers={"X-API-Key": settings.weknora_api_key, "Accept": "*/*"})
    try:
        with rag.NO_PROXY_OPENER.open(request, timeout=60) as response:
            data = response.read(MAX_DOCUMENT_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise PreviewError(f"原文档下载失败（HTTP {exc.code}）。") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
        raise PreviewError("原文档暂时无法读取，请确认本地 WeKnora 服务已启动。") from None
    if len(data) > MAX_DOCUMENT_BYTES:
        raise PreviewError("原文档过大，暂不提供在线预览。")
    return data


def fetch_preview(
    knowledge_id: str,
    chunk_id: str,
    *,
    claim: str = "",
    question: str = "",
    context: str = "",
) -> dict[str, Any]:
    """Fetch metadata/chunks/source from WeKnora and return a safe view."""
    claim = _context_text(claim, MAX_CLAIM_CHARS)
    question = _context_text(question, MAX_QUESTION_CHARS)
    context = _context_text(context, MAX_CONTEXT_CHARS)
    if not re.fullmatch(r"[0-9a-fA-F-]{32,40}", knowledge_id or "") or not re.fullmatch(
        r"[0-9a-zA-Z_-]{8,80}", chunk_id or ""
    ):
        raise PreviewError("文档或来源编号格式不正确。")
    try:
        settings = rag.get_settings()
    except rag.RagError as exc:
        raise PreviewError(str(exc)) from None
    base = _api_base(settings)
    headers = {"X-API-Key": settings.weknora_api_key}
    metadata_url = base + "/knowledge/" + quote(knowledge_id, safe="")
    try:
        metadata_response = rag._request(rag.NO_PROXY_OPENER, "GET", metadata_url, headers=headers, timeout=30)
    except rag.RagError as exc:
        upstream = str(exc)
        if "HTTP 404" in upstream:
            raise PreviewError("未找到对应的知识库文档。") from None
        if "HTTP 403" in upstream:
            raise PreviewError("该文档不在当前知识库范围内。") from None
        raise PreviewError("原文档暂时无法读取，请稍后重试。") from exc
    metadata = metadata_response.get("data") if isinstance(metadata_response, dict) else None
    if not isinstance(metadata, dict):
        raise PreviewError("未找到对应的知识库文档。")
    owner_kb = str(metadata.get("knowledge_base_id") or metadata.get("kb_id") or "")
    if owner_kb and owner_kb != settings.kb_id:
        raise PreviewError("该文档不在当前知识库范围内。")

    all_chunks: list[dict[str, Any]] = []
    target: dict[str, Any] | None = None
    for page in range(1, MAX_CHUNK_PAGES + 1):
        chunk_url = base + "/chunks/" + quote(knowledge_id, safe="") + f"?page={page}&page_size=100"
        try:
            response = rag._request(rag.NO_PROXY_OPENER, "GET", chunk_url, headers=headers, timeout=60)
        except rag.RagError as exc:
            raise PreviewError("文档片段暂时无法读取，请稍后重试。") from exc
        items = response.get("data") if isinstance(response, dict) else None
        if not isinstance(items, list):
            raise PreviewError("文档片段返回格式不正确。")
        for item in items:
            if isinstance(item, dict):
                all_chunks.append(item)
                if str(item.get("id") or "") == chunk_id:
                    target = item
        total = _int(response.get("total"), len(all_chunks))
        if not items or len(all_chunks) >= total or len(items) < 100:
            break
    if target is None:
        raise PreviewError("未在当前文档中找到这条引用片段。请刷新后重试。")

    file_name = str(metadata.get("file_name") or metadata.get("title") or "未命名文档")
    file_type = str(metadata.get("file_type") or "")
    data = _download(settings, knowledge_id)
    try:
        view = build_preview(
            data,
            file_name,
            file_type,
            _locators_for(target),
            str(target.get("content") or ""),
            claim=claim,
            question=question,
            context=context,
        )
    except ImportError:
        raise PreviewError("原文档预览组件未安装，请联系维护人员。") from None
    except PreviewError:
        raise
    except Exception:  # noqa: BLE001 - never expose traceback/upstream content
        raise PreviewError("原文档解析失败，暂时无法展示预览。") from None
    return {
        "success": True,
        "document": {
            "id": knowledge_id,
            "title": str(metadata.get("title") or file_name),
            "file_name": file_name,
            "file_type": file_type,
            "parse_status": str(metadata.get("parse_status") or ""),
        },
        "chunk": {
            "id": chunk_id,
            "index": target.get("chunk_index"),
            "excerpt": rag._excerpt(str(target.get("content") or ""), 260),
            "char_count": len(str(target.get("content") or "")),
        },
        "context": {
            "claim_supplied": bool(claim),
            "question_supplied": bool(question),
            "surrounding_supplied": bool(context),
        },
        "view": view,
    }
