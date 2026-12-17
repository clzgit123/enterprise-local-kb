# 星桥智造 · 企业级本地知识库

一个完全在本机运行的、可核对原文出处的企业制度问答原型。课题要求的多格式语料、十题测试集、原生基线、优化前后对照、自研极简 Web 和验收报告均已保存在本仓库。答案里的 `[n]` 和参考来源会直接打开原始文档，把高亮精确到该句话实际用到的原文词句、PDF 条款或表格单元格，而不是整行或整段检索分块。

> **重要：** `corpus/` 中的星桥智造科技有限公司、员工、制度、金额与规则全部是为课题验收虚构的测试数据，不对应真实企业。本仓库不包含管理员密码、JWT、API Key 或真实业务资料。

![真实浏览器中的答案与可点击引用](docs/screenshots/phase3-precise-answer.webp)

## 当前成果

| 项目 | 状态 |
| --- | --- |
| WeKnora v0.9.1、WSL2、Docker Desktop、Ollama 本机部署 | 已完成，容器与模型均在运行 |
| 中文向量模型 `bge-m3`、本地对话 `qwen3:4b` / `qwen2.5:3b` | 已安装、导入并验证 |
| 五份虚构制度语料 | TXT、Markdown、带多级标题的 DOCX、PDF、含合并表头的 XLSX |
| 十题带参考答案的测试集 | JSON、Markdown、DOCX、PDF 四种形态 |
| 原生基线与最终优化结果 | 原始响应、人工复核、CSV、汇总指标均已保留 |
| 脱开默认 UI 的极简 Web | 已用真实浏览器验证答案、可点击引用，以及 TXT / Markdown / DOCX / PDF / XLSX 的证据句、短语或单元格级定位高亮 |
| 验收报告 | [Markdown](docs/第二阶段验收报告.md) / [Word](docs/第二阶段验收报告.docx) / [PDF](docs/第二阶段验收报告.pdf) |

### 核心结果

| 指标 | 原生基线 | 最终版本 |
| --- | ---: | ---: |
| 可回答题答案准确率 | 0/8 = 0% | 8/8 = 100% |
| 未提及题拒答准确率 | 2/2 = 100% | 2/2 = 100% |
| 可回答题引用准确率 | 0/8 = 0% | 8/8 = 100% |
| 无依据陈述率 | 8/10 = 80% | 0/10 = 0% |
| 任务成功率 | 2/10 = 20% | 10/10 = 100% |
| 平均耗时 | 7.15 秒 | 37.652 秒 |

这些数字来自**同一套 10 道虚构题、单机、单轮、人工逐题语义复核**。自动筛选仅帮助定位，不替代人工结论；小样本结果不代表生产质量。

## 马上使用

当前机器已启动服务，打开浏览器访问：

- **自研极简问答页：** <http://127.0.0.1:8090>
- WeKnora 管理页：<http://127.0.0.1:8080>
- WeKnora 健康检查：<http://127.0.0.1:8081/health>
- Ollama 本机 API：<http://127.0.0.1:11434>

示例问题：

> 高级工程师（P6）到上海出差 4 天 3 晚，只按《年度费用标准与审批矩阵》的住宿费上限、伙食补贴和市内交通补贴计算，最高可报销多少元？

页面返回 2670 元，列出 `650×3=1950`、`120×4=480`、`60×4=240` 的算式，并用 `[1]` 标出答案依据。点击答案中的 `[1]`，会在新标签页打开真实的 `05_年度费用标准与审批矩阵.xlsx`，自动定位到该句话所引用的证据：住宿费一句只高亮工作表「差旅费用标准」的 `C7` 单元格 `650`，伙食补贴和市内交通补贴分别定位 `E7` 的 `120` 与 `F7` 的 `60`。总计 2670 元是模型依据原文做的加法，原文没有写着 2670 的单元格，因此总计引用只打开完整原文、不会硬标一个并不存在的“证据”；下方来源卡片会定位该来源首个引用句的同一精确证据，右侧“摘录”按钮仍可展开检索分块。

> 本地模型较慢：最终十题单题耗时约 22～63 秒，平均 37.652 秒；真实 UI 中同一道稍改写的问题先后用了 103.3、103.8、96.9 秒。请等待加载完成，不要连续重复发送。

## 引用怎么精确定位到原文

旧版只在来源卡片里展开检索分块。第一次增量改为打开原始文档，但高亮范围仍可能覆盖整行或整段，用户指出这还不够精确。现在的阅读页保留“摘录”，并把引用落到证据级：

1. 在答案中点击 `[n]`。前端从该 `[n]` 所在的句子提取“引用主张”，并把少量相邻答案文字作为消歧上下文；点击来源卡片时使用该来源首个被引用句。只读链接形如 `/document?knowledge_id=…&chunk_id=…&claim=…&context=…`，不含任何 API Key。
2. 阅读页从本机自研服务请求结构化原文预览。服务端只使用受限 WeKnora 凭据读取**原始文件的字节**、该分块的文本与 `source_locators`；不把 Markdown 检索分块当作原文档。
3. `app/evidence_match.py` 在原文候选句、短语或单元格中，用字词覆盖、数字/量词匹配和局部上下文消歧选出证据；它不调用大模型，也不把答案里的计算值当成原文。`claim` 决定优先匹配什么，`context` 只在多个相似行/条之间帮助取舍，不会盖过主张本身。
4. 阅读页自动滚动到命中的原文位置，并只给证据词句加金色底纹、金色文字或单元格边框。

- **TXT / Markdown：** 保留真实行号、段落和 Markdown 结构，高亮精确到行内的词句。例如“试用期一般为三个月”只标这九个字及句号，不标整条合同条款；Markdown 的 L4 定义则精确覆盖该定义整行。
- **DOCX：** 按原始正文顺序重建多级标题、段落和真实表格，高亮段落内的具体词句，或命中单元格里的具体内容，而不是整个段落或表格行。
- **PDF：** 在原始页的文本抽取块内匹配词句和条款，支持同一证据跨多个抽取行显示；例如供应商 Q08 只标“连续两个季度评为C级”及对应的“30个工作日过渡库存计划”，不标前一档的“30个日历日”。这是可检索文本预览，不是扫描件 OCR 或页面截图。
- **XLSX：** 保留真实工作表、列位置、合并单元格（`rowspan` / `colspan`）和数值，只高亮命中证据的单元格。例如 P6 的住宿标准只标 `差旅费用标准!C7=650`；18 万元采购的审批链只标 `采购审批矩阵!C8`。支持多工作表命中，当前最多展示 1000 行 × 80 列并提示截断。
- **找不到可靠证据时不猜：** 页面展示完整原文并明确提示“未能精确定位”，不把整行、整页或无关内容冒充出处。对最终十题答案中的 37 条行内引用逐条实测，34 条得到句、词或单元格级高亮；其余 3 条是总起句、模型计算的合计（2670）和转述句，阅读页不作虚假高亮。

![点击答案中的住宿费引用后，原 Excel 只高亮 P6 一线城市住宿上限 C7 单元格 650](docs/screenshots/phase3-precise-xlsx.webp)

同一份审批矩阵中，18 万元研发软件采购的“申请部门负责人 → 采购负责人 → 财务负责人”只高亮 `采购审批矩阵!C8`，与相邻的 5 万元档、30 万元档清楚区分：

![上下文消歧后的采购审批矩阵只高亮对应的 C8 单元格](docs/screenshots/phase3-precise-context-xlsx.webp)

本次已用真实 Edge 重新提问验证：同一报销题返回 2670 元、耗时 96.9 秒；点击 `[1]` 和点击参考来源卡片都只定位并高亮 `C7=650`，来源摘录仍能展开。还用真实答案中的引用主张分别打开 TXT（只亮“试用期一般为三个月。”）、Markdown（只亮 L4 定义行）、DOCX（只在原段中亮“事件恢复后5个工作日内提交最终复盘报告……”）、PDF（只在第 3 页亮连续两次 C 级的触发和处理两段）以及上下文敏感的采购矩阵。离线回归测试 21 项通过；`scripts/audit_citation_precision.py` 对 37 条引用逐条核对命中文本，结果保存于 [`evaluation/evidence-precision/live-verification.json`](evaluation/evidence-precision/live-verification.json)。相关截图见 [`docs/screenshots/`](docs/screenshots/)。

## 系统怎么工作

```text
浏览器 127.0.0.1:8090
   │ POST /api/ask
   ▼
app/server.py + app/rag.py
   ├─ 调用 WeKnora POST /api/v1/knowledge-search（受限 API Key）
   │    └─ 混合检索：向量 bge-m3 + 关键词，返回带文件名/分块/分数的片段
   ├─ 丢弃 # Summary 自动摘要、过滤低分命中、限制证据条数与上下文长度
   ├─ 证据不足 → 固定拒答，不调用模型
   └─ 足够 → 本地 Ollama /api/chat
        ├─ 首选 qwen3:4b（最多 2400 tokens）
        └─ 仅空答或失败时回退 qwen2.5:3b（1200 tokens）
   ▼
带 [n] 的中文答案及 knowledge_id / chunk_id（非密钥）
   ├─ 问答页：渲染可点击[n]、来源标题；仍可展开当前分块“摘录”
   ├─ 前端从引用所在句提取 claim + 局部 context（原文卡片取该来源首个引用）
   └─ 点击 → GET /document?claim=…&context=… → GET /api/document
                → 只读读取原始文件、分块与 source_locators
                → evidence_match 选证据词句/单元格 → 自动滚动并精确定位高亮
```

我们只使用 WeKnora 的**开放检索 API**，自研应用负责证据筛选、严格提示词和引用编号，再直接调用本地 Ollama，所以没有使用 WeKnora 默认问答 UI 来充当课题成果。WeKnora 仍提供后台知识库管理与解析能力。

## 常用操作（Windows PowerShell）

以下示例在项目根目录执行；`python` 指可用的 Python 3 解释器，本机验证使用 DSH 随附运行时，`node` 指可选的 Node.js。自研问答、检索、证据匹配与评测脚本主要使用 Python 标准库；PDF 阅读页用 `pypdf`，重建 DOCX/PDF 题本与报告还需 `python-docx`、`openpyxl`、`Pillow`，这些库已在本机运行时中。缺少解析库时阅读页会显示明确错误，不会返回伪造预览。

```powershell
cd E:\aizsk\enterprise-local-kb

# 查看模型；如 Docker Desktop 已启动，可查看本机相关容器
ollama list
docker ps

# 若自研页没有运行，则启动（监听 127.0.0.1:8090）
python -X utf8 app\server.py

# 原文定位与五格式解析的离线回归测试
python -X utf8 -m unittest discover -s tests -p "test_document_preview.py" -v

# 可选：从最终十题答案重建引用主张，核对精确证据命中（只读、不调用 LLM）
node scripts\build_citation_contexts.js
python -X utf8 scripts\audit_citation_precision.py
```

服务启动顺序建议：Docker Desktop/WSL2 → Ollama → WeKnora app/数据库（Compose）→ 自研 Web。当前机器已部署并运行，不需要重复安装或初始化。

## 目录说明

| 路径 | 内容 |
| --- | --- |
| `app/` | 极简自研应用：`rag.py` 证据/提示词/模型编排，`evidence_match.py` 引用主张到原文证据的确定性匹配，`document_preview.py` 五格式原文预览与精确定位，`server.py` 仅本机 HTTP 服务，`static/` 问答页与原文阅读页（含引用提取 `citations.js`，无需构建的 HTML/CSS/JS） |
| `tests/test_document_preview.py` | 原文定位纯函数、格式解析/降级、输入校验、引用字段与证据级匹配的 21 项离线测试 |
| `corpus/` | 五份虚构制度：TXT、MD、DOCX、PDF、XLSX |
| `tests/phase2/questions.json` | 十题的题目、类型、期望要点组、必需来源文档、参考答案 |
| `tests/phase2/` 其余文件 | 人工阅读版题本 DOCX/PDF/MD |
| `evaluation/` | 基线、早期迭代、加固前结果、最终结果、人工复核、指标汇总；先看 [`evaluation/README.md`](evaluation/README.md) |
| `scripts/` | 语料/题本生成、阶段二入库与 API 验评、人工复核、PDF/Word 报告渲染；另有第一阶段安装运维脚本 |
| `docs/第二阶段验收报告.md` / `.docx` / `.pdf` | 完整选型、语料、基线诊断、优化记录、最终结果、演示、风险与复现（Markdown 为源，Word 可编辑，PDF 便于阅读归档） |
| `docs/screenshots/` | 真实 Edge 中首页、加载态、成功答案、展开摘录，以及五格式证据级定位截图（`phase3-precise-*.webp`）；`phase3-*-citation.webp` 等保留为旧版行级高亮问题证据，不代表当前行为 |
| `docs/第一阶段部署验收与新手说明.md` 等 | 第一阶段的 WeKnora 安装、管理员与部署经验；旧说明中的默认模型等细节以本 README 和报告为准 |
| `deploy/weknora/docker-compose.override.yml` | 仅回环发布端口的本机安全配置参考 |
| `acceptance/` | 第一阶段部署与检索验收证据 |
| `runtime/`、`secrets/`、`.env` | 本机运行时、模型、日志与真实凭据；被忽略，**不会也不能从 Git 克隆得到** |

## 验收与复现

### 先读证据

- [`evaluation/manual-review-baseline.json`](evaluation/manual-review-baseline.json)：原生基线逐题失败原因。
- [`evaluation/manual-review-final.json`](evaluation/manual-review-final.json)：最终十题人工结论和指标，是最终成绩依据。
- [`evaluation/retest/results.json`](evaluation/retest/results.json)：最终十题原始答案、完整来源、耗时、模型及回退标志。
- [`evaluation/retest/answers-review.csv`](evaluation/retest/answers-review.csv)：便于在表格软件逐题阅读的答案清单。
- [`evaluation/metrics.json`](evaluation/metrics.json)：基线与最终统计、公式、差值和逐题耗时。
- [`evaluation/evidence-precision/live-verification.json`](evaluation/evidence-precision/live-verification.json)：最终答案 37 条行内引用的精确证据命中审计（34 条有精确高亮，3 条诚实留空及原因）。
- [`evaluation/pre-ui-hardening/`](evaluation/pre-ui-hardening/)：保留加固前结果及第一次真实 UI 空答截图，是问题发现与修复的证据。

### 重跑工具

```powershell
# 可选：确定性重建虚构语料与题本（会覆盖同名生成文件）
python -X utf8 scripts\generate_corpus.py
python -X utf8 scripts\build_test_paper.py

# 对当前已入库知识库重跑加固后的十题 API 验收
python -X utf8 scripts\phase2_app_evaluate.py --label final-retest-hardened --output evaluation\retest\results.json

# 人工逐题复核 manual-review-final.json 后更新统计
python -X utf8 scripts\phase2_manual_review.py --manual evaluation\manual-review-final.json --results evaluation\retest\results.json --csv evaluation\retest\manual-review.csv

# 重建报告 PDF（使用真实 Edge 无头打印）
python -X utf8 scripts\render_report_pdf.py docs\第二阶段验收报告.md docs\第二阶段验收报告.pdf

# 重建报告 Word（可编辑版；自动把 WebP 截图转为 DOCX 可嵌入的 PNG）
python -X utf8 scripts\render_report_docx.py docs\第二阶段验收报告.md docs\第二阶段验收报告.docx
```

`phase2_app_evaluate.py` 只做自动筛查并输出原始证据，**不会把筛查通过写成最终人工成绩**。`phase2_manual_review.py` 才根据人工判定更新指标。重跑会覆盖 `evaluation/retest/`，请先保存自己的结果。

本仓库是“本机已部署工程”的完整源码与证据，不是克隆后一键安装包：由于密钥、模型、镜像和本机目录被有意排除，新机器需先按第一阶段说明部署 WeKnora/Ollama，再在本机初始化管理员、API Key 与阶段二知识库，之后才能运行自研 Web 与评测。

## 安全、隐私与已知边界

- 所有服务只监听回环地址；浏览器到自研应用、自研应用到 WeKnora/Ollama 都在本机。没有把虚构制度、真实凭据或提示词发往云端模型。
- 密码、JWT、刷新令牌和 API Key 只在 `secrets/` 本地受限文件中；`.env` 也在被忽略的 WeKnora 运行目录里。提交前做秘密扫描，不要把 `secrets/`、`.env`、日志或模型目录加入 Git。
- 自研页不做用户登录、会话持久化、历史记录、权限管理、上传或管理功能；管理使用 WeKnora 本体。它是课题演示小工具，不是生产门户。
- 原文预览是**只读**接口：只接受当前验收知识库里的既有文档与片段 ID，不接收客户端文件路径；下载上限 30 MB，上游错误与异常已转为不泄密的错误消息；浏览器只得到文档/片段不透明 ID 和渲染数据，不得到 WeKnora API Key。PDF/DOCX/XLSX 的显示是解析后的文本/结构视图，不等同于原排版的高保真渲染或 OCR。
- 平均耗时 37.652 秒，不适合实时交互；本次未做并发、HTTPS、SSO、备份恢复、双机高可用、故障注入或真实敏感资料测试。
- `qwen3` 曾出现空答、引文格式与角色限定不清等问题，均已记录并修复；最终十题全部由 `qwen3:4b` 成功完成，`qwen2.5:3b` 回退分支未在真实失败中触发验证。
- 没有录制 2～4 分钟视频；以可现场演示的 Web、真实截图和报告交付。没有安装 DSH 插件，也没有导入任何真实企业材料。

## 后续如需进入真实试用

请先提供经批准入本地知识库的少量脱敏制度材料，并由业务负责人共同扩充 30～50 道有明确出处的题；再按真实并发与响应要求评估模型、重排、分块、访问控制和备份。任何真实数据导入、云端模型、插件安装或生产部署都应另行确认。
