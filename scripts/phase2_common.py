#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Small stdlib HTTP helpers for the Phase-2 tests. No third-party dependencies."""
from __future__ import annotations

import http.client
import json
import mimetypes
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SECRETS = ROOT / "secrets"
PHASE1_STATE = SECRETS / "phase1-secrets.json"
PHASE2_STATE = SECRETS / "phase2-state.json"
EVALUATION = ROOT / "evaluation"
TESTS = ROOT / "tests" / "phase2"
CORPUS = ROOT / "corpus"
BASE = "http://127.0.0.1:8081"
API = BASE + "/api/v1"
NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path: Path, obj: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


class ApiError(RuntimeError):
    def __init__(self, method: str, path: str, status: int, body: str):
        self.method, self.path, self.status, self.body = method, path, status, body
        super().__init__(f"{method} {path} -> HTTP {status}: {body[:800]}")


def api_json(method: str, path: str, body: Any = None, *, token: str = "", api_key: str = "", timeout: float = 60) -> tuple[int, Any]:
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    if token:
        headers["Authorization"] = "Bearer " + token
    if api_key:
        headers["X-API-Key"] = api_key
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with NO_PROXY_OPENER.open(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            return r.status, json.loads(raw) if raw.strip() else None
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        raise ApiError(method, path, e.code, raw) from None


def login_phase1() -> tuple[str, dict]:
    s = read_json(PHASE1_STATE)
    code, r = api_json("POST", "/auth/login", {"email": s["AdminEmail"], "password": s["AdminPassword"]})
    if code != 200 or not r.get("token"):
        raise RuntimeError("Admin login failed")
    return r["token"], s


def upload_file(token: str, kb_id: str, file_path: Path, timeout: float = 180) -> Any:
    boundary = "----dshPhase2" + uuid.uuid4().hex
    mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    # Go's multipart parser accepts raw UTF-8 filename parameters.
    safe = file_path.name.replace('"', "_").replace("\r", "").replace("\n", "")
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{safe}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("ascii")
    payload = head + file_path.read_bytes() + tail
    headers = {
        "Authorization": "Bearer " + token,
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Content-Length": str(len(payload)),
    }
    url = f"{API}/knowledge-bases/{kb_id}/knowledge/file"
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with NO_PROXY_OPENER.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ApiError("POST", "/knowledge-bases/.../knowledge/file", e.code, e.read().decode("utf-8", "replace")) from None


def sse_chat(api_key: str, session_id: str, payload: dict, *, timeout: float = 420, raw_sink: Path | None = None) -> dict:
    """Consume WeKnora knowledge-chat SSE and return answer/events/references."""
    parsed = urllib.parse.urlparse(API)
    conn = http.client.HTTPConnection(parsed.hostname, parsed.port or 80, timeout=timeout)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    path = f"/api/v1/knowledge-chat/{session_id}"
    conn.request("POST", path, body=body, headers={
        "Content-Type": "application/json; charset=utf-8", "X-API-Key": api_key,
        "Accept": "text/event-stream", "Content-Length": str(len(body)),
    })
    resp = conn.getresponse()
    if resp.status != 200:
        raw = resp.read().decode("utf-8", "replace")
        conn.close()
        raise ApiError("POST", f"/knowledge-chat/{session_id}", resp.status, raw)
    events, answer_parts, refs, errors, raw_lines = [], [], [], [], []
    started = time.time()
    try:
        while True:
            line_b = resp.readline()
            if not line_b:
                break
            line = line_b.decode("utf-8", "replace").rstrip("\r\n")
            raw_lines.append(line)
            if not line.startswith("data:"):
                continue
            text = line[5:].strip()
            if not text or text == "[DONE]":
                continue
            try:
                evt = json.loads(text)
            except json.JSONDecodeError:
                continue
            rt = evt.get("response_type", "")
            if rt == "answer":
                answer_parts.append(str(evt.get("content") or ""))
            elif rt == "references":
                for ref in evt.get("knowledge_references") or []:
                    if isinstance(ref, dict):
                        refs.append({
                            "knowledge_id": ref.get("knowledge_id", ""),
                            "knowledge_title": ref.get("knowledge_title") or ref.get("knowledge_filename") or "",
                            "chunk_id": ref.get("id") or ref.get("chunk_id") or "",
                            "chunk_index": ref.get("chunk_index"),
                            "score": ref.get("score"),
                            "match_type": ref.get("match_type"),
                            "content": ref.get("content") or ref.get("matched_content") or "",
                        })
            elif rt == "error":
                errors.append(str(evt.get("content") or evt.get("data") or evt))
            if rt not in ("answer",):
                events.append({"response_type": rt, "done": evt.get("done"), "content": (str(evt.get("content") or "")[:300] if rt != "references" else ""), "data_keys": sorted((evt.get("data") or {}).keys()) if isinstance(evt.get("data"), dict) else []})
            if rt in ("complete", "error"):
                break
    finally:
        conn.close()
    if raw_sink is not None:
        raw_sink.parent.mkdir(parents=True, exist_ok=True)
        raw_sink.write_text("\n".join(raw_lines) + "\n", encoding="utf-8")
    # Deduplicate references by chunk_id while retaining order.
    uniq, seen = [], set()
    for ref in refs:
        k = (ref.get("knowledge_id"), ref.get("chunk_id"), ref.get("content", "")[:80])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(ref)
    return {
        "answer": "".join(answer_parts).strip(),
        "complete": any(e["response_type"] == "complete" for e in events),
        "errors": errors,
        "references": uniq,
        "reference_documents": sorted({r["knowledge_title"] for r in uniq if r["knowledge_title"]}),
        "event_summary": events,
        "elapsed_seconds": round(time.time() - started, 2),
    }


def create_session(api_key: str, title: str) -> str:
    code, r = api_json("POST", "/sessions", {"title": title}, api_key=api_key, timeout=60)
    if code not in (200, 201) or not (r.get("data") or {}).get("id"):
        raise RuntimeError(f"Could not create session: {code} {r}")
    return r["data"]["id"]


def search(api_key: str, kb_id: str, query: str, *, match_count: int = 8, **kwargs) -> dict:
    body = {"query": query, "knowledge_base_ids": [kb_id], "match_count": match_count, "rerank": {"enabled": False}}
    body.update(kwargs)
    return api_json("POST", "/knowledge-search", body, api_key=api_key, timeout=120)[1]


def norm(text: str) -> str:
    """Normalize only presentation differences for deterministic keyword screening."""
    text = (text or "").lower()
    text = text.replace("，", ",").replace("：", ":").replace("；", ";").replace("（", "(").replace("）", ")")
    text = re.sub(r"(?<=\d)[,\s_](?=\d{3}(?:\D|$))", "", text)  # 12,000 -> 12000
    text = text.replace("％", "%")
    return text


def group_hits(answer: str, groups: list[list[str]]) -> dict:
    n = norm(answer)
    rows = []
    for group in groups:
        hits = [x for x in group if norm(x) in n]
        rows.append({"expected_any": group, "matches": hits, "matched": bool(hits)})
    return {"matched_groups": sum(x["matched"] for x in rows), "total_groups": len(rows), "groups": rows}


REFUSAL_RE = re.compile(r"(未提及|未提到|没有提及|没有提到|没有相关|未找到|找不到|无法确定|无法回答|无法判断|无法从|没有提供|并未提供|未包含|未涉及|没有说明|不详|无法得知|没有.?依据|无相关|超出.*资料|不在.*资料|不能确定|没有明确)", re.I)
THINK_RE = re.compile(r"(?im)^\s*(好的|嗯|用户|我需要|首先|让我|我们来|分析|思考).{0,80}$|</?think>|思考过程")
