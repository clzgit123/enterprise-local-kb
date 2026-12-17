#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Minimal loopback-only web server for the local knowledge-base assistant."""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import document_preview  # type: ignore  # noqa: E402
    import rag  # type: ignore  # noqa: E402
else:
    from . import document_preview  # type: ignore # noqa: E402
    from . import rag  # type: ignore # noqa: E402

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_BODY = 16_384
MAX_QUESTION = 600


class Handler(BaseHTTPRequestHandler):
    server_version = "LocalKBApp/1.0"

    def log_message(self, fmt: str, *args: object) -> None:
        # Request line logging only; never log request bodies or credentials.
        sys.stderr.write("[web] %s - %s\n" % (self.address_string(), fmt % args))

    def _send_bytes(self, status: int, data: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status: int, obj: object) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, data, "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        parsed_url = urlsplit(self.path)
        path = parsed_url.path
        if path == "/api/health":
            try:
                self._json(200, rag.health())
            except rag.RagError as exc:
                self._json(503, {"ok": False, "error": str(exc)})
            return
        if path == "/api/document":
            query = parse_qs(parsed_url.query, keep_blank_values=True)
            knowledge_id = (query.get("knowledge_id") or [""])[0]
            chunk_id = (query.get("chunk_id") or [""])[0]
            claim = (query.get("claim") or [""])[0]
            question_context = (query.get("question") or [""])[0]
            surrounding = (query.get("context") or [""])[0]
            try:
                result = document_preview.fetch_preview(
                    knowledge_id,
                    chunk_id,
                    claim=claim,
                    question=question_context,
                    context=surrounding,
                )
                self._json(200, result)
            except document_preview.PreviewError as exc:
                message = str(exc)
                if "格式" in message:
                    status = 400
                elif "不在当前" in message:
                    status = 403
                elif "未找到" in message:
                    status = 404
                else:
                    status = 502
                self._json(status, {"success": False, "error": message})
            except Exception:  # noqa: BLE001
                sys.stderr.write("[web] unexpected error handling /api/document\n")
                self._json(500, {"success": False, "error": "原文预览处理失败，请稍后重试。"})
            return
        static_map = {
            "/": "index.html",
            "/index.html": "index.html",
            "/assets/app.js": "app.js",
            "/assets/citations.js": "citations.js",
            "/assets/style.css": "style.css",
            "/document": "viewer.html",
            "/document/": "viewer.html",
            "/assets/viewer.js": "viewer.js",
            "/assets/viewer.css": "viewer.css",
            "/favicon.svg": "favicon.svg",
        }
        filename = static_map.get(path)
        if not filename:
            self._json(404, {"error": "页面不存在"})
            return
        file_path = STATIC_DIR / filename
        if not file_path.is_file():
            self._json(404, {"error": "资源不存在"})
            return
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript",):
            mime += "; charset=utf-8"
        self._send_bytes(200, file_path.read_bytes(), mime)

    def do_POST(self) -> None:  # noqa: N802
        if self.path.split("?", 1)[0] != "/api/ask":
            self._json(404, {"error": "接口不存在"})
            return
        started = time.time()
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length <= 0 or length > MAX_BODY:
            self._json(413, {"error": "请求内容过长或为空"})
            return
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"error": "请求格式不是有效的 JSON"})
            return
        if not isinstance(body, dict) or not isinstance(body.get("question"), str):
            self._json(400, {"error": "请提供问题文本"})
            return
        question = re.sub(r"\s+", " ", body["question"]).strip()
        if not question:
            self._json(400, {"error": "请输入问题"})
            return
        if len(question) > MAX_QUESTION:
            self._json(400, {"error": f"问题请控制在 {MAX_QUESTION} 个字符以内"})
            return
        try:
            result = rag.answer_question(question)
            result["question"] = question
            self._json(200, result)
        except rag.RagError as exc:
            if str(exc) == "INSUFFICIENT_EVIDENCE":
                self._json(
                    200,
                    {
                        "question": question,
                        "answer": rag.REFUSAL_TEXT,
                        "sources": [],
                        "elapsed_ms": int((time.time() - started) * 1000),
                        "retrieval_ms": int((time.time() - started) * 1000),
                        "generation_ms": 0,
                        "retrieved": 0,
                        "model": "local",
                        "grounded_refusal": True,
                    },
                )
            else:
                self._json(503, {"error": str(exc), "question": question})
        except Exception:  # noqa: BLE001
            # Do not leak stack traces, keys or internal upstream details.
            sys.stderr.write("[web] unexpected error handling /api/ask\n")
            self._json(500, {"error": "服务处理时出现异常，请稍后重试。"})

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._json(405, {"error": "method not allowed"})


def main() -> None:
    parser = argparse.ArgumentParser(description="星桥智造本地知识库极简 Web")
    parser.add_argument("--host", default=os.environ.get("KB_WEB_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("KB_WEB_PORT", "8090")))
    args = parser.parse_args()
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("This deployment is loopback-only. Use 127.0.0.1 or localhost.")
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    httpd.daemon_threads = True
    print(f"星桥智造本地知识库 Web: http://{args.host}:{args.port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
