# -*- coding: utf-8 -*-
"""N102（D-117）：服务端会话 TTL/容量边界 + 网页忙碌点击可见提示。

覆盖：
- SessionStore 空闲过期（默认 30 分钟，可配 0 关闭）、活跃请求续期、LRU 容量淘汰、
  drop、stats 不含会话内容、非法参数报错；
- 过期/淘汰后同 id 从第 1 轮重新开始，首个 session 壳一次性带 `reset`=expired/capacity，
  第二次请求不再重复带；默认 TTL 下原有 N85 多轮行为不变；
- `/api/health` 返回 session_policy（active/max_sessions/ttl_seconds/expired/evicted）；
- 网页模板/导出页：忙碌时禁用原发送按钮外，另有可点击的 `askSendWait`，点击走 `askSend`
  显示「上一条还在发送中」；收到 `session.reset` 时在 meta 里显示「会话闲置超时已过期 / 已自动新建会话」。
"""

from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

import pytest

from tfm.serve.handler import handle
from tfm.serve.http import make_server
from tfm.serve.session import DEFAULT_MAX_SESSIONS, DEFAULT_TTL_SECONDS, SessionStore

ROOT = Path(__file__).resolve().parents[1]
_Q = "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗"


def _ask(store: SessionStore, sid: str, q: str = _Q) -> dict:
    out = handle({"id": "t", "question": q, "session": sid}, sessions=store)
    assert out.get("ok") is True, out
    return out["session"]


class TestSessionTTL:
    def test_默认策略是30分钟且最多200个(self):
        st = SessionStore()
        assert DEFAULT_TTL_SECONDS == 1800 and st.ttl_seconds == 1800
        assert DEFAULT_MAX_SESSIONS == 200 and st.max_sessions == 200
        assert st.stats() == {"active": 0, "max_sessions": 200, "ttl_seconds": 1800,
                              "expired": 0, "evicted": 0}

    def test_空闲到点过期后同id从第1轮重来并带reset(self):
        now = [0.0]
        st = SessionStore(ttl_seconds=10, clock=lambda: now[0])
        first = _ask(st, "s1")
        assert first["turn"] == 1 and "reset" not in first
        now[0] = 10.0  # 恰好到点即过期
        second = _ask(st, "s1")
        assert second["turn"] == 1 and second["reset"] == "expired"
        third = _ask(st, "s1")
        assert third["turn"] == 2 and "reset" not in third
        assert st.stats()["expired"] == 1

    def test_活跃请求会续期(self):
        now = [0.0]
        st = SessionStore(ttl_seconds=10, clock=lambda: now[0])
        _ask(st, "s1")
        now[0] = 6.0
        assert _ask(st, "s1")["turn"] == 2
        now[0] = 12.0  # 距上次 6s，未过期
        assert _ask(st, "s1")["turn"] == 3
        now[0] = 22.0  # 距上次 10s，过期
        out = _ask(st, "s1")
        assert out["turn"] == 1 and out["reset"] == "expired"

    def test_过期不续接旧等待态(self):
        now = [0.0]
        st = SessionStore(ttl_seconds=5, clock=lambda: now[0])
        # 先进入等待区段的澄清态
        out1 = _ask(st, "s1", "最小间隔 3 分钟，BC 段是否满足间隔")
        assert out1["waiting"] == "window_fix"
        now[0] = 6.0
        # 过期后补格不再被上一轮接住，按新问题处理
        out2 = _ask(st, "s1", _Q)
        assert out2["turn"] == 1 and out2["reset"] == "expired"
        assert out2["waiting"] is None
        assert out2["followed"] is None

    def test_ttl为0或None视为不过期(self):
        for ttl in (0, None):
            now = [0.0]
            st = SessionStore(ttl_seconds=ttl, clock=lambda: now[0])
            _ask(st, "s1")
            now[0] = 10_000.0
            assert _ask(st, "s1")["turn"] == 2
            assert st.stats()["expired"] == 0

    def test_非法参数报错(self):
        with pytest.raises(ValueError):
            SessionStore(max_sessions=0)
        with pytest.raises(ValueError):
            SessionStore(ttl_seconds=-1)

    def test_多个会话各自计时(self):
        now = [0.0]
        st = SessionStore(ttl_seconds=10, clock=lambda: now[0])
        _ask(st, "a")
        now[0] = 6.0
        _ask(st, "b")
        now[0] = 11.0
        # a 已过期（11s），b 未过期（5s）
        assert _ask(st, "a")["reset"] == "expired"
        b = _ask(st, "b")
        assert "reset" not in b and b["turn"] == 2


class TestSessionCapacity:
    def test_超过上限按最久未使用淘汰(self):
        now = [0.0]
        st = SessionStore(max_sessions=2, ttl_seconds=0, clock=lambda: now[0])
        _ask(st, "s1")
        now[0] = 1.0
        _ask(st, "s2")
        now[0] = 2.0
        _ask(st, "s1")  # s1 变成最近使用，s2 最旧
        now[0] = 3.0
        _ask(st, "s3")
        assert len(st) == 2
        stat = st.stats()
        assert stat["active"] == 2 and stat["evicted"] == 1
        # s2 被淘汰，再用同 id 从第 1 轮重来并带 reset=capacity
        out = _ask(st, "s2")
        assert out["turn"] == 1 and out["reset"] == "capacity"
        assert st.stats()["evicted"] == 2
        # 再加 s2 时最旧的 s1 被淘汰：同 id 回来同样从第 1 轮重来
        old = _ask(st, "s1")
        assert old["turn"] == 1 and old["reset"] == "capacity"
        assert st.stats()["evicted"] == 3

    def test_默认上限大量会话不崩(self):
        st = SessionStore(max_sessions=3, ttl_seconds=0)
        for i in range(10):
            _ask(st, f"u{i}")
        assert len(st) == 3
        assert st.stats()["evicted"] == 7
        assert _ask(st, "u9")["turn"] == 2

    def test_drop清除会话与遗憾表(self):
        now = [0.0]
        st = SessionStore(ttl_seconds=10, clock=lambda: now[0])
        _ask(st, "s1")
        now[0] = 11.0
        st.stats()  # 触发过期登记
        st.drop("s1")
        assert now[0] == 11.0
        out = _ask(st, "s1")
        assert out["turn"] == 1 and "reset" not in out

    def test_stats不暴露会话内容(self):
        st = SessionStore()
        _ask(st, "secret-session-id")
        stat = st.stats()
        assert set(stat) == {"active", "max_sessions", "ttl_seconds", "expired", "evicted"}
        blob = json.dumps(stat)
        assert "secret-session-id" not in blob and "超容量" not in blob


class TestServerSessionPolicy:
    def _serve(self, store):
        server = make_server("127.0.0.1", 0, page=False, sessions=store)
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        host, port = server.server_address[:2]
        return server, f"http://{host}:{port}"

    def _get(self, url):
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def _post(self, url, obj):
        data = json.dumps(obj).encode("utf-8")
        req = urllib.request.Request(url + "/api/ask", data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def test_health带会话策略与活动数(self):
        st = SessionStore(ttl_seconds=120, max_sessions=5)
        server, base = self._serve(st)
        try:
            status, j = self._get(base + "/api/health")
            assert status == 200 and j["ok"] is True and j["sessions"] is True
            assert j["session_policy"] == {"active": 0, "max_sessions": 5, "ttl_seconds": 120,
                                           "expired": 0, "evicted": 0}
            self._post(base, {"question": _Q, "session": "s1"})
            _, j2 = self._get(base + "/api/health")
            assert j2["session_policy"]["active"] == 1
        finally:
            server.shutdown()
            server.server_close()

    def test_HTTP过期会话带reset过期(self):
        now = [0.0]
        st = SessionStore(ttl_seconds=10, clock=lambda: now[0])
        server, base = self._serve(st)
        try:
            status, out1 = self._post(base, {"question": _Q, "session": "s1"})
            assert status == 200 and out1["session"]["turn"] == 1
            assert "reset" not in out1["session"]
            now[0] = 11.0
            status, out2 = self._post(base, {"question": _Q, "session": "s1"})
            assert status == 200 and out2["session"]["turn"] == 1
            assert out2["session"]["reset"] == "expired"
            status, out3 = self._post(base, {"question": _Q, "session": "s1"})
            assert out3["session"]["turn"] == 2 and "reset" not in out3["session"]
        finally:
            server.shutdown()
            server.server_close()

    def test_HTTP容量淘汰带reset_capacity(self):
        st = SessionStore(ttl_seconds=0, max_sessions=1)
        server, base = self._serve(st)
        try:
            self._post(base, {"question": _Q, "session": "a"})
            self._post(base, {"question": _Q, "session": "b"})
            status, out = self._post(base, {"question": _Q, "session": "a"})
            assert status == 200 and out["session"]["turn"] == 1
            assert out["session"]["reset"] == "capacity"
        finally:
            server.shutdown()
            server.server_close()


class TestWebBusyHintAndResetNotice:
    def setup_method(self):
        self.t = (ROOT / "tools" / "web_template.html").read_text(encoding="utf-8")
        self.html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    def test_模板与导出页都有忙碌可点按钮和过期提示(self):
        for marker in (
            'id="askSendWait"',
            "askSendWait",
            "askBusyUi",
            "发送中…（点我提示）",
            's.reset === "expired"',
            "上一会话闲置超时已过期，已自动新建会话",
            "服务端会话数达到上限",
        ):
            assert marker in self.t, f"模板缺 {marker}"
            assert marker in self.html, f"导出页缺 {marker}（跑 tools/export_web.py）"

    def test_忙碌按钮点击仍走askSend显示提示(self):
        # 原发送按钮保持 disabled（N99 静态断言仍成立），另给一个可点按钮绑定同一个 askSend
        assert "b.disabled = !!busy" in self.t
        assert 'view.querySelector("#askSendWait")' in self.t
        assert "if(awaitBtn) awaitBtn.addEventListener(\"click\", askSend);" in self.t
        assert "上一条还在发送中" in self.t

    def test_忙碌时原按钮隐藏可点按钮显示(self):
        assert 'b.style.display = busy ? "none" : "";' in self.t
        assert 'w.style.display = busy ? "" : "none";' in self.t
        assert "askBusyUi(true)" in self.t and "askBusyUi(false)" in self.t

    def test_默认策略文案与服务端一致(self):
        assert DEFAULT_TTL_SECONDS == 1800 and DEFAULT_MAX_SESSIONS == 200
        # 不在页面写死具体分钟数，过期文案只说「闲置超时」，避免 CLI 改 --session-ttl 后文案失真
        assert "分钟已过期" not in self.t