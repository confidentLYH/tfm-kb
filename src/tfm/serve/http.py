"""N87（D-102）：本机小接口——把会话版 ask（N85）暴露成 HTTP，给网页「问一句」用。

为什么要有它：网页是单文件静态页（数据内联，GitHub Pages 只托管数据），它自己没有
判定引擎，也**不应该**把判定逻辑用 JS 再写一遍——两份逻辑迟早分叉。所以网页
「问一句」只做一件事：把问题 POST 给本机 `python -m tfm.serve.http`，由它交给和终端、
批处理完全相同的 `tfm.serve.handler.handle(..., sessions=SessionStore())`：
同一套规则、同一套会话（N85：补格 / 为什么 / 改数）。

接口面（就这四个）：
    GET  /             → web/index.html（同源托管，双击即用；--no-page 可关）
    GET  /api/health   → {"ok": true, "service": "tfm-local", "sessions": true}
    POST /api/ask      → 请求体同 `python -m tfm.serve` 的一行 JSON（可带 session）
    OPTIONS *          → CORS 预检（含 Private-Network 头，供 https 页访问本机）

边界：
    - 只绑 127.0.0.1（默认），不对外网开放；没有鉴权（本机单用户）。
    - 会话在进程内存里（SessionStore），停进程即清；N102 起默认闲置 30 分钟过期、
      最多保留 200 个会话（超出按最久未使用淘汰），过期后同一 id 从第 1 轮重新开始并在
      `session.reset` 里一次性说明原因。
    - 一次请求体上限 64 KB；超了回 413 + `too_large`，不读 body 直接关连接。
    - 响应外层形状与 JSONL 批处理一致（`{id, ok, response?, error?}`，带 session 时多
      `session` 壳），所以网页和批处理读的是同一种 JSON。
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from ..knowledge.materials import load_sources, search_materials, source_stats
from .handler import handle
from .pipeline import build_pipeline
from .session import DEFAULT_MAX_SESSIONS, DEFAULT_TTL_SECONDS, SessionStore

MAX_BODY = 64 * 1024
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_INDEX = ROOT / "web" / "index.html"

CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Allow-Private-Network": "true",
}


def _make_handler(store: SessionStore, lock: threading.Lock, index_path: Path | None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "tfm-local/1"

        def log_message(self, fmt, *args):  # 静默：不往终端刷访问日志
            return

        def _send(self, status: int, body: bytes, ctype: str):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in CORS_HEADERS.items():
                self.send_header(k, v)
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _json(self, status: int, obj) -> None:
            self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Content-Length", "0")
            for k, v in CORS_HEADERS.items():
                self.send_header(k, v)
            self.end_headers()

        def do_GET(self):
            parts = urlsplit(self.path)
            path = parts.path
            if path == "/api/health":
                with lock:
                    policy = store.stats()
                self._json(200, {"ok": True, "service": "tfm-local", "sessions": True,
                                 "ask": "/api/ask", "session_policy": policy})
                return
            if path == "/api/materials":
                # N114：资料库检索（GET /api/materials?q=...）；只返回原文片段与来源元信息
                qs = parse_qs(parts.query)
                q = (qs.get("q") or [""])[0].strip()
                top = (qs.get("top") or ["3"])[0]
                try:
                    top_k = max(1, min(8, int(top)))
                except ValueError:
                    top_k = 3
                hits = search_materials(q, top_k=top_k) if q else []
                body = {"ok": True, "query": q, "stats": source_stats(),
                        "sources": load_sources().get("sources", []),
                        "hits": [{"id": h.get("id"), "source": h.get("source"),
                                  "title": h.get("title"), "short": h.get("short"),
                                  "kind": h.get("kind"), "section": h.get("section"),
                                  "score": h.get("score"), "text": h.get("text")} for h in hits]}
                self._json(200, body)
                return
            if path.startswith("/data/") and ".." not in path and "\\" not in path:
                # 静态数据：GitHub Pages 与本地接口共用同一份 web/data/materials.json
                name = path[len("/data/"):]
                if name in ("materials.json",):
                    p = DEFAULT_INDEX.parent / "data" / name
                    if p.is_file():
                        self._send(200, p.read_bytes(), "application/json; charset=utf-8")
                        return
                self._json(404, {"ok": False, "error": {
                    "code": "not_found", "message": f"没有这个数据文件：{name}"}})
                return
            if path in ("/", "/index.html"):
                if index_path is not None and index_path.is_file():
                    self._send(200, index_path.read_bytes(), "text/html; charset=utf-8")
                else:
                    self._json(404, {"ok": False, "error": {
                        "code": "no_page",
                        "message": "找不到 web/index.html；先在项目根运行 python tools/export_web.py"}})
                return
            self._json(404, {"ok": False, "error": {
                "code": "not_found", "message": f"没有这个路径：{path}"}})

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            if path != "/api/ask":
                self._json(404, {"ok": False, "error": {
                    "code": "not_found", "message": f"没有这个路径：{path}"}})
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if n < 0:
                self._json(400, {"ok": False, "error": {
                    "code": "bad_length", "message": "Content-Length 不合法"}})
                return
            if n > MAX_BODY:
                # 先把（有上限的）请求体读掉再回 413：直接关连接的话客户端多半在写半截时被重置，
                # 读到的是「连接断开」而不是「太大了」。超过 4×上限 的干脆不读，回完就关。
                self.close_connection = True
                try:
                    self.connection.settimeout(1.0)
                    left = min(n, 4 * MAX_BODY)
                    while left > 0:
                        chunk = self.rfile.read(min(65536, left))
                        if not chunk:
                            break
                        left -= len(chunk)
                except OSError:
                    pass
                self._json(413, {"ok": False, "error": {
                    "code": "too_large", "message": f"请求体超过 {MAX_BODY} 字节上限"}})
                return
            raw = self.rfile.read(n) if n else b""
            text = raw.decode("utf-8", errors="replace")
            req_obj = None
            try:
                parsed = json.loads(text) if text else None
                if isinstance(parsed, dict):
                    req_obj = parsed
            except Exception:
                req_obj = None
            t0 = time.perf_counter()
            with lock:  # SessionStore 不是线程安全的：同一进程里串行进会话
                out = handle(text, sessions=store)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            # N114：界面需要四段流程时（explain:true）在信封外层附加 pipeline；
            # response 的 15 个契约字段保持不变，老调用方不传 explain 时响应形状不变。
            if req_obj and req_obj.get("explain") is True and isinstance(out, dict) and out.get("ok") \
                    and isinstance(out.get("response"), dict):
                req_model = req_obj.get("model")
                out = dict(out)
                out["pipeline"] = build_pipeline(
                    str(req_obj.get("question") or ""), out["response"],
                    requested_model=req_model if isinstance(req_model, str) else None,
                    session=out.get("session") if isinstance(out.get("session"), dict) else None,
                    elapsed_ms=elapsed_ms)
            self._json(200, out)

    return Handler


class _LocalServer(ThreadingHTTPServer):
    """只监听本机线程；客户端中途断开（浏览器关页、413 被重置）不算服务器错误，不刷栈。"""

    daemon_threads = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def make_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, *,
                sessions: SessionStore | None = None, page: bool = True,
                index_path: Path | None = None) -> ThreadingHTTPServer:
    """建一个（未启动的）本机接口服务器。`port=0` 让系统挑空闲端口（测试用）。"""
    store = sessions if sessions is not None else SessionStore()
    lock = threading.Lock()
    idx = index_path if index_path is not None else (DEFAULT_INDEX if page else None)
    server = _LocalServer((host, port), _make_handler(store, lock, idx))
    server.store = store  # 暴露给测试 / 调用方查会话
    return server


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m tfm.serve.http",
        description="TFM 本机接口：网页「问一句」与多轮会话（只绑 127.0.0.1）")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-page", action="store_true", help="只提供 /api/*，不托管 web/index.html")
    ap.add_argument("--session-ttl", type=int, default=DEFAULT_TTL_SECONDS,
                    help=f"会话空闲过期秒数（默认 {DEFAULT_TTL_SECONDS}；0 表示不过期）")
    ap.add_argument("--max-sessions", type=int, default=DEFAULT_MAX_SESSIONS,
                    help=f"进程内最多保留会话数（默认 {DEFAULT_MAX_SESSIONS}，超出按最久未使用淘汰）")
    args = ap.parse_args(argv)
    try:
        sessions = SessionStore(max_sessions=args.max_sessions, ttl_seconds=args.session_ttl)
        server = make_server(args.host, args.port, page=not args.no_page, sessions=sessions)
    except (OSError, ValueError) as exc:
        print(f"[tfm-local] 起不来（{args.host}:{args.port}）：{exc}\n"
              f"            端口被占用时换一个：python -m tfm.serve.http --port 8766",
              flush=True)
        return 2
    host, port = server.server_address[:2]
    print(f"[tfm-local] 接口已启动：http://{host}:{port}/   （Ctrl+C 停）", flush=True)
    print("[tfm-local] 页面：打开上面的地址 → 页签「问一句」；接口：GET /api/health  POST /api/ask",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[tfm-local] 已停止", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())