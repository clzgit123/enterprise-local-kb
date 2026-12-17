#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render the phase-2 report from its Markdown source to an editable DOCX.

Uses the bundled python-docx. The Markdown subset matches render_report_pdf.py.
"""
from __future__ import annotations

import argparse
import re
import tempfile
from pathlib import Path

from docx import Document
from PIL import Image
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


TEAL = RGBColor(14, 66, 55)
GREEN = RGBColor(22, 97, 79)
GOLD = RGBColor(169, 120, 54)
GRAY = RGBColor(80, 100, 94)


def set_font(run, name="Microsoft YaHei", size=None, bold=None, color=None, italic=None):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color
    if italic is not None:
        run.italic = italic


def shade(element, fill: str):
    pr = element.get_or_add_pPr() if hasattr(element, "get_or_add_pPr") else element
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pr.append(shd)


def shade_cell(cell, fill: str):
    pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pr.append(shd)


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    for tag, text in [("begin", None), (None, "PAGE"), ("end", None)]:
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
            run._r.append(el)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
            run._r.append(el)
    set_font(run, size=8, color=GRAY)


def add_inline(paragraph, text: str, size: float = 10.3, color: RGBColor | None = None):
    # **bold**, `code`, and [label](url): local links only need the readable label.
    pattern = re.compile(r"(\*\*.+?\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")
    for token in pattern.split(text):
        if not token:
            continue
        if token.startswith("**") and token.endswith("**"):
            r = paragraph.add_run(token[2:-2])
            set_font(r, size=size, bold=True, color=color or TEAL)
        elif token.startswith("`") and token.endswith("`"):
            r = paragraph.add_run(token[1:-1])
            set_font(r, "Consolas", size - 0.6, color=GREEN)
        elif token.startswith("[") and "](" in token:
            label = token[1:].split("](", 1)[0]
            r = paragraph.add_run(label)
            set_font(r, size=size, color=color or TEAL)
        else:
            r = paragraph.add_run(token)
            set_font(r, size=size, color=color)


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def add_table(doc: Document, rows: list[list[str]]):
    ncols = len(rows[0])
    table = doc.add_table(rows=len(rows), cols=ncols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for ri, row in enumerate(rows):
        for ci in range(ncols):
            cell = table.cell(ri, ci)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.space_before = Pt(0)
            text = row[ci] if ci < len(row) else ""
            if ri == 0:
                shade_cell(cell, "155A4A")
                r = p.add_run(text.replace("**", "").replace("`", ""))
                set_font(r, size=8.5, bold=True, color=RGBColor(255, 255, 255))
            else:
                if ri % 2 == 0:
                    shade_cell(cell, "F4F9F7")
                add_inline(p, text, size=8.5)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)


def build(md_path: Path, out_path: Path):
    md = md_path.read_text(encoding="utf-8")
    lines = md.splitlines()
    image_tmp = tempfile.TemporaryDirectory(prefix="kb-report-")
    figure_no = 0
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
    sec.top_margin = sec.bottom_margin = Inches(0.66)
    sec.left_margin = sec.right_margin = Inches(0.7)
    sec.header_distance = sec.footer_distance = Inches(0.28)
    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.3)
    normal.font.color.rgb = RGBColor(35, 53, 47)
    normal.paragraph_format.line_spacing = 1.25
    normal.paragraph_format.space_after = Pt(5)
    for style_name, size in (("Heading 1", 25), ("Heading 2", 16), ("Heading 3", 12.5), ("Heading 4", 11)):
        st = doc.styles[style_name]
        st.font.name = "Microsoft YaHei"
        st._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = TEAL if style_name == "Heading 1" else GREEN
        st.paragraph_format.space_before = Pt(13 if style_name == "Heading 2" else 9)
        st.paragraph_format.space_after = Pt(5)
        st.paragraph_format.keep_with_next = True
    hp = sec.header.paragraphs[0]
    hp.text = "星桥智造企业级本地知识库 · 第二阶段验收报告"
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for r in hp.runs:
        set_font(r, size=8, color=GRAY)
    fp = sec.footer.paragraphs[0]
    fp.add_run("虚构测试语料 · 本机验收　|　")
    add_page_number(fp)
    for r in fp.runs[:1]:
        set_font(r, size=8, color=GRAY)
    doc.core_properties.title = "星桥智造企业级本地知识库 · 第二阶段验收报告"
    doc.core_properties.subject = "企业级本地知识库搭建与集成课题"
    doc.core_properties.author = "星桥智造本地知识库项目（虚构）"
    doc.core_properties.comments = "所有企业、人名、数字、规则均为虚构。"

    i = 0
    para_index = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.12)
            p.paragraph_format.right_indent = Inches(0.08)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(7)
            p.paragraph_format.line_spacing = 1.05
            shade(p._p, "EDF4F1")
            for j, ln in enumerate(code):
                if j:
                    p.add_run().add_break()
                r = p.add_run(ln)
                set_font(r, "Consolas", 8.2, color=RGBColor(21, 76, 64))
            continue
        m = re.match(r"^(#{1,4})\s+(.+)$", line)
        if m:
            level = len(m.group(1))
            p = doc.add_paragraph(style=f"Heading {level}")
            add_inline(p, m.group(2), size={1: 25, 2: 16, 3: 12.5, 4: 11}[level], color=TEAL if level == 1 else GREEN)
            if level == 1:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                # gold bottom rule
                pPr = p._p.get_or_add_pPr()
                pbdr = OxmlElement("w:pBdr")
                bottom = OxmlElement("w:bottom")
                bottom.set(qn("w:val"), "single")
                bottom.set(qn("w:sz"), "20")
                bottom.set(qn("w:color"), "C49A52")
                bottom.set(qn("w:space"), "8")
                pbdr.append(bottom)
                pPr.append(pbdr)
            i += 1
            continue
        m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", line.strip())
        if m:
            img_path = (md_path.parent / m.group(2)).resolve()
            # python-docx does not recognize WebP directly; convert a transient
            # PNG copy for the editable Word version.
            if img_path.suffix.lower() == ".webp":
                figure_no += 1
                png_path = Path(image_tmp.name) / f"figure-{figure_no}.png"
                Image.open(img_path).convert("RGB").save(png_path, "PNG")
                img_path = png_path
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(5)
            p.paragraph_format.keep_with_next = True
            run = p.add_run()
            run.add_picture(str(img_path), width=Inches(6.55))
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cap.paragraph_format.space_after = Pt(9)
            r = cap.add_run(m.group(1))
            set_font(r, size=8.7, color=GRAY)
            i += 1
            continue
        if line.strip() == "---":
            doc.add_paragraph()
            i += 1
            continue
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{3,}", lines[i + 1]):
            rows = [cells(line)]
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(cells(lines[i]))
                i += 1
            add_table(doc, rows)
            continue
        if line.startswith(">"):
            quote_lines = []
            while i < len(lines) and lines[i].startswith(">"):
                quote_lines.append(lines[i].lstrip("> ").strip())
                i += 1
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.22)
            p.paragraph_format.right_indent = Inches(0.12)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(8)
            shade(p._p, "F4F8F6")
            pPr = p._p.get_or_add_pPr()
            pbdr = OxmlElement("w:pBdr")
            left = OxmlElement("w:left")
            left.set(qn("w:val"), "single")
            left.set(qn("w:sz"), "20")
            left.set(qn("w:color"), "B7863D")
            left.set(qn("w:space"), "8")
            pbdr.append(left)
            pPr.append(pbdr)
            add_inline(p, " ".join(quote_lines), size=9.8, color=RGBColor(49, 84, 74))
            continue
        m = re.match(r"^([-*]|\d+\.)\s+", line)
        if m:
            ordered = m.group(1)[0].isdigit()
            pattern = r"^\d+\.\s+" if ordered else r"^[-*]\s+"
            while i < len(lines) and re.match(pattern, lines[i]):
                p = doc.add_paragraph(style="List Number" if ordered else "List Bullet")
                p.paragraph_format.space_after = Pt(3)
                add_inline(p, re.sub(pattern, "", lines[i]), size=10.1)
                i += 1
            continue
        # Plain paragraph: preserve deliberate hard line breaks in metadata.
        para = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,4}\s|```|\||>|[-*]\s|\d+\.\s|---$|!\[)", lines[i]):
            para.append(lines[i].strip())
            i += 1
        p = doc.add_paragraph()
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        add_inline(p, "\n".join(para), size=10.3)
        para_index += 1
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    image_tmp.cleanup()
    print(f"DOCX: {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("markdown")
    ap.add_argument("docx")
    args = ap.parse_args()
    build(Path(args.markdown).resolve(), Path(args.docx).resolve())
