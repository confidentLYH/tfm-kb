"""N122：GitHub 云端账号——预置管理员、注册开关/审核/管理员通知、云端文件读取。

和 N120 的区别：不再允许在登录门里「本地随便注册」，任何账号都必须绑定 GitHub 身份；
预置管理员账号可立即使用；公开注册默认关闭，管理员开启后申请进后台并通知管理员。
"""

from __future__ import annotations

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

from tfm.serve.auth import (OWNER_ALIASES, OWNER_GITHUB, AccountStore, AuthError,  # noqa: E402
                            cli_main, is_github_token)
from tfm.serve.cloud import CloudConnector, contract  # noqa: E402
from tfm.serve.http import make_server  # noqa: E402

from test_n120_auth_cloud import GH_PAT, PW, _Clock, _FakeGH, _req  # noqa: E402

ALICE_PAT = "ghp_" + "B" * 36
BOB_PAT = "ghp_" + "C" * 36


class _MultiGH:
    """按 token 区分 GitHub 用户：confidentLYH / alice / bob。"""

    def __init__(self):
        self.tokens = {GH_PAT: "confidentLYH", ALICE_PAT: "alice", BOB_PAT: "bob"}
        self.files = _FakeGH()

    def __call__(self, url, headers=None):
        auth = (headers or {}).get("Authorization") or (headers or {}).get("authorization") or ""
        tok = auth.replace("Bearer ", "").strip() if isinstance(auth, str) else ""
        if url.endswith("/user"):
            login = self.tokens.get(tok)
            if not login:
                return 401, b'{"message":"Bad credentials"}'
            return 200, json.dumps({"login": login}).encode("utf-8")
        if url.endswith("/repos/confidentLYH/tfm-kb"):
            return 200, json.dumps({"full_name": "confidentLYH/tfm-kb", "private": False}).encode("utf-8")
        return self.files(url, headers)


class _Srv:
    def __init__(self, tmp_path, *, server_token=None, webhook_sender=None):
        self.clock = _Clock()
        self.sent: list[dict] = []
        self.store = AccountStore(
            tmp_path / "accounts.json", iterations=1200, max_fails=3, lock_seconds=60,
            ttl_seconds=3600, now=self.clock,
            webhook_sender=webhook_sender or (lambda url, payload: (self.sent.append(payload) or {"ok": True})))
        self.server = make_server("127.0.0.1", 0, page=False, auth=self.store,
                                  cloud=CloudConnector(fetch=_MultiGH()),
                                  server_token_provider=(lambda: server_token) if server_token else None)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture()
def srv(tmp_path):
    s = _Srv(tmp_path)
    s.store.ensure_owner(OWNER_GITHUB, OWNER_ALIASES, PW)
    yield s
    s.close()


def _owner_login(s: _Srv) -> str:
    st, j = _req(s.base, "POST", "/api/auth/login", {"username": "confidentLYH", "password": GH_PAT})
    assert st == 200 and j["token"], j
    return j["token"]


# ============================================================ 1. 登录模型
class TestLoginModel:
    def test_token_prefix_detection(self):
        assert is_github_token(GH_PAT) and is_github_token("github_pat_11ABCDEFG_xyz")
        assert not is_github_token("Traffic#2026") and not is_github_token("ghp_short")

    def test_owner_logs_in_with_github_pat_and_cloud_is_connected(self, srv):
        st, j = _req(srv.base, "POST", "/api/auth/login",
                     {"username": "confidentLYH", "password": GH_PAT})
        assert st == 200 and j["ok"]
        assert j["username"] == "confidentLYH" and j["role"] == "owner"
        assert j["account_status"] == "approved" and j["github"] == "confidentLYH"
        assert j["cloud"]["connected"] is True and j["cloud"]["user"] == "confidentLYH"
        assert j["cloud"]["repo"] == "confidentLYH/tfm-kb"
        assert j["cloud"]["files_verifiable"] == 2
        assert GH_PAT not in json.dumps(j, ensure_ascii=False)

    def test_owner_logs_in_with_email_alias_and_pat(self, srv):
        st, j = _req(srv.base, "POST", "/api/auth/login",
                     {"username": "1436779982@qq.com", "password": GH_PAT})
        assert st == 200 and j["username"] == "confidentLYH"

    def test_pat_must_match_bound_github_account(self, srv):
        # alice 的 PAT 拿来说自己是 confidentLYH → 401 github_user_mismatch
        st, j = _req(srv.base, "POST", "/api/auth/login",
                     {"username": "confidentLYH", "password": ALICE_PAT})
        assert st == 401 and j["error"]["code"] == "github_user_mismatch"

    def test_old_local_login_now_requires_registered_owner(self, srv):
        # 截图里的 1436779982@qq.com + 随便一个本机密码：不匹配就 401，且说明新用户走 GitHub
        st, j = _req(srv.base, "POST", "/api/auth/login",
                     {"username": "1436779982@qq.com", "password": "whatever-local-password"})
        assert st == 401 and j["error"]["code"] == "invalid_credentials"
        assert "GitHub" in j["error"]["message"]


# ============================================================ 2. 注册开关与管理员审核
class TestRegistrationWorkflow:
    def test_registration_closed_rejects_without_creating_account(self, srv):
        st, j = _req(srv.base, "POST", "/api/auth/register",
                     {"username": "alice", "password": ALICE_PAT})
        assert st == 403 and j["error"]["code"] == "registration_closed"
        assert srv.store.find("alice") is None
        st, j = _req(srv.base, "POST", "/api/auth/login", {"username": "alice", "password": ALICE_PAT})
        assert st == 403 and j["error"]["code"] == "registration_closed" and srv.store.find("alice") is None

    def test_open_registration_pending_recorded_notified_then_approved(self, srv):
        owner = _owner_login(srv)
        # 管理员开启公开注册（非管理员不行）
        st, j = _req(srv.base, "POST", "/api/admin/registration-policy", {"registration": "open"})
        assert st == 401
        # 先登录一个普通成员，确认其无权改注册开关
        srv.store.ensure_account("member1", password=PW, role="member")
        st, mj = _req(srv.base, "POST", "/api/auth/login", {"username": "member1", "password": PW})
        assert st == 200
        st, j = _req(srv.base, "POST", "/api/admin/registration-policy", {"registration": "open"},
                     token=mj["token"])
        assert st == 403 and j["error"]["code"] == "forbidden"
        st, j = _req(srv.base, "POST", "/api/admin/registration-policy",
                     {"registration": "open", "webhook_url": "https://example.invalid/admin-hook"}, token=owner)
        assert st == 200 and j["registration_mode"] == "open"
        assert srv.store.policy()["webhook_url"] == "https://example.invalid/admin-hook"

        # 现在登录门也显示开放；alice 用 GitHub 用户名 + PAT 申请注册
        st, j = _req(srv.base, "GET", "/api/auth/status")
        assert j["registration_mode"] == "open"
        st, reg = _req(srv.base, "POST", "/api/auth/register",
                       {"username": "alice", "password": ALICE_PAT, "note": "交通专业学生，想查论文"})
        assert st == 200 and reg["ok"] and reg["account_status"] == "pending"
        assert reg["message"].startswith("注册申请已提交")
        assert reg["registration"]["github"] == "alice" and reg["registration"]["status"] == "pending"
        alice_pending_tok = reg["token"]
        # 后台记录：accounts.json + 通知队列 + Webhook
        saved = json.loads((srv.store.path).read_text(encoding="utf-8"))
        assert saved["accounts"]["alice"]["status"] == "pending"
        assert saved["registrations"][-1]["note"] == "交通专业学生，想查论文"
        inbox = srv.store.inbox()
        assert inbox[-1]["type"] == "registration_submitted" and inbox[-1]["delivery"]["webhook"] == "ok"
        assert srv.sent and srv.sent[-1]["registration_id"] == reg["registration"]["id"]
        # 审核前：令牌可用来看状态，但不能提问/读云端
        st, sj = _req(srv.base, "GET", "/api/auth/status", token=alice_pending_tok)
        assert st == 200 and sj["logged_in"] and sj["account_status"] == "pending" and sj["role"] == "member"
        assert "pending_registrations" not in sj
        st, aj = _req(srv.base, "POST", "/api/ask", {"question": "什么是服务水平"},
                      token=alice_pending_tok)
        assert st == 403 and aj["error"]["code"] == "pending_approval"
        st, aj = _req(srv.base, "GET", "/api/kb/search?q=" + urllib.parse.quote("前向链接"),
                      token=alice_pending_tok)
        assert st == 403
        st, aj = _req(srv.base, "GET", "/api/cloud/file?path=data/meta.json", token=alice_pending_tok)
        assert st == 403
        # 普通成员不能看管理员列表
        st, j = _req(srv.base, "GET", "/api/admin/registrations", token=mj["token"])
        assert st == 403 and j["error"]["code"] == "forbidden"
        # 管理员看到待审核列表与通知
        st, j = _req(srv.base, "GET", "/api/admin/registrations?status=pending", token=owner)
        assert st == 200 and j["pending"] == 1 and j["registration_mode"] == "open"
        assert [r["github"] for r in j["registrations"]] == ["alice"]
        assert any(n["type"] == "registration_submitted" for n in j["notifications"])
        # 管理员通过
        rid = reg["registration"]["id"]
        st, j = _req(srv.base, "POST", f"/api/admin/registrations/{rid}/approve", {}, token=owner)
        assert st == 200 and j["registration"]["status"] == "approved" and j["pending"] == 0
        assert j["account"]["status"] == "approved" and j["registration"]["decided_by"] == "confidentLYH"
        # 通过后 alice 的旧令牌立即可用
        st, aj = _req(srv.base, "POST", "/api/ask", {"question": "什么是服务水平"},
                      token=alice_pending_tok)
        assert st == 200 and aj["ok"] and aj["response"]["answer"]
        # 重复审核 → 400 already_decided
        st, j = _req(srv.base, "POST", f"/api/admin/registrations/{rid}/approve", {}, token=owner)
        assert st == 400 and j["error"]["code"] == "already_decided"

    def test_reject_flow_and_relogin_after_approval(self, srv):
        owner = _owner_login(srv)
        _req(srv.base, "POST", "/api/admin/registration-policy", {"registration": "open"}, token=owner)
        st, reg = _req(srv.base, "POST", "/api/auth/register", {"username": "bob", "password": BOB_PAT})
        assert st == 200 and reg["registration"]["github"] == "bob"
        rid = reg["registration"]["id"]
        st, j = _req(srv.base, "POST", f"/api/admin/registrations/{rid}/reject", {}, token=owner)
        assert st == 200 and j["registration"]["status"] == "rejected"
        st, aj = _req(srv.base, "POST", "/api/ask", {"question": "什么是服务水平"}, token=reg["token"])
        assert st == 403 and aj["error"]["code"] == "registration_rejected"
        # 被拒绝后再次用 PAT 登录：403 registration_rejected（不重新自动建号）
        st, j = _req(srv.base, "POST", "/api/auth/login", {"username": "bob", "password": BOB_PAT})
        assert st == 403 and j["error"]["code"] == "registration_rejected"
        # 通知队列里同时有 submitted 与 rejected
        st, j = _req(srv.base, "GET", "/api/admin/notifications", token=owner)
        types = [n["type"] for n in j["notifications"]]
        assert "registration_submitted" in types and "registration_rejected" in types

    def test_register_requires_github_token_and_valid_github_login(self, srv):
        owner = _owner_login(srv)
        _req(srv.base, "POST", "/api/admin/registration-policy", {"registration": "open"}, token=owner)
        st, j = _req(srv.base, "POST", "/api/auth/register", {"username": "alice", "password": PW})
        assert st == 400 and j["error"]["code"] == "github_token_required"
        # 邮箱别名不能当 GitHub 用户名来申请
        st, j = _req(srv.base, "POST", "/api/auth/register",
                     {"username": "1436779982@qq.com", "password": ALICE_PAT})
        assert st == 400 and j["error"]["code"] == "bad_github_login"
        # 已经通过审核的账号重复注册 → 409 account_exists
        st, j = _req(srv.base, "POST", "/api/auth/register",
                     {"username": "confidentLYH", "password": GH_PAT})
        assert st == 409 and j["error"]["code"] == "account_exists"
        # 令牌属于 bob 却申请 alice → 401 github_user_mismatch
        st, j = _req(srv.base, "POST", "/api/auth/register", {"username": "alice", "password": BOB_PAT})
        assert st == 401 and j["error"]["code"] == "github_user_mismatch"

    def test_policy_validation_and_close_again(self, srv):
        owner = _owner_login(srv)
        st, j = _req(srv.base, "POST", "/api/admin/registration-policy", {"registration": "maybe"}, token=owner)
        assert st == 400 and j["error"]["code"] == "bad_mode"
        st, j = _req(srv.base, "GET", "/api/admin/registration-policy", token=owner)
        assert st == 200 and j["registration_mode"] == "closed"
        _req(srv.base, "POST", "/api/admin/registration-policy", {"registration": "open"}, token=owner)
        st, j = _req(srv.base, "POST", "/api/admin/registration-policy", {"registration": "closed"}, token=owner)
        assert st == 200 and j["registration_mode"] == "closed"
        st, j = _req(srv.base, "POST", "/api/auth/register", {"username": "alice", "password": ALICE_PAT})
        assert st == 403 and j["error"]["code"] == "registration_closed"


# ============================================================ 3. 读取 GitHub 云端内容
class TestCloudFileAccess:
    def test_owner_reads_manifest_registered_file_with_sha256_check(self, srv):
        owner = _owner_login(srv)
        st, j = _req(srv.base, "GET", "/api/cloud/file?path=" + urllib.parse.quote("data/meta.json"),
                     token=owner)
        assert st == 200 and j["ok"]
        cf = j["cloud_file"]
        assert cf["path"] == "data/meta.json" and cf["sha256_ok"] is True
        assert cf["json"]["counts"]["clauses"] == 263
        assert cf["sha256"] == hashlib.sha256(
            json.dumps({"schema": "tfm-meta/1", "counts": {"clauses": 263, "predicates": 18}},
                       ensure_ascii=False).encode("utf-8")).hexdigest()

    def test_file_whitelist_and_traversal_blocked(self, srv):
        owner = _owner_login(srv)
        for bad in ("../config/api_tokens.json", "data/../../secret.txt", "index.html", ""):
            st, j = _req(srv.base, "GET", "/api/cloud/file?path=" + urllib.parse.quote(bad), token=owner)
            assert st == 400 and j["error"]["code"] == "file_not_allowed", (bad, st, j)

    def test_file_requires_login_and_cloud_connection(self, srv):
        st, j = _req(srv.base, "GET", "/api/cloud/file?path=data/meta.json")
        assert st == 401
        # 未开启自动连接时，密码登录不触网，云端未连接 → 409 cloud_not_connected
        st, j = _req(srv.base, "POST", "/api/auth/login", {"username": "confidentLYH", "password": PW})
        assert st == 200 and j["cloud"]["connected"] is False
        tok = j["token"]
        st, j = _req(srv.base, "GET", "/api/cloud/file?path=data/meta.json", token=tok)
        assert st == 409 and j["error"]["code"] == "cloud_not_connected"
        # 再连接一次即可读取
        st, j = _req(srv.base, "POST", "/api/cloud/connect",
                     {"username": "confidentLYH", "token": GH_PAT}, token=tok)
        assert st == 200 and j["cloud"]["connected"] is True
        st, j = _req(srv.base, "GET", "/api/cloud/file?path=data/meta.json", token=tok)
        assert st == 200 and j["cloud_file"]["sha256_ok"] is True

    def test_tampered_cloud_file_fails_sha256(self, srv):
        owner = _owner_login(srv)
        # 模拟 Pages 返回被篡改的内容：sha256 不再等于清单登记值
        fake = srv.server.cloud._fetch  # noqa: SLF001
        orig = fake.files.file_bodies["data/meta.json"]

        def tampered(url, headers=None):
            if url.endswith("/data/meta.json"):
                return 200, orig + b" "
            return fake.__call__(url, headers)

        fake.files.file_bodies["data/meta.json"] = orig
        srv.server.cloud._fetch = tampered  # noqa: SLF001
        st, j = _req(srv.base, "GET", "/api/cloud/file?path=data/meta.json", token=owner)
        assert st == 200 and j["cloud_file"]["sha256_ok"] is False


# ============================================================ 4. 预置账号与 CLI
class TestPresetAndCli:
    def test_cli_preset_owner_open_registration_and_approve(self, tmp_path, capsys):
        acc = tmp_path / "accounts.json"
        assert cli_main(["preset-owner", "--accounts", str(acc), "--password", PW]) == 0
        st = AccountStore(acc)
        owner = st.find("confidentLYH")
        assert owner and owner["role"] == "owner" and "1436779982@qq.com" in owner["aliases"]
        assert PW not in acc.read_text(encoding="utf-8")
        assert cli_main(["open-registration", "--accounts", str(acc)]) == 0
        st = AccountStore(acc)
        assert st.registration_mode() == "open"
        out = st.register_pending("charlie", note="同学")
        rid = out["registration"]["id"]
        assert cli_main(["approve", "--accounts", str(acc), rid]) == 0
        assert AccountStore(acc).find("charlie")["status"] == "approved"
        assert cli_main(["close-registration", "--accounts", str(acc)]) == 0
        assert AccountStore(acc).registration_mode() == "closed"
        assert cli_main(["list", "--accounts", str(acc)]) == 0
        txt = capsys.readouterr().out
        assert "confidentLYH" in txt and "charlie" in txt

    def test_contract_mentions_github_account_model(self):
        c = contract()
        assert c["version"] == "N123"
        note = c["auth"]["note"]
        assert "GitHub" in note and "默认关闭" in note and "管理员" in note
        assert "users.json" not in json.dumps(c, ensure_ascii=False)

    def test_template_wires_admin_panel_after_login_and_hides_on_logout(self):
        """走查回归：管理员登录成功后必须触发 adminLoad，否则 #adminBox 一直隐藏；退出时隐藏。"""
        tpl = (ROOT / "tools" / "web_template.html").read_text(encoding="utf-8")
        # 登录成功分支（authSubmit）与状态刷新分支（authRefresh）都要按角色刷新管理员面板
        assert tpl.count('if(state.authRole === "owner") adminLoad();') >= 2
        assert 'if(state.authRole === "owner") adminLoad(); else adminRender(null);' in tpl
        # 退出登录必须隐藏管理员面板
        logout = tpl.split("function authLogout()")[1].split("function ")[0]
        assert "adminRender(null)" in logout
        # 管理员面板默认隐藏，只有 owner 渲染时才显示
        adm = tpl.split("function adminRender(")[1].split("function adminLoad")[0]
        assert 'box.style.display = "none"' in adm and 'state.authRole !== "owner"' in adm
        assert 'id="adminBox" class="adm-box" style="display:none"' in tpl