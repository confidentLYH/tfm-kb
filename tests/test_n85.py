"""N85（D-100）：JSONL 批处理接口的会话——请求带 `session` 就接得上上一轮。

N82/N83 的承接与补格原本只在 `tools/ask.py` 的交互循环里；
`python -m tfm.serve` 一行一问、行与行之间不记事：上一行刚被追问「缺 window_fix」，
下一行照答 `T1 占用 [0,8)，T2 占用 [3,11)` 却被当成新话重读。

本文件走**真实入口**：`SessionStore` + `handle(..., sessions=…)`，以及 `cli.main(["--in", …])`。
另外钉住：不带 `session` 的请求逐字节与 N41 一致（响应里没有 `session` 字段）。
"""

from __future__ import annotations

import json

import pytest

from tfm.serve import SessionStore, handle, parse_request
from tfm.serve.request import RequestError
from tfm.serve.cli import main

Q_GAP = "最小间隔 3 分钟，BC 段是否满足间隔"
A_WIN = "T1 占用 [0,8)，T2 占用 [3,11)"
Q_CAP = "BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗"


def _run(rows: list[dict]) -> list[dict]:
    s = SessionStore()
    return [handle(r, sessions=s) for r in rows]


class TestSessionProtocol:
    def test_请求解析带session(self):
        assert parse_request({"question": "问", "session": "s1"}).session == "s1"
        assert parse_request({"question": "问", "session": 7}).session == 7

    @pytest.mark.parametrize("bad", [True, "", "  ", [], {}])
    def test_坏session给错误码(self, bad):
        with pytest.raises(RequestError) as ei:
            parse_request({"question": "问", "session": bad})
        assert ei.value.code == "bad_session"

    def test_带session的响应多一个session壳但不改response(self):
        got = _run([{"id": 1, "session": "s1", "question": Q_CAP}])[0]
        assert got["ok"] is True and got["session"]["id"] == "s1"
        # response 仍是契约那 15 个字段
        assert set(got["response"]) == {
            "schema_version", "question", "action", "verdict", "answer", "check", "codes",
            "clarify", "caveats", "route", "trace", "mode", "grade", "compute", "handoff"}

    def test_不带session保持无状态(self):
        rows = [{"id": 1, "question": Q_CAP}, {"id": 2, "question": Q_CAP}]
        out = _run(rows)
        assert "session" not in out[0] and "session" not in out[1]
        assert out[0]["response"] == out[1]["response"]

    def test_没传SessionStore就按无状态处理(self):
        got = handle({"session": "s1", "question": Q_CAP})
        assert got["ok"] is True and "session" not in got


class Test补一格能接住:
    def test_照问补窗就收敛(self):
        out = _run([
            {"id": 1, "session": "s1", "question": Q_GAP},
            {"id": 2, "session": "s1", "question": A_WIN},
        ])
        assert out[0]["response"]["action"] == "clarify"
        assert out[0]["session"]["waiting"] == "window_fix"
        assert out[1]["response"]["action"] == "explain"
        assert out[1]["response"]["verdict"] == "REFUTED"
        assert out[1]["session"]["waiting"] is None
        assert "T1 占用 [0,8)，T2 占用 [3,11)" in out[1]["session"]["question"]

    def test_补完能问为什么(self):
        out = _run([
            {"session": "s1", "question": Q_GAP},
            {"session": "s1", "question": A_WIN},
            {"session": "s1", "question": "为什么"},
        ])
        r = out[2]["response"]
        assert "你在问上一问的依据" in r["answer"]
        assert out[2]["session"]["followed"] == "复述上一问，不重判"

    def test_不收的补充说明白且不丢会话(self):
        out = _run([
            {"session": "s1", "question": Q_GAP},
            {"session": "s1", "question": "讲个笑话"},
            {"session": "s1", "question": A_WIN},
        ])
        assert "〔没收〕" in out[1]["response"]["answer"]
        assert out[1]["session"]["waiting"] == "window_fix"
        assert out[2]["response"]["verdict"] == "REFUTED"

    def test_连拒两次退回新问题(self):
        out = _run([
            {"session": "s1", "question": Q_GAP},
            {"session": "s1", "question": "讲个笑话"},
            {"session": "s1", "question": "红绿灯是什么"},
        ])
        assert "本库没有收录" in out[2]["response"]["answer"]

    def test_取消放弃这一格(self):
        out = _run([
            {"session": "s1", "question": Q_GAP},
            {"session": "s1", "question": "取消"},
            {"session": "s1", "question": Q_CAP},
        ])
        assert "不补了" in out[1]["response"]["answer"]
        assert out[1]["session"]["waiting"] is None
        assert out[2]["response"]["verdict"] == "ENTAILED"


class Test追问承接:
    def test_判定题加一段窗(self):
        out = _run([
            {"session": "s1", "question": Q_CAP},
            {"session": "s1", "question": "再加 T3 [10,12) 呢"},
        ])
        assert out[1]["session"]["followed"], "应该被当成承接"
        assert "T3 占用 [10,12)" in out[1]["session"]["question"]
        assert out[1]["response"]["action"] == "explain"

    def test_计算题换一个数(self):
        out = _run([
            {"session": "s1", "question": "120 km 跑 80 km/h 要多久"},
            {"session": "s1", "question": "换成 100 km/h 呢"},
            {"session": "s1", "question": "如果 2 小时跑完呢"},
        ])
        assert out[1]["response"]["compute"]["value"] == 72.0
        assert out[1]["session"]["question"] == "120 km 跑 100 km/h 要多久"
        # 换不了的那个数：给承接说明（mode=followup，verdict=None），不冒充判定
        r = out[2]["response"]
        assert r["mode"] == "followup" and r["verdict"] is None
        assert "能换的数只有：距离、速度" in r["answer"]

    def test_完整的新问题不被当成改数(self):
        """「120 km 跑完，平均速度是多少？」只是恰好含一个距离数，不能被改写成上一问。"""
        out = _run([
            {"session": "s1", "question": "120 km 跑 80 km/h 要多久"},
            {"session": "s1", "question": "120 km 跑完，平均速度是多少？"},
        ])
        r = out[1]["response"]
        assert out[1]["session"]["followed"] is None
        assert r["action"] == "clarify" and out[1]["session"]["waiting"] == "用时"

    def test_第一句为什么给说明而不是没读准(self):
        out = _run([{"session": "s1", "question": "为什么"}])
        assert out[0]["response"]["mode"] == "followup"
        assert "要接着上一句" in out[0]["response"]["answer"]


class Test计算题缺参数补数:
    def test_缺速度补上就出结果(self):
        out = _run([
            {"session": "c1", "question": "距离 120 公里，要跑多久"},
            {"session": "c1", "question": "80"},
            {"session": "c1", "question": "80 km/h"},
        ])
        assert out[0]["session"]["waiting"] == "速度"
        assert "〔没收〕" in out[1]["response"]["answer"] and "带单位" in out[1]["response"]["answer"]
        assert out[2]["response"]["compute"]["value"] == 90.0
        assert out[2]["session"]["waiting"] is None

    def test_缺用时补上就出结果(self):
        out = _run([
            {"session": "c2", "question": "120 km 跑完，平均速度是多少？"},
            {"session": "c2", "question": "2 小时"},
        ])
        assert out[0]["session"]["waiting"] == "用时"
        assert out[1]["response"]["compute"]["value"] == 60.0

    def test_补完还能接着换数(self):
        out = _run([
            {"session": "c3", "question": "距离 120 公里，要跑多久"},
            {"session": "c3", "question": "80 km/h"},
            {"session": "c3", "question": "距离改成 240 km 呢"},
        ])
        assert out[2]["response"]["compute"]["value"] == 180.0


class TestCli:
    def test_jsonl端到端带会话(self, tmp_path):
        rows = [
            {"id": 1, "session": "x", "question": Q_GAP},
            {"id": 2, "session": "x", "question": A_WIN},
            {"id": 3, "session": "y", "question": "120 km 跑 80 km/h 要多久"},
            {"id": 4, "session": "y", "question": "换成 100 km/h 呢"},
            {"id": 5, "question": Q_CAP},
        ]
        src = tmp_path / "in.jsonl"
        src.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                       encoding="utf-8")
        dst = tmp_path / "out.jsonl"
        assert main(["--in", str(src), "--out", str(dst), "--quiet"]) == 0
        got = [json.loads(x) for x in dst.read_text(encoding="utf-8").splitlines()]
        assert [g["id"] for g in got] == [1, 2, 3, 4, 5]
        assert got[1]["response"]["verdict"] == "REFUTED"
        assert got[3]["response"]["compute"]["value"] == 72.0
        assert "session" not in got[4]            # 没写 session 的行不受影响