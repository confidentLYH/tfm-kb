# -*- coding: utf-8 -*-
"""N110（D-125）：第 12 轮遗留的泛化收口。

1. 教材/口语泛指区段（「某段」「该区段」「这一段」）不再因为没有字母名被当缺区段；
   用占位名 `Section_未命名` 进入同一判定管线，规范句显示 `X 区段`，仍只吃题面给的窗与阈值。
2. 带数字例子的纯规则问法（「最小间隔 3 分钟怎么判」「容量 2 怎么判」）走规则说明 meta；
   带问号/吗/是否、占用窗、车次或区段字母的判定题仍走原判定管线，不被抢。
3. 非澄清等待态说「取消」：与终端 ask.py 对齐，说明「现在没有待补的格」，不再丢给 signature。
"""

from __future__ import annotations

from tfm.llm.contract import ask_json
from tfm.modes import meta
from tfm.serve.handler import handle
from tfm.serve.session import SessionStore


def _ask(store: SessionStore, q: str, sid: str = "n110") -> tuple[dict, dict]:
    out = handle({"id": "t", "question": q, "session": sid}, sessions=store)
    assert out.get("ok") is True, out
    return out["response"], out["session"]


class TestGenericSection:
    def test_某段最小间隔完整题可直接判(self):
        a = ask_json("某段最小间隔 4 分钟，T1 [0,3)，T2 [6,10)，满足最小间隔吗")
        assert a["action"] == "explain" and a["verdict"] == "REFUTED" and a.get("mode") is None
        assert "间隔不足" in a["answer"] and "要求间隔 4" in a["answer"]
        assert "X 区段" in a["answer"] and "未命名" not in a["answer"]

    def test_该区段容量题可判(self):
        a = ask_json("该区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗")
        assert a["action"] == "explain" and a["verdict"] == "ENTAILED"
        assert "峰值 2" in a["answer"] and "未命名" not in a["answer"]

    def test_这一段容量超员题可判(self):
        a = ask_json("这一段容量为 1，T1 占用 [0,5)，T2 占用 [3,8)，超容量吗")
        assert a["action"] == "explain" and a["verdict"] == "CONFLICT"
        assert "超员 1 列" in a["answer"]

    def test_泛指区段缺字段仍如实追问且不露内部名(self):
        a = ask_json("某段的容量是多少？")
        assert a["action"] == "clarify" and a["verdict"] == "NOT_APPLICABLE"
        assert "该区段" in a["answer"] and "未命名" not in a["answer"]
        assert "Section_" not in a["answer"]

    def test_具体字母区段优先不受影响(self):
        a = ask_json("BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗")
        assert a["action"] == "explain" and a["verdict"] == "ENTAILED"
        assert "X 区段" not in a["answer"]

    def test_泛指区段后改间隔仍承接(self):
        st = SessionStore()
        r1, _ = _ask(st, "某段最小间隔 4 分钟，T1 [0,3)，T2 [6,10)，满足最小间隔吗", "g1")
        assert r1["action"] == "explain" and r1["verdict"] == "REFUTED"
        r2, s2 = _ask(st, "间隔改成 5 分钟呢", "g1")
        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert "要求间隔 5" in r2["answer"]
        assert "把「最小间隔」换成 5" in (s2.get("followed") or "") or "间隔阈值改成 5" in (s2.get("followed") or "")


class TestNumericRuleHowto:
    def test_最小间隔带数字问规则(self):
        assert meta.looks_meta("最小间隔 3 分钟怎么判") is True
        a = ask_json("最小间隔 3 分钟怎么判")
        assert a["action"] == "explain" and a.get("mode") == "meta" and a["verdict"] is None
        assert "最小间隔怎么判" in a["answer"] and "只是规则说明" in a["answer"]
        assert "需要：区段" in a["answer"]

    def test_容量带数字问规则(self):
        assert meta.looks_meta("容量 2 怎么判") is True
        a = ask_json("容量 2 怎么判")
        assert a["action"] == "explain" and a.get("mode") == "meta"
        assert "容量怎么判" in a["answer"] and "峰值 > 容量" in a["answer"]

    def test_超速带数字问规则(self):
        a = ask_json("超速 80 怎么判")
        assert a["action"] == "explain" and a.get("mode") == "meta"
        assert "超速怎么判" in a["answer"]

    def test_带问法或占用窗的数字题仍走判定不被抢(self):
        assert meta.looks_meta("超速怎么判，限速 80 行吗") is False
        a1 = ask_json("超速怎么判，限速 80 行吗")
        assert a1["action"] == "clarify" and a1.get("mode") != "meta"
        assert meta.looks_meta("最小间隔 3 分钟，BC 段是否满足间隔") is False
        a2 = ask_json("最小间隔 3 分钟，BC 段是否满足间隔")
        assert a2["action"] == "clarify" and a2.get("mode") != "meta"
        a3 = ask_json("BC 区段最小间隔 3。T1 占用 [0,10)，T2 占用 [12,20)，是否满足最小间隔？")
        assert a3["action"] == "explain" and a3["verdict"] == "REFUTED" and a3.get("mode") is None

    def test_带字母区段或车次的规则问法不进元信息(self):
        assert meta.looks_meta("BC 区段最小间隔 3 分钟怎么判") is False
        assert meta.looks_meta("T1 超速 80 怎么判") is False


class TestNonPendingCancel:
    def test_规则说明后取消说清没有待补(self):
        st = SessionStore()
        r1, _ = _ask(st, "超速怎么判", "c1")
        assert r1["action"] == "explain" and r1.get("mode") == "meta"
        r2, s2 = _ask(st, "取消", "c1")
        assert r2["action"] == "clarify" and r2.get("mode") == "followup"
        assert r2["verdict"] is None and "现在没有待补的格" in r2["answer"]
        assert s2.get("waiting") is None
        r3, _ = _ask(st, "BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗", "c1")
        assert r3["action"] == "explain" and r3["verdict"] == "ENTAILED"

    def test_空会话首句取消同样说清(self):
        st = SessionStore()
        r, s = _ask(st, "取消", "c2")
        assert r["action"] == "clarify" and r.get("mode") == "followup"
        assert "现在没有待补的格" in r["answer"] and s.get("waiting") is None

    def test_英文无待补取消(self):
        st = SessionStore()
        _ask(st, "How do you judge speeding", "c3")
        r, s = _ask(st, "cancel", "c3")
        assert r["action"] == "clarify" and r.get("mode") == "followup"
        assert "nothing pending to cancel" in r["answer"].lower() and s.get("waiting") is None

    def test_等待态取消仍放弃补格(self):
        st = SessionStore()
        r1, s1 = _ask(st, "最小间隔 3 分钟，BC 段是否满足间隔", "c4")
        assert r1["action"] == "clarify" and s1.get("waiting") == "window_fix"
        r2, s2 = _ask(st, "取消", "c4")
        assert "这一格不补了" in r2["answer"] and s2.get("waiting") is None
        r3, _ = _ask(st, "最小间隔 3 分钟，BC 段是否满足间隔", "c4")
        assert r3["action"] == "clarify" and r3.get("mode") != "followup"