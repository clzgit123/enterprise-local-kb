# 企业级本地知识库 · 第一阶段部署工程

本目录保存本机部署所需的脚本、验收样例和验收证据。**真实密码、JWT、API Key 只在被 `.gitignore` 排除的 `secrets\` 目录中，绝不写入本文档或提交到 Git。**

## 当前可用入口

- 新手请先读：[第一阶段部署验收与新手说明](docs/第一阶段部署验收与新手说明.md)
- Web 界面：<http://127.0.0.1:8080>（仅本机可访问）
- 健康检查：<http://127.0.0.1:8081/health>
- 本机模型：Ollama `127.0.0.1:11434`，`bge-m3`、`qwen2.5:3b`、`qwen3:4b`
- 当前 QA 默认：`qwen2.5:3b`；向量模型：`bge-m3`

## 目录

| 路径 | 用途 |
| --- | --- |
| `docs\` | 新手说明、现状与后续步骤 |
| `runtime\scripts\` | 分阶段安装、初始化与验收脚本 |
| `deploy\weknora\` | 需要覆盖到 WeKnora 源码目录的本机安全配置模板 |
| `runtime\test-data\` | 两份**纯虚构**验收文档及验收计划 |
| `acceptance\` | 本次自验结果与修复前后证据；不含凭据 |
| `secrets\` | 管理凭据、令牌与状态；仅本机、ACL 受限、**不提交** |
| `runtime\src\WeKnora-0.9.1\` | 上游源码与本地 `.env`、运行配置；被忽略 |
| `runtime\logs\`、`runtime\downloads\`、`runtime\models\` | 日志、安装包与模型元数据；被忽略 |

## 复验

在 PowerShell 5.1 中，脚本需要 UTF-8 BOM；`phase1-bootstrap.ps1` 与 `phase1-verify.ps1` 已处理。只读取结果时不需要运行脚本。

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& 'E:\aizsk\enterprise-local-kb\runtime\scripts\phase1-verify.ps1'
```

脚本会重新做关键词、向量、混合检索，并新建一个会话做中文问答。若只更新证据而不想重建会话，可先另存 `acceptance\chat-result.json` 再运行。敏感的原始配置只从 `secrets\phase1-secrets.json` 读取，请勿打印整个文件。

## 边界

这是单机第一阶段验收环境，不是已经过生产压测或等保认证的系统。尚未导入真实资料，未配置 HTTPS/域名/企业 SSO，未验证备份恢复和双机高可用，也未安装 DSH 集成插件。进入下一阶段前请先提出并提供材料/决策。

