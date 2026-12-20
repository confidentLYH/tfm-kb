"""N87（D-102）：本机 HTTP 接口 + 网页「问一句」带多轮。

网页是单文件静态页（数据内联，Pages 只托管不推理），它自己**没有**判定引擎，
也不该用 JS 再写一份判定逻辑。N87 的做法：起一个只绑 127.0.0.1 的小接口
（`python -m tfm.serve.http`），把 N85 的会话版 `handle(..., sessions=SessionStore())`
暴露成 `POST /api/ask`；网页「问一句」页签只是它的前端。

本文件两半：
    ① 真的起一个服务器（端口 0 = 系统挑），用 HTTP 打进去：健康检查、静态页、
       无状态一问、带 session 的补格 / 为什么 / 改数、坏输入错误码、CORS 预检、413、双会话隔离；
    ② 静态核对模板与导出页：有「问一句」页签、指向本机接口、有「新会话」与例句，没有第二套判定。
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from tfm.serve.http import MAX_BODY, make_server

ROOT = Path(__file__).resolve().parents[1]
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 绕开任何系统代理

Q_GAP = "最小间隔 3 分钟，BC 段是否满足间隔"
A_WIN = "T1 占用 [0,8)，T2 占用 [3,11)"
Q_CAP = "BC 区段容量 2，是否超容量？"
Q_CAP_INLINE = "BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗"
FACTS_CAP = ["Occupancy(T1, Section_BC, 0, 8)", "Occupancy(T2, Section_BC, 6, 10)"]


@pytest.fixture()
def base():
    server = make_server("127.0.0.1", 0, page=True)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    host, port = server.server_address[:2]
    yield f"http://{host}:{port}"
    server.shutdown()
    server.server_close()


def _get(base: str, path: str):
    try:
        with OPENER.open(base + path, timeout=5) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def _post(base: str, obj, *, path: str = "/api/ask", raw: bytes | None = None):
    data = raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(base + path, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with OPENER.open(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def _ask(base: str, question: str, session: str | None = None, facts=None):
    obj = {"question": question}
    if session is not None:
        obj["session"] = session
    if facts:
        obj["facts"] = list(facts)
    st, out = _post(base, obj)
    assert st == 200, (st, out)
    return out


class Test接口面:
    def test_健康检查(self, base):
        st, hdr, body = _get(base, "/api/health")
        j = json.loads(body)
        assert st == 200 and j["ok"] is True and j["service"] == "tfm-local" and j["sessions"] is True

    def test_同源托管网页(self, base):
        st, hdr, body = _get(base, "/")
        assert st == 200 and "text/html" in hdr.get("Content-Type", "")
        html = body.decode("utf-8")
        assert 'id="askQ"' in html and 'id="askSend"' in html and "python -m tfm.serve.http" in html

    def test_静态页已内联数据(self, base):
        html = _get(base, "/")[2].decode("utf-8")
        assert '"schema": "tfm-web/1"' in html or '"schema":"tfm-web/1"' in html

    def test_未知路径404(self, base):
        st, _, body = _get(base, "/nope")
        assert st == 404 and json.loads(body)["error"]["code"] == "not_found"
        st2, out2 = _post(base, {"question": "x"}, path="/api/nope")
        assert st2 == 404 and out2["ok"] is False and out2["error"]["code"] == "not_found"

    def test_OPTIONS预检带CORS与私有网络头(self, base):
        req = urllib.request.Request(base + "/api/ask", method="OPTIONS")
        with OPENER.open(req, timeout=5) as r:
            assert r.status == 204
            assert r.headers.get("Access-Control-Allow-Origin") == "*"
            assert r.headers.get("Access-Control-Allow-Private-Network") == "true"
            assert "POST" in r.headers.get("Access-Control-Allow-Methods", "")

    def test_关掉页面托管时根路径404(self):
        server = make_server("127.0.0.1", 0, page=False)
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            host, port = server.server_address[:2]
            st, _, body = _get(f"http://{host}:{port}", "/")
            assert st == 404 and json.loads(body)["error"]["code"] == "no_page"
            st2, _, body2 = _get(f"http://{host}:{port}", "/api/health")
            assert st2 == 200 and json.loads(body2)["ok"] is True
        finally:
            server.shutdown()
            server.server_close()


class Test没有session保持无状态:
    def test_一次问答(self, base):
        out = _ask(base, Q_CAP, facts=FACTS_CAP)
        assert out["ok"] is True and out["response"]["verdict"] == "ENTAILED"
        assert "session" not in out
        assert set(out["response"]) == {
            "schema_version", "question", "action", "verdict", "answer", "check", "codes",
            "clarify", "caveats", "route", "trace", "mode", "grade", "compute", "handoff"}

    def test_坏JSON回错误码而不是异常(self, base):
        st, out = _post(base, None, raw=b"{not json")
        assert st == 200 and out["ok"] is False and out["error"]["code"] == "bad_json"

    def test_坏session(self, base):
        st, out = _post(base, {"question": Q_CAP, "session": True})
        assert st == 200 and out["ok"] is False and out["error"]["code"] == "bad_session"

    def test_请求体过大413(self, base):
        st, out = _post(base, None, raw=b'{"question":"' + b"x" * (MAX_BODY + 10) + b'"}')
        assert st == 413 and out["ok"] is False and out["error"]["code"] == "too_large"


class Test网页多轮走同一套会话:
    def test_补一格(self, base):
        a = _ask(base, Q_GAP, "w1")
        assert a["response"]["action"] == "clarify" and a["session"]["waiting"] == "window_fix"
        b = _ask(base, A_WIN, "w1")
        assert b["response"]["verdict"] == "REFUTED" and b["session"]["waiting"] is None
        assert b["session"]["followable"] is True          # 补完还能接「为什么」（N87 加的壳字段）

    def test_补完问为什么(self, base):
        _ask(base, Q_GAP, "w2")
        _ask(base, A_WIN, "w2")
        c = _ask(base, "为什么", "w2")
        assert "你在问上一问的依据" in c["response"]["answer"]

    def test_计算题换数(self, base):
        a = _ask(base, "120 km 跑 80 km/h 要多久", "w3")
        assert a["response"]["compute"]["value"] == 90.0
        b = _ask(base, "换成 100 km/h 呢", "w3")
        assert b["response"]["compute"]["value"] == 72.0
        assert b["session"]["followed"]

    def test_两个会话互不干扰(self, base):
        _ask(base, Q_GAP, "sa")
        _ask(base, Q_CAP_INLINE, "sb")
        r = _ask(base, A_WIN, "sa")
        assert r["response"]["verdict"] == "REFUTED"
        r2 = _ask(base, "为什么", "sb")
        assert "你在问上一问的依据" in r2["response"]["answer"]
        assert "最小间隔" not in r2["response"]["answer"]
        r3 = _ask(base, Q_CAP, facts=FACTS_CAP)          # 不带 session：仍是纯无状态
        assert r3["response"]["verdict"] == "ENTAILED" and "session" not in r3

    def test_事实库题的边界_不假装有上一问(self, base):
        """只靠 --facts 答出来的题没有规范句（trace 里没有 nlu:canonical），
        所以网页不提示「接着问：为什么」；硬问也只会如实说「没有上一问」，不编依据。"""
        a = _ask(base, Q_CAP, "fac", facts=FACTS_CAP)
        assert not any(str(x).startswith("nlu:canonical=") for x in a["response"]["trace"])
        assert a["session"]["followable"] is False        # 界面据此不提示「为什么」
        b = _ask(base, "为什么", "fac")
        assert b["response"]["mode"] == "followup" and b["response"]["verdict"] is None
        assert "没有上一问" in b["response"]["answer"]

    def test_示例组合与页面一致(self, base):
        """网页例句按钮里那四条，逐条打接口都应 ok。"""
        cases = [
            (Q_CAP, FACTS_CAP),
            (Q_GAP, None),
            ("120 km 跑 80 km/h 要多久", None),
            ("服务水平是什么", None),
        ]
        for q, f in cases:
            out = _ask(base, q, facts=f)
            assert out["ok"] is True, (q, out)


class Test模板与导出页:
    def test_模板有问一句页签(self):
        t = (ROOT / "tools" / "web_template.html").read_text(encoding="utf-8")
        assert '["ask","问一句"]' in t
        assert "python -m tfm.serve.http" in t
        assert 'id="askQ"' in t and 'id="askNew"' in t and "askSend" in t
        assert "四条上手路径" in t and "问一句" in t.split("四条上手路径")[1][:2500]

    def test_网页不重复实现判定(self):
        """判定只能在 Python 管线里：模板里不许出现结论常量或判定词做分支。"""
        t = (ROOT / "tools" / "web_template.html").read_text(encoding="utf-8")
        ask_part = t.split("视图：问一句（N87）")[1].split("/* ---------- 渲染与事件")[0]
        for word in ("ENTAILED", "REFUTED", "CONFLICT", "peak_trains"):
            assert word not in ask_part, f"网页问答段出现了判定常量 {word}"

    def test_导出页含问一句(self):
        p = ROOT / "web" / "index.html"
        assert p.exists(), "先运行 python tools/export_web.py"
        html = p.read_text(encoding="utf-8")
        assert '["ask","问一句"]' in html and 'id="askQ"' in html
        assert 'data-ex="calc"' in html and "python -m tfm.serve.http" in html