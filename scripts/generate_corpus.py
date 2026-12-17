#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the five fictional Phase-2 corpus documents.

All organisations, people, numbers and rules in this corpus are fictional and
are provided solely for the knowledge-base acceptance exercise. The script is
deterministic; rerun it with the bundled Python to regenerate the deliverables.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import time
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "corpus"
TMP = ROOT / "runtime" / "logs" / "phase2-build"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def write_text(name: str, content: str) -> None:
    (OUT / name).write_text(content.strip() + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------
# 01 plain text
# ---------------------------------------------------------------------------
TXT_CONTENT = r"""
星桥智造科技有限公司
员工入职与考勤管理办法

文件编号：HR-2026-01    版本：V2.1    生效日期：2026年1月1日
【虚构测试语料】星桥智造科技有限公司、本文件中的人名、证照、考核数据和规则均为课题测试而虚构，不对应任何真实主体或真实制度。

第一章  入职与试用期

第一条  本办法适用于星桥智造科技有限公司全体正式员工。实习生、劳务派遣人员和外部顾问的日常考勤参照执行，但不适用本办法中的年假条款。

第二条  新员工应在报到当日向人力资源部提交任职资格材料，并在入职后10个工作日内补交离职证明。入职第一周须完成公司级安全与合规培训；结业考核满分100分，80分及以上为合格，不合格者可在5个工作日内补考一次。

第三条  新员工劳动合同期限为三年，试用期一般为三个月。试用期表现特别突出、经直属主管提出且人力资源负责人批准的，可以将试用期缩短，最短为一个月的；任何部门不得自行延长试用期。试用期员工的转正评估由直属主管负责，员工应在试用期届满前10个工作日提交转正申请。

第二章  工作时间与远程办公

第四条  公司实行标准工时制：周一至周五上午9:00至12:00、下午13:00至18:00为工作时间，午餐时间12:00至13:00不计入工作时间。

第五条  员工因公外出或忘记打卡的，应在2个工作日内通过考勤系统补报，并上传直属主管确认的说明。无正当理由迟到或早退超过30分钟的，按事假0.5天处理。

第六条  研发中心正式员工每周最多可以申请2天远程办公，并须提前至少1个工作日取得直属主管批准；试用期员工不适用远程办公。经批准的远程办公日计入正常出勤，员工须保持企业通讯工具在线并完成当日工作安排。远程办公的设备和数据安全要求，按照《信息安全与数据分级规范》执行。

第三章  休假与调休

第七条  员工依法享受带薪年假。累计工作年限满1年不满10年的，年假5天；满10年不满20年的，年假10天；满20年的，年假15天。年假以0.5天为最小申请单位；当年未休年假可结转至次年3月31日，逾期未休且非因公司原因的自动失效。

第八条  员工申请事假须提前1个工作日提交，申请年假须提前3个工作日提交，并经直属主管批准。员工突发疾病的，应于当日上午9:30前以电话或企业通讯工具告知直属主管，返岗后2个工作日内补办病假手续并提交合规医疗机构证明。

第九条  工作日延时加班和休息日加班均须事先在考勤系统提出申请并经直属主管批准；未经批准的自行延时不计为加班。加班调休应在产生之日起6个月内使用，逾期失效。

第四章  附则

第十条  员工对考勤记录有异议的，应在收到月度考勤确认单后3个工作日内向人力资源部提出复核。本办法由人力资源部负责解释，自2026年1月1日起施行。
"""

# ---------------------------------------------------------------------------
# 02 Markdown
# ---------------------------------------------------------------------------
MD_CONTENT = r"""
# 星桥智造科技有限公司信息安全与数据分级规范

> 文件编号：SEC-2026-02 ｜ 版本：V3.0 ｜ 生效日期：2026-02-01 ｜ **虚构测试语料，仅用于课题验收**

## 1. 适用范围与基本原则

本规范适用于星桥智造科技有限公司全体员工、实习生、劳务派遣人员以及代表公司处理数据的供应商人员。公司数据遵循**分类分级、最小权限、按需知悉、全程留痕**的原则。

## 2. 数据分级

### 2.1 四级分类

| 级别 | 名称 | 定义 | 典型数据 |
|---|---|---|---|
| L1 | 公开数据 | 已获授权可以向社会公众发布的数据 | 公司官网介绍、已发布的新闻稿、公开招聘信息 |
| L2 | 内部数据 | 仅限公司内部使用，泄露后可能造成轻微影响 | 内部会议通知、一般行政流程、已公开产品的内部培训材料 |
| L3 | 敏感数据 | 泄露后可能损害公司、客户或员工权益 | 客户联系人清单、员工人事档案、未公开的季度财务数据、源代码 |
| L4 | 核心数据 | 泄露或篡改后可能造成重大损失或影响生产连续性 | 核心配方与工艺参数、核心生产系统特权账号凭据、未公开的核心专利技术交底书 |

### 2.2 存储与对外提供

L3 数据应存放在公司批准的系统或加密工作区中；L4 数据只能存放在核心数据区，访问须经数据所有者和信息安全部双重批准。禁止将 L3、L4 数据存入个人网盘、个人邮箱或未经批准的即时通信工具。向外部提供 L3、L4 数据，须完成脱敏评估、数据所有者审批和加密传输。

## 3. 账号、权限与审查

### 3.1 账号实名与最小权限

每位员工使用唯一的企业账号，禁止多人共用账号或口令。权限按岗位授予，遵循最小权限原则。L4 数据的访问权限一次审批有效期不超过90天，到期须重新申请。

### 3.2 权限复核

数据所有者应于每季度结束后10个工作日内完成本部门权限复核，重点核查离岗人员、转岗人员和超期临时权限。信息安全部每半年组织一次抽查。

### 3.3 服务账号与密钥

服务账号由系统责任人负责登记和保管，其口令或访问密钥至少每90个自然日轮换一次；确认或合理怀疑发生泄露时，应在4小时内完成应急轮换并保留操作记录。本条与《信息设备与账号运维手册》配套执行。

## 4. 远程办公与终端安全

### 4.1 远程接入

远程办公或居家接入公司系统，必须同时使用公司统一配发并启用全盘加密的终端、公司VPN和多因素认证（MFA）。禁止使用未登记的私人电脑、公共电脑或公共无线网络直接接入生产系统。

### 4.2 移动介质与传输

向 L3、L4 工作区复制文件须经数据所有者批准，移动介质须使用公司批准的加密U盘。L4 数据原则上不得复制到移动介质；因运维确需导出的，须由信息安全部人员现场登记并双人复核。

## 5. 信息安全事件与报告

### 5.1 报告时限

任何员工发现或合理怀疑发生数据泄露、账号失窃、勒索软件或设备丢失时，应立即停止相关操作、保护现场证据，并在**30分钟内**报告信息安全热线 **8110** 和直属主管；不得自行删除日志、清空邮箱或格式化设备。

### 5.2 与故障应急的衔接

涉及 L4 数据的确认或疑似泄露事件，以及核心生产系统遭勒索软件攻击的事件，自动升级为《信息设备与账号运维手册》规定的 P1 事件。信息安全部负责事件调查与取证，信息技术部负责隔离、恢复和系统加固；现场处置以控制影响和保全证据为先。

## 6. 培训与责任

全体员工每年须完成不少于2学时的信息安全培训，新员工须在入职第一周完成基础培训。违反本规范造成数据泄露的，依据公司奖惩制度处理；涉嫌违法犯罪的，移送有关机关。

## 7. 附则

本规范由信息安全部负责解释。与本规范冲突的旧版本同时废止。本文件中的机构、人员、电话号码和规则均为虚构测试数据。
"""

# ---------------------------------------------------------------------------
# 03 DOCX helpers
# ---------------------------------------------------------------------------
BLUE = "17365D"
MID_BLUE = "D9EAF7"
LIGHT_BLUE = "EAF2F8"
GRAY = "667085"
RED = "9C0006"


def shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_cn_font(run, name="Microsoft YaHei", size=None, bold=None, color=None):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)


def set_doc_defaults(doc: Document) -> None:
    for sec in doc.sections:
        sec.top_margin = Inches(0.8)
        sec.bottom_margin = Inches(0.72)
        sec.left_margin = Inches(0.86)
        sec.right_margin = Inches(0.86)
    styles = doc.styles
    for nm in ["Normal", "Body Text"]:
        s = styles[nm]
        s.font.name = "Microsoft YaHei"
        s.font.size = Pt(10.5)
        s.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        s.paragraph_format.line_spacing = 1.35
        s.paragraph_format.space_after = Pt(4)
    for level, size, color in [(1, 16, BLUE), (2, 13, "245A81"), (3, 11.5, "1F4E79")]:
        s = styles[f"Heading {level}"]
        s.font.name = "Microsoft YaHei"
        s.font.size = Pt(size)
        s.font.bold = True
        s.font.color.rgb = RGBColor.from_string(color)
        s.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        s.paragraph_format.space_before = Pt(10 if level == 1 else 7)
        s.paragraph_format.space_after = Pt(4)
        s.paragraph_format.keep_with_next = True
    # Remove unused default spacing oddities and set header/footer font.
    for nm in ["Header", "Footer"]:
        s = styles[nm]
        s.font.name = "Microsoft YaHei"
        s.font.size = Pt(8.5)
        s.font.color.rgb = RGBColor.from_string(GRAY)
        s.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run("第 ")
    set_cn_font(run, size=8.5, color=GRAY)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "1"
    r.append(t)
    fld.append(r)
    paragraph._p.append(fld)
    run2 = paragraph.add_run(" 页")
    set_cn_font(run2, size=8.5, color=GRAY)


def add_para(doc: Document, text: str, *, bold_lead: str | None = None) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Inches(0.24) if bold_lead is None else None
    p.paragraph_format.line_spacing = 1.35
    if bold_lead and text.startswith(bold_lead):
        r = p.add_run(bold_lead)
        set_cn_font(r, bold=True)
        r2 = p.add_run(text[len(bold_lead):])
        set_cn_font(r2)
    else:
        r = p.add_run(text)
        set_cn_font(r)


def add_table(doc: Document, headers: list[str], rows: list[list[str]], widths: list[float] | None = None, font_size=9.0):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    hdr = table.rows[0]
    set_repeat_table_header(hdr)
    for i, h in enumerate(headers):
        cell = hdr.cells[i]
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(h)
        set_cn_font(run, size=font_size, bold=True, color="FFFFFF")
        shade_cell(cell, BLUE)
    for ri, rowdata in enumerate(rows):
        cells = table.add_row().cells
        for i, val in enumerate(rowdata):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.space_after = Pt(1)
            for j, line in enumerate(str(val).split("\n")):
                if j:
                    p = cells[i].add_paragraph()
                    p.paragraph_format.line_spacing = 1.15
                    p.paragraph_format.space_after = Pt(1)
                run = p.add_run(line)
                set_cn_font(run, size=font_size, bold=(i == 0))
            if ri % 2 == 1:
                shade_cell(cells[i], "F3F7FB")
    if widths:
        for row in table.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Inches(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return table


def build_ops_docx() -> None:
    doc = Document()
    set_doc_defaults(doc)
    # Header/footer
    for sec in doc.sections:
        hp = sec.header.paragraphs[0]
        hp.text = "星桥智造科技有限公司 ｜ 信息设备与账号运维手册（虚构测试语料）"
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for r in hp.runs:
            set_cn_font(r, size=8.5, color=GRAY)
        add_page_number(sec.footer.paragraphs[0])

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(28)
    r = p.add_run("星桥智造科技有限公司")
    set_cn_font(r, size=16, bold=True, color=GRAY)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    r = p.add_run("信息设备与账号运维手册")
    set_cn_font(r, size=26, bold=True, color=BLUE)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("文件编号：IT-OPS-2026-03   版本：V2.0   生效日期：2026-02-01")
    set_cn_font(r, size=10, color=GRAY)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(14)
    r = p.add_run("【虚构测试语料】本文件中的机构、人名、系统、时限与规则均为课题测试而虚构，不对应任何真实主体或真实制度。")
    set_cn_font(r, size=9, color="9C0006")

    doc.add_heading("1 总则", level=1)
    doc.add_heading("1.1 目的与适用范围", level=2)
    add_para(doc, "为规范星桥智造科技有限公司信息设备、账号权限和故障应急管理，保障业务连续性与数据安全，制定本手册。本手册适用于公司全体员工、实习生、劳务派遣人员及经授权访问公司系统的供应商人员。")
    doc.add_heading("1.2 术语与职责", level=2)
    add_para(doc, "信息技术部（IT）负责终端、账号平台、基础设施和备份运维；信息安全部（Security）负责数据分级、安全事件调查与合规监督；各业务系统责任人负责本系统账号及权限的业务合理性。值班工程师负责受理告警、确认事件等级并按本手册升级。")

    doc.add_heading("2 终端设备管理", level=1)
    doc.add_heading("2.1 设备配置标准", level=2)
    add_para(doc, "公司终端按岗位需要分为三类。设备均须启用全盘加密和屏幕锁定，安装公司统一终端管理系统。")
    add_table(doc, ["设备类别", "适用岗位", "内存", "本地存储", "其他关键配置"], [
        ["标准办公配置", "行政、人力、财务等一般办公岗位", "16 GB", "512 GB SSD", "14英寸屏幕"],
        ["研发开发配置", "软件、测试、数据与算法岗位", "32 GB", "1 TB SSD", "可申请本地管理员用于开发工具安装"],
        ["设计工作站配置", "工业设计、视觉与仿真岗位", "64 GB", "2 TB SSD", "独立显卡显存不低于16 GB"],
    ], widths=[0.95, 1.75, 0.6, 0.78, 1.72], font_size=8.8)
    doc.add_heading("2.2 设备领用、更换与归还", level=2)
    add_para(doc, "新员工终端由直属主管在入职前2个工作日提交领用申请，IT在员工报到当日完成发放和初始加密。终端标准使用周期为4年；因性能不满足岗位要求可提前申请更换，原设备须同时归还。电池鼓包、冒烟或进液等安全异常不等待使用周期，应立即停用并报修。")
    add_para(doc, "员工离职时须在最后工作日前归还全部公司设备及配件，IT在设备归还后2个工作日内完成数据清除并登记。未归还设备的，IT应通知人力资源部和直属主管跟进。")
    doc.add_heading("2.3 终端安全基线", level=2)
    add_para(doc, "终端须开启自动更新，高危安全补丁应在发布后7日内安装。离开座位时须锁定屏幕，自动锁屏等待时间不得超过5分钟。严禁在终端上安装来源不明的软件或关闭公司终端管理代理。")

    doc.add_heading("3 账号与权限运维", level=1)
    doc.add_heading("3.1 账号开通与权限审批", level=2)
    add_para(doc, "直属主管应在员工入职前至少2个工作日提交账号开通申请，列明岗位和所需系统。普通权限由直属主管批准；访问L3敏感数据须由数据所有者批准；访问L4核心数据须经数据所有者和信息安全部双重批准，且一次审批有效期不超过90天。")
    doc.add_heading("3.2 转岗与离职处置", level=2)
    add_para(doc, "员工转岗的，原直属主管须在转岗生效当日提交权限回收清单，新主管同时提交新权限申请，禁止保留与原岗位无关的权限。人力资源部应在员工离职生效前通知IT和Security；IT应在离职生效时点后30分钟内禁用统一身份账号、邮箱和VPN，Security同步冻结高敏权限；全部账号应在15个工作日内完成删除或匿名化。")
    doc.add_heading("3.3 服务账号与密钥管理", level=2)
    add_para(doc, "所有服务账号和非人类身份须在配置管理数据库中登记系统责任人、用途、有效期和权限清单。服务账号口令或访问密钥每90个自然日至少轮换一次，离职人员的系统责任人身份须在3个工作日内变更。确认或合理怀疑密钥泄露时，系统责任人应在4小时内完成应急轮换、吊销旧凭据并通知信息安全部。")

    doc.add_heading("4 故障分级与应急响应", level=1)
    doc.add_heading("4.1 故障分级标准", level=2)
    add_table(doc, ["等级", "判定标准", "应答时限", "恢复目标"], [
        ["P1", "核心生产系统全面不可用或数据损坏；确认或疑似L4数据泄露；核心生产系统遭勒索软件攻击", "15分钟", "4小时"],
        ["P2", "多个部门或对外关键功能受损，但未达到P1标准", "30分钟", "8小时"],
        ["P3", "单一用户或小范围受影响，存在临时替代方案", "2小时", "1个工作日"],
        ["P4", "一般服务请求或咨询，不造成业务中断", "1个工作日", "3个工作日"],
    ], widths=[0.55, 3.25, 0.82, 0.95], font_size=9)
    doc.add_heading("4.2 P1响应、报告与复盘时限", level=2)
    add_para(doc, "值班工程师接到P1告警后应在15分钟内响应并确认事件。确认P1后，值班负责人应在30分钟内建立应急指挥室；1小时内向首席技术官（CTO）和首席信息安全官（CISO）书面通报；24小时内提交初步故障报告；事件恢复后5个工作日内提交最终复盘报告，复盘须包含时间线、根因、影响、处置过程和防止再发措施。")
    doc.add_heading("4.3 重大故障处置与证据保全", level=3)
    add_para(doc, "处置遵循先遏制、后恢复的顺序。对于疑似L4数据泄露或勒索软件，现场指挥可决定立即从网络隔离受影响主机，但不得擅自重启、格式化或清除日志；证据保全优先于一般恢复。涉及L4数据泄露时，信息安全部按《信息安全与数据分级规范》组织调查，信息技术部配合恢复和加固。")
    doc.add_heading("4.4 备份与演练", level=2)
    add_para(doc, "核心生产数据库每日02:00执行全量备份，每小时执行一次增量备份，备份保留30天，其中月度全量副本保留180天。信息技术部每季度至少执行一次恢复演练，演练报告在10个工作日内提交CTO审阅。")

    doc.add_heading("5 变更与发布管理", level=1)
    add_para(doc, "生产系统常规变更窗口为每周四22:00至23:30。变更申请须提前2个工作日提交，并经系统责任人和变更经理批准。紧急变更可由值班负责人在线批准后实施，但应在恢复后1个工作日内补录审批记录；涉及L4系统的紧急变更还须通知信息安全部。")

    doc.add_heading("6 附则", level=1)
    add_para(doc, "本手册由信息技术部负责解释，自2026年2月1日起执行。本文件为课题测试编写的虚构样本，不代表任何真实企业的真实制度。")

    props = doc.core_properties
    props.title = "星桥智造信息设备与账号运维手册（虚构测试语料）"
    props.author = "星桥智造（虚构）"
    props.subject = "企业知识库课题测试语料"
    props.comments = "All content is fictional and for knowledge-base evaluation only."
    doc.save(OUT / "03_信息设备与账号运维手册.docx")


# ---------------------------------------------------------------------------
# 04 PDF through Edge headless printing of semantic HTML
# ---------------------------------------------------------------------------
HTML_STYLE = r"""
@page { size: A4; margin: 17mm 16mm 16mm 16mm; }
* { box-sizing: border-box; }
body { font-family: "Microsoft YaHei", "SimSun", sans-serif; color:#1f2937; font-size:10.6pt; line-height:1.68; margin:0; }
.cover { text-align:center; padding-top:25mm; padding-bottom:8mm; }
.cover .org { font-size:13pt; letter-spacing:1px; color:#52606d; }
.cover h1 { font-size:25pt; color:#17365d; margin:14px 0 8px; border:none; padding:0; }
.cover .meta { font-size:9.5pt; color:#667085; }
.cover .notice { margin:16px auto 0; border:1px solid #e2c3c3; background:#fff5f5; color:#9c0006; padding:8px 12px; font-size:9pt; text-align:left; max-width:165mm; }
h2 { font-size:15pt; color:#17365d; border-bottom:2px solid #9fc5e8; padding-bottom:4px; margin:19px 0 8px; page-break-after:avoid; }
h3 { font-size:12pt; color:#245a81; margin:12px 0 4px; page-break-after:avoid; }
p { margin:5px 0; text-align:justify; }
ul, ol { margin:4px 0 6px 1.5em; padding-left:1.1em; }
li { margin:3px 0; text-align:justify; }
strong { color:#17365d; }
table { border-collapse:collapse; width:100%; font-size:9.1pt; margin:7px 0 9px; page-break-inside:avoid; }
th { background:#17365d; color:white; font-weight:600; text-align:left; padding:5px 6px; }
td { border:1px solid #bfd3e3; padding:5px 6px; vertical-align:top; }
tr:nth-child(even) td { background:#f4f8fb; }
.small { color:#667085; font-size:9pt; }
.callout { border-left:4px solid #2e86ab; background:#eef7fb; padding:8px 11px; margin:8px 0; }
.sign { margin-top:22px; border-top:1px solid #cad5df; padding-top:8px; color:#667085; font-size:9pt; }
.footnote { page-break-before:auto; font-size:9pt; color:#667085; border-top:1px solid #d0d7de; margin-top:18px; padding-top:6px; }
"""

PDF_HTML = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>星桥智造供应商准入与采购管理规范</title><style>__STYLE__</style></head>
<body>
<div class="cover">
  <div class="org">星桥智造科技有限公司</div>
  <h1>供应商准入与采购管理规范</h1>
  <div class="meta">文件编号：PUR-2026-02　｜　版本：V3.1　｜　生效日期：2026-03-01</div>
  <div class="notice"><strong>【虚构测试语料】</strong>本文件中的机构、人名、供应商、金额与规则均为企业知识库课题测试而虚构，不对应任何真实主体、真实采购项目或真实制度。</div>
</div>

<h2>第一章 总则</h2>
<h3>1.1 目的与适用范围</h3>
<p>为规范星桥智造科技有限公司供应商准入、采购申请、采购方式选择、合同验收与供应商绩效管理，控制采购质量、交付、成本与廉洁风险，制定本规范。本规范适用于公司及各部门使用公司资金采购货物、工程和服务的活动。</p>
<h3>1.2 基本原则</h3>
<p>采购活动遵循公开透明、公平竞争、质量优先、权责对等和诚实信用原则。任何部门和个人不得将同一采购需求拆分为多个小额订单以规避审批或采购方式要求；采购金额按<strong>含税总额</strong>确定。采购项目的预算来源、技术规格、数量、交付时间和验收标准应在申请时说明。</p>

<h2>第二章 供应商分类与准入</h2>
<h3>2.1 供应商分类</h3>
<ul>
<li><strong>A类（战略供应商）：</strong>提供核心原材料、关键设备备件或对生产连续性有重大影响的服务，或年度采购金额达到300万元的供应商。</li>
<li><strong>B类（合格供应商）：</strong>提供一般生产物资、常规服务或通用软件，具有一定可替代性的供应商。</li>
<li><strong>C类（临时供应商）：</strong>因一次性、低值、非核心需求临时合作的供应商。</li>
</ul>
<h3>2.2 准入条件</h3>
<p>所有供应商在首次合作前均须提供合法有效的营业执照、法定代表人身份证明或其授权委托书、银行账户信息，并签署《供应商廉洁承诺书》和保密协议。A类、B类供应商还须通过采购部组织的资质审核；A类供应商在首次下单前须完成一次现场审核，之后每两年至少复审一次，B类供应商每三年至少复审一次。C类供应商原则上不进行现场审核，但不得承接涉及L3、L4数据或核心生产系统的服务。</p>
<h3>2.3 现场审核与整改</h3>
<p>现场审核由采购部牵头，质量部、信息技术部或财务部按需参加。审核发现重大不符合项的，供应商须在收到审核报告后30个日历日内完成整改并提交证据；逾期未整改或整改仍不合格的，暂停其新增订单资格。审核人员不得接受供应商提供的旅游、礼金或其他不当利益。</p>

<h2>第三章 年度计划与采购申请</h2>
<h3>3.1 年度采购计划</h3>
<p>各部门应于每年11月30日前提交下一年度采购计划，采购部于12月10日前完成汇总和分类，预算委员会于12月20日前审议批准。未纳入年度计划且未取得预算调整批准的项目，原则上不得发起采购。</p>
<h3>3.2 申请与审批依据</h3>
<p>每项采购须在系统中提交采购申请，至少包含需求说明、预算科目、预算金额、推荐技术方案和预计交付时间。审批权限、采购方式、法务审查要求和最少供应商数量按本规范附件《年度费用标准与审批矩阵.xlsx》中的“采购审批矩阵”执行。采用单一来源采购的，仅限专利或专有技术、原设备唯一配套、紧急抢修等确有不可替代性的情形，并须由申请部门分管副总经理批准。</p>
<h3>3.3 利益冲突申报</h3>
<p>参与需求提出、评审、定标或验收的员工，如本人或近亲属在参与本项目的供应商中持有超过5%的权益、担任董事或高级管理人员，或存在其他可能影响公正履职的关系，应在知悉后3个工作日内向采购部和审计部书面申报并回避。</p>

<h2>第四章 采购方式、比价与合同管理</h2>
<h3>4.1 采购方式</h3>
<p>直接采购、询价采购、竞争性谈判、邀请招标和公开招标的适用金额区间、必需审批人及法务审查要求，以附件“采购审批矩阵”为准。采购方式确定后不得擅自变更；确需变更的，应说明理由并按原审批路径重新批准。</p>
<h3>4.2 比价与谈判</h3>
<p>采用询价采购的，应取得不少于3家合格供应商的有效报价；采用竞争性谈判的，应邀请不少于3家合格供应商参与谈判；采用邀请招标的，应邀请不少于5家合格投标人。报价或投标文件应载明价格、税率、交付期、质保期和付款条件。采购不得仅以最低报价作为唯一定标依据，应综合考虑质量、交付和技术响应。</p>
<h3>4.3 合同签署与法务审查</h3>
<p>达到书面合同要求的采购，应在履行前完成合同签署；标准合同由采购部起草，非标准合同或达到法务审查标准的合同须经法务部审查，法务部应在收到完整材料后5个工作日内反馈意见。合同应明确标的、价格、交付、验收、付款、违约责任、保密和知识产权归属。涉及供应商访问公司信息系统或处理公司数据的，必须约定数据安全、访问权限、安全事件通知和审计条款，并遵守《信息安全与数据分级规范》。</p>
<h3>4.4 验收与付款</h3>
<p>需求部门应在货物或服务交付后10个工作日内组织验收，验收人员不得少于两人，并形成书面验收记录。付款实行“采购订单、验收记录、合规发票”三单匹配；材料齐全且发票查验无误后30日内付款。验收不合格的，应要求供应商在合同约定期限内整改或退换，并暂缓付款。</p>

<h2>第五章 供应商绩效与退出</h2>
<h3>5.1 绩效评价周期与指标</h3>
<p>采购部会同质量部、使用部门和财务部按季度对A类、B类供应商进行绩效评价。季度综合评分满分100分，其中产品/服务质量40分、交付30分、成本15分、服务与合规15分。评价结果应在季度结束后15个工作日内通知供应商。</p>
<h3>5.2 绩效等级</h3>
<table>
<thead><tr><th>等级</th><th>季度综合得分</th><th>评价</th><th>管理动作</th></tr></thead>
<tbody>
<tr><td>A级</td><td>90分及以上</td><td>优秀</td><td>优先合作，可纳入长期合作协议候选</td></tr>
<tr><td>B级</td><td>80分（含）至89分</td><td>良好</td><td>保持正常合作</td></tr>
<tr><td>C级</td><td>60分（含）至79分</td><td>需改进</td><td>限期整改并加强交期与质量跟踪</td></tr>
<tr><td>D级</td><td>60分以下</td><td>不合格</td><td>暂停新增订单并启动淘汰评估</td></tr>
</tbody></table>
<h3>5.3 整改与退出机制</h3>
<p>首次评为C级的，采购部应在5个工作日内发出书面改进通知，供应商须在10个工作日内提交纠正措施计划；采购部在下一季度复评。连续两个季度评为C级，或单次评为D级的，暂停新增订单并列入淘汰名单；由采购部牵头在30个工作日内完成替代方案评估，涉及核心物资的应同步制定过渡库存计划。供应商存在商业贿赂、提供虚假材料或严重违约的，立即终止合作并依法追究责任。</p>

<h2>第六章 廉洁与监督</h2>
<p>采购人员及所有参与采购的员工须严格遵守廉洁从业规定，不得索取或收受供应商财物、回扣或其他不当利益。公司审计部负责采购专项审计，任何员工发现采购违规可向审计部举报。对打击报复举报人的行为，公司从严处理。</p>

<h2>第七章 附则</h2>
<p>本规范由采购部负责解释，自2026年3月1日起施行。附件《年度费用标准与审批矩阵.xlsx》是本规范不可分割的组成部分，与本规范具有同等效力；附件中的培训资助标准同时适用于人力资源部的人才培养项目。本文件所有内容均为课题测试编写的虚构数据。</p>

<div class="footnote">星桥智造科技有限公司（虚构）｜供应商准入与采购管理规范 PUR-2026-02 V3.1｜仅用于“企业级本地知识库搭建与集成”课题测试</div>
</body></html>
"""


def find_edge() -> Path:
    candidates = [
        EDGE,
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    ]
    for p in candidates:
        if p.exists():
            return p
    raise FileNotFoundError("Microsoft Edge was not found; cannot print semantic HTML to PDF")


def print_to_pdf(html_path: Path, pdf_path: Path, profile_name: str) -> None:
    TMP.mkdir(parents=True, exist_ok=True)
    profile = TMP / f"edge-profile-{profile_name}"
    edge = find_edge()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    args = [
        str(edge), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
        "--disable-extensions", "--disable-background-networking", f"--user-data-dir={profile}",
        "--no-pdf-header-footer", f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri(),
    ]
    proc = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
    if not pdf_path.exists() or pdf_path.stat().st_size < 5000:
        raise RuntimeError(f"PDF generation failed (exit={proc.returncode}): {proc.stderr.decode('utf-8', 'replace')[-800:]}")


def build_supplier_pdf() -> None:
    TMP.mkdir(parents=True, exist_ok=True)
    html_path = TMP / "supplier-spec.html"
    html_path.write_text(PDF_HTML.replace("__STYLE__", HTML_STYLE), encoding="utf-8")
    print_to_pdf(html_path, OUT / "04_供应商准入与采购管理规范.pdf", "corpus")


# ---------------------------------------------------------------------------
# 05 XLSX with merged, multi-level headers
# ---------------------------------------------------------------------------
FONT_CN = "Microsoft YaHei"
THIN = Side(style="thin", color="9FBAD0")
MEDIUM = Side(style="medium", color="17365D")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEADER_FILL = PatternFill("solid", fgColor="17365D")
SUBHEADER_FILL = PatternFill("solid", fgColor="245A81")
GROUP_FILL = PatternFill("solid", fgColor="D9EAF7")
ALT_FILL = PatternFill("solid", fgColor="F4F8FB")
NOTE_FILL = PatternFill("solid", fgColor="FFF8E7")


def style_header_cell(cell, fill=HEADER_FILL, color="FFFFFF", size=10):
    cell.font = Font(name=FONT_CN, bold=True, color=color, size=size)
    cell.fill = fill
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border = BORDER


def add_sheet_title(ws, last_col: str, title: str, note: str) -> None:
    ws.merge_cells(f"A1:{last_col}1")
    c = ws["A1"]
    c.value = title
    c.font = Font(name=FONT_CN, bold=True, color="FFFFFF", size=16)
    c.fill = HEADER_FILL
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 30
    ws.merge_cells(f"A2:{last_col}2")
    c = ws["A2"]
    c.value = note
    c.font = Font(name=FONT_CN, bold=True, color="9C0006", size=9)
    c.fill = PatternFill("solid", fgColor="FFF2CC")
    c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.row_dimensions[2].height = 23


def border_range(ws, cell_range: str) -> None:
    for row in ws[cell_range]:
        for c in row:
            c.border = BORDER


def add_notes(ws, start_row: int, last_col: str, notes: list[str]) -> None:
    ws.merge_cells(f"A{start_row}:{last_col}{start_row}")
    c = ws[f"A{start_row}"]
    c.value = "填表及口径说明"
    c.font = Font(name=FONT_CN, bold=True, color="17365D", size=10.5)
    c.fill = GROUP_FILL
    c.alignment = Alignment(horizontal="left", vertical="center")
    for i, n in enumerate(notes, 1):
        row = start_row + i
        ws.merge_cells(f"A{row}:{last_col}{row}")
        c = ws[f"A{row}"]
        c.value = f"{i}. {n}"
        c.font = Font(name=FONT_CN, color="344054", size=9)
        c.fill = NOTE_FILL
        c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        c.border = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
        ws.row_dimensions[row].height = 30 if len(n) > 55 else 22


def build_finance_xlsx() -> None:
    wb = Workbook()
    # ---------------- Sheet 1: Travel ----------------
    ws = wb.active
    ws.title = "差旅费用标准"
    add_sheet_title(ws, "G", "星桥智造科技有限公司｜2026年度差旅费用标准", "【虚构测试语料】单位：人民币元。仅用于企业知识库课题验收，不作为任何真实报销依据。")
    ws["A3"] = "职级代码"; ws["B3"] = "职级名称"
    ws.merge_cells("A3:A4"); ws.merge_cells("B3:B4")
    ws["C3"] = "住宿费上限（元/人/晚）"; ws.merge_cells("C3:D3")
    ws["C4"] = "一线城市"; ws["D4"] = "其他城市"
    ws["E3"] = "伙食补贴（元/人/天）"; ws.merge_cells("E3:E4")
    ws["F3"] = "市内交通补贴（元/人/天）"; ws.merge_cells("F3:F4")
    ws["G3"] = "长途交通标准（火车/飞机）"; ws.merge_cells("G3:G4")
    for row in ws["A3:G4"]:
        for c in row:
            style_header_cell(c)
    for rng in ["C3:D3", "C4:D4"]:
        for row in ws[rng]:
            for c in row:
                style_header_cell(c, fill=SUBHEADER_FILL)
    travel_rows = [
        ("P4", "初级工程师", 350, 300, 80, 40, "高铁二等座；飞机经济舱"),
        ("P5", "工程师", 500, 420, 100, 50, "高铁二等座；飞机经济舱"),
        ("P6", "高级工程师", 650, 550, 120, 60, "高铁二等座；飞机经济舱"),
        ("P7", "主任工程师", 800, 650, 150, 80, "高铁一等座；飞机经济舱"),
        ("M3", "部门经理", 900, 750, 160, 90, "高铁一等座；飞机经济舱"),
        ("M4", "总监", 1100, 900, 180, 100, "高铁一等座；飞机经济舱"),
    ]
    for i, rowdata in enumerate(travel_rows, 5):
        for j, val in enumerate(rowdata, 1):
            c = ws.cell(i, j, val)
            c.font = Font(name=FONT_CN, size=10)
            c.border = BORDER
            c.alignment = Alignment(horizontal="center" if j not in (2, 7) else "left", vertical="center", wrap_text=True)
            if j in (3, 4, 5, 6):
                c.number_format = '#,##0.00'
            if i % 2 == 0:
                c.fill = ALT_FILL
        ws.row_dimensions[i].height = 25
    add_notes(ws, 12, "G", [
        "一线城市仅指北京、上海、广州、深圳；其他城市（含新一线城市、省会城市及其他地区）均适用“其他城市”标准。",
        "住宿费在标准内凭合规增值税发票据实报销，超出上限部分由个人承担；伙食补贴和市内交通补贴按出差自然天数包干，出发日和返回日均计1天，无需提供发票。",
        "由会议、培训主办方统一安排住宿或餐食的，相应项目不再重复报销或补贴；未统一安排的按本表执行。",
        "飞机限经济舱；高铁/动车原则上二等座，主任工程师（P7）及以上职级可乘一等座。交通超标须事先取得分管副总经理书面批准。",
        "本表为虚构测试数据。"
    ])
    ws.column_dimensions["A"].width = 11
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 15
    ws.column_dimensions["E"].width = 20
    ws.column_dimensions["F"].width = 23
    ws.column_dimensions["G"].width = 31
    ws.freeze_panes = "A5"
    ws.auto_filter.ref = "A4:G10"

    # ---------------- Sheet 2: Procurement ----------------
    ws = wb.create_sheet("采购审批矩阵")
    add_sheet_title(ws, "F", "星桥智造科技有限公司｜采购审批矩阵", "【虚构测试语料】金额为含税采购总额（人民币元）。不得拆分采购需求以规避审批或采购方式。")
    ws["A4"] = "含税采购金额（人民币元）"; ws.merge_cells("A4:A5")
    ws["B4"] = "采购方式"; ws.merge_cells("B4:B5")
    ws["C4"] = "必需审批人（依次完成）"; ws.merge_cells("C4:C5")
    ws["D4"] = "合同、法务与询价要求"; ws.merge_cells("D4:F4")
    ws["D5"] = "是否签订书面合同"; ws["E5"] = "是否需法务审查"; ws["F5"] = "有效报价/参与供应商最低数量"
    for row in ws["A4:F5"]:
        for c in row:
            style_header_cell(c)
    for c in ws["D4:F4"][0]:
        style_header_cell(c, fill=SUBHEADER_FILL)
    proc_rows = [
        ("小于 5,000", "直接采购", "申请部门负责人", "否", "否", "1家有效报价"),
        ("5,000（含）至 50,000（不含）", "询价采购", "申请部门负责人 → 采购负责人", "是（可使用标准采购订单）", "否", "不少于3家有效报价"),
        ("50,000（含）至 300,000（不含）", "竞争性谈判", "申请部门负责人 → 采购负责人 → 财务负责人", "是", "是", "不少于3家参与谈判的合格供应商"),
        ("300,000（含）至 1,000,000（不含）", "邀请招标", "申请部门负责人 → 采购负责人 → 财务负责人 → 分管副总经理", "是", "是", "不少于5家合格投标人"),
        ("1,000,000（含）及以上", "公开招标", "申请部门负责人 → 采购负责人 → 财务负责人 → 总经理办公会", "是", "是", "发布公开招标公告并按规定进行资格审查"),
    ]
    for i, rowdata in enumerate(proc_rows, 6):
        for j, val in enumerate(rowdata, 1):
            c = ws.cell(i, j, val)
            c.font = Font(name=FONT_CN, size=9.5)
            c.border = BORDER
            c.alignment = Alignment(horizontal="center" if j in (1,2,4,5) else "left", vertical="center", wrap_text=True)
            if i % 2 == 0:
                c.fill = ALT_FILL
        ws.row_dimensions[i].height = 39
    add_notes(ws, 12, "F", [
        "采购金额按含税总额确定；同一需求拆分为多个订单的，按同一供应商、同一预算项目12个月内的累计含税金额适用采购方式。",
        "表中审批人为必需角色，应按箭头顺序完成；未列明的其他控制要求按《供应商准入与采购管理规范》执行。",
        "“书面合同”列中的“是”表示须在履行前签署合同；达到法务审查标准的须在签署前经法务部审查。",
        "本表为虚构测试数据。"
    ])
    for col, width in {"A":28, "B":16, "C":34, "D":25, "E":16, "F":31}.items():
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A6"
    ws.auto_filter.ref = "A5:F10"

    # ---------------- Sheet 3: Talent ----------------
    ws = wb.create_sheet("人才培养资助")
    add_sheet_title(ws, "G", "星桥智造科技有限公司｜人才培养资助标准", "【虚构测试语料】金额单位：人民币元。本表仅用于企业知识库课题验收，不代表任何真实机构政策。")
    ws["A4"] = "资助类别"; ws.merge_cells("A4:A5")
    ws["B4"] = "适用对象"; ws.merge_cells("B4:B5")
    ws["C4"] = "公司承担比例"; ws.merge_cells("C4:C5")
    ws["D4"] = "每人每年度上限（元）"; ws.merge_cells("D4:D5")
    ws["E4"] = "服务期承诺"; ws.merge_cells("E4:E5")
    ws["F4"] = "其他要求"; ws.merge_cells("F4:G4")
    ws["F5"] = "学习形式"; ws["G5"] = "前置审批与报销条件"
    for row in ws["A4:G5"]:
        for c in row:
            style_header_cell(c)
    for c in ws["F4:G4"][0]:
        style_header_cell(c, fill=SUBHEADER_FILL)
    train_rows = [
        ("岗位必需认证", "已转正的正式员工，且证书属于所在岗位强制要求", "100%", 6000, "无额外服务期", "在岗学习", "凭合规发票及合格证书报销"),
        ("战略技术认证", "研发中心、工艺部正式员工，且认证列入年度战略技术认证目录", "80%", 12000, "12个月", "在岗学习（非脱产）", "须事先经部门负责人和技术委员会批准"),
        ("学历提升", "司龄满2年的正式员工，且所学专业与现任岗位直接相关", "50%", 8000, "24个月", "非脱产学习", "每学期成绩合格方可继续资助"),
        ("通用技能培训", "全体正式员工", "50%", 2000, "无额外服务期", "在岗学习", "须事先经直属主管批准"),
    ]
    for i, rowdata in enumerate(train_rows, 6):
        for j, val in enumerate(rowdata, 1):
            c = ws.cell(i, j, val)
            c.font = Font(name=FONT_CN, size=9.5)
            c.border = BORDER
            c.alignment = Alignment(horizontal="center" if j in (1,3,4,5,6) else "left", vertical="center", wrap_text=True)
            if j == 4:
                c.number_format = '#,##0.00'
            if i % 2 == 0:
                c.fill = ALT_FILL
        ws.row_dimensions[i].height = 42
    add_notes(ws, 11, "G", [
        "公司承担比例按实际发生且合规的培训费、考试费计算；超过年度上限部分由个人承担，年度上限不结转至下一年度。",
        "服务期自取得证书、结业或毕业之日起计算。服务期内因个人原因主动离职的，应按未履行服务期比例向公司退还已承担费用。",
        "“战略技术认证”目录由技术委员会每年1月更新；未列入目录的认证不得按该类别报销。",
        "本表为虚构测试数据。"
    ])
    for col, width in {"A":18, "B":37, "C":14, "D":19, "E":17, "F":18, "G":34}.items():
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A6"
    ws.auto_filter.ref = "A5:G9"

    for sh in wb.worksheets:
        sh.sheet_view.showGridLines = False
        sh.page_setup.orientation = "landscape"
        sh.page_setup.fitToWidth = 1
        sh.sheet_properties.pageSetUpPr.fitToPage = True
        sh.print_title_rows = "1:5"

    wb.properties.title = "星桥智造2026年度费用标准与审批矩阵（虚构测试语料）"
    wb.properties.creator = "星桥智造（虚构）"
    wb.properties.subject = "企业知识库课题测试语料"
    wb.save(OUT / "05_年度费用标准与审批矩阵.xlsx")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-temp", action="store_true")
    parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    write_text("01_员工入职与考勤管理办法.txt", TXT_CONTENT)
    write_text("02_信息安全与数据分级规范.md", MD_CONTENT)
    build_ops_docx()
    build_supplier_pdf()
    build_finance_xlsx()
    for p in sorted(OUT.iterdir()):
        if p.is_file():
            print(f"{p.name}\t{p.stat().st_size} bytes")


if __name__ == "__main__":
    main()
