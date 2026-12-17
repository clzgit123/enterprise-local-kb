#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Retrieval-grounded QA built on WeKnora's open retrieval API and local Ollama.

The application deliberately owns only the answer-orchestration layer:

1. WeKnora performs hybrid retrieval and returns traceable document chunks.
2. Weak/noisy hits are filtered and numbered as evidence.
3. The local model must answer from that evidence, cite its sources and refuse
   when the evidence is insufficient.

No third-party Python dependencies are required.
"""
from __future__ import annotations

import json
import math
import os
import re
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
SECRETS_STATE = ROOT / "secrets" / "phase2-state.json"
LOCAL_CONFIG = ROOT / "app" / "config.local.json"
NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

SYSTEM_PROMPT = """你是星桥智造科技有限公司的本地知识库问答助手。你的唯一依据是本次消息中编号为[1]...[n]的“参考资料”；不得使用资料之外的知识，也不得猜测。

必须遵守：
1. 先判断资料是否足以回答所问的具体对象和内容。如果资料没有提到所问的对象、时间、数字、机构或条件，只回答“现有资料未提及该信息，无法确定。”可简短说明缺少哪方面依据；不要给出“通常做法”“估算值”“建议标准”等未出现在资料中的具体内容。
2. 如果资料足够，给出直接、完整、有条理的中文答案。逐项覆盖资料与问题相关的全部要点，包括主体、期限、比例、金额、条件、审批角色和禁止事项，不得偷换成近似的说法。严格保持资料中的角色与动作关系：提出、通知、审核、批准、决定不可互换，不得把“由甲提出、乙批准”写成“甲和乙共同批准”。问项全部答完后立即停止，不再追加重复总结或换词概括。
3. 每个事实主张末尾必须标注它实际依据的编号，如[1]或[2]。编号必须来自所给资料；不得引用未用到的编号。综合多份资料时，各要点分别标注。
4. 表格和计算题：准确读取对应行列、单位和口径。如问题要求计算，写出取数、算式与结果。注意“按晚”“按天”“工作日”“自然日”等计费/期限单位差异。仅可做由给定数据直接推出的算术，不得补造缺失的分类或数值。
5. 不输出思考过程、提纲或与答案无关的客套话。引用编号写在对应句子末尾。不得自行添加资料没有的例子、类别或解释。
6. 作答前逐项核对问题中的对象与前提条件，开头先用一句话写明题干对象与限定词（如“研发中心已转正员工”“首次”“连续两次”），不得省略或扩大适用范围。不得猜测题目没有给出的季度、日期或编号。问“如何管理/如何处理/有哪些要求”时，先扫描资料中所有相关条款，把首次处理、后续复评、升级或从重处理分别列全，不能只写最重后果或其中一步。例如等级管理题，要分别说明首次触发时的通知与整改、主管/供应商各自期限、何时复评，以及达到更重条件后的升级措施、替代评估时限和配套安排。
7. 本次可引用的编号范围由用户消息中的【编号提示】给出。只能标注该范围内的编号；只有[1]时，所有引用都必须是[1]而不得写[2]或其他编号。"""

REFUSAL_TEXT = "现有资料未提及该信息，无法确定。"
REFUSAL_RE = re.compile(
    r"(现有资料未提及|资料未提及|资料中没有|资料中未找到|资料未包含|无法确定|无法回答|没有相关(?:信息|依据|规定)|未找到.{0,12}(?:依据|信息|记录))"
)
SUMMARY_RE = re.compile(r"^\s*#{1,3}\s*(?:Table\s+)?Summary\b", re.I)
THINK_RE = re.compile(r"</?think>|思考过程[:：]?\s*$", re.I)
CITATION_RE = re.compile(r"\[(\d{1,2})\]")
HEADING_RE = re.compile(r"^(?:#{1,6}\s+|第[一二三四五六七八九十百]+章(?:\s|$))")
TABLE_RULE_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")


class RagError(RuntimeError):
    """A user-presentable application error (never includes secrets)."""


@dataclass(frozen=True)
class Settings:
    weknora_url: str
    weknora_api_key: str
    kb_id: str
    ollama_url: str
    chat_model: str
    top_k: int = 8
    min_score: float = 0.93
    max_evidence: int = 5
    max_context_chars: int = 7500
    num_ctx: int = 8192
    num_predict: int = 2400
    fallback_model: str = "qwen2.5:3b"
    fallback_num_predict: int = 1200


def _load_config() -> dict[str, Any]:
    cfg: dict[str, Any] = {}
    if LOCAL_CONFIG.exists():
        try:
            cfg.update(json.loads(LOCAL_CONFIG.read_text(encoding="utf-8-sig")))
        except (OSError, json.JSONDecodeError) as exc:
            raise RagError("本地配置文件无法读取，请检查 app/config.local.json") from exc

    # Convenient loopback deployment: fall back to the local, git-ignored state
    # files. A portable deployment can set environment variables instead.
    state_path = SECRETS_STATE
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8-sig"))
            cfg.setdefault("weknora_api_key", state.get("ApiKey", ""))
            cfg.setdefault("kb_id", state.get("KbId", ""))
            cfg.setdefault("kb_name", "星桥智造企业制度知识库（正式验收）")
        except (OSError, json.JSONDecodeError):
            pass

    env_map = {
        "WEKNORA_BASE_URL": "weknora_base_url",
        "WEKNORA_API_KEY": "weknora_api_key",
        "WEKNORA_KB_ID": "kb_id",
        "OLLAMA_BASE_URL": "ollama_base_url",
        "OLLAMA_CHAT_MODEL": "chat_model",
    }
    for env_name, key in env_map.items():
        if os.environ.get(env_name):
            cfg[key] = os.environ[env_name]

    return cfg


def get_settings() -> Settings:
    cfg = _load_config()
    missing = [
        key
        for key in ("weknora_api_key", "kb_id")
        if not str(cfg.get(key, "")).strip()
    ]
    if missing:
        raise RagError(
            "缺少运行配置 WEKNORA_API_KEY / WEKNORA_KB_ID；请参考 README 配置环境变量。"
        )
    try:
        return Settings(
            weknora_url=str(cfg.get("weknora_base_url") or "http://127.0.0.1:8081").rstrip("/"),
            weknora_api_key=str(cfg["weknora_api_key"]),
            kb_id=str(cfg["kb_id"]),
            ollama_url=str(cfg.get("ollama_base_url") or "http://127.0.0.1:11434").rstrip("/"),
            chat_model=str(cfg.get("chat_model") or "qwen3:4b"),
            top_k=int(cfg.get("top_k") or os.environ.get("RAG_TOP_K") or 8),
            min_score=float(cfg.get("min_score") or os.environ.get("RAG_MIN_SCORE") or 0.93),
            max_evidence=int(cfg.get("max_evidence") or os.environ.get("RAG_MAX_EVIDENCE") or 5),
            max_context_chars=int(os.environ.get("RAG_MAX_CONTEXT_CHARS") or 7500),
            num_ctx=int(os.environ.get("OLLAMA_NUM_CTX") or 8192),
            # Qwen3 is a reasoning model: its internal deliberation and the final
            # answer share this budget. 1200 was enough for most questions but a
            # slightly reworded acceptance question exhausted it before any final
            # content. Keep headroom for both phases.
            num_predict=int(os.environ.get("OLLAMA_NUM_PREDICT") or 2400),
            fallback_model=str(cfg.get("fallback_chat_model") or os.environ.get("OLLAMA_FALLBACK_CHAT_MODEL") or "qwen2.5:3b"),
            fallback_num_predict=int(os.environ.get("OLLAMA_FALLBACK_NUM_PREDICT") or 1200),
        )
    except (TypeError, ValueError) as exc:
        raise RagError("运行配置格式不正确，请检查环境变量。") from exc


def _request(
    opener: urllib.request.OpenerDirector,
    method: str,
    url: str,
    *,
    payload: Any = None,
    headers: dict[str, str] | None = None,
    timeout: float = 180,
) -> Any:
    data = None
    req_headers = {"Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req_headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with opener.open(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.HTTPError as exc:
        # Do not echo upstream error bodies into the browser: they may contain
        # request details. Keep only a bounded, sanitized diagnostic.
        raise RagError(f"上游服务返回 HTTP {exc.code}，本次未完成，请稍后重试。") from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError):
        raise RagError("上游本地服务暂时不可用或响应超时，请确认 WeKnora 与 Ollama 已启动。") from None
    except json.JSONDecodeError:
        raise RagError("上游服务返回了无法解析的响应。") from None


def retrieve(question: str, settings: Settings | None = None) -> list[dict[str, Any]]:
    settings = settings or get_settings()
    if settings.weknora_url.endswith("/api/v1"):
        endpoint = settings.weknora_url + "/knowledge-search"
    else:
        endpoint = settings.weknora_url + "/api/v1/knowledge-search"
    body = {
        "query": question,
        "knowledge_base_ids": [settings.kb_id],
        "match_count": settings.top_k,
        "rerank": {"enabled": False},
    }
    result = _request(
        NO_PROXY_OPENER,
        "POST",
        endpoint,
        payload=body,
        headers={"X-API-Key": settings.weknora_api_key},
        timeout=120,
    )
    if not isinstance(result, dict) or not result.get("success"):
        raise RagError("知识库检索未成功，请稍后重试。")
    hits = []
    for raw in result.get("data") or []:
        if not isinstance(raw, dict):
            continue
        content = str(raw.get("content") or "").strip()
        if not content or SUMMARY_RE.match(content):
            # Auto-generated summaries are not primary evidence and were noisy
            # in the baseline; retain only real document chunks.
            continue
        try:
            score = float(raw.get("score") or 0.0)
        except (TypeError, ValueError):
            score = 0.0
        if score < settings.min_score:
            continue
        hits.append(
            {
                "title": str(raw.get("knowledge_title") or raw.get("knowledge_filename") or "未命名文档"),
                "knowledge_id": str(raw.get("knowledge_id") or ""),
                "chunk_id": str(raw.get("chunk_id") or raw.get("id") or ""),
                "score": round(score, 4),
                "content": content,
            }
        )
    hits.sort(key=lambda item: item["score"], reverse=True)
    return hits[: settings.max_evidence]


def _compact_markdown(text: str) -> str:
    """Remove presentation-only table noise and repeated page banners.

    This is used only for the model's reading copy. Stored evidence and API
    excerpts remain the unmodified WeKnora text.
    """
    lines: list[str] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = re.sub(r"[ \t]+", " ", raw.strip())
        if not line or TABLE_RULE_RE.match(line):
            continue
        if line.startswith("|") and not line.replace("|", "").strip():
            continue
        if line in seen and (line.startswith("|") or line.startswith("星桥智造")):
            continue
        seen.add(line)
        lines.append(line)
    return "\n".join(lines)


def _concept_grams(text: str) -> set[str]:
    """A dependency-free fuzzy term set suited to short Chinese questions."""
    grams: set[str] = set()
    for sequence in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        grams.update(sequence[i : i + 2] for i in range(len(sequence) - 1))
    for word in re.findall(r"[a-z0-9_]{2,}", text.lower()):
        grams.add(word)
    return grams


def _focus_long_evidence(question: str, content: str) -> str:
    """Select the most relevant sections of a long document for small models.

    WeKnora returns a long PDF chunk as one hit. A 3B–4B local model can lose
    late conditions in several thousand characters of unrelated sections. If
    the text has Markdown headings or Chinese chapter headings, rank whole
    sections by question-term overlap (with inverse frequency weighting) and
    keep the strong matches in their original order. Selection is extractive:
    every word shown to the model still comes from the cited source chunk.
    """
    compact = _compact_markdown(content)
    if len(compact) < 1400:
        return compact
    sections: list[str] = []
    current: list[str] = []
    for line in compact.splitlines():
        if HEADING_RE.match(line) and current:
            sections.append("\n".join(current).strip())
            current = []
        current.append(line)
    if current:
        sections.append("\n".join(current).strip())
    if len(sections) < 2:
        return compact

    query_terms = _concept_grams(question)
    section_terms = [_concept_grams(section) for section in sections]
    document_frequency: dict[str, int] = {}
    for terms in section_terms:
        for term in terms:
            document_frequency[term] = document_frequency.get(term, 0) + 1
    scored: list[tuple[float, int]] = []
    for index, terms in enumerate(section_terms):
        score = sum(
            math.log((len(sections) + 1) / (document_frequency.get(term, 0) + 0.5))
            for term in query_terms & terms
        )
        scored.append((score, index))
    best = max(score for score, _ in scored)
    if best <= 0:
        return compact
    cutoff = max(6.0, best * 0.45)
    chosen = sorted(index for score, index in scored if score >= cutoff)
    focused = "\n\n".join(sections[index] for index in chosen)
    # Very short matches can be heading-only; keep the original text in that
    # unlikely case rather than presenting a misleading fragment.
    return focused if len(focused) >= 160 else compact


def _clauseize(text: str) -> list[str]:
    """Reflow PDF soft-wraps, then split a long passage into readable clauses."""
    lines = text.splitlines()
    merged: list[str] = []
    buffer = ""
    for raw in lines:
        line = raw.strip()
        if not line:
            if buffer:
                merged.append(buffer)
                buffer = ""
            continue
        is_heading = bool(
            HEADING_RE.match(line)
            or re.match(r"^\d+(?:\.\d+)+\s*", line)
            or line.startswith("|")
            or re.match(r"^(?:等级\s|[A-D](?:级)?\s+\d)", line)
        )
        if is_heading:
            if buffer:
                merged.append(buffer)
                buffer = ""
            merged.append(line)
            continue
        joiner = " " if re.search(r"[A-Za-z0-9]$", buffer) and re.match(r"[A-Za-z0-9]", line) else ""
        buffer = f"{buffer}{joiner}{line}" if buffer else line
        if re.search(r"[。！？；]$", line):
            merged.append(buffer)
            buffer = ""
    if buffer:
        merged.append(buffer)

    clauses: list[str] = []
    for unit in merged:
        if (
            HEADING_RE.match(unit)
            or re.match(r"^\d+(?:\.\d+)+\s*", unit)
            or unit.startswith("|")
            or re.match(r"^(?:等级\s|[A-D](?:级)?\s+\d)", unit)
        ):
            clauses.append(unit)
            continue
        clauses.extend(part.strip() for part in re.split(r"(?<=[。！？；])", unit) if part.strip())
    return clauses


def build_messages(question: str, evidence: list[dict[str, Any]], settings: Settings) -> list[dict[str, str]]:
    blocks = []
    used = 0
    for number, hit in enumerate(evidence, 1):
        heading = f"[{number}] 来源：《{hit['title']}》\n"
        original_length = len(hit["content"])
        body = _focus_long_evidence(question, hit["content"])
        if original_length >= 2000:
            # For long returned chunks, make each original clause separately
            # visible. Small models otherwise tend to skip the first remedy in
            # a paragraph and jump straight to the escalation rule. This is a
            # faithful reflow of the same source, not an LLM-generated summary.
            clauses = _clauseize(body)
            body = (
                "以下为同一来源的原文分句。请逐条核对是否有与问题相关的处理步骤、时限、比例、分值或前提条件；"
                "属于同一条原文的多个分句仍只对应本编号。\n"
                + "\n".join(f"- 原文分句{i:02d}：{clause}" for i, clause in enumerate(clauses, 1))
            )
        remaining = settings.max_context_chars - used - len(heading)
        if remaining < 160:
            break
        if len(body) > remaining:
            body = body[:remaining].rstrip() + "\n（片段因上下文预算截断）"
        blocks.append(heading + body)
        used += len(heading) + len(body)
    if not blocks:
        raise RagError("INSUFFICIENT_EVIDENCE")
    user_content = (
        "请严格依据下面的参考资料回答问题。引用资料时使用方括号编号。\n\n"
        "【参考资料】\n"
        + "\n\n".join(blocks)
        + f"\n\n【编号提示】本次仅有 {len(evidence)} 条资料可引用，编号范围是 [1] 至 [{len(evidence)}]。"
        + ("只有[1]可引用，出现[2]或更大编号即为错误。" if len(evidence) == 1 else "")
        + "\n\n【问题】\n"
        + question.strip()
        + "\n\n【作答提醒】若题目涉及资格、等级、故障、事故或异常事件的管理，请按阶段逐项写明：首次触发的处理、后续复评或复查、再次/连续发生时的升级措施；每一阶段的实施主体、期限、比例、分值、禁止事项都不得遗漏。不要只写最终或最重后果。"
        + "\n\n【最终答案】"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def generate(
    question: str,
    evidence: list[dict[str, Any]],
    settings: Settings | None = None,
) -> tuple[str, str, bool]:
    """Generate with the primary local model and fall back on empty output.

    Returns ``(answer, model_used, fallback_used)``. The fallback is a second
    local Ollama model already installed in this deployment; no data leaves the
    machine and the retrieved evidence is unchanged.
    """
    settings = settings or get_settings()
    messages = build_messages(question, evidence, settings)
    candidates = [(settings.chat_model, settings.num_predict, False)]
    if settings.fallback_model and settings.fallback_model != settings.chat_model:
        candidates.append((settings.fallback_model, settings.fallback_num_predict, True))
    last_error = RagError("本地模型没有返回有效答案，请稍后重试。")
    for model, num_predict, is_fallback in candidates:
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": 0.05,
                "top_p": 0.8,
                "seed": 42,
                "repeat_penalty": 1.05,
                "num_ctx": settings.num_ctx,
                "num_predict": num_predict,
            },
        }
        try:
            result = _request(
                NO_PROXY_OPENER,
                "POST",
                settings.ollama_url + "/api/chat",
                payload=payload,
                timeout=300,
            )
        except RagError as exc:
            last_error = exc
            continue
        raw_content = (result.get("message") or {}).get("content") if isinstance(result, dict) else None
        if not isinstance(raw_content, str) or not raw_content.strip():
            last_error = RagError("本地模型没有返回有效答案，请稍后重试。")
            continue
        answer = THINK_RE.sub("", raw_content).strip()
        if not answer:
            last_error = RagError("本地模型返回了空答案，请稍后重试。")
            continue
        return answer, model, is_fallback
    raise last_error


def _excerpt(text: str, length: int = 240) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    return compact if len(compact) <= length else compact[:length].rstrip() + "…"


def _cited_numbers(answer: str, count: int) -> list[int]:
    found = []
    for raw in CITATION_RE.findall(answer):
        number = int(raw)
        if 1 <= number <= count and number not in found:
            found.append(number)
    return found


def _raw_cited_numbers(answer: str) -> list[int]:
    """All bracket citation numbers, including invalid ones we must flag."""
    return sorted({int(raw) for raw in CITATION_RE.findall(answer)})


def answer_question(question: str, *, settings: Settings | None = None) -> dict[str, Any]:
    started = time.time()
    settings = settings or get_settings()
    evidence = retrieve(question, settings)
    retrieval_ms = int((time.time() - started) * 1000)
    if not evidence:
        return {
            "answer": REFUSAL_TEXT,
            "sources": [],
            "elapsed_ms": int((time.time() - started) * 1000),
            "retrieval_ms": retrieval_ms,
            "generation_ms": 0,
            "retrieved": 0,
            "model": settings.chat_model,
            "grounded_refusal": True,
        }
    generation_started = time.time()
    answer, used_model, fallback_used = generate(question, evidence, settings)
    generation_ms = int((time.time() - generation_started) * 1000)
    cited = _cited_numbers(answer, len(evidence))
    raw_cited = _raw_cited_numbers(answer)
    invalid_citations = [number for number in raw_cited if not 1 <= number <= len(evidence)]
    sources = [
        {
            "id": number,
            "title": evidence[number - 1]["title"],
            "score": evidence[number - 1]["score"],
            "excerpt": _excerpt(evidence[number - 1]["content"]),
            # Opaque identifiers used by the browser only to request the
            # original-document preview/highlight.  They are not secrets.
            "knowledge_id": evidence[number - 1]["knowledge_id"],
            "chunk_id": evidence[number - 1]["chunk_id"],
        }
        for number in cited
    ]
    warnings: list[str] = []
    refused = bool(REFUSAL_RE.search(answer) and not cited and not invalid_citations)
    if invalid_citations:
        warnings.append("模型输出了超出本次资料编号范围的引用，请核对原文后再采用。")
    if not cited and not refused:
        warnings.append("模型答案未包含可核验的引用编号，请谨慎采用。")
    return {
        "answer": answer,
        "sources": sources,
        "cited_numbers": raw_cited,
        "invalid_citation_numbers": invalid_citations,
        "elapsed_ms": int((time.time() - started) * 1000),
        "retrieval_ms": retrieval_ms,
        "generation_ms": generation_ms,
        "retrieved": len(evidence),
        "model": used_model,
        "fallback_used": fallback_used,
        "grounded_refusal": refused,
        "warnings": warnings,
    }


def health(settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    # Read-only readiness probes. They do not disclose credentials.
    try:
        tags = _request(NO_PROXY_OPENER, "GET", settings.ollama_url + "/api/tags", timeout=5)
        model_names = [m.get("name", "") for m in (tags or {}).get("models", []) if isinstance(m, dict)]
        model_ready = any(name == settings.chat_model or name == settings.chat_model + ":latest" for name in model_names)
    except RagError:
        model_ready = False
    parsed = urlparse(settings.weknora_url)
    reachable = False
    try:
        with socket.create_connection((parsed.hostname or "127.0.0.1", parsed.port or 80), timeout=2):
            reachable = True
    except OSError:
        pass
    return {
        "ok": bool(reachable and model_ready),
        "weknora_reachable": reachable,
        "model_ready": model_ready,
        "model": settings.chat_model,
        "app": "星桥智造 · 本地知识库问答",
        "transport": "loopback-only",
    }
