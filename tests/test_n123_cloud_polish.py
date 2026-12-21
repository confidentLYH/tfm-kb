"""N123：GitHub 云端账号体验完善——云端文件列表/下拉选择、JSON 预览、管理员通知队列与 Webhook 真实投递。

本轮不放松 N122 的安全边界：
- 云端读取仍只允许线上清单登记的文件（/api/cloud/files 只返回清单登记的元信息，不读正文）；
- 管理员接口仍只允许 owner；Webhook URL 只接受 http/https 且 ≤300 字符，留空表示清除；
- 注册仍需 GitHub PAT + 管理员审核，本机不开放自由注册。
"""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tfm.serve.auth import (OWNER_ALIASES, OWNER_GITHUB, AccountStore, AuthError,  # noqa: E402
                            cli_main)
from tfm.serve.cloud import CloudConnector, CloudError, contract  # noqa: E402

from test_n120_auth_cloud import GH_PAT, PW, _req  # noqa: E402
from test_n122_github_account import _MultiGH, _Srv, _owner_login  # noqa: E402


class _Hook:
    """本地真实 HTTP Webhook 接收器：记录收到的 JSON 并回 200。"""

    def __init__(self, status: int = 200):
        self.items: list[dict] = []
        self.status = status
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):  # noqa: D401
                return

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
                try:
                    outer.items.append(json.loads(raw.decode("utf-8")))
                except Exception:
                    outer.items.append({"_raw": raw.decode("utf-8", "replace")})
                body = b'{"ok":true}'
                self.send_response(outer.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/hook"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def _store(tmp_path, **kw) -> AccountStore:
    return AccountStore(tmp_path / "accounts.json", iterations=1200, **kw)


# ============================================================ 1. 云端文件列表
class TestCloudFileIndex:
    def test_files_requires_connected(self, tmp_path):
        c = CloudConnector(fetch=_MultiGH())
        with pytest.raises(CloudError) as ei:
            c.files()
        assert ei.value.code == "cloud_not_connected"

    def test_connect_builds_sorted_file_index(self):
        c = CloudConnector(fetch=_MultiGH())
        st = c.connect("confidentLYH", GH_PAT)
        idx = st["manifest"]["files_index"]
        assert [f["path"] for f in idx] == ["data/meta.json", "data/standards.json"]
        first = idx[0]
        assert first["key"] == "meta" and first["kind"] == "data"
        assert first["bytes"] > 0 and len(first["sha256"]) == 64
        assert idx[1]["key"] == "standards" and idx[1]["kind"] == "data"
        assert c.files() == idx  # 返回副本，内容一致
        assert c.files() is not c.files()

    def test_disconnect_clears_file_index(self):
        c = CloudConnector(fetch=_MultiGH())
        c.connect("confidentLYH", GH_PAT)
        c.disconnect()
        with pytest.raises(CloudError) as ei:
            c.files()
        assert ei.value.code == "cloud_not_connected"


# ============================================================ 2. HTTP /api/cloud/files
class TestCloudFilesApi:
    def test_requires_login(self, tmp_path):
        s = _Srv(tmp_path)
        s.store.ensure_owner(OWNER_GITHUB, OWNER_ALIASES, PW)
        try:
            st, j = _req(s.base, "GET", "/api/cloud/files")
            assert st == 401 and j["error"]["code"] == "unauthorized"
        finally:
            s.close()

    def test_owner_gets_manifest_files(self, tmp_path):
        s = _Srv(tmp_path)
        s.store.ensure_owner(OWNER_GITHUB, OWNER_ALIASES, PW)
        try:
            tok = _owner_login(s)
            st, j = _req(s.base, "GET", "/api/cloud/files", token=tok)
            assert st == 200 and j["ok"]
            assert j["count"] == 2 and [f["path"] for f in j["files"]] == ["data/meta.json", "data/standards.json"]
            assert GH_PAT not in json.dumps(j, ensure_ascii=False)
            # 断开后再取：明确 409 cloud_not_connected
            _req(s.base, "POST", "/api/cloud/disconnect", {}, token=tok)
            st, j = _req(s.base, "GET", "/api/cloud/files", token=tok)
            assert st == 409 and j["error"]["code"] == "cloud_not_connected"
        finally:
            s.close()

    def test_contract_lists_new_endpoint(self):
        c = contract()
        assert c["version"] == "N123"
        paths = {e["path"] for e in c["endpoints"]}
        assert "/api/cloud/files" in paths
        assert "/api/cloud/file?path=data/meta.json" in paths


# ============================================================ 3. Webhook URL 校验与真实投递
class TestWebhook:
    def test_set_policy_validates_webhook_url(self, tmp_path):
        s = _store(tmp_path)
        for bad in ("javascript:alert(1)", "ftp://example.com/h", "file:///C:/x", "https://" + "a" * 320):
            with pytest.raises(AuthError) as ei:
                s.set_policy(webhook_url=bad)
            assert ei.value.code == "bad_webhook"
        pol = s.set_policy(webhook_url="  https://example.com/hook  ")
        assert pol["webhook_url"] == "https://example.com/hook"
        assert s.set_policy(webhook_url="")["webhook_url"] == ""
        with pytest.raises(AuthError):
            s.set_policy(webhook_url="-")  # "-" 只是 CLI 的清除记号，store 层不接受非 http(s)

    def test_invalid_webhook_via_http_is_400(self, tmp_path):
        s = _Srv(tmp_path)
        s.store.ensure_owner(OWNER_GITHUB, OWNER_ALIASES, PW)
        try:
            tok = _owner_login(s)
            st, j = _req(s.base, "POST", "/api/admin/registration-policy",
                         {"webhook_url": "javascript:alert(1)"}, token=tok)
            assert st == 400 and j["error"]["code"] == "bad_webhook"
            st, j = _req(s.base, "GET", "/api/admin/registration-policy", token=tok)
            assert st == 200 and j["policy"]["webhook_url"] == "" and j["webhook_env"] is False
        finally:
            s.close()

    def test_real_http_webhook_receives_submitted_and_approved(self, tmp_path):
        hook = _Hook()
        try:
            s = _store(tmp_path)
            s.set_policy(registration="open", webhook_url=hook.url)
            out = s.register_pending("alice", note="交通学院学生，用于课程实验")
            reg = out["registration"]
            assert reg["status"] == "pending" and reg["note"].startswith("交通学院")
            assert len(hook.items) == 1
            got = hook.items[0]
            assert got["type"] == "registration_submitted" and got["github"] == "alice"
            assert got["registration_id"] == reg["id"] and "alice" in got["message"]
            inbox = s.inbox()
            assert inbox[-1]["delivery"]["webhook"] == "ok"
            assert inbox[-1]["delivery"]["channel"] == "inbox"
            # 重复申请幂等：不重复通知、不重复 POST
            dup = s.register_pending("alice")
            assert dup["duplicate"] is True and len(hook.items) == 1
            # 审核通过也通知
            s.decide(reg["id"], "approve", actor="confidentLYH")
            assert len(hook.items) == 2
            assert hook.items[1]["type"] == "registration_approved" and hook.items[1]["actor"] == "confidentLYH"
            assert s.inbox()[-1]["delivery"]["webhook"] == "ok"
        finally:
            hook.close()

    def test_webhook_failure_does_not_block_registration(self, tmp_path):
        hook = _Hook(status=500)
        try:
            s = _store(tmp_path)
            s.set_policy(registration="open", webhook_url=hook.url)
            out = s.register_pending("bob")
            assert out["registration"]["status"] == "pending"
            rec = s.inbox()[-1]
            assert rec["delivery"]["webhook"] == "failed" and rec["delivery"]["webhook_status"] == 500
            # 被拒绝的通知同样记录
            s.decide(out["registration"]["id"], "reject", actor="confidentLYH")
            assert s.inbox()[-1]["type"] == "registration_rejected"
            assert s.inbox()[-1]["delivery"]["webhook"] == "failed"
        finally:
            hook.close()

    def test_unreachable_webhook_records_failed_not_raise(self, tmp_path):
        # 先占一个端口再关闭，得到一个几乎肯定拒绝连接的地址
        hook = _Hook()
        dead = hook.url
        hook.close()
        s = _store(tmp_path)
        s.set_policy(registration="open", webhook_url=dead)
        out = s.register_pending("carol")
        assert out["registration"]["status"] == "pending"
        assert s.inbox()[-1]["delivery"]["webhook"] == "failed"

    def test_webhook_sender_injection_still_works(self, tmp_path):
        sent: list[tuple[str, dict]] = []
        s = _store(tmp_path, webhook_sender=lambda url, payload: (sent.append((url, payload)) or {"ok": True}))
        s.set_policy(registration="open", webhook_url="https://example.invalid/hook")
        s.register_pending("dave")
        assert sent and sent[0][0] == "https://example.invalid/hook" and sent[0][1]["github"] == "dave"
        assert s.inbox()[-1]["delivery"]["webhook"] == "ok"


# ============================================================ 4. 管理员接口带通知与 Webhook 配置
class TestAdminNotifyApi:
    def test_registrations_response_includes_notifications_and_webhook(self, tmp_path):
        s = _Srv(tmp_path)
        s.store.ensure_owner(OWNER_GITHUB, OWNER_ALIASES, PW)
        try:
            tok = _owner_login(s)
            s.store.set_policy(registration="open", webhook_url="https://example.com/hook")
            s.store.register_pending("alice", note="想做实验")
            st, j = _req(s.base, "GET", "/api/admin/registrations", token=tok)
            assert st == 200 and j["ok"]
            assert j["registration_mode"] == "open" and j["pending"] == 1
            assert j["webhook_url"] == "https://example.com/hook" and j["webhook_env"] is False
            notes = j["notifications"]
            assert notes and notes[-1]["type"] == "registration_submitted" and notes[-1]["github"] == "alice"
            assert notes[-1]["delivery"]["webhook"] == "ok"
            assert "想做实验" in json.dumps(j["registrations"], ensure_ascii=False)
            # 通知接口也可单独分页取
            st, n2 = _req(s.base, "GET", "/api/admin/notifications?limit=1", token=tok)
            assert st == 200 and len(n2["notifications"]) == 1
        finally:
            s.close()

    def test_non_owner_cannot_read_admin_notifications(self, tmp_path):
        s = _Srv(tmp_path)
        s.store.ensure_owner(OWNER_GITHUB, OWNER_ALIASES, PW)
        s.store.ensure_account("alice", password=None)
        try:
            # alice 通过 GitHub PAT 登录后只是普通 member，不能访问管理接口
            st, j = _req(s.base, "POST", "/api/auth/login", {"username": "alice", "password": "ghp_" + "B" * 36})
            assert st == 200 and j["role"] == "member"
            tok = j["token"]
            for path in ("/api/admin/registrations", "/api/admin/notifications", "/api/admin/registration-policy"):
                st, e = _req(s.base, "GET", path, token=tok)
                assert st == 403 and e["error"]["code"] == "forbidden"
        finally:
            s.close()


# ============================================================ 5. CLI
class TestCliN123:
    def test_set_webhook_and_clear(self, tmp_path, capsys):
        acc = tmp_path / "accounts.json"
        assert cli_main(["preset-owner", "--accounts", str(acc), "--password", PW]) == 0
        assert cli_main(["set-webhook", "https://example.com/hook", "--accounts", str(acc)]) == 0
        out = capsys.readouterr().out
        assert "https://example.com/hook" in out
        s = AccountStore(acc, iterations=1200)
        assert s.policy()["webhook_url"] == "https://example.com/hook"
        assert cli_main(["set-webhook", "-", "--accounts", str(acc)]) == 0
        assert AccountStore(acc, iterations=1200).policy()["webhook_url"] == ""

    def test_set_webhook_rejects_bad_url(self, tmp_path, capsys):
        acc = tmp_path / "accounts.json"
        assert cli_main(["set-webhook", "ftp://bad", "--accounts", str(acc)]) == 2
        err = capsys.readouterr().err
        assert "bad_webhook" in err

    def test_inbox_limit(self, tmp_path, capsys):
        acc = tmp_path / "accounts.json"
        s = AccountStore(acc, iterations=1200, webhook_sender=lambda u, p: {"ok": True})
        s.set_policy(registration="open")
        for name in ("alice", "bob", "carol"):
            s.register_pending(name)
        capsys.readouterr()
        assert cli_main(["inbox", "--accounts", str(acc), "--limit", "2"]) == 0
        lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.strip()]
        assert len(lines) == 2


# ============================================================ 6. 模板接线与静态页
class TestTemplateN123:
    def test_template_markers_and_wiring(self):
        tpl = (ROOT / "tools" / "web_template.html").read_text(encoding="utf-8")
        for marker in ('id="authNote"', 'id="cloudFileSel"', 'id="cloudFileBtn"', 'id="adminInbox"',
                       'id="adminWebhook"', 'id="adminWebhookSave"', 'id="adminWebhookState"'):
            assert marker in tpl, f"模板缺 {marker}"
        # 注册时把留言放进请求体
        assert "payload.note = note" in tpl and "maxlength=\"200\"" in tpl
        # 云端文件读取使用下拉框所选路径（不再写死 data/meta.json）
        assert 'document.getElementById("cloudFileSel")' in tpl
        assert '"/api/cloud/file?path=" + encodeURIComponent(rel)' in tpl
        # 文件下拉从清单 files_index 生成，JSON 预览有截断
        assert "function cloudFilesPopulate(st)" in tpl and "files_index" in tpl
        assert "function cloudFilePreview(res)" in tpl and "cf-pre" in tpl
        # 管理员面板通知队列与 Webhook 保存
        assert "function adminNotifyRender(data)" in tpl and "adminNotifyRender(data)" in tpl
        assert "function adminSaveWebhook()" in tpl and 'addEventListener("click", adminSaveWebhook)' in tpl
        assert '"/api/admin/registration-policy"' in tpl
        # 隐私边界：仍在 sessionStorage 之外不留令牌；不写 localStorage
        assert "localStorage" not in tpl

    def test_exported_page_contains_new_widgets(self):
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        for marker in ('id="authNote"', 'id="cloudFileSel"', 'id="adminInbox"',
                       'id="adminWebhook"', 'id="adminWebhookSave"'):
            assert marker in html, f"导出页缺 {marker}（先运行 python tools/export_web.py）"