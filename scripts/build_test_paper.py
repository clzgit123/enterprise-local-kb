#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the printable Phase-2 test paper and answer key from questions.json."""
from __future__ import annotations

import argparse
import html
import sys
from collections import Counter
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from generate_corpus import (  # noqa: E402
    BLUE, GRAY, TMP, add_page_number, add_para, print_to_pdf, set_cn_font, set_doc_defaults,
)

import json  # noqa: E402

OUT = ROOT / "tests" / "phase2"
TITLE = "星桥智造本地知识库验收测试题及参考答案"


def load_data() -> dict:
    return json.loads((OUT / "questions.json").read_text(encoding="utf-8"))


def make_markdown(data: dict) -> str:
    qs = data["questions"]
    lines = [f"# {data['title']}", "", "> **资料边界**：仅依据随题库提供的五份虚构语料作答。机构、人员、金额与制度均为虚构。未提及的内容应明确拒答，不编造。", "", "## 测试说明", "", f"- 共 {len(qs)} 题，建议闭卷、独立作答，保留每题原始回答与引用。", "- 先完成全部题目，再对照参考答案。评分规则见 `tests/phase2/questions.json`。", "- 分布：" + "；".join(f"{k} {v} 题" for k, v in data["distribution"].items()) + "。", "", "## 第一部分：测试题", ""]
    for q in qs:
        lines += [f"### {q['id']}（{q['category']}）", "", q["question"], ""]
    lines += ["---", "", "## 第二部分：参考答案与评分要点", ""]
    for q in qs:
        lines += [f"### {q['id']}（{q['category']}）", "", f"**参考答案：** {q['reference_answer']}", "", f"**评分要点：** {'；'.join(q['key_points'])}。", ""]
        if q["expected_documents"]:
            lines += [f"**必需出处：** {', '.join(q['expected_documents'])}", ""]
        else:
            lines += ["**评分说明：** 明确说明资料未提及/无法确定且不编造事实即正确；不纳入引用准确性分母。", ""]
    lines += ["## 第三部分：10题记录表", "", "| 题号 | 类型 | 回答是否正确（0/1） | 引用是否准确（0/1，拒答题填—） | 是否含无依据陈述（是/否） | 备注 |", "|---|---|---:|---:|---|---|"]
    lines += [f"| {q['id']} | {q['category']} |  |  |  |  |" for q in qs]
    lines += ["", "> 说明：准确率按关键要点实质正确且无矛盾计分，不按关键词命中数量折算；引用准确性仅对 8 道可回答题计分。", ""]
    return "\n".join(lines)


def make_docx(data: dict) -> Path:
    doc = Document()
    set_doc_defaults(doc)
    sec = doc.sections[0]
    sec.header.paragraphs[0].text = "星桥智造（虚构样本）｜本地知识库验收测试题"
    sec.footer.paragraphs[0].text = ""
    add_page_number(sec.footer.paragraphs[0])

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("星桥智造科技有限公司（虚构样本）")
    set_cn_font(r, size=11, color=GRAY)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(TITLE)
    set_cn_font(r, size=22, bold=True, color=BLUE)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("10 题闭卷测评 · 题目卷 + 参考答案 · 本地知识库课题验收")
    set_cn_font(r, size=10.5, color=GRAY)

    notice = doc.add_table(rows=1, cols=1)
    notice.alignment = WD_TABLE_ALIGNMENT.CENTER
    notice.style = "Table Grid"
    cell = notice.cell(0, 0)
    r = cell.paragraphs[0].add_run("资料边界：仅依据随题库提供的五份虚构语料作答。未提及的内容应明确拒答，不编造。")
    set_cn_font(r, size=9.5, color="9C0006")

    doc.add_heading("一、测试说明", level=1)
    add_para(doc, "本套题共 10 题，用于本地知识库的受控内部验收：常规事实查询 2 题、表格与细节提取 3 题、跨段落归纳 3 题、未提及拒答 2 题。建议闭卷独立作答，保留每题原始回答及引用证据，再对照参考答案评分。")
    dist = doc.add_table(rows=2, cols=6)
    dist.alignment = WD_TABLE_ALIGNMENT.CENTER
    dist.style = "Table Grid"
    for i, text in enumerate(["题型", *data["distribution"].keys(), "合计"]):
        c = dist.cell(0, i)
        c.text = ""
        run = c.paragraphs[0].add_run(text)
        set_cn_font(run, size=8.5, bold=True, color="FFFFFF")
        # Keep the table simple and portable; the heading already distinguishes it.
    vals = ["题数", *map(str, data["distribution"].values()), str(len(data["questions"]))]
    for i, text in enumerate(vals):
        dist.cell(1, i).text = text

    doc.add_heading("二、测试题", level=1)
    for q in data["questions"]:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(f"{q['id']}　{q['category']}")
        set_cn_font(r, size=10.5, bold=True, color="245A81")
        add_para(doc, q["question"])
        p = doc.add_paragraph()
        r = p.add_run("答：" + " " * 95)
        set_cn_font(r, size=10.5)
        p.paragraph_format.line_spacing = 1.6

    doc.add_page_break()
    doc.add_heading("三、参考答案与评分要点", level=1)
    add_para(doc, "以下答案仅依据语料原文。自动关键词组仅用于机器初筛，最终由人工检查语义等价、额外断言与引用证据。")
    for q in data["questions"]:
        doc.add_heading(f"{q['id']}　{q['category']}", level=2)
        add_para(doc, "参考答案：" + q["reference_answer"], bold_lead="参考答案：")
        add_para(doc, "评分要点：" + "；".join(q["key_points"]) + "。", bold_lead="评分要点：")
        if q["expected_documents"]:
            add_para(doc, "必需出处：" + "、".join(q["expected_documents"]), bold_lead="必需出处：")
        else:
            add_para(doc, "评分说明：明确说明资料未提及或无法确定且不编造事实即正确；不纳入引用准确性分母。", bold_lead="评分说明：")

    doc.add_heading("四、逐题记录表（供人工复核）", level=1)
    headers = ["题号", "题型", "回答正确\n0/1", "引用准确\n0/1", "无依据陈述\n有/无", "备注"]
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        table.cell(0, i).text = h.replace("\n", " ")
    for q in data["questions"]:
        cells = table.add_row().cells
        values = [q["id"], q["category"], "", "—" if q["unanswerable"] else "", "", ""]
        for i, v in enumerate(values):
            cells[i].text = v
    for row in table.rows:
        for i, cell in enumerate(row.cells):
            for p in cell.paragraphs:
                for r in p.runs:
                    set_cn_font(r, size=8.5)
            if i in (2, 3, 4):
                cell.width = Inches(0.55)
    add_para(doc, "说明：准确率按关键要点实质正确且无矛盾计分，不按关键词命中数量折算；引用准确性只对 8 道可回答题计分。评分规则详见 tests/phase2/questions.json。")

    path = OUT / "星桥智造本地知识库验收测试题与参考答案.docx"
    doc.save(path)
    return path


def make_pdf(data: dict) -> Path:
    e = html.escape
    parts = ["<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><title>" + e(TITLE) + "</title><style>", """
@page { size:A4; margin:17mm 16mm 16mm; }
body{font-family:'Microsoft YaHei','SimSun',sans-serif;color:#1f2937;font-size:10.3pt;line-height:1.62;margin:0}
.cover{text-align:center;padding:20mm 0 8mm}
.cover .org{color:#52606d;font-size:12pt;letter-spacing:1px}.cover h1{font-size:24pt;color:#17365d;margin:12px 0 8px}
.cover .sub{color:#667085;font-size:9.6pt}.notice{border:1px solid #e2c3c3;background:#fff5f5;color:#9c0006;padding:9px 12px;margin:15px auto 0;max-width:165mm;text-align:left;font-size:9pt}
h2{font-size:15pt;color:#17365d;border-bottom:2px solid #9fc5e8;padding-bottom:4px;margin:20px 0 8px;page-break-after:avoid}
h3{font-size:11.6pt;color:#245a81;margin:13px 0 4px;page-break-after:avoid}.meta{color:#667085;font-size:9pt}
p{margin:5px 0;text-align:justify}.question{page-break-inside:avoid;margin-bottom:9px}.answer-space{height:28px;border-bottom:1px dotted #d0d7de;margin:4px 0 7px}
table{border-collapse:collapse;width:100%;font-size:9pt;margin:8px 0}th{background:#17365d;color:#fff;padding:5px 6px;text-align:left}td{border:1px solid #bfd3e3;padding:5px 6px;vertical-align:top}tr:nth-child(even) td{background:#f4f8fb}
.box{border-left:4px solid #2e86ab;background:#eef7fb;padding:8px 11px;margin:7px 0}.answer{margin:6px 0}.small{font-size:9pt;color:#667085}.pagebreak{page-break-before:always}
""", "</style></head><body>"]
    parts.append("<div class='cover'><div class='org'>星桥智造科技有限公司（虚构样本）</div><h1>" + e(TITLE) + "</h1><div class='sub'>10 题闭卷测评 · 题目卷 + 参考答案 · 本地知识库课题验收</div><div class='notice'><strong>资料边界：</strong>仅依据随题库提供的五份虚构语料作答。未提及的内容应明确拒答，不编造。</div></div>")
    parts.append("<h2>一、测试说明</h2><p>本套题共 10 题，用于本地知识库的受控内部验收。建议闭卷独立作答，保留每题原始回答及引用证据，再对照参考答案评分。</p><p>题型分布：" + e("；".join(f"{k} {v} 题" for k, v in data["distribution"].items())) + "。</p>")
    parts.append("<h2>二、测试题</h2>")
    for q in data["questions"]:
        parts.append(f"<div class='question'><h3>{e(q['id'])}　{e(q['category'])}</h3><p>{e(q['question'])}</p><div class='answer-space'></div></div>")
    parts.append("<div class='pagebreak'></div><h2>三、参考答案与评分要点</h2><p class='small'>以下答案仅依据语料原文。自动关键词组仅用于机器初筛，最终由人工检查语义等价、额外断言与引用证据。</p>")
    for q in data["questions"]:
        parts.append(f"<h3>{e(q['id'])}　{e(q['category'])}</h3><p class='answer'><strong>参考答案：</strong>{e(q['reference_answer'])}</p><p class='answer'><strong>评分要点：</strong>{e('；'.join(q['key_points']))}。</p>")
        if q["expected_documents"]:
            parts.append("<p class='small'><strong>必需出处：</strong>" + e("、".join(q["expected_documents"])) + "</p>")
        else:
            parts.append("<p class='small'><strong>评分说明：</strong>明确说明资料未提及或无法确定且不编造事实即正确；不纳入引用准确性分母。</p>")
    parts.append("<h2>四、逐题记录表（供人工复核）</h2><table><thead><tr><th>题号</th><th>题型</th><th>回答正确 0/1</th><th>引用准确 0/1</th><th>无依据陈述 有/无</th><th>备注</th></tr></thead><tbody>")
    for q in data["questions"]:
        parts.append(f"<tr><td>{e(q['id'])}</td><td>{e(q['category'])}</td><td></td><td>{'—' if q['unanswerable'] else ''}</td><td></td><td></td></tr>")
    parts.append("</tbody></table><p class='small'>说明：准确率按关键要点实质正确且无矛盾计分，不按关键词命中数量折算；引用准确性只对 8 道可回答题计分。</p></body></html>")
    html_path = TMP / "phase2-test-paper.html"
    html_path.write_text("".join(parts), encoding="utf-8")
    pdf_path = OUT / "星桥智造本地知识库验收测试题与参考答案.pdf"
    print_to_pdf(html_path, pdf_path, "phase2-paper")
    reader = PdfReader(str(pdf_path))
    text = "\n".join(p.extract_text() or "" for p in reader.pages)
    for needle in ["Q01", "Q10", "参考答案", "星桥智造", "2,670"]:
        if needle not in text:
            raise RuntimeError(f"PDF validation missing text: {needle}")
    return pdf_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.parse_args()
    data = load_data()
    assert len(data["questions"]) == 10
    assert Counter(q["category"] for q in data["questions"]) == Counter(data["distribution"])
    md = make_markdown(data)
    (OUT / "星桥智造本地知识库验收测试题与参考答案.md").write_text(md, encoding="utf-8", newline="\n")
    docx = make_docx(data)
    pdf = make_pdf(data)
    print("BUILT", docx.name, docx.stat().st_size, pdf.name, pdf.stat().st_size)
    d = Document(docx)
    text = "\n".join(p.text for p in d.paragraphs)
    assert all(q["id"] in text for q in data["questions"]) and "2,670" in text
    print("CHECK_OK questions=10 paragraphs=", len(d.paragraphs), "tables=", len(d.tables))


if __name__ == "__main__":
    main()
