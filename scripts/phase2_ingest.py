#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create the independent Phase-2 KB, upload the five corpus files and validate parsing."""
from __future__ import annotations

import hashlib
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from phase2_common import (  # noqa: E402
    API, CORPUS, PHASE2_STATE, ROOT, ApiError, api_json, create_session, login_phase1,
    now, read_json, upload_file, write_json,
)

KB_NAME = "星桥智造企业制度知识库（正式验收）"
KB_DESCRIPTION = "第二阶段正式测试知识库：仅存放为课题虚构的星桥智造五份制度语料，用于十题基线、优化、复测与网页问答演示。"
FILES = [
    "01_员工入职与考勤管理办法.txt",
    "02_信息安全与数据分级规范.md",
    "03_信息设备与账号运维手册.docx",
    "04_供应商准入与采购管理规范.pdf",
    "05_年度费用标准与审批矩阵.xlsx",
]


def save(state: dict) -> None:
    state["UpdatedAt"] = now()
    write_json(PHASE2_STATE, state)


def main() -> None:
    token, p1 = login_phase1()
    state = read_json(PHASE2_STATE) if PHASE2_STATE.exists() else {
        "Version": 1, "KbId": "", "KbName": KB_NAME, "Documents": {}, "CreatedAt": now(),
    }
    # Validate the corpus hashes before any upload. Values are also written to a non-secret manifest later.
    for fn in FILES:
        path = CORPUS / fn
        if not path.is_file() or path.stat().st_size < 1000:
            raise RuntimeError(f"Missing or suspicious corpus file: {fn}")

    code, models = api_json("GET", "/models", token=token)
    by_name = {m.get("name"): m for m in (models.get("data") or []) if m.get("type") == "KnowledgeQA" and m.get("source") == "local"}
    qa = by_name.get("qwen2.5:3b")
    emb = next((m for m in (models.get("data") or []) if m.get("name") == "bge-m3" and m.get("type") == "Embedding"), None)
    if not qa or qa.get("status") != "active" or not emb or emb.get("status") != "active":
        raise RuntimeError("Required local QA/embedding models are not active")
    state["Models"] = {"qa": {"id": qa["id"], "name": qa["name"], "status": qa["status"]}, "embedding": {"id": emb["id"], "name": emb["name"], "status": emb["status"]}}

    if not state.get("KbId"):
        _, kb = api_json("POST", "/knowledge-bases", {"name": KB_NAME, "description": KB_DESCRIPTION, "type": "document"}, token=token)
        if not kb.get("success") or not (kb.get("data") or {}).get("id"):
            raise RuntimeError("Knowledge base creation did not return an id")
        state["KbId"] = kb["data"]["id"]
        save(state)
        print("KB_CREATED", state["KbId"], flush=True)
    kb_id = state["KbId"]

    if not state.get("Initialized"):
        init_body = {
            "llm": {"source": "local", "modelName": "qwen2.5:3b"},
            "embedding": {"source": "local", "modelName": "bge-m3", "dimension": 1024},
            "rerank": {"enabled": False},
            "multimodal": {"enabled": False},
            "documentSplitting": {"chunkSize": 512, "chunkOverlap": 50, "separators": ["\n\n", "\n", "。"]},
            "nodeExtract": {"enabled": False},
            # Temporarily off during first-time ingestion, then enabled by PATCH after parsing
            # (same safe sequence proven in Phase 1 for ParadeDB keyword search compatibility).
            "questionGeneration": {"enabled": False},
        }
        code, init = api_json("POST", f"/initialization/initialize/{kb_id}", init_body, token=token, timeout=180)
        if not init.get("success"):
            raise RuntimeError(f"Initialization failed: {init}")
        state["Initialized"] = True
        state["Initialization"] = {"chunkSize": 512, "chunkOverlap": 50, "llm": "qwen2.5:3b", "embedding": "bge-m3", "dimension": 1024}
        save(state)
        print("KB_INITIALIZED qwen2.5:3b + bge-m3/1024", flush=True)

    # Upload each document once. The source name is kept in Chinese to match the test paper.
    docs = state.setdefault("Documents", {})
    for fn in FILES:
        rec = docs.get(fn) or {}
        if not rec.get("knowledge_id"):
            path = CORPUS / fn
            up = upload_file(token, kb_id, path)
            data = up.get("data") or {}
            if not data.get("id"):
                raise RuntimeError(f"Upload returned no id for {fn}: {up}")
            rec = {"knowledge_id": data["id"], "filename": fn, "bytes": path.stat().st_size,
                   "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "parse_status": "pending"}
            docs[fn] = rec
            save(state)
            print("UPLOADED", fn, "id=" + rec["knowledge_id"], flush=True)
        else:
            print("UPLOAD_SKIP_EXISTING", fn, flush=True)

    # Poll all five until completed; fail fast on failed status.
    deadline = time.time() + 480
    while time.time() < deadline:
        pending = []
        for fn in FILES:
            rec = docs[fn]
            if rec.get("parse_status") == "completed":
                continue
            _, detail = api_json("GET", f"/knowledge/{rec['knowledge_id']}", token=token, timeout=60)
            d = detail.get("data") or {}
            rec["parse_status"] = d.get("parse_status", "unknown")
            rec["parse_error"] = d.get("last_error") if rec["parse_status"] == "failed" else None
            if rec["parse_status"] == "completed":
                rec["parse_meta"] = {k: d.get(k) for k in ("chunk_count", "size", "file_type", "parse_metadata", "processed_at", "updated_at") if k in d}
                print("PARSED", fn, "status=completed", flush=True)
            elif rec["parse_status"] == "failed":
                save(state)
                raise RuntimeError(f"Parse failed for {fn}: {d.get('last_error')}")
            else:
                pending.append(f"{fn}={rec['parse_status']}")
        save(state)
        if not pending:
            break
        print("WAITING_PARSING", "; ".join(pending), flush=True)
        time.sleep(5)
    else:
        raise TimeoutError("Timed out waiting for corpus parsing")

    # Turn on question generation for compatibility with ParadeDB keyword search; existing parsed docs stay as is.
    code, kb = api_json("PATCH", f"/knowledge-bases/{kb_id}", {"summary_model_id": qa["id"], "question_generation_config": {"enabled": True, "question_count": 1}}, token=token)
    if not kb.get("success"):
        raise RuntimeError(f"KB PATCH failed: {kb}")
    state["QuestionGeneration"] = {"enabled": True, "question_count": 1, "note": "enabled after initial corpus parsing to avoid ParadeDB 0.25.11 NOT-predicate error"}
    save(state)
    print("KB_PATCHED summary_model=qwen2.5:3b question_generation=enabled", flush=True)

    if state.get("ApiKey") and state.get("ApiKeyId"):
        print("API_KEY_REUSE_EXISTING", flush=True)
    else:
        key_body = {"name": "phase2-web-readonly", "full_access": False, "knowledge_base_ids": [kb_id], "capabilities": ["retrieve", "chat"]}
        _, key = api_json("POST", f"/tenants/{p1['TenantId']}/api-keys", key_body, token=token, timeout=90)
        token_value = ((key or {}).get("data") or {}).get("token")
        if not token_value:
            raise RuntimeError("Scoped API key creation missing plaintext token")
        state["ApiKey"] = token_value
        state["ApiKeyId"] = key["data"]["id"]
        state["ApiKeyCapabilities"] = ["retrieve", "chat"]
        save(state)
        print("API_KEY_CREATED id=" + str(state["ApiKeyId"]), flush=True)

    # Verify scope and chat session without printing secrets.
    _, keys = api_json("GET", f"/tenants/{p1['TenantId']}/api-keys", token=token)
    k = next((x for x in (keys.get("data") or []) if x.get("id") == state["ApiKeyId"]), None)
    if not k or k.get("full_access") is not False or k.get("knowledge_base_ids") != [kb_id] or sorted(k.get("capabilities") or []) != ["chat", "retrieve"]:
        raise RuntimeError(f"API key scope verification failed: {k}")
    state["ApiKeyVerified"] = {"full_access": False, "knowledge_base_ids": [kb_id], "capabilities": ["retrieve", "chat"]}
    if not state.get("BaselineSessionId"):
        state["BaselineSessionId"] = create_session(state["ApiKey"], "Phase2 baseline evaluation")
    # A second session is reserved for the optimized retest so that baseline history is not reused.
    if not state.get("RetestSessionId"):
        state["RetestSessionId"] = create_session(state["ApiKey"], "Phase2 optimized retest")
    save(state)
    print("INGEST_COMPLETE", kb_id, "docs=5", "api_key_verified=true", flush=True)


if __name__ == "__main__":
    main()
