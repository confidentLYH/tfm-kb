# -*- coding: utf-8 -*-
"""N108（D-123）：第 11 轮遗留边界收口。

1. 超速题只缺车次（「限速 80 跑 90 超速吗」）不再回含糊的「速度或限速缺失」：
   按类追问缺「哪一列车」，例句沿用用户已给的速度/限速；会话里补「T1」即可判，
   仍不替用户补主体。
2. 等待补格态收到带自己判定问法的新问题（如删车等待「还有别的列车吗」时重发
   「BC 区段容量 2，T1 占用 [0,8)，超容量吗」），切走按新问题澄清，不再回「没收」；
   正常补格 / 是/否回答 / 取消 / 带「行吗」的窗仍按补格受理。
3. 通行能力 vs 需求的中英混写 / 英文「is it enough」直接走确定性数值题并独立复算；
   裸 `capacity 2` 仍归铁路区段容量判定，不被流量分支抢走。
"""

from __future__ import annotations

import pytest

from tfm.explain.answer import answer
from tfm.llm.contract import ask_json
from tfm.nlu.retry import retry
from tfm.numeric import solve
from tfm.serve.handler import handle
from tfm.serve.session import SessionStore, _explicit_new_question


def _ask(store: SessionStore, q: str, sid: str = "n108") -> tuple[dict, dict]:
    out = handle({"id": "t", "question": q, "session": sid}, sessions=store)
    assert out.get("ok") is True, out
    return out["response"], out["session"]


class TestSpeedingMissingTrain:
    @pytest.mark.parametrize("q", [
        "限速 80 跑 90 超速吗",
        "限速 80，跑 90，超速吗",
        "限速 80 km/h，跑 90 km/h，超速吗",
    ])
    def test_缺车次超速回具体追问而非速度缺失(self, q):
        out = ask_json(q)
        assert out["action"] == "clarify" and out["verdict"] == "NOT_APPLICABLE"
        assert (out.get("clarify") or [{}])[0].get("slot") == "train"
        assert "哪一列车" in out["answer"]
        assert "速度或限速缺失" not in out["answer"]
        assert "T1 速度记为 90" in out["answer"]

    def test_例句保留用户单位(self):
        out = ask_json("限速 80 km/h，跑 90 km/h，超速吗")
        assert "T1 速度记为 90 km/h，限速 80 km/h" in out["answer"]

    def test_补车次后得到判定并可问为什么(self):
        st = SessionStore()
        r1, s1 = _ask(st, "限速 80 跑 90 超速吗")
        assert r1["action"] == "clarify" and s1["waiting"] == "train"
        r2, s2 = _ask(st, "T1")
        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert "超过限速" in r2["answer"] and s2["waiting"] is None
        assert "T1 速度记为 90" in (s2.get("question") or "") or "T1" in (s2.get("question") or "")
        r3, s3 = _ask(st, "为什么")
        assert r3["action"] == "explain" and r3["verdict"] == "REFUTED"
        assert "复述上一问" in (s3["followed"] or "")

    def test_补格不收数值只收车次(self):
        st = SessionStore()
        _ask(st, "限速 80 跑 90 超速吗")
        r2, s2 = _ask(st, "80 km/h")
        assert r2["action"] == "clarify" and "〔没收〕" in r2["answer"]
        assert s2["waiting"] == "train"
        r3, _ = _ask(st, "T1")
        assert r3["action"] == "explain" and r3["verdict"] == "REFUTED"

    def test_带车次的超速题不受影响(self):
        a = answer("限速 80，T1 跑 90，超速吗")
        assert a.action == "explain" and a.verdict == "REFUTED"

    def test_超速缺速度与缺车次分别说清(self):
        # 「限速 80 超速吗」既没车次也没自身速度：先追问车次（最小必要一格），
        # 例句不替用户补一个速度，只把已有 80 限速带入。
        out = ask_json("限速 80 超速吗")
        assert out["action"] == "clarify"
        assert "哪一列车" in out["answer"]
        assert "限速 80" in out["answer"]


class TestWaitingStateNewQuestion:
    def test_删车等待态重发不完整新容量题不被没收(self):
        st = SessionStore()
        r1, _ = _ask(st, "BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗")
        assert r1["action"] == "explain" and r1["verdict"] == "ENTAILED"
        r2, s2 = _ask(st, "去掉 T2 呢")
        assert r2["action"] == "clarify" and s2["waiting"] == "other_trains"
        r3, s3 = _ask(st, "BC 区段容量 2，T1 占用 [0,8)，超容量吗")
        assert r3["action"] == "clarify" and "〔没收〕" not in r3["answer"]
        assert "只看到 T1 一条占用窗" in r3["answer"]
        assert s3["waiting"] == "other_trains"
        r4, s4 = _ask(st, "没有别的列车")
        assert r4["action"] == "explain" and r4["verdict"] == "ENTAILED"
        assert "partial_occupancy" in (r4.get("codes") or [])
        assert s4["waiting"] is None

    def test_等待窗时收到明显新算题会切走(self):
        st = SessionStore()
        r1, s1 = _ask(st, "最小间隔 3 分钟，BC 段是否满足间隔")
        assert r1["action"] == "clarify" and s1["waiting"] == "window_fix"
        r2, s2 = _ask(st, "限速 80 跑 90 超速吗")
        assert r2["action"] == "clarify" and "哪一列车" in r2["answer"]
        assert s2["waiting"] == "train"

    def test_带行吗的窗补答仍按补格受理(self):
        st = SessionStore()
        r1, _ = _ask(st, "BC 区段容量 2，T1 占用 [0,8)，超容量吗")
        assert r1["action"] == "clarify"
        r2, s2 = _ask(st, "T2 占用 [6,10) 行吗")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert s2["waiting"] is None

    def test_没有别的列车仍按补格受理(self):
        st = SessionStore()
        _ask(st, "BC 区段容量 2，T1 占用 [0,8)，超容量吗")
        r2, s2 = _ask(st, "没有别的列车")
        assert r2["action"] == "explain" and "partial_occupancy" in (r2.get("codes") or [])
        assert s2["waiting"] is None

    def test_取消仍有效(self):
        st = SessionStore()
        _ask(st, "BC 区段容量 2，T1 占用 [0,8)，超容量吗")
        r2, s2 = _ask(st, "取消")
        assert "〔放弃〕" in r2["answer"] and s2["waiting"] is None

    @pytest.mark.parametrize("q,want", [
        ("BC 区段容量 2，T1 占用 [0,8)，超容量吗", True),
        ("限速 80 跑 90 超速吗", True),
        ("T1 速度 132 km/h，限速 120 km/h，超速吗？", True),
        ("90 km/h 等于多少 m/s？", True),
        ("T2 占用 [6,10)", False),
        ("T2 占用 [6,10) 行吗", False),
        ("没有别的列车", False),
        ("取消", False),
        ("为什么", False),
        ("T1", False),
    ])
    def test_新问题判别器(self, q, want):
        assert _explicit_new_question(q) is want


class TestCapacityDemandMixed:
    def test_中英混写公式加数据直接算(self):
        a = answer("通行能力怎么算？capacity 1800 veh/h，demand 1950 veh/h")
        assert a.action == "explain" and a.verdict == "REFUTED" and a.mode == "compute"
        assert a.value == 150.0 and "numeric" in a.codes
        assert "独立复算：3/3" in a.text  # N115 增加饱和度复算项

    def test_中英混写纯数据也直接算(self):
        a = answer("capacity 1800 veh/h，demand 1950 veh/h")
        assert a.action == "explain" and a.verdict == "REFUTED" and a.mode == "compute"
        assert a.value == 150.0

    @pytest.mark.parametrize("q", [
        "capacity 1800 veh/h, demand 1950 veh/h, is it enough?",
        "capacity 1800 veh/h, demand 1950 veh/h, is demand sufficient?",
        "how do you compute capacity vs demand? capacity 1800 veh/h, demand 1950 veh/h",
    ])
    def test_英文带两个流量值直接算(self, q):
        a = answer(q)
        assert a.action == "explain" and a.verdict == "REFUTED" and a.mode == "compute"
        assert a.value == 150.0
        assert "exceeds capacity 1800 by 150" in a.text

    def test_英文只给一个值仍澄清缺另一项(self):
        a = answer("capacity 1800 veh/h, by how much is demand exceeded?")
        assert a.action == "clarify" and a.mode == "bilingual"
        assert "demand" in a.text

    def test_英文无数字仍走公式说明(self):
        a = answer("how do you calculate capacity vs demand")
        assert a.action == "explain" and a.mode == "meta"
        assert "excess demand" in a.text

    def test_铁路区段容量不被流量分支抢走(self):
        a = answer("BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗")
        assert a.action == "explain" and a.verdict == "ENTAILED" and a.mode is None

    def test_无流量单位的capacity_demand不进数值题(self):
        r = solve("capacity 2, demand 0")
        assert r.task != "capacity_demand"
        r2 = solve("capacity 2，T1 占用 [0,8)，超容量吗")
        assert r2.task != "capacity_demand"