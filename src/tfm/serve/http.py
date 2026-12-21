"""N87（D-102）：本机小接口——把会话版 ask（N85）暴露成 HTTP，给网页「问一句」用。

为什么要有它：网页是单文件静态页（数据内联，GitHub Pages 只托管数据），它自己没有
判定引擎，也**不应该**把判定逻辑用 JS 再写一遍——两份逻辑迟早分叉。所以网页
「问一句」只做一件事：把问题 POST 给本机 `python -m tfm.serve.http`，由它交给和终端、
批处理完全相同的 `tfm.serve.handler.handle(..., sessions=SessionStore())`：
同一套规则、同一套会话（N85：补格 / 为什么 / 改数）。

接口面：
    GET  /                      → web/index.html（同源托管，双击即用；--no-page 可关）
    GET  /api/health            → {"ok": true, "service": "tfm-local", ...}
    GET  /api/auth/status       → N120：登录状态（是否开启登录、是否已登录）
    POST /api/auth/register     → N120：创建本机账号并返回 Bearer 令牌
    POST /api/auth/login        → N120：账密登录，返回 Bearer 令牌
    POST /api/auth/logout       → N120：注销当前令牌
    GET  /api/contract          → N120：接口契约（本机接口 + GitHub 静态接口）
    POST /api/ask               → 请求体同 `python -m tfm.serve` 的一行 JSON（可带 session）
    GET  /api/materials?q=      → N114：资料库原文片段检索
    GET  /api/kb/search?q=...   → N121：语料知识库 BM25F/向量/RRF 检索 + 追溯
    GET  /api/kb/term?term=     → N121：规范词条查表（原文定义）
    GET  /api/kb/neighbors?term= → N121：词向量近邻
    POST /api/cloud/connect     → N120：GitHub 用户名 + 访问令牌，校验并读回线上接口清单
    GET  /api/cloud/status      → N120：最近一次云端连接状态（不含令牌）
    POST /api/cloud/disconnect  → N120：清除云端连接记录
    OPTIONS *                   → CORS 预检（含 Private-Network 头，供 https 页访问本机）

边界：
    - 只绑 127.0.0.1（默认），不对外网开放。
    - N120 起命令行入口默认开启登录（`--no-auth` 可关）：/api/ask、/api/materials、
      /api/cloud/* 需要 `Authorization: Bearer <token>`；`make_server()` 直接调用默认
      不开启登录，保持旧调用方与测试兼容。账号只存本机 data/auth/users.json（PBKDF2 哈希），
      令牌只在进程内存，重启失效。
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
from ..knowledge import kb_service as _kb
from .auth import DEFAULT_USERS_PATH, TOKEN_TTL_SECONDS, AuthError, AuthStore
from .cloud import CloudConnector, CloudError, contract, DEFAULT_PAGES, DEFAULT_REPO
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
    "Access-Control-Allow-Headers": "Content-Type, Authorization, X-Auth-Token",
    "Access-Control-Allow-Private-Network": "true",
}

UNAUTHORIZED = {"code": "unauthorized",
                "message": "请先登录：在页面输入账号密码，或携带 Authorization: Bearer <token>"}

_CLOUD_HTTP_STATUS = {
    "missing_credentials": 400, "bad_repo": 400,
    "github_unauthorized": 401, "github_user_mismatch": 401,
    "github_forbidden": 403, "repo_not_found": 404,
    "github_unreachable": 502, "github_error": 502,
}


def kb_stats() -> dict:
    """N121：语料知识库清单摘要（读 data/kb/manifest.json，不重算）。"""
    p = ROOT / "data" / "kb" / "manifest.json"
    if not p.is_file():
        return {}
    try:
        m = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    c = m.get("counts") or {}
    return {"kb_version": m.get("kb_version"), "no_llm": m.get("no_llm"),
            "no_network": m.get("no_network"), "chunks": c.get("chunks"),
            "terms": c.get("terms_indexed"), "lexicon": c.get("lexicon"),
            "embed_terms": c.get("embed_terms"), "embed_dim": c.get("embed_dim"),
            "vocab": c.get("vocab_indexed")}


def kb_sources() -> list[dict]:
    return [{"id": s.get("id"), "short": s.get("short"), "kind": s.get("kind"), "title": s.get("title")}
            for s in load_sources().get("sources", [])]


def _make_handler(store: SessionStore, lock: threading.Lock, index_path: Path | None,
                  auth: AuthStore | None = None, cloud: CloudConnector | None = None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "tfm-local/2"

        def log_message(self, fmt, *args):  # 静默：不往终端刷访问日志（也不让敏感头进日志）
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

        def _error(self, status: int, code: str, message: str, **extra) -> None:
            err = {"code": code, "message": message}
            err.update(extra)
            self._json(status, {"ok": False, "error": err})

        # ------------------------------------------------------------ 鉴权
        def _token(self) -> str:
            authz = self.headers.get("Authorization") or ""
            if authz.lower().startswith("bearer "):
                return authz[7:].strip()
            return (self.headers.get("X-Auth-Token") or "").strip()

        def _client(self) -> str:
            try:
                return str(self.client_address[0])
            except Exception:
                return ""

        def _require_auth(self) -> tuple[bool, str | None]:
            """返回 (是否放行, 用户名)。未启用登录时直接放行。"""
            if auth is None:
                return True, None
            user = auth.verify(self._token())
            if not user:
                self._json(401, {"ok": False, "error": UNAUTHORIZED})
                return False, None
            return True, user

        def _read_json(self):
            """读请求体；出错时已写好响应并返回 None，否则返回 (text, obj)。"""
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if n < 0:
                self._error(400, "bad_length", "Content-Length 不合法")
                return None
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
                self._error(413, "too_large", f"请求体超过 {MAX_BODY} 字节上限")
                return None
            raw = self.rfile.read(n) if n else b""
            text = raw.decode("utf-8", errors="replace")
            obj = None
            try:
                parsed = json.loads(text) if text else None
                if isinstance(parsed, dict):
                    obj = parsed
            except Exception:
                obj = None
            return text, obj

        # ------------------------------------------------------------ GET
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
                                 "ask": "/api/ask", "session_policy": policy,
                                 "auth_required": auth is not None})
                return
            if path == "/api/auth/status":
                user = auth.verify(self._token()) if auth is not None else None
                self._json(200, {"ok": True, "auth_required": auth is not None,
                                 "has_users": bool(auth.has_users()) if auth is not None else False,
                                 "logged_in": user is not None, "username": user,
                                 "token_ttl_seconds": auth.ttl_seconds if auth is not None else 0})
                return
            if path == "/api/contract":
                self._json(200, contract())
                return
            if path == "/api/materials":
                ok, _ = self._require_auth()
                if not ok:
                    return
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
            if path == "/api/kb/search":
                ok, _ = self._require_auth()
                if not ok:
                    return
                qs = parse_qs(parts.query)
                q = (qs.get("q") or [""])[0].strip()
                mode = (qs.get("mode") or ["hybrid"])[0].strip().lower() or "hybrid"
                src_raw = (qs.get("source") or [""])[0].strip()
                sf = [s.strip() for s in src_raw.split(",") if s.strip()] or None
                try:
                    top_k = max(1, min(8, int((qs.get("top") or ["3"])[0])))
                except ValueError:
                    top_k = 3
                if mode not in ("hybrid", "bm25", "vector"):
                    self._error(400, "bad_mode", "mode 只能是 hybrid / bm25 / vector")
                    return
                try:
                    res = _kb.search_traced(q, mode=mode, source_filter=sf, top_k=top_k)
                except ValueError as exc:
                    self._error(400, "bad_source", f"来源参数不合法：{exc}。可选：{', '.join(_kb.SOURCE_IDS)}")
                    return
                body = {"ok": True, "stats": kb_stats(), "sources": kb_sources()}
                body.update(res)
                self._json(200, body)
                return
            if path == "/api/kb/term":
                ok, _ = self._require_auth()
                if not ok:
                    return
                qs = parse_qs(parts.query)
                term = (qs.get("term") or qs.get("q") or [""])[0].strip()
                res = _kb.lookup_term(term)
                body = {"ok": True}
                body.update(res)
                self._json(200, body)
                return
            if path == "/api/kb/neighbors":
                ok, _ = self._require_auth()
                if not ok:
                    return
                qs = parse_qs(parts.query)
                term = (qs.get("term") or [""])[0].strip()
                try:
                    top_k = max(1, min(20, int((qs.get("top") or ["8"])[0])))
                except ValueError:
                    top_k = 8
                res = _kb.term_neighbors(term, top_k=top_k)
                body = {"ok": True}
                body.update(res)
                self._json(200, body)
                return
            if path == "/api/cloud/status":
                ok, _ = self._require_auth()
                if not ok:
                    return
                self._json(200, {"ok": True, "cloud": cloud.status() if cloud is not None else {"connected": False}})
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

        # ------------------------------------------------------------ POST
        def _handle_auth(self, path: str) -> bool:
            """处理 /api/auth/*；返回是否已处理。"""
            if path not in ("/api/auth/register", "/api/auth/login", "/api/auth/logout"):
                return False
            if auth is None:
                self._error(400, "auth_disabled", "本服务未开启登录（--no-auth）")
                return True
            got = self._read_json()
            if got is None:
                return True
            _, obj = got
            obj = obj or {}
            try:
                if path == "/api/auth/logout":
                    done = auth.logout(self._token())
                    self._json(200, {"ok": True, "logged_out": done})
                    return True
                username = str(obj.get("username") or "")
                password = str(obj.get("password") or "")
                if path == "/api/auth/register":
                    res = auth.register(username, password, client=self._client())
                    status = 200
                else:
                    res = auth.login(username, password, client=self._client())
                    status = 200
                res = dict(res)
                res["ok"] = True
                self._json(status, res)
            except AuthError as exc:
                st = {"invalid_credentials": 401, "locked": 429,
                      "username_taken": 409, "bad_username": 400, "weak_password": 400}.get(exc.code, 400)
                if exc.code == "locked":
                    self._error(st, exc.code, exc.message, retry_after=exc.retry_after)
                else:
                    self._error(st, exc.code, exc.message)
            return True

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            if self._handle_auth(path):
                return

            if path == "/api/cloud/connect":
                # 先读完（有上限的）请求体再鉴权：边写边被 401 关连接会让客户端收到连接重置
                got = self._read_json()
                if got is None:
                    return
                ok, _ = self._require_auth()
                if not ok:
                    return
                _, obj = got
                obj = obj or {}
                conn = cloud if cloud is not None else CloudConnector()
                try:
                    st = conn.connect(str(obj.get("username") or ""),
                                      str(obj.get("token") or ""),
                                      str(obj.get("repo") or "") or None)
                except CloudError as exc:
                    self._error(_CLOUD_HTTP_STATUS.get(exc.code, 502), exc.code, exc.message)
                    return
                self._json(200, {"ok": True, "cloud": st})
                return

            if path == "/api/cloud/disconnect":
                got = self._read_json()
                if got is None:
                    return
                ok, _ = self._require_auth()
                if not ok:
                    return
                st = cloud.disconnect() if cloud is not None else {"connected": False}
                self._json(200, {"ok": True, "cloud": st})
                return

            if path != "/api/ask":
                self._json(404, {"ok": False, "error": {
                    "code": "not_found", "message": f"没有这个路径：{path}"}})
                return
            got = self._read_json()
            if got is None:
                return
            ok, _ = self._require_auth()
            if not ok:
                return
            text, req_obj = got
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
                index_path: Path | None = None, require_auth: bool = False,
                auth: AuthStore | None = None, cloud: CloudConnector | None = None,
                users_path: str | Path | None = None,
                token_ttl: int = TOKEN_TTL_SECONDS) -> ThreadingHTTPServer:
    """建一个（未启动的）本机接口服务器。`port=0` 让系统挑空闲端口（测试用）。

    require_auth=True 或传入 auth 时开启登录；默认不开启，保持旧调用方兼容。
    """
    store = sessions if sessions is not None else SessionStore()
    lock = threading.Lock()
    idx = index_path if index_path is not None else (DEFAULT_INDEX if page else None)
    auth_store = auth
    if auth_store is None and require_auth:
        auth_store = AuthStore(users_path if users_path is not None else DEFAULT_USERS_PATH,
                               ttl_seconds=token_ttl)
    cloud_conn = cloud if cloud is not None else CloudConnector()
    server = _LocalServer((host, port), _make_handler(store, lock, idx, auth_store, cloud_conn))
    server.store = store  # 暴露给测试 / 调用方查会话
    server.auth = auth_store
    server.cloud = cloud_conn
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
    ap.add_argument("--auth", action=argparse.BooleanOptionalAction, default=True,
                    help="开启本机账号登录（默认开启；--no-auth 关闭）")
    ap.add_argument("--users", default=str(DEFAULT_USERS_PATH),
                    help=f"账号文件（默认 {DEFAULT_USERS_PATH}，只存密码哈希）")
    ap.add_argument("--token-ttl", type=int, default=TOKEN_TTL_SECONDS,
                    help=f"登录令牌有效期秒数（默认 {TOKEN_TTL_SECONDS}）")
    args = ap.parse_args(argv)
    try:
        sessions = SessionStore(max_sessions=args.max_sessions, ttl_seconds=args.session_ttl)
        server = make_server(args.host, args.port, page=not args.no_page, sessions=sessions,
                             require_auth=args.auth, users_path=args.users, token_ttl=args.token_ttl)
    except (OSError, ValueError) as exc:
        print(f"[tfm-local] 起不来（{args.host}:{args.port}）：{exc}\n"
              f"            端口被占用时换一个：python -m tfm.serve.http --port 8766",
              flush=True)
        return 2
    host, port = server.server_address[:2]
    print(f"[tfm-local] 接口已启动：http://{host}:{port}/   （Ctrl+C 停）", flush=True)
    if args.auth:
        n_users = len(server.auth._users) if server.auth else 0  # noqa: SLF001
        print(f"[tfm-local] 登录：已开启（本机账号 {n_users} 个；首次打开页面点「注册」创建账号）",
              flush=True)
    else:
        print("[tfm-local] 登录：已关闭（--no-auth，仅建议本机单用户临时使用）", flush=True)
    print("[tfm-local] 页面：打开上面的地址 → 登录 → 页签「问一句」；接口：GET /api/health  POST /api/ask",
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