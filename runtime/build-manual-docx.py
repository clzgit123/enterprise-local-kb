# -*- coding: utf-8 -*-
"""Build the beginner-friendly WeKnora operations manual as a polished DOCX."""
from pathlib import Path
import re
from docx import Document
from docx.shared import Cm, Pt, RGBColor, Emu
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING, WD_TAB_ALIGNMENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

OUT = Path(r"E:\aizsk\enterprise-local-kb\docs\知识库日常操作手册-零基础版.docx")

# Palette
NAVY = "18324A"
TEAL = "0F766E"
TEAL_DARK = "115E59"
TEXT = "243746"
MUTED = "64748B"
BLUE = "2463A6"
BLUE_BG = "EAF3FB"
TEAL_BG = "E8F5F1"
GREEN_TEXT = "16624C"
GREEN_BG = "EAF6EF"
ORANGE = "B45309"
ORANGE_BG = "FFF4E5"
RED = "B42318"
RED_BG = "FDECEA"
LIGHT = "F3F6F8"
BORDER = "D7E0E7"
WHITE = "FFFFFF"

FONT_CN = "微软雅黑"
FONT_CODE = "Consolas"
PAGE_W_CM = 17.0

def rgb(h):
    return RGBColor.from_string(h)

def set_run_font(run, name=FONT_CN, east=None, size=None, bold=None, color=None, italic=None):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)
    rfonts.set(qn("w:eastAsia"), east or FONT_CN)
    rfonts.set(qn("w:cs"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    if color:
        run.font.color.rgb = rgb(color)
    return run

def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = tcPr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tcPr.append(shd)
    shd.set(qn("w:fill"), fill)
    shd.set(qn("w:val"), "clear")

def set_cell_margins(cell, top=0.14, bottom=0.14, left=0.20, right=0.18):
    tcPr = cell._tc.get_or_add_tcPr()
    mar = tcPr.first_child_found_in("w:tcMar")
    if mar is None:
        mar = OxmlElement("w:tcMar")
        tcPr.append(mar)
    for tag, cm in (("w:top", top), ("w:left", left), ("w:bottom", bottom), ("w:right", right)):
        el = mar.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            mar.append(el)
        el.set(qn("w:w"), str(int(Cm(cm).twips)))
        el.set(qn("w:type"), "dxa")

def set_cell_borders(cell, **kwargs):
    """kwargs like top=('single', 8, 'color'), left=('nil', 0, 'auto')"""
    tcPr = cell._tc.get_or_add_tcPr()
    borders = tcPr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tcPr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        if edge in kwargs:
            spec = kwargs[edge]
            if spec is None:
                continue
            val, sz, col = spec
            tag = "w:" + edge
            el = borders.find(qn(tag))
            if el is None:
                el = OxmlElement(tag)
                borders.append(el)
            el.set(qn("w:val"), val)
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), col)

def set_table_borders(table, top=None, bottom=None, left=None, right=None, insideH=None, insideV=None):
    tblPr = table._tbl.tblPr
    borders = tblPr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tblPr.append(borders)
    for edge, spec in (("top", top), ("left", left), ("bottom", bottom), ("right", right), ("insideH", insideH), ("insideV", insideV)):
        tag = "w:" + edge
        el = borders.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            borders.append(el)
        if spec is None:
            val, sz, col = "nil", 0, "auto"
        else:
            val, sz, col = spec
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), col)

def set_table_width(table, widths_cm):
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    tblPr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    tblW = tblPr.first_child_found_in("w:tblW")
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(int(Cm(sum(widths_cm)).twips)))
    tblW.set(qn("w:type"), "dxa")
    for i, wcm in enumerate(widths_cm):
        table.columns[i].width = Cm(wcm)
        for cell in table.columns[i].cells:
            cell.width = Cm(wcm)

def row_no_split(row, header=False):
    trPr = row._tr.get_or_add_trPr()
    cs = OxmlElement("w:cantSplit")
    trPr.append(cs)
    if header:
        th = OxmlElement("w:tblHeader")
        trPr.append(th)

def clear_cell(cell):
    # remove the initial empty paragraph only after writing paragraphs; reused helper
    return cell

def add_rich(paragraph, text, size=10.5, color=TEXT, bold=False, font=FONT_CN, italic=False):
    """Add text supporting **bold** and `code` inline spans."""
    tokens = re.split(r"(\*\*.*?\*\*|`[^`]+`)", text)
    for token in tokens:
        if not token:
            continue
        if token.startswith("**") and token.endswith("**"):
            r = paragraph.add_run(token[2:-2])
            set_run_font(r, size=size, bold=True, color=color, name=font, italic=italic)
        elif token.startswith("`") and token.endswith("`"):
            r = paragraph.add_run(token[1:-1])
            set_run_font(r, name=FONT_CODE, east=FONT_CN, size=size - 0.5, bold=bold, color=TEAL_DARK, italic=italic)
        else:
            r = paragraph.add_run(token)
            set_run_font(r, size=size, bold=bold, color=color, name=font, italic=italic)
    return paragraph

def para_format(p, before=0, after=4, line=1.30, keep=False, align=None, page_before=False, left=0, first=0, right=0):
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line
    pf.keep_with_next = keep
    pf.page_break_before = page_before
    if left:
        pf.left_indent = Pt(left)
    if right:
        pf.right_indent = Pt(right)
    if first:
        pf.first_line_indent = Pt(first)
    if align is not None:
        p.alignment = align
    return p

def body(doc, text="", size=10.5, color=TEXT, after=4, before=0, bold=False, align=None, left=0, right=0, keep=False):
    p = doc.add_paragraph()
    para_format(p, before=before, after=after, align=align, left=left, right=right, keep=keep)
    if text:
        add_rich(p, text, size=size, color=color, bold=bold)
    return p

def bullet(doc, text, level=0, marker="•", size=10.5, color=TEXT, after=3, marker_color=TEAL):
    p = doc.add_paragraph()
    para_format(p, after=after, left=16 + level * 16, first=-12.5)
    r = p.add_run(marker + "  ")
    set_run_font(r, size=size, bold=True, color=marker_color)
    add_rich(p, text, size=size, color=color)
    return p

def numbered(doc, n, text, size=10.5, color=TEXT, after=4, ncolor=TEAL):
    p = doc.add_paragraph()
    para_format(p, after=after, left=19, first=-19)
    r = p.add_run(f"{n}.  ")
    set_run_font(r, size=size, bold=True, color=ncolor)
    add_rich(p, text, size=size, color=color)
    return p

def bottom_border(p, color=TEAL, size=12, space=3):
    pPr = p._p.get_or_add_pPr()
    pBdr = pPr.find(qn("w:pBdr"))
    if pBdr is None:
        pBdr = OxmlElement("w:pBdr")
        pPr.append(pBdr)
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), str(space))
    bottom.set(qn("w:color"), color)
    pBdr.append(bottom)

def add_field(paragraph, instr, size=8, color=MUTED, bold=False):
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr_el = OxmlElement("w:instrText")
    instr_el.set(qn("xml:space"), "preserve")
    instr_el.text = instr
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    r = paragraph.add_run()
    r._r.append(fld_begin)
    r._r.append(instr_el)
    r._r.append(fld_sep)
    placeholder = paragraph.add_run("1")
    set_run_font(placeholder, size=size, color=color, bold=bold)
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    rend = paragraph.add_run()
    rend._r.append(fld_end)

def callout(doc, title, lines, tone="blue", bullets=False, title_size=11, size=10.3, after_gap=7):
    palettes = {
        "blue": (BLUE, BLUE_BG),
        "green": (GREEN_TEXT, GREEN_BG),
        "orange": (ORANGE, ORANGE_BG),
        "red": (RED, RED_BG),
        "teal": (TEAL_DARK, TEAL_BG),
        "navy": (NAVY, "EDF2F7"),
    }
    accent, fill = palettes[tone]
    t = doc.add_table(rows=1, cols=1)
    set_table_width(t, [PAGE_W_CM])
    set_table_borders(t, left=None, top=None, bottom=None, right=None, insideH=None, insideV=None)
    c = t.cell(0, 0)
    shade(c, fill)
    set_cell_margins(c, top=0.14, bottom=0.14, left=0.38, right=0.26)
    set_cell_borders(c, left=("single", 24, accent), top=("nil", 0, "auto"), bottom=("nil", 0, "auto"), right=("nil", 0, "auto"))
    row_no_split(t.rows[0])
    p0 = c.paragraphs[0]
    para_format(p0, after=3 if (lines or bullets) else 0, line=1.2, keep=bool(lines or bullets))
    add_rich(p0, title, size=title_size, color=accent, bold=True)
    for i, line in enumerate(lines or []):
        p = c.add_paragraph()
        para_format(p, after=2 if i < len(lines) - 1 else 0, line=1.30, left=14 if bullets else 0, first=-10 if bullets else 0)
        if bullets:
            r = p.add_run("•  ")
            set_run_font(r, size=size, bold=True, color=accent)
        add_rich(p, line, size=size, color=TEXT)
    # trailing spacer outside table (Word needs a following paragraph)
    sp = doc.add_paragraph()
    para_format(sp, after=after_gap - 4 if after_gap >= 4 else 0, line=0.5)
    sp.paragraph_format.space_before = Pt(0)
    r = sp.add_run("")
    set_run_font(r, size=2)
    return t

def section_title(doc, number, title, subtitle=None, new_page=False):
    p = doc.add_paragraph()
    para_format(p, before=0 if new_page else 16, after=2, line=1.12, keep=True, page_before=new_page)
    r = p.add_run(number + "  ")
    set_run_font(r, size=22, bold=True, color=TEAL, name=FONT_CN)
    r2 = p.add_run(title)
    set_run_font(r2, size=17.5, bold=True, color=NAVY)
    bottom_border(p, color="BFE3DD", size=10, space=6)
    if subtitle:
        sp = doc.add_paragraph()
        para_format(sp, before=5, after=10, line=1.25, keep=True)
        add_rich(sp, subtitle, size=10.5, color=MUTED)
    else:
        sp = doc.add_paragraph()
        para_format(sp, after=3, line=0.5)
    return p

def subsection(doc, title, before=8, after=4, size=12.5):
    p = doc.add_paragraph()
    para_format(p, before=before, after=after, line=1.2, keep=True)
    r = p.add_run(title)
    set_run_font(r, size=size, bold=True, color=NAVY)
    return p

def step_heading(doc, n, title, new_page=False):
    if new_page:
        doc.add_page_break()
    t = doc.add_table(rows=1, cols=2)
    set_table_width(t, [1.05, PAGE_W_CM - 1.05])
    set_table_borders(t, top=None, bottom=None, left=None, right=None, insideH=None, insideV=None)
    row_no_split(t.rows[0])
    c0, c1 = t.rows[0].cells
    shade(c0, TEAL)
    set_cell_margins(c0, top=0.08, bottom=0.08, left=0.06, right=0.06)
    set_cell_margins(c1, top=0.05, bottom=0.05, left=0.22, right=0.10)
    c0.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    c1.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    p0 = c0.paragraphs[0]
    para_format(p0, after=0, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER)
    rr = p0.add_run(str(n))
    set_run_font(rr, size=14, bold=True, color=WHITE)
    p1 = c1.paragraphs[0]
    para_format(p1, after=0, line=1.12)
    rr2 = p1.add_run(title)
    set_run_font(rr2, size=13.0, bold=True, color=NAVY)
    # keep whole step heading together
    for p in (p0, p1):
        p.paragraph_format.keep_with_next = True
    sp = doc.add_paragraph()
    para_format(sp, after=1, line=0.3)
    sp.add_run("")
    return t

def keyval_table(doc, headers, rows, widths, first_col_bold=False, font_size=9.7, header_bg=NAVY, zebra=True):
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    set_table_width(t, widths)
    set_table_borders(t, top=("single", 6, header_bg), bottom=("single", 6, BORDER), left=("nil", 0, "auto"), right=("nil", 0, "auto"), insideH=("single", 4, BORDER), insideV=("nil", 0, "auto"))
    for j, h in enumerate(headers):
        c = t.rows[0].cells[j]
        shade(c, header_bg)
        set_cell_margins(c, top=0.12, bottom=0.12, left=0.17, right=0.15)
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = c.paragraphs[0]
        para_format(p, after=0, line=1.15)
        add_rich(p, h, size=font_size + 0.2, color=WHITE, bold=True)
    row_no_split(t.rows[0], header=True)
    for i, row in enumerate(rows):
        row_no_split(t.rows[i + 1])
        for j, val in enumerate(row):
            c = t.rows[i + 1].cells[j]
            if zebra and i % 2 == 1:
                shade(c, "F7F9FB")
            set_cell_margins(c, top=0.12, bottom=0.12, left=0.17, right=0.15)
            c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
            p = c.paragraphs[0]
            para_format(p, after=0, line=1.28)
            if isinstance(val, list):
                for k, line in enumerate(val):
                    if k:
                        p = c.add_paragraph()
                        para_format(p, after=0, line=1.28)
                    add_rich(p, line, size=font_size, color=TEXT, bold=(first_col_bold and j == 0))
            else:
                add_rich(p, val, size=font_size, color=TEXT, bold=(first_col_bold and j == 0))
    sp = doc.add_paragraph()
    para_format(sp, after=4, line=0.4)
    sp.add_run("")
    return t

def add_check(doc, text, size=10.5):
    p = doc.add_paragraph()
    para_format(p, after=4, line=1.29, left=4)
    r = p.add_run("☐  ")
    set_run_font(r, size=size + 1, bold=True, color=TEAL)
    add_rich(p, text, size=size, color=TEXT)
    return p

# Make compatible: remove bogus import placeholder logic

doc = Document()
sec = doc.sections[0]
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.top_margin = Cm(1.60)
sec.bottom_margin = Cm(1.50)
sec.left_margin = Cm(2.0)
sec.right_margin = Cm(2.0)
sec.header_distance = Cm(0.8)
sec.footer_distance = Cm(0.75)
sec.different_first_page_header_footer = True

# Base styles
normal = doc.styles["Normal"]
normal.font.name = FONT_CN
normal.font.size = Pt(10.5)
normal.font.color.rgb = rgb(TEXT)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
normal.paragraph_format.space_after = Pt(4)
normal.paragraph_format.line_spacing = 1.30

# Document properties
cp = doc.core_properties
cp.title = "企业本地知识库日常操作手册（零基础版）"
cp.subject = "WeKnora v0.9.1 本机演示环境操作指南"
cp.author = "企业本地知识库项目"
cp.keywords = "WeKnora, 本地知识库, 新手操作手册, 演示环境"
cp.comments = "基于第一阶段已验收的本地演示环境编写。请勿在文档中保存密码或 API Key。"

# Header (sections after first page)
hdr = sec.header
hp = hdr.paragraphs[0]
para_format(hp, after=2, line=1.0)
hp.paragraph_format.tab_stops.add_tab_stop(Cm(PAGE_W_CM), WD_TAB_ALIGNMENT.RIGHT)
r = hp.add_run("企业本地知识库 · 日常操作手册")
set_run_font(r, size=8.2, color=MUTED, bold=True)
r = hp.add_run("\t零基础版  /  WeKnora v0.9.1")
set_run_font(r, size=8.2, color=MUTED)
bottom_border(hp, color="D7E0E7", size=4, space=3)

# Footer
ftr = sec.footer
fp = ftr.paragraphs[0]
para_format(fp, after=0, line=1.0)
fp.paragraph_format.tab_stops.add_tab_stop(Cm(PAGE_W_CM), WD_TAB_ALIGNMENT.RIGHT)
r = fp.add_run("仅用于本机演示环境 · 请勿在文档中填写密码或密钥")
set_run_font(r, size=8, color=MUTED)
r = fp.add_run("\t第 ")
set_run_font(r, size=8, color=MUTED)
add_field(fp, "PAGE", size=8, color=MUTED, bold=True)
r = fp.add_run(" 页")
set_run_font(r, size=8, color=MUTED)

# First-page footer blank, tiny notice
ff = sec.first_page_footer.paragraphs[0]
para_format(ff, after=0, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER)
r = ff.add_run("内部演示 · 不包含密码、密钥或真实企业资料")
set_run_font(r, size=8, color=MUTED)

# ---------------- COVER ----------------
sp = doc.add_paragraph()
para_format(sp, before=38, after=12, line=1.0)
r = sp.add_run("ENTERPRISE LOCAL KNOWLEDGE BASE")
set_run_font(r, size=8.5, bold=True, color=TEAL)
rpr = r._element.get_or_add_rPr()
spc = OxmlElement("w:spacing"); spc.set(qn("w:val"), "28"); rpr.append(spc)

p = doc.add_paragraph()
para_format(p, before=0, after=2, line=1.12)
r = p.add_run("企业本地知识库")
set_run_font(r, size=30, bold=True, color=NAVY)

p = doc.add_paragraph()
para_format(p, before=0, after=12, line=1.12)
r = p.add_run("日常操作手册")
set_run_font(r, size=30, bold=True, color=TEAL)

p = doc.add_paragraph()
para_format(p, before=1, after=12, line=1.25)
r = p.add_run("零基础版 ｜ 从登录、提问，到核对原文")
set_run_font(r, size=13, color=TEXT)
# accent rule via bottom border on a tiny paragraph
rule = doc.add_paragraph()
para_format(rule, before=0, after=16, line=0.3)
bottom_border(rule, color=TEAL, size=22, space=1)

# three feature cards
cards = doc.add_table(rows=1, cols=3)
set_table_width(cards, [5.55, 5.55, 5.55])
set_table_borders(cards, top=None, bottom=None, left=None, right=None, insideH=None, insideV=None)
row_no_split(cards.rows[0])
for i, (big, small, col, bg) in enumerate([
    ("跟着做", "完成第一次提问", TEAL_DARK, TEAL_BG),
    ("三步核对", "看答案 → 点引用 → 核原文", BLUE, BLUE_BG),
    ("仅限本机", "演示资料，不上传真实数据", ORANGE, ORANGE_BG),
]):
    c = cards.rows[0].cells[i]
    shade(c, bg)
    set_cell_margins(c, top=0.20, bottom=0.19, left=0.25, right=0.20)
    set_cell_borders(c, left=("single", 22 if i == 0 else 8, col), top=("nil", 0, "auto"), bottom=("nil", 0, "auto"), right=("nil", 0, "auto"))
    p1 = c.paragraphs[0]
    para_format(p1, after=4, line=1.12)
    rr = p1.add_run(big)
    set_run_font(rr, size=14, bold=True, color=col)
    p2 = c.add_paragraph()
    para_format(p2, after=0, line=1.3)
    rr = p2.add_run(small)
    set_run_font(rr, size=9.2, color=TEXT)

sp = doc.add_paragraph(); para_format(sp, after=10, line=0.5)

# scope block
meta = doc.add_table(rows=3, cols=2)
set_table_width(meta, [2.65, 14.35])
set_table_borders(meta, top=None, bottom=None, left=None, right=None, insideH=None, insideV=None)
meta_rows = [
    ("适用环境", "这台 Windows 电脑上的 WeKnora v0.9.1 演示知识库"),
    ("网页入口", "http://127.0.0.1:8080　（仅本机可访问）"),
    ("更新日期", "2026 年 12 月 16 日"),
]
for i, (k, v) in enumerate(meta_rows):
    row_no_split(meta.rows[i])
    c0, c1 = meta.rows[i].cells
    set_cell_margins(c0, top=0.06, bottom=0.06, left=0.0, right=0.15)
    set_cell_margins(c1, top=0.06, bottom=0.06, left=0.0, right=0.1)
    p0 = c0.paragraphs[0]; para_format(p0, after=0, line=1.25)
    add_rich(p0, k, size=10, bold=True, color=NAVY)
    p1 = c1.paragraphs[0]; para_format(p1, after=0, line=1.25)
    add_rich(p1, v, size=10, color=TEXT)

sp = doc.add_paragraph(); para_format(sp, after=12, line=0.5)
callout(
    doc, "读之前，先记住三句话",
    [
        "这份手册只教**日常使用**：怎么看资料、怎么提问、怎么判断答案是否可信。",
        "回答要有依据：**点开引用，核对原文**。没有引用或与原文不一致，就不要把它当结论。",
        "遇到不懂、报错或想改设置：**先停下，截图反馈**。不要删文件、重装软件或尝试“修复”。",
    ],
    tone="navy", title_size=11.5, size=10.2, after_gap=0,
)

# preserve cover to one page by starting section 1 with page_break_before (section_title sets it)

# ---------------- 01 QUICK START ----------------
section_title(doc, "01", "先看这一页", "照着做，就能完成第一次提问。更详细的解释在后面，先不用全部读完。", new_page=True)
quick = [
    ("打开网页", "在这台电脑的浏览器**地址栏**输入 `http://127.0.0.1:8080`，按回车。"),
    ("登录账号", "登录邮箱写 `admin@weknora.test`；若问用户名，写 `admin`。密码在步骤 2 说明的本机文件中。"),
    ("进入演示库", "点击左侧 **“知识库”**，打开 **“企业知识库本地验收（演示）”**。"),
    ("提出问题", "点击 **“新对话”**，在输入框输入下面的问题，再点 **“发送”**。"),
]
for i, (title, text) in enumerate(quick, 1):
    step_heading(doc, i, title)
    body(doc, text, after=3, left=2)

# question box nested as callout
callout(doc, "请复制或输入这句已实测的问题", ["青岚三号出现 E-107 报警时应立即采取哪些措施？"], tone="blue", title_size=10.5, size=12.0, after_gap=6)

step_heading(doc, 5, "核对答案和来源")
body(doc, "等待回答生成结束（不是立即出字）。先看答案要点，再**点开回答下方的引用/来源**，确认原文真是这样写的。", after=5, left=2)
callout(doc, "正确结果应包含", ["**停止测量 → 保存当前数据 → 通知设备管理员周遥（演示角色）**，并带有可点开的原文引用。"], tone="green", title_size=10.8, size=10.6, after_gap=7)

callout(doc, "重要边界：现在只做虚构演示", [
    "当前只有两份虚构演示文档，**只在这台电脑本机使用**。",
    "先不要上传真实资料，不要修改模型、账号、权限等设置，也不要删除原有的演示文档。",
], tone="orange", title_size=10.8, size=10.2, after_gap=4)

# ---------------- 02 WHAT IS IT ----------------
section_title(doc, "02", "先用大白话弄懂它", "把它看成一位“只能根据你提供的资料回答问题”的资料员。")
body(doc, "它和普通聊天机器人不同。你可以按下面的顺序理解它怎样工作：", after=5)
for i, (a, b) in enumerate([
    ("把文档交给它", "文档上传后，先要经过系统处理，变成可检索的内容，这一步叫“解析入库”。"),
    ("先找相关段落", "你提问后，系统用向量检索及关键词检索，从资料里找出最相关的几段。"),
    ("本机模型再总结", "本机的聊天模型阅读找出的段落，用中文整理成一段回答。"),
    ("标出来源供核对", "回答附带引用。点开引用，就能查看命中的原文片段。"),
], 1):
    p = doc.add_paragraph(); para_format(p, after=4, left=18, first=-18, line=1.33)
    rr = p.add_run(f"{i}  "); set_run_font(rr, size=12, bold=True, color=TEAL)
    add_rich(p, f"**{a}。**{b}", size=10.5, color=TEXT)
callout(doc, "所以请记住", ["答案好不好，首先取决于**资料里有没有写、有没有被正确找到**。看到回答后，一定要点开引用核对原文。"], tone="teal", title_size=10.7, size=10.4, after_gap=7)

subsection(doc, "当前这个演示环境有什么？", before=2, after=5)
keyval_table(doc, ["项目", "当前情况"], [
    ["网页入口", "`http://127.0.0.1:8080`，只有这台电脑可以打开"],
    ["管理员登录邮箱", "`admin@weknora.test`；如果页面要求用户名，填 `admin`"],
    ["登录密码", "只保存在本机密钥文件的 `AdminPassword` 字段中，不在本手册里公开"],
    ["演示知识库", "企业知识库本地验收（演示）"],
    ["演示文档", "《青岚设备使用须知（演示资料）》《虚谷实验室差旅与采购简章（演示资料）》两份；都是虚构内容"],
    ["本地模型", "问答用 qwen2.5:3b，向量检索用 bge-m3；后台自动运行，不用你手动启动"],
    ["当前未启用", "真实资料导入、DSH 集成、企业 SSO、远程访问、自动备份、HTTPS"],
], [3.4, 13.6], first_col_bold=True, font_size=9.5)

# ---------------- 03 SIX STEPS ----------------
section_title(doc, "03", "第一次使用：六个步骤", "下面把“先看这一页”的流程展开。第一次照着做，以后就熟悉了。", new_page=True)

step_heading(doc, 1, "打开知识库网页")
numbered(doc, 1, "如果电脑刚刚开机或重启过，先等半分钟到两分钟，让后台服务自动启动。")
numbered(doc, 2, "打开这台电脑上的浏览器（Edge、Chrome 等都可以），在**最上面的地址栏**输入 `http://127.0.0.1:8080`，按回车。")
numbered(doc, 3, "正常情况下，你会看到 WeKnora 的登录页面。")
body(doc, "**如果打不开：**先确认没有把地址输进搜索框，也没有把 `http` 写成 `https`；再确认 Docker Desktop 已经启动（见下方小提示）。仍然打不开就停下，截图发给我。", left=2, after=5)
callout(doc, "小提示｜Docker Desktop 是什么？", ["它是承载知识库后台的程序。平时让它在后台运行即可，不需要每天点里面的按钮。**只关掉浏览器网页，不会删除知识库。**"], tone="blue", title_size=10.2, size=9.9, after_gap=10)

step_heading(doc, 2, "登录管理员账号")
numbered(doc, 1, "在登录页的邮箱栏填写 `admin@weknora.test`。如果页面要求“用户名”，填 `admin`。")
numbered(doc, 2, "取得登录密码：打开文件资源管理器，在地址栏粘贴 `E:\\aizsk\\enterprise-local-kb\\secrets` 后按回车。")
numbered(doc, 3, "右键 `phase1-secrets.json` →“打开方式”→“记事本”。找到 `\"AdminPassword\": \"……\"` 这一行；**引号里面**的那串字符就是密码，不含两边的引号。")
numbered(doc, 4, "把密码填入“密码”框，点击 **“登录”**。成功后就能看到知识库界面。")
body(doc, "**注意：**", left=2, after=2, before=3)
bullet(doc, "不要改动这个文件，也不要把文件、密码或里面的 `ApiKey`、`Jwt` 发给别人或贴到聊天里。")
bullet(doc, "不要误把 `ApiKey` 当登录密码；它是程序调用用的，不是人登录用的。")
bullet(doc, "密码区分大小写。如果提示错误，先检查大写锁定，以及复制时是否多带了空格或引号。", after=8)

step_heading(doc, 3, "找到演示知识库", new_page=True)
numbered(doc, 1, "看页面左侧的导航栏，点击 **“知识库”**。")
numbered(doc, 2, "在列表里找到并点击 **“企业知识库本地验收（演示）”**。")
numbered(doc, 3, "进去后，应能看到两份状态为 **“已完成”** 或 **“可检索”** 的演示文档。")
callout(doc, "不要做的事", ["不要删除这两份文档，也不要修改分块、模型绑定等设置。现在只管“看资料”和“问问题”。"], tone="orange", title_size=10.2, size=9.9, after_gap=9)

step_heading(doc, 4, "开始提问")
numbered(doc, 1, "点击左侧或页面上的 **“新对话”**。如果演示库页面里直接有问答输入框，也可以直接使用。")
numbered(doc, 2, "如果输入框支持 `@`，可输入 `@` 后，在列表里选中 **“企业知识库本地验收（演示）”**；如果当前已经显示在这个库的对话里，就不必再选。")
numbered(doc, 3, "在输入框粘贴下面这句已经验证过的问题：", after=3)
callout(doc, "已实测的问题", ["青岚三号出现 E-107 报警时应立即采取哪些措施？"], tone="blue", title_size=10.2, size=11.6, after_gap=4)
numbered(doc, 4, "点击 **“发送”**。看到转圈或暂时没字是正常的，等它生成完，不要连续点击。", after=5)
body(doc, "**你会看到：**一段中文回答，可能附带“引用来源”“引用了 1 篇文档”或编号引用。第一次加载模型可能要等一会儿；如果超过两分钟仍没有任何变化，先刷新页面重试一次，再不行就截图给我。", left=2, after=8)

step_heading(doc, 5, "读答案，并点开原文核对")
body(doc, "对刚才的问题，实测通过的回答意思是：", left=2, after=4)
callout(doc, "正确回答应包含这三个要点", ["**停止测量 → 保存当前数据 → 通知设备管理员周遥（演示角色）**"], tone="green", title_size=10.3, size=11, after_gap=5)
body(doc, "接着做最重要的一步：**点击回答下方的引用/来源**，一般能看到《青岚设备使用须知（演示资料）》的原文片段。核对原文是否真的这么写。", left=2, after=5)
bullet(doc, "有引用且与原文一致：说明这次是“有依据的回答”。")
bullet(doc, "没有引用、引用打不开，或回答内容与原文不一致：**不要把它当成可靠答案。**换一个更具体的问题，或截图发给我排查。")
bullet(doc, "周遥和青岚设备都是虚构角色，仅用于演示，不能当作真实设备处置依据。", after=8)

step_heading(doc, 6, "继续问，或开始新问题")
bullet(doc, "想追问：直接在输入框继续输入，一次只问一个小问题。")
bullet(doc, "想换话题：点 **“新对话”**，避免前一个话题干扰。")
bullet(doc, "想再体验一次：可以问“单笔超过五千元人民币的采购需要谁批准？”或试试输入 `@` 看能否选择文档。", after=4)

# ---------------- 04 ASKING WELL ----------------
section_title(doc, "04", "怎么问，答案才更容易准确", "好问题 = 哪份资料或哪个对象 + 具体编号或关键词 + 想知道的一件事。")
keyval_table(doc, ["推荐这样问", "为什么不推荐"], [
    ["**带上文档、设备或制度的名称和编号。**例如：“《青岚设备使用须知（演示资料）》中，E-107 报警时要先做什么？”", "“这个怎么办？”——太模糊，不知道指哪份资料、哪件事。"],
    ["**一次问一个事实。**比如“谁批准？”“多久内提交？”", "一句话塞进五六个问题，容易漏答或答偏。"],
    ["**先问“文档里有没有写／怎么规定”。**", "直接让 AI“帮我写合同、做决定、预测风险”，它可能开始自由发挥。"],
    ["得到答案后，**点引用、核对原文**。", "只看加粗结论，不看依据。"],
], [8.5, 8.5], font_size=9.9)
callout(doc, "知识库不是全知全能的", ["对资料里没有的问题，它可能回答“没找到”，也可能出错。**任何重要决定都要回到原文确认。**"], tone="orange", title_size=10.7, size=10.1, after_gap=4)

# ---------------- 05 ADD DOCUMENT ----------------
section_title(doc, "05", "添加自己的演示文档", "目前只允许继续做虚构测试。先不要上传真实资料。")
callout(doc, "安全边界｜这些内容不要上传", ["真实合同、客户资料、病案、身份证号、账号密码、公司内部制度，以及任何你不希望离开本机或出现在测试环境中的信息。"], tone="red", title_size=10.5, size=10.1, after_gap=8)
for i, txt in enumerate([
    "在“知识库”里进入 **“企业知识库本地验收（演示）”**。",
    "点击 **“上传文档”**，选择一两个**很小、纯虚构**的测试文件。最稳妥的是 `.md` 或 `.txt`；其他格式尚未在这个环境逐个验证。",
    "上传时不要关闭或刷新页面。上传完成后，系统还会在后台“排队解析”，状态可能显示为“解析中”。",
    "耐心等待，直到该文档状态变成 **“已完成”** 或 **“可检索”**。仅仅“上传到 100%”不等于已经能提问。",
    "问一个只有你刚上传的文件才写得明确、答案唯一的问题。如果回答带上了这份新文档的引用，说明入库和检索成功。",
    "如果提示“知识库中已有相同文件”，说明之前传过，不必重复传。若显示“解析失败”或长时间卡住，请截取文件名和状态发给我，**不要反复删除重传**。",
], 1):
    numbered(doc, i, txt)
callout(doc, "关于删除文档", ["只有你自己上传、并确认不需要的测试文件才可删除：在文档列表里选中它，找“删除文档”并确认。**删除后一般不可恢复。不要删除原有的两份演示文档。**"], tone="orange", title_size=10.3, size=9.9, after_gap=8)
callout(doc, "为什么新文档解析要多等一会儿？", ["当前版本的检索兼容性配置启用了“问题生成”。新文档解析时可能额外调用一次本地问答模型，因此比上传本身慢一些是正常的。"], tone="blue", title_size=10.3, size=9.9, after_gap=4)

# ---------------- 06 FAQ ----------------
section_title(doc, "06", "常见情况怎么办？", "先按表里的“先这样做”处理。拿不准就停下，不要删文件或改设置。")
keyval_table(doc, ["你看到的情况", "先这样做"], [
    ["输入网址后变成搜索页面，或提示无法访问", "把 `http://127.0.0.1:8080` 完整输入到**浏览器地址栏**。目前本机以外的设备不能访问。"],
    ["网页打不开／连接被拒绝", "从开始菜单打开 Docker Desktop，等它就绪，再等 1～2 分钟刷新浏览器。仍不行就截图反馈。"],
    ["登录提示账号或密码错误", "邮箱或用户名用 `admin@weknora.test` 或 `admin`；确认用的是 `AdminPassword` 而不是 `ApiKey`；检查有没有多带空格或引号。"],
    ["点发送后半天没反应", "第一次加载模型可能较慢，等 1～2 分钟；仍没反应刷新一次。不要不停点击或重复发送很多次。"],
    ["回答无关，或没有引用", "确认文档状态是“已完成／可检索”；把问题改成带准确名称、编号的一句话，或点“新对话”重新问。"],
    ["上传后一直没有“已完成”", "上传完成前别关页面；解析在后台继续，等一会儿刷新。仍不行就记下时间和文件名反馈，先别删原文件。"],
    ["不小心改了设置或删了东西", "立即停下，把刚才点了哪里告诉我；**不要继续尝试“修复”**，以免覆盖现场。"],
], [4.25, 12.75], first_col_bold=True, font_size=9.45)
callout(doc, "反馈问题时请带上", ["你在哪一步、原本想做什么、屏幕原文或截图、发生时间。**不要附密码、API Key、Token。**"], tone="teal", title_size=10.5, size=10.1, after_gap=4)

# ---------------- 07 SAFETY ----------------
section_title(doc, "07", "暂时不要碰的地方与数据安全", "演示阶段，稳妥比“多点几下试试”更重要。")
safety = [
    ("只在这台电脑用。", "地址里的 `127.0.0.1` 表示“本机自己”。不要把端口转发、放到公网，或发给同事直接连接。"),
    ("演示阶段不上真实资料。", "等明确批准进入真实资料阶段后，再确定脱敏、权限、留存和备份规则。"),
    ("不要在“系统设置”里改模型、用户、权限、注册方式和 API Key。", "新手先不要点“保存”“删除”“重新解析”等按钮。查看前也先问我。"),
    ("不要卸载或重装 WSL、Docker、Ollama。", "不要删除 `E:\\Software\\Docker\\data`、模型目录或 `runtime\\src`。这些不是普通缓存，删了可能要重新下载和部署。"),
    ("目前没有配置自动备份。", "浏览器收藏夹、快捷方式或只复制上传的文档，都不算可恢复的完整备份。需要备份时请另行提出，不要自己复制数据库文件。"),
    ("电脑可以正常关机。", "已验证重启后服务能够恢复。若重启后网页打不开，先打开 Docker Desktop 等一会儿；无需自己运行任何 PowerShell 命令。"),
    ("DSH 集成、企业 SSO 都还没有启用。", "如果看到相关页面或按钮，不要自行配置。"),
]
for lead, rest in safety:
    bullet(doc, f"**{lead}**{rest}", after=4)
# extra breathing room
sp = doc.add_paragraph(); para_format(sp, after=3, line=0.5)

subsection(doc, "关机、重启和日常维护速查", before=5, after=5)
keyval_table(doc, ["场景", "你要做什么"], [
    ["每天第一次用", "打开 Docker Desktop（若已运行就不点），等它就绪；浏览器打开 `http://127.0.0.1:8080` 登录。"],
    ["只是暂时不用", "可以关掉浏览器标签页。知识库仍在这台电脑，下次重新打开登录即可。"],
    ["下班或关机", "正常关机即可，不要删除任何文件夹。下次开机等半分钟到两分钟再访问。"],
    ["页面异常", "刷新一次；检查 Docker Desktop 是否运行；仍异常就截图反馈。"],
    ["想改密码、加人、换模型、导真实资料或做备份", "先告诉我，由我说明影响并征得同意后再做。"],
], [5.1, 11.9], first_col_bold=True, font_size=9.65)

# ---------------- 08 CHECKLIST ----------------
section_title(doc, "08", "最后一次自测", "如果以下都能做到，你已经掌握这个演示知识库的日常使用了。做一项，在方框里打一个勾。")
for txt in [
    "我能用浏览器打开 `http://127.0.0.1:8080` 并看到登录页。",
    "我能用管理员邮箱和本机密钥文件中的密码登录。",
    "我能进入“企业知识库本地验收（演示）”，看到两份“已完成／可检索”的文档。",
    "我能提出 E-107 报警问题，得到带引用的回答。",
    "我能点开引用，核对“停止测量、保存当前数据、通知设备管理员周遥”。",
    "我知道：不确定时不要凭回答做决定；不上传真资料；不分享密码；不随便改设置。",
]:
    add_check(doc, txt, size=10.5)
callout(doc, "最后一条建议", ["把这份手册放在手边。第一次操作时慢慢来，遇到任何与手册不一致的页面或提示，**先截图、先停下、再反馈**。"], tone="green", title_size=10.8, size=10.2, after_gap=4)

# Close with a quiet centered line
end = doc.add_paragraph()
para_format(end, before=22, after=0, align=WD_ALIGN_PARAGRAPH.CENTER, line=1.2)
r = end.add_run("—  本手册适用于已验收的本地演示环境  —")
set_run_font(r, size=8.8, color=MUTED)

# Save
OUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(str(OUT))
print("SAVED", str(OUT), OUT.stat().st_size)
