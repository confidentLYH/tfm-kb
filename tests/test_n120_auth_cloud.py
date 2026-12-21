"""N122：GitHub 云端账号（预置管理员 + GitHub PAT 登录 + 注册开关/审核/通知）与 GitHub 云端接口。

N120 的「本机自由注册」已按用户要求撤掉：账号绑定 GitHub 身份，登录后可读取该 GitHub
账号名下的云端内容；公开注册默认关闭，由管理员在后台开启并审核。
"""

from __future__ import annotations

import base64
import hashlib
import json
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "client") not in sys.path:
    sys.path.insert(0, str(ROOT / "client"))

from tfm.serve.auth import AccountStore, AuthError, hash_password, verify_password  # noqa: E402
from tfm.serve.cloud import CloudConnector, CloudError, contract  # noqa: E402
from tfm.serve.http import make_server  # noqa: E402

PW = "Traffic#2026"
GH_PAT = "ghp_" + "A" * 36


class _Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def _req(base: str, method: str, path: str, obj=None, token: str | None = None):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8") if obj is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


class _FakeGH:
    """GitHub API / Pages 替身：记录每个请求 URL 与头，按配置返回。"""

    def __init__(self, *, user="alice", user_status=200, repo_status=200, pages_ok=True,
                 contents_ok=True, raise_net=False):
        self.user, self.user_status, self.repo_status = user, user_status, repo_status
        self.pages_ok, self.contents_ok, self.raise_net = pages_ok, contents_ok, raise_net
        self.calls: list[tuple[str, dict]] = []
        self.file_bodies = {
            "data/meta.json": json.dumps({"schema": "tfm-meta/1", "counts": {"clauses": 263, "predicates": 18}},
                                         ensure_ascii=False).encode("utf-8"),
        }
        files = {"standards": {"path": "data/standards.json", "bytes": 10, "rows": 3, "sha256": "0" * 64}}
        for rel, body in self.file_bodies.items():
            files["meta"] = {"path": rel, "bytes": len(body), "rows": 1,
                             "sha256": hashlib.sha256(body).hexdigest()}
        self.manifest = {"schema": "tfm-web/1", "generated_at": "2026-12-21T10:00:00+08:00",
                         "entry": "index.html", "files": files}

    def __call__(self, url, headers=None):
        self.calls.append((url, dict(headers or {})))
        if self.raise_net:
            raise OSError("network down")
        if url.endswith("/user"):
            return self.user_status, json.dumps({"login": self.user}).encode("utf-8")
        if url.endswith("/repos/confidentLYH/tfm-kb"):
            if self.repo_status == 200:
                return 200, json.dumps({"full_name": "confidentLYH/tfm-kb", "private": False}).encode("utf-8")
            return self.repo_status, b"{}"
        if url.endswith("/data/manifest.json"):
            if self.pages_ok:
                return 200, json.dumps(self.manifest).encode("utf-8")
            return 404, b"{}"
        for rel, body in self.file_bodies.items():
            if url.endswith("/" + rel):
                return 200, body
        if "/contents/" in url:
            if self.contents_ok:
                b = base64.b64encode(json.dumps(self.manifest).encode("utf-8")).decode("ascii")
                return 200, json.dumps({"encoding": "base64", "content": b}).encode("utf-8")
            return 404, b"{}"
        return 404, b"{}"


class _Server:
    def __init__(self, tmp_path, *, cloud=None, client_ip="127.0.0.1", server_token=None):
        self.clock = _Clock()
        self.store = AccountStore(tmp_path / "accounts.json", iterations=1200, max_fails=3,
                                  lock_seconds=60, ttl_seconds=3600, now=self.clock)
        self.server = make_server("127.0.0.1", 0, page=False, auth=self.store,
                                  cloud=cloud or CloudConnector(fetch=_FakeGH()),
                                  server_token_provider=(lambda: server_token) if server_token else None)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


# ============================================================ 1. 认证核心
class TestAccountStore:
    def test_hash_is_salted_and_verifiable(self):
        a, b = hash_password("same-password", iterations=500), hash_password("same-password", iterations=500)
        assert a != b and a.startswith("pbkdf2_sha256$500$")
        assert verify_password("same-password", a) and not verify_password("wrong", a)
        assert not verify_password("x", "garbage")

    def test_preset_owner_login_by_github_or_email_alias_and_file_has_no_plaintext(self, tmp_path):
        st = AccountStore(tmp_path / "accounts.json", iterations=1200)
        owner = st.ensure_owner("confidentLYH", ("1436779982@qq.com",), PW)
        assert owner["username"] == "confidentLYH" and owner["role"] == "owner"
        assert owner["status"] == "approved" and owner["github"] == "confidentLYH"
        raw = (tmp_path / "accounts.json").read_text(encoding="utf-8")
        assert PW not in raw and "pbkdf2_sha256$" in raw
        res = st.login("1436779982@qq.com", PW)
        assert res["username"] == "confidentLYH" and res["role"] == "owner" and res["token"]
        res2 = st.login("confidentlyh", PW)
        assert res2["username"] == "confidentLYH" and st.verify(res2["token"]) == "confidentLYH"
        assert st.owner_hint()["github"] == "confidentLYH"
        assert "1436779982@qq.com" in st.owner_hint()["aliases"]
        st.logout(res2["token"])
        assert st.verify(res2["token"]) is None
        with pytest.raises(AuthError) as e:
            st.login("confidentLYH", "wrong-password")
        assert e.value.code == "invalid_credentials"

    def test_local_password_login_cannot_create_new_account(self, tmp_path):
        st = AccountStore(tmp_path / "accounts.json", iterations=800)
        with pytest.raises(AuthError) as e:
            st.login("newbie01", PW)
        assert e.value.code == "invalid_credentials"

    def test_github_login_checks_bound_github_user(self, tmp_path):
        st = AccountStore(tmp_path / "accounts.json", iterations=800)
        st.ensure_owner("confidentLYH", ("1436779982@qq.com",), PW)
        res = st.login_github("1436779982@qq.com", "confidentLYH")
        assert res["username"] == "confidentLYH" and res["github"] == "confidentLYH"
        with pytest.raises(AuthError) as e:
            st.login_github("confidentLYH", "someone-else")
        assert e.value.code == "github_user_mismatch"

    def test_validation_rules(self, tmp_path):
        st = AccountStore(tmp_path / "u.json", iterations=800)
        for name in ("a", "has space", "x" * 30, ""):
            with pytest.raises(AuthError) as e:
                st.ensure_account(name, password=PW)
            assert e.value.code == "bad_username"
        with pytest.raises(AuthError) as e:
            st.ensure_account("okuser", password="short")
        assert e.value.code == "weak_password"

    def test_lockout_and_auto_unlock(self, tmp_path):
        clock = _Clock()
        st = AccountStore(tmp_path / "u.json", iterations=800, max_fails=3, lock_seconds=60, now=clock)
        st.ensure_owner("bob", (), PW)
        for _ in range(3):
            with pytest.raises(AuthError) as e:
                st.login("bob", "bad-password")
            assert e.value.code == "invalid_credentials"
        with pytest.raises(AuthError) as e:
            st.login("bob", PW)  # 正确密码也被锁
        assert e.value.code == "locked" and e.value.retry_after >= 1
        clock.t += 61
        assert st.login("bob", PW)["token"]

    def test_token_expiry_and_password_change(self, tmp_path):
        clock = _Clock()
        st = AccountStore(tmp_path / "u.json", iterations=800, ttl_seconds=100, now=clock)
        st.ensure_owner("carol", (), PW)
        r = st.login("carol", PW)
        assert st.verify(r["token"]) == "carol"
        st.set_password("carol", "NewPass#2026", old_password=PW)
        assert st.verify(r["token"]) is None
        r2 = st.login("carol", "NewPass#2026")
        clock.t += 101
        assert st.verify(r2["token"]) is None

    def test_unknown_user_message_does_not_leak(self, tmp_path):
        st = AccountStore(tmp_path / "u.json", iterations=800)
        st.ensure_owner("dave", (), PW)
        with pytest.raises(AuthError) as e1:
            st.login("dave", "bad-password")
        with pytest.raises(AuthError) as e2:
            st.login("nobody", "bad-password")
        assert (e1.value.code, e1.value.message) == (e2.value.code, e2.value.message)

    def test_registration_closed_by_default(self, tmp_path):
        st = AccountStore(tmp_path / "u.json", iterations=800)
        assert st.registration_mode() == "closed"
        with pytest.raises(AuthError) as e:
            st.register_pending("newcomer")
        assert e.value.code == "registration_closed" and "尚未开放" in e.value.message
        assert not st.inbox()

    def test_registration_open_records_and_notifies_then_admin_decides(self, tmp_path):
        sent: list[tuple[str, dict]] = []
        st = AccountStore(tmp_path / "u.json", iterations=800,
                          webhook_sender=lambda url, payload: (sent.append((url, payload)) or {"ok": True}))
        st.ensure_owner()
        st.set_policy(registration="open", webhook_url="https://example.invalid/hook")
        out = st.register_pending("newcomer", note="想用来查论文", client="10.0.0.8", repo="confidentLYH/tfm-kb")
        reg = out["registration"]
        assert not out["duplicate"] and reg["status"] == "pending" and reg["github"] == "newcomer"
        assert out["session"]["account_status"] == "pending"
        assert st.pending_count() == 1
        # 写入后台文件 + 通知队列 + Webhook
        saved = json.loads((tmp_path / "u.json").read_text(encoding="utf-8"))
        assert saved["registrations"][0]["github"] == "newcomer"
        assert saved["accounts"]["newcomer"]["status"] == "pending"
        inbox = st.inbox()
        assert inbox and inbox[-1]["type"] == "registration_submitted"
        assert inbox[-1]["delivery"]["webhook"] == "ok" and inbox[-1]["delivery"]["channel"] == "inbox"
        assert (tmp_path / "admin_inbox.jsonl").is_file()
        assert len(sent) == 1 and sent[0][1]["github"] == "newcomer"
        # 重复申请幂等：不重复建记录、不重复通知
        dup = st.register_pending("newcomer")
        assert dup["duplicate"] is True and st.pending_count() == 1 and len(sent) == 1
        # 待审核账号不能登录（github 路径）
        with pytest.raises(AuthError) as e:
            st.login_github("newcomer", "newcomer")
        assert e.value.code == "pending_approval"
        # 管理员通过
        decided = st.decide(reg["id"], "approve", actor="confidentLYH")
        assert decided["registration"]["status"] == "approved"
        assert decided["account"]["status"] == "approved" and st.pending_count() == 0
        assert st.inbox()[-1]["type"] == "registration_approved"
        assert st.login_github("newcomer", "newcomer")["username"] == "newcomer"
        with pytest.raises(AuthError) as e2:
            st.decide(reg["id"], "reject", actor="confidentLYH")
        assert e2.value.code == "already_decided"

    def test_rejected_registration_cannot_login(self, tmp_path):
        st = AccountStore(tmp_path / "u.json", iterations=800,
                          webhook_sender=lambda url, payload: {"ok": False, "status": 500})
        st.set_policy(registration="open", webhook_url="https://example.invalid/hook")
        out = st.register_pending("spammer")
        rec = st.decide(out["registration"]["id"], "reject", actor="owner")
        assert rec["account"]["status"] == "rejected"
        assert st.inbox()[-1]["delivery"]["webhook"] == "failed"
        with pytest.raises(AuthError) as e:
            st.login_github("spammer", "spammer")
        assert e.value.code == "registration_rejected"


# ============================================================ 2. 本机接口鉴权
class TestHttpAuth:
    def test_ask_and_materials_require_login_and_preset_owner_works(self, tmp_path):
        s = _Server(tmp_path, server_token="ghp_localtoken_for_autoconnect")
        try:
            s.store.ensure_owner("confidentLYH", ("1436779982@qq.com",), PW)
            # 让自动连云端用的替身 GitHub 把客户端当成 confidentLYH
            s.server.cloud._fetch = _FakeGH(user="confidentLYH")  # noqa: SLF001
            st, j = _req(s.base, "GET", "/api/health")
            assert st == 200 and j["ok"] and j["auth_required"] is True
            st, j = _req(s.base, "GET", "/api/auth/status")
            assert st == 200 and j["auth_required"] and j["has_users"] and not j["logged_in"]
            assert j["registration_mode"] == "closed"
            assert j["owner"]["github"] == "confidentLYH"
            assert "1436779982@qq.com" in j["owner"]["aliases"]

            st, j = _req(s.base, "POST", "/api/ask", {"question": "什么是服务水平"})
            assert st == 401 and j["error"]["code"] == "unauthorized"
            st, j = _req(s.base, "GET", "/api/materials?q=" + urllib.parse.quote("交通"))
            assert st == 401

            # 预置管理员用别名 + 本机密码登录：不触网也成功，并自动用本机 GitHub 身份连上云端
            st, j = _req(s.base, "POST", "/api/auth/login",
                         {"username": "1436779982@qq.com", "password": PW})
            assert st == 200 and j["ok"] and j["token"] and j["username"] == "confidentLYH"
            assert j["role"] == "owner" and j["account_status"] == "approved"
            assert j["cloud"]["connected"] is True and j["cloud"]["user"] == "confidentLYH"
            assert j["cloud"]["manifest"]["files"] == 2
            tok = j["token"]
            assert PW not in json.dumps(j, ensure_ascii=False) and "ghp_localtoken" not in json.dumps(j)

            st, j = _req(s.base, "GET", "/api/auth/status", token=tok)
            assert j["logged_in"] and j["username"] == "confidentLYH" and j["role"] == "owner"
            assert j["has_users"] and j["cloud"]["connected"] is True
            assert "pending_registrations" in j

            st, j = _req(s.base, "POST", "/api/ask",
                         {"question": "BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗"},
                         token=tok)
            assert st == 200 and j["ok"] and j["response"]["answer"]
            st, j = _req(s.base, "GET", "/api/materials?q=" + urllib.parse.quote("交通语义"), token=tok)
            assert st == 200 and j["ok"]

            # 退出后令牌立即失效
            st, j = _req(s.base, "POST", "/api/auth/logout", {}, token=tok)
            assert st == 200 and j["logged_out"] is True
            st, j = _req(s.base, "POST", "/api/ask", {"question": "什么是服务水平"}, token=tok)
            assert st == 401
        finally:
            s.close()

    def test_github_token_login_connects_cloud_and_no_local_free_registration(self, tmp_path):
        fake = _FakeGH(user="confidentLYH")
        s = _Server(tmp_path, cloud=CloudConnector(fetch=fake))
        try:
            s.store.ensure_owner("confidentLYH", ("1436779982@qq.com",), PW)
            # 1) 直接输入 GitHub 用户名 + PAT 登录：向 GitHub 校验令牌并自动连上云端
            st, j = _req(s.base, "POST", "/api/auth/login",
                         {"username": "confidentLYH", "password": GH_PAT})
            assert st == 200 and j["ok"] and j["role"] == "owner"
            assert j["account_status"] == "approved" and j["github"] == "confidentLYH"
            assert j["cloud"]["connected"] and j["cloud"]["user"] == "confidentLYH"
            assert j["cloud"]["source"] == "pages" and j["cloud"]["manifest"]["files"] == 2
            dumped = json.dumps(j, ensure_ascii=False)
            assert GH_PAT not in dumped
            tok = j["token"]
            st, j2 = _req(s.base, "GET", "/api/cloud/status", token=tok)
            assert st == 200 and j2["cloud"]["connected"] and GH_PAT not in json.dumps(j2)
            # PAT 不落盘：账号文件里没有令牌明文
            assert GH_PAT not in (tmp_path / "accounts.json").read_text(encoding="utf-8")

            # 2) 未知 GitHub 账号 + PAT：注册关闭 → 403 registration_closed，不会“本地随便注册”
            fake.alice = "alice"
            st, j = _req(s.base, "POST", "/api/auth/login", {"username": "alice", "password": GH_PAT})
            assert st == 403 and j["error"]["code"] == "registration_closed"
            assert "尚未开放" in j["error"]["message"] and s.store.find("alice") is None

            # 3) 注册接口用普通密码 → 400 github_token_required（本地密码注册已撤掉）
            st, j = _req(s.base, "POST", "/api/auth/register", {"username": "alice", "password": PW})
            assert st == 400 and j["error"]["code"] == "github_token_required"
            # 注册接口用 PAT 但注册未开放 → 403 registration_closed
            st, j = _req(s.base, "POST", "/api/auth/register", {"username": "alice", "password": GH_PAT})
            assert st == 403 and j["error"]["code"] == "registration_closed"
            assert s.store.find("alice") is None
        finally:
            s.close()

    def test_login_failures_lockout_and_wrong_github_token(self, tmp_path):
        fake = _FakeGH(user="confidentLYH", user_status=401)
        s = _Server(tmp_path, cloud=CloudConnector(fetch=fake))
        try:
            s.store.ensure_owner("confidentLYH", ("1436779982@qq.com",), PW)
            st, j = _req(s.base, "POST", "/api/auth/login",
                         {"username": "confidentLYH", "password": "bad-password"})
            assert st == 401 and j["error"]["code"] == "invalid_credentials"
            for _ in range(2):
                _req(s.base, "POST", "/api/auth/login", {"username": "confidentLYH", "password": "bad-password"})
            st, j = _req(s.base, "POST", "/api/auth/login", {"username": "confidentLYH", "password": PW})
            assert st == 429 and j["error"]["code"] == "locked" and j["error"]["retry_after"] >= 1
            s.clock.t += 61
            # 错误/过期 PAT：GitHub 返回 401 → 401 github_unauthorized，且计入失败次数
            st, j = _req(s.base, "POST", "/api/auth/login",
                         {"username": "confidentLYH", "password": GH_PAT})
            assert st == 401 and j["error"]["code"] == "github_unauthorized"
            assert GH_PAT not in json.dumps(j, ensure_ascii=False)
            st, j = _req(s.base, "POST", "/api/auth/login", {"username": "confidentLYH", "password": PW})
            assert st == 200 and j["token"] and PW not in json.dumps(j) and "pbkdf2" not in json.dumps(j)
        finally:
            s.close()

    def test_static_page_and_contract_are_public(self, tmp_path):
        s = _Server(tmp_path)
        try:
            st, j = _req(s.base, "GET", "/api/contract")
            assert st == 200 and j["schema"] == "tfm-api/1"
            assert j["version"] == "N123"
            paths = {e["path"] for e in j["endpoints"]}
            assert {"/api/auth/login", "/api/auth/register", "/api/ask", "/api/cloud/connect",
                    "/api/cloud/file?path=data/meta.json", "/api/admin/registrations",
                    "/api/admin/registration-policy", "/api/admin/notifications"} <= paths
            assert j["auth"]["type"] == "bearer" and "GitHub" in j["auth"]["note"]
        finally:
            s.close()

    def test_server_client_logs_in_then_asks(self, tmp_path):
        import tfm_client
        s = _Server(tmp_path)
        try:
            s.store.ensure_account("enterprise1", password=PW)
            c = tfm_client.ServerClient(s.base)
            with pytest.raises(tfm_client.KBError):
                c.login("enterprise1", "wrong-password")
            info = c.login("enterprise1", PW)
            assert info["username"] == "enterprise1"
            env = c.ask("BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗")
            assert env["ok"] and env["response"]["answer"]
            c2 = tfm_client.ServerClient(s.base)
            with pytest.raises(tfm_client.KBError):
                c2.ask("什么是服务水平")  # 未登录
        finally:
            s.close()


# ============================================================ 3. GitHub 云端连接
class TestCloudConnector:
    def test_connect_reads_pages_manifest_without_leaking_token(self):
        f = _FakeGH()
        c = CloudConnector(fetch=f, repo="confidentLYH/tfm-kb")
        st = c.connect("Alice", "ghp_secret_token", "confidentLYH/tfm-kb")
        assert st["connected"] and st["user"] == "alice" and st["repo"] == "confidentLYH/tfm-kb"
        assert st["source"] == "pages" and st["manifest"]["files"] == 2
        dumped = json.dumps(st, ensure_ascii=False)
        assert "ghp_secret_token" not in dumped
        assert c.status() == st
        # /user 与 /repos 带 Bearer；Pages 请求不带令牌
        assert f.calls[0][1].get("Authorization") == "Bearer ghp_secret_token"
        pages_calls = [h for u, h in f.calls if u.endswith("/data/manifest.json")]
        assert pages_calls and all("Authorization" not in h for h in pages_calls)

    def test_error_mapping(self):
        with pytest.raises(CloudError) as e:
            CloudConnector(fetch=_FakeGH()).connect("", "tok")
        assert e.value.code == "missing_credentials"
        with pytest.raises(CloudError) as e:
            CloudConnector(fetch=_FakeGH(user_status=401)).connect("alice", "bad")
        assert e.value.code == "github_unauthorized"
        with pytest.raises(CloudError) as e:
            CloudConnector(fetch=_FakeGH(user="someoneelse")).connect("alice", "tok")
        assert e.value.code == "github_user_mismatch"
        with pytest.raises(CloudError) as e:
            CloudConnector(fetch=_FakeGH(repo_status=404)).connect("alice", "tok")
        assert e.value.code == "repo_not_found"
        with pytest.raises(CloudError) as e:
            CloudConnector(fetch=_FakeGH(raise_net=True)).connect("alice", "tok")
        assert e.value.code == "github_unreachable"

    def test_private_repo_falls_back_to_api_contents(self):
        f = _FakeGH(pages_ok=False, contents_ok=True)
        st = CloudConnector(fetch=f).connect("alice", "tok", "confidentLYH/tfm-kb")
        assert st["connected"] and st["source"] == "github_api" and st["manifest"]["files"] == 2
        assert any("/contents/web/data/manifest.json" in u for u, _ in f.calls)

    def test_http_cloud_routes_require_auth_and_keep_token_out_of_status(self, tmp_path):
        fake = _FakeGH()
        s = _Server(tmp_path, cloud=CloudConnector(fetch=fake))
        try:
            st, j = _req(s.base, "POST", "/api/cloud/connect", {"username": "alice", "token": "ghp_secret"})
            assert st == 401
            s.store.ensure_account("alice", password=PW)
            tok = s.store.login("alice", PW)["token"]
            st, j = _req(s.base, "POST", "/api/cloud/connect",
                         {"username": "alice", "token": "ghp_secret"}, token=tok)
            assert st == 200 and j["cloud"]["connected"] and j["cloud"]["manifest"]["files"] == 2
            assert "ghp_secret" not in json.dumps(j, ensure_ascii=False)
            st, j = _req(s.base, "GET", "/api/cloud/status", token=tok)
            assert st == 200 and j["cloud"]["connected"] and "ghp_secret" not in json.dumps(j)
            st, j = _req(s.base, "POST", "/api/cloud/disconnect", {}, token=tok)
            assert j["cloud"]["connected"] is False
            # 错误码透传：401
            s.server.cloud._fetch = _FakeGH(user_status=401)  # noqa: SLF001
            st, j = _req(s.base, "POST", "/api/cloud/connect",
                         {"username": "alice", "token": "wrong"}, token=tok)
            assert st == 401 and j["error"]["code"] == "github_unauthorized"
        finally:
            s.close()

    def test_token_is_not_persisted_on_disk(self, tmp_path):
        f = _FakeGH()
        c = CloudConnector(fetch=f)
        c.connect("alice", "ghp_only_in_memory")
        assert all("ghp_only_in_memory" not in p.read_text(encoding="utf-8", errors="ignore")
                   for p in tmp_path.rglob("*") if p.is_file())
        assert "ghp_only_in_memory" not in json.dumps(c.status())


# ============================================================ 4. 静态接口与页面
class TestPublishedContractAndPage:
    def test_contract_exported_and_hashed_in_manifest(self):
        api_p = ROOT / "web" / "api.json"
        mf_p = ROOT / "web" / "data" / "manifest.json"
        assert api_p.is_file() and mf_p.is_file(), "先运行 python tools/export_web.py"
        api = json.loads(api_p.read_text(encoding="utf-8"))
        assert api["schema"] == "tfm-api/1" and api["version"] == "N123"
        assert api == contract()
        mf = json.loads(mf_p.read_text(encoding="utf-8"))
        import hashlib
        assert mf["api"]["sha256"] == hashlib.sha256(api_p.read_bytes()).hexdigest()
        # 清单 files 里每份 sha256 都必须和磁盘一致（含后写入的 meta.json）
        for _k, info in mf["files"].items():
            got = hashlib.sha256((ROOT / "web" / info["path"]).read_bytes()).hexdigest()
            assert got == info["sha256"], f"manifest sha 不一致：{info['path']}"
        assert mf["github"]["pages_base"].startswith("https://confidentLYH.github.io/")

    def test_kb_exports(self):
        import hashlib
        t_p = ROOT / "web" / "data" / "kb_terms.json"
        e_p = ROOT / "web" / "data" / "kb_embeddings.json"
        mf = json.loads((ROOT / "web" / "data" / "manifest.json").read_text(encoding="utf-8"))
        t = json.loads(t_p.read_text(encoding="utf-8"))
        assert t["n"] == len(t["items"]) == 421
        assert mf["kb"]["terms"]["sha256"] == hashlib.sha256(t_p.read_bytes()).hexdigest()
        e = json.loads(e_p.read_text(encoding="utf-8"))
        assert e["config"]["dim"] == 128 and len(e["terms"]) == 422
        assert mf["kb"]["embeddings"]["sha256"] == hashlib.sha256(e_p.read_bytes()).hexdigest()
        meta = json.loads((ROOT / "web" / "data" / "meta.json").read_text(encoding="utf-8"))
        assert meta["counts"]["kb_terms"] == 421 and meta["kb"]["embed_terms"] == 422

    def test_template_and_exported_page_have_login_gate_and_cloud_card(self):
        tpl = (ROOT / "tools" / "web_template.html").read_text(encoding="utf-8")
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        for marker in ('id="authGate"', 'id="authLogin"', 'id="authRegister"', 'id="authPass"',
                       'id="hLogout"', 'id="cloudConnect"', 'id="cloudToken"', 'id="cloudState"',
                       'id="cloudFileBtn"', 'id="adminBox"', 'id="adminRegs"', 'id="authPolicy"',
                       "/api/auth/login", "/api/auth/status", "/api/cloud/connect", "/api/cloud/file",
                       "/api/admin/registrations", "Authorization", "authHeaders", "cloudRender"):
            assert marker in tpl, f"模板缺 {marker}"
            assert marker in html, f"导出页缺 {marker}（跑 tools/export_web.py）"
        # 本地自由注册的旧文案不能再出现：登录门只说 GitHub 云端账号
        assert "注册并登录" not in tpl.split("function askLogHtml")[0] or "本机账号" not in tpl
        # 令牌只放 sessionStorage，不进 localStorage
        assert "sessionStorage.setItem" in tpl and "localStorage" not in tpl