#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline regression tests for citation -> original document previews."""
from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "corpus"
sys.path.insert(0, str(ROOT / "app"))

import document_preview as preview  # noqa: E402
import evidence_match as matcher  # noqa: E402
import rag  # noqa: E402


class RangeLabelTests(unittest.TestCase):
    def test_compacts_sorted_unique_ranges(self) -> None:
        self.assertEqual(preview._ranges_label([5, 1, 2, 3, 3, 8, 9]), "1–3、5、8–9")
        self.assertEqual(preview._ranges_label([]), "")


class PlainTextTests(unittest.TestCase):
    def test_original_character_offsets_become_focused_lines(self) -> None:
        path = CORPUS / "01_员工入职与考勤管理办法.txt"
        text = path.read_text(encoding="utf-8-sig")
        quote = "试用期一般为三个月"
        start = text.index(quote)
        view = preview.build_preview(
            path.read_bytes(),
            path.name,
            "txt",
            [{"type": "text", "start": start, "end": start + len(quote)}],
            quote,
        )
        self.assertEqual(view["kind"], "text")
        self.assertEqual(view["format"], "plain")
        self.assertTrue(view["matched"])
        self.assertEqual(len(view["lines"]), len(text.splitlines()))
        focused = [line["text"] for line in view["lines"] if line["focus"]]
        self.assertTrue(any(quote in line for line in focused))
        self.assertTrue(view["location"].startswith("原文第 "))

    def test_exact_chunk_text_is_a_fallback_when_offsets_are_missing(self) -> None:
        content = "第三条  新员工劳动合同期限为三年，试用期一般为三个月。"
        view = preview.build_preview(
            (CORPUS / "01_员工入职与考勤管理办法.txt").read_bytes(),
            "policy.txt",
            "txt",
            [],
            content,
        )
        self.assertTrue(view["matched"])
        self.assertTrue(any(line["focus"] and "试用期一般为三个月" in line["text"] for line in view["lines"]))

    def test_markdown_headings_and_line_highlight(self) -> None:
        path = CORPUS / "02_信息安全与数据分级规范.md"
        text = path.read_text(encoding="utf-8-sig")
        quote = "## 2. 数据分级"
        start = text.index(quote)
        view = preview.build_preview(
            path.read_bytes(),
            path.name,
            "markdown",
            [{"type": "text", "start": start, "end": start + len(quote)}],
            quote,
        )
        self.assertEqual(view["format"], "markdown")
        heading = next(line for line in view["lines"] if line["focus"])
        self.assertEqual(heading["level"], 2)
        self.assertEqual(heading["text"], "2. 数据分级")
        self.assertTrue(view["matched"])

    def test_no_matching_location_is_reported_honestly(self) -> None:
        view = preview.build_preview(b"alpha\nbeta\n", "tiny.md", "md", [], "")
        self.assertFalse(view["matched"])
        self.assertEqual(view["location"], "原文")
        self.assertFalse(any(line["focus"] for line in view["lines"]))


class DocxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.path = CORPUS / "03_信息设备与账号运维手册.docx"
        cls.data = cls.path.read_bytes()
        cls.blocks = preview._docx_blocks(cls.data)

    def test_paragraph_focus_uses_verified_locator_offset(self) -> None:
        # WeKnora's 1-based body ordinal is one higher than python-docx's body
        # children in this sample.  Offset selection must find that mapping.
        target_indices = [1, 4, 5, 6, 10, 15, 20]
        locators = [
            {"type": "docx", "block": index + 1, "quote": self.blocks[index]["text"]}
            for index in target_indices
        ]
        view = preview.build_preview(self.data, self.path.name, "docx", locators, "")
        self.assertTrue(view["matched"])
        paragraphs = [block for block in view["blocks"] if block["kind"] == "paragraph"]
        focused_ids = {block["id"] for block in paragraphs if block["focus"]}
        self.assertEqual(focused_ids, {f"block-{index}" for index in target_indices})
        self.assertIn("Word 正文第", view["location"])
        self.assertTrue(any(block["level"] > 0 for block in paragraphs))

    def test_real_table_is_kept_and_quote_focuses_only_its_row(self) -> None:
        table_index = 12
        self.assertEqual(self.blocks[table_index]["kind"], "table")
        paragraph_indices = [1, 4, 5, 6]
        locators = [
            {"type": "docx", "block": index + 1, "quote": self.blocks[index]["text"]}
            for index in paragraph_indices
        ]
        locators.append({"type": "docx", "block": table_index + 1, "quote": "设备类别 适用岗位"})
        view = preview.build_preview(self.data, self.path.name, "docx", locators, "")
        table = next(block for block in view["blocks"] if block["id"] == f"block-{table_index}")
        self.assertEqual(table["kind"], "table")
        self.assertTrue(table["focus"])
        self.assertEqual(len(table["rows"]), 4)
        self.assertEqual([row["focus"] for row in table["rows"]], [True, False, False, False])
        self.assertTrue(any("设备类别" in cell["text"] for cell in table["rows"][0]["cells"]))

    def test_nonmatching_quote_inside_located_table_falls_back_to_whole_table(self) -> None:
        paragraph_indices = [1, 4, 5, 6]
        locators = [
            {"type": "docx", "block": index + 1, "quote": self.blocks[index]["text"]}
            for index in paragraph_indices
        ]
        locators.append({"type": "docx", "block": 13, "quote": "完全不存在的表格文字"})
        view = preview.build_preview(self.data, self.path.name, "docx", locators, "")
        table = next(block for block in view["blocks"] if block["id"] == "block-12")
        self.assertTrue(all(row["focus"] for row in table["rows"]))


class PdfTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from pypdf import PdfReader

        cls.path = CORPUS / "04_供应商准入与采购管理规范.pdf"
        cls.data = cls.path.read_bytes()
        cls.pages = [page.extract_text() or "" for page in PdfReader(io.BytesIO(cls.data)).pages]

    def test_locator_highlights_lines_on_the_right_page(self) -> None:
        page_number = 2
        quote = self.pages[1]
        view = preview.build_preview(
            self.data,
            self.path.name,
            "pdf",
            [{"type": "pdf", "page": page_number, "quote": quote}],
            quote,
        )
        self.assertTrue(view["matched"])
        self.assertEqual(view["location"], "PDF 第 2 页")
        self.assertEqual(view["page_level_fallback"], [])
        focused_pages = [page["number"] for page in view["pages"] if any(line["focus"] for line in page["lines"])]
        self.assertEqual(focused_pages, [2])

    def test_known_page_without_matching_quote_uses_explicit_page_fallback(self) -> None:
        view = preview.build_preview(
            self.data,
            self.path.name,
            "pdf",
            [{"type": "pdf", "page": 2, "quote": "原文中绝对不存在的词XYZ"}],
            "",
        )
        self.assertEqual(view["page_level_fallback"], [2])
        self.assertTrue(view["matched"])
        page2 = next(page for page in view["pages"] if page["number"] == 2)
        self.assertTrue(all(line["focus"] for line in page2["lines"]))

    def test_missing_locator_never_guesses(self) -> None:
        view = preview.build_preview(self.data, self.path.name, "pdf", [], "")
        self.assertFalse(view["matched"])
        self.assertEqual(view["page_level_fallback"], [])
        self.assertFalse(any(line["focus"] for page in view["pages"] for line in page["lines"]))


class XlsxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.path = CORPUS / "05_年度费用标准与审批矩阵.xlsx"
        cls.data = cls.path.read_bytes()

    def test_focused_rows_merges_and_column_data_are_preserved(self) -> None:
        view = preview.build_preview(
            self.data,
            self.path.name,
            "xlsx",
            [{"type": "sheet", "sheet": "差旅费用标准", "row_start": 6, "row_end": 10}],
            "",
        )
        self.assertTrue(view["matched"])
        self.assertFalse(view["truncated"])
        self.assertIn("差旅费用标准", view["location"])
        self.assertIn("6–10 行", view["location"])
        sheet = next(item for item in view["sheets"] if item["name"] == "差旅费用标准")
        self.assertEqual(sheet["row_count"], 17)
        self.assertEqual(sheet["column_count"], 7)
        self.assertEqual(sheet["focus_rows"], [6, 7, 8, 9, 10])
        self.assertEqual([row["number"] for row in sheet["rows"] if row["focus"]], [6, 7, 8, 9, 10])
        header = sheet["rows"][0]
        self.assertEqual(len(header["cells"]), 1)
        self.assertEqual(header["cells"][0]["colspan"], 7)
        # Covered cells of merged ranges are omitted rather than repeated.
        for row in sheet["rows"]:
            columns = [cell["column"] for cell in row["cells"]]
            self.assertEqual(columns, sorted(set(columns)))
        p6 = next(row for row in sheet["rows"] if row["number"] == 7)
        self.assertEqual(p6["cells"][0]["text"], "P6")
        self.assertTrue(any(cell["text"] == "650" for cell in p6["cells"]))

    def test_other_worksheets_and_missing_sheet_do_not_cross_highlight(self) -> None:
        view = preview.build_preview(
            self.data,
            self.path.name,
            "xlsx",
            [{"type": "sheet", "sheet": "采购审批矩阵", "row_start": 9, "row_end": 10}],
            "",
        )
        by_name = {sheet["name"]: sheet for sheet in view["sheets"]}
        self.assertEqual(by_name["采购审批矩阵"]["focus_rows"], [9, 10])
        self.assertEqual(by_name["差旅费用标准"]["focus_rows"], [])
        self.assertEqual(by_name["人才培养资助"]["focus_rows"], [])
        unmatched = preview.build_preview(
            self.data,
            self.path.name,
            "xlsx",
            [{"type": "sheet", "sheet": "不存在的工作表", "row_start": 1, "row_end": 2}],
            "",
        )
        self.assertFalse(unmatched["matched"])


class EvidencePrecisionTests(unittest.TestCase):
    """Claim-level highlighting must narrow evidence, not just the page/row."""

    def test_context_breaks_a_tie_between_identical_approval_chains(self) -> None:
        candidates = [
            {"text": "普通采购 申请部门负责人 → 采购负责人 → 财务负责人"},
            {"text": "竞争性谈判 申请部门负责人 → 采购负责人 → 财务负责人"},
        ]
        selected = matcher.select_evidence(
            candidates,
            claim="需依次由申请部门负责人 → 采购负责人 → 财务负责人审批。",
            question="",
            context="采用竞争性谈判方式，需依次由申请部门负责人→采购负责人→财务负责人审批。",
        )
        self.assertEqual(selected, [1])

    def test_near_verbatim_clause_outranks_a_context_rich_related_clause(self) -> None:
        candidates = [
            {"text": "连续两个季度评为C级，"},
            {"text": "首次评为C级的，"},
            {"text": "采购部应在5个工作日内发出书面改进通知，"},
            {"text": "供应商须在10个工作日内提交纠正措施计划；"},
        ]
        claim = (
            "首次评为C级时，采购部应在5个工作日内发出书面改进通知，"
            "供应商须在10个工作日内提交纠正措施计划；"
        )
        context = (
            "某供应商绩效得分为68分，属于C级；下一季度再次获得68分，仍为C级。"
            "首次评为C级时，采购部应发出改进通知。"
        )
        selected = matcher.select_evidence(candidates, claim=claim, question="", context=context)
        self.assertEqual(selected, [1, 2, 3])
        self.assertNotIn(0, selected)

    def test_thousands_separator_is_not_split_or_matched_as_12_months(self) -> None:
        candidates = [
            {"text": "服务期承诺为12个月；"},
            {"text": "每人每年度上限为12000元；"},
        ]
        claim = "每人每年度上限为 12,000元；"
        self.assertEqual(matcher._claim_atoms(claim), [claim.rstrip("；")])
        self.assertEqual(matcher.select_evidence(candidates, claim=claim, question="", context=""), [1])

    def test_arithmetic_result_is_not_painted_as_if_source_stated_it(self) -> None:
        candidates = [
            {"text": "住宿费上限为650元/人/晚。"},
            {"text": "伙食补贴标准为120元/人/天。"},
        ]
        claim = "总计：1950 + 480 + 240 = 2670元。"
        self.assertEqual(matcher.select_evidence(candidates, claim=claim, question="", context=""), [])

    def test_real_pdf_claim_spans_cover_the_exact_trigger_and_consequences(self) -> None:
        path = CORPUS / "04_供应商准入与采购管理规范.pdf"
        data = path.read_bytes()
        base_context = (
            "某供应商某一季度绩效综合得分为68分，属于C级（60-79分）；"
            "下一季度再次获得68分，仍为C级。连续两次C级触发的管理动作包括："
            "暂停新增订单并列入淘汰名单。质量、交付两项指标分值分别为40分和30分。"
        )
        later_context = (
            base_context
            + " "
            "首次评为C级时，采购部应在5个工作日内发出书面改进通知，"
            "供应商须在10个工作日内提交纠正措施计划；连续两个季度评为C级后，"
            "采购部需在30个工作日内完成替代方案评估，涉及核心物资的应同步制定过渡库存计划。"
        )
        cases = [
            (
                "质量、交付两项指标分值分别为40分",
                "其中产品/服务质量40分、交付30分",
                "30个日历日",
                base_context,
            ),
            (
                "和30分。",
                "交付30分",
                "30个日历日",
                base_context,
            ),
            (
                "首次评为C级时，采购部应在5个工作日内发出书面改进通知，"
                "供应商须在10个工作日内提交纠正措施计划；",
                "首次评为C级的，采购部应在5个工作日内",
                "连续两个季度评为C级",
                later_context,
            ),
            (
                "连续两个季度评为C级后，采购部需在30个工作日内完成替代方案评估，"
                "涉及核心物资的应同步制定过渡库存计划。",
                "30个工作日内完成替代方案评估",
                "30个日历日",
                later_context,
            ),
        ]
        for claim, expected, forbidden, context in cases:
            with self.subTest(claim=claim):
                view = preview.build_preview(
                    data,
                    path.name,
                    "pdf",
                    [],
                    "",
                    claim=claim,
                    question="供应商绩效评价与管理动作是什么？",
                    context=context,
                )
                painted = "".join(
                    line["text"][start:end]
                    for page in view["pages"]
                    for line in page["lines"]
                    for start, end in line.get("marks", [])
                )
                self.assertIn(expected, painted)
                self.assertNotIn(forbidden, painted)


class ValidationAndRagTests(unittest.TestCase):
    def test_unknown_extension_is_rejected(self) -> None:
        with self.assertRaisesRegex(preview.PreviewError, "暂不支持"):
            preview.build_preview(b"payload", "payload.exe", "exe", [], "")

    def test_invalid_identifiers_are_rejected_before_network_access(self) -> None:
        with patch.object(
            preview.rag,
            "get_settings",
            side_effect=AssertionError("invalid identifiers must not reach the network path"),
        ):
            with self.assertRaisesRegex(preview.PreviewError, "格式不正确"):
                preview.fetch_preview("../../anything", "valid_chunk_123")
            with self.assertRaisesRegex(preview.PreviewError, "格式不正确"):
                preview.fetch_preview("a" * 36, "../../secret")

    def test_answer_returns_opaque_document_and_chunk_ids_for_citations(self) -> None:
        evidence = [
            {
                "title": "示例制度.md",
                "score": 0.91,
                "content": "条款正文",
                "knowledge_id": "11111111-2222-3333-4444-555555555555",
                "chunk_id": "chunk-abcdef123456",
            }
        ]
        settings = SimpleNamespace(chat_model="fake-model")
        with patch.object(rag, "retrieve", return_value=evidence), patch.object(
            rag, "generate", return_value=("依据条款，结论成立[1]。", "fake-model", False)
        ):
            result = rag.answer_question("测试问题", settings=settings)
        self.assertEqual(len(result["sources"]), 1)
        self.assertEqual(result["sources"][0]["knowledge_id"], evidence[0]["knowledge_id"])
        self.assertEqual(result["sources"][0]["chunk_id"], evidence[0]["chunk_id"])
        self.assertEqual(result["sources"][0]["id"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
