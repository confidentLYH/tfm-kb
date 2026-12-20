# -*- coding: utf-8 -*-
"""N109（D-124）：第 12 轮 90 人 + 31 项误操作暴露的四处承接/提示收口。

1. 中英混写流量题（capacity/demand 英文标签）算完后，中文追问「需求改成 2100 veh/h 呢」
   以前在上一问原话里找不到「需求」而回承接说明；现在按原话读出两值、重写中文规范句，
   继续走同一条数值管线，随后「为什么」也能复述。
2. 计算题追问里名义与单位打架（「距离改成 90 km/h 呢」）以前被默默当成改速度；
   现在明确说清矛盾并给两种改法，不替用户改口，也不阻止随后正确改速度。
3. 闲聊交接单补上「冷笑话 / 段子」说法，不再掉进未识别 signature。
4. 网页等待提示按槽位给示例：等 train 不再举例占用窗，等 speed_unit 不再举例窗。
"""

from __future__ import annotations

from pathlib import Path

from tfm.llm.contract import ask_json
from tfm.modes.handoff import answer_handoff
from tfm.serve.handler import handle
from tfm.serve.session import SessionStore


def _ask(store: SessionStore, q: str, sid: str = "n109") -> tuple[dict, dict]:
    out = handle({"id": "t", "question": q, "session": sid}, sessions=store)
    assert out.get("ok") is True, out
    return out["response"], out["session"]


class TestMixedCapacityDemandFollowup:
    def test_混写供需后中文改需求并接为什么(self):
        st = SessionStore()
        r1, _ = _ask(st, "通行能力怎么算？capacity 1800 veh/h，demand 1950 veh/h")
        assert r1["action"] == "explain" and r1["verdict"] == "REFUTED"
        assert r1["mode"] == "compute" and "数值 150" in r1["answer"]
        r2, s2 = _ask(st, "需求改成 2100 veh/h 呢")
        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert r2["mode"] == "compute" and "数值 300" in r2["answer"]
        assert "把「需求」换成 2100" in (s2.get("followed") or "")
        assert "demand=2100.0" in r2["answer"] and "独立复算：2/2" in r2["answer"]
        r3, s3 = _ask(st, "为什么")
        assert r3["action"] == "explain" and r3["mode"] == "compute"
        assert r3["verdict"] == "REFUTED" and "复述上一问" in (s3.get("followed") or "")
        assert "数值 300" in r3["answer"]

    def test_混写供需后中文改通行能力(self):
        st = SessionStore()
        _ask(st, "通行能力怎么算？capacity 1800 veh/h，demand 1950 veh/h")
        r2, s2 = _ask(st, "通行能力改成 2000 veh/h 呢")
        assert r2["action"] == "explain" and r2["mode"] == "compute"
        assert "capacity=2000.0" in r2["answer"] and "demand=1950.0" in r2["answer"]
        assert "把「通行能力」换成 2000" in (s2.get("followed") or "")

    def test_纯英文第一问仍走英文追问(self):
        st = SessionStore()
        r1, _ = _ask(st, "capacity 1800 veh/h, demand 1950 veh/h, is it enough?")
        assert r1["mode"] == "compute" and "数值 150" in r1["answer"]
        r2, _ = _ask(st, "What if demand is 2100 veh/h?")
        assert r2["mode"] == "compute" and "数值 300" in r2["answer"]
        r3, _ = _ask(st, "Why?")
        assert r3["mode"] == "compute" and "Previous question:" in r3["answer"]

    def test_中文原句式改需求不受影响(self):
        st = SessionStore()
        _ask(st, "某区段通行能力 1800 veh/h，需求 1950 veh/h，超出多少")
        r2, _ = _ask(st, "需求改成 2100 veh/h 呢")
        assert r2["mode"] == "compute" and "数值 300" in r2["answer"]


class TestComputeLabelUnitMismatch:
    def test_说改距离却给速度单位要指出矛盾(self):
        st = SessionStore()
        r1, _ = _ask(st, "120 km 跑 80 km/h 要多久")
        assert r1["mode"] == "compute" and "数值 90" in r1["answer"]
        r2, s2 = _ask(st, "距离改成 90 km/h 呢")
        assert r2["action"] == "clarify" and r2["mode"] == "followup"
        assert "你说改「距离」" in r2["answer"] and "速度的单位" in r2["answer"]
        assert "速度改成 90 km/h 呢" in r2["answer"]
        assert s2["waiting"] is None
        r3, s3 = _ask(st, "速度改成 100 km/h 呢")
        assert r3["action"] == "explain" and r3["mode"] == "compute"
        assert "数值 72" in r3["answer"] and "把「速度」换成 100 km/h" in (s3.get("followed") or "")

    def test_不点名参数只给单位仍按单位认(self):
        st = SessionStore()
        _ask(st, "120 km 跑 80 km/h 要多久")
        r2, s2 = _ask(st, "换成 100 km/h 呢")
        assert r2["mode"] == "compute" and "数值 72" in r2["answer"]
        assert "把「速度」换成 100 km/h" in (s2.get("followed") or "")

    def test_正确改距离仍可用(self):
        st = SessionStore()
        _ask(st, "120 km 跑 80 km/h 要多久")
        r2, s2 = _ask(st, "距离改成 240 km 呢")
        assert r2["mode"] == "compute" and "数值 180" in r2["answer"]
        assert "把「距离」换成 240 km" in (s2.get("followed") or "")

    def test_平均速度题改时间仍可用(self):
        st = SessionStore()
        _ask(st, "200 km 用 2.5 小时，平均速度是多少")
        r2, s2 = _ask(st, "时间改成 4 小时呢")
        assert r2["mode"] == "compute" and "把「用时」换成 4 小时" in (s2.get("followed") or "")

    def test_说改时间却给速度单位也指出矛盾(self):
        st = SessionStore()
        _ask(st, "120 km 跑 80 km/h 要多久")
        r2, _ = _ask(st, "时间改成 90 km/h 呢")
        assert r2["action"] == "clarify" and r2["mode"] == "followup"
        assert "你说改「用时」" in r2["answer"] and "速度的单位" in r2["answer"]


class TestChitchatHandoff:
    def test_冷笑话与段子都走转交(self):
        for q in ("讲个冷笑话", "讲个段子", "说个段子"):
            out = ask_json(q)
            assert out["action"] == "refuse" and out.get("mode") == "handoff", (q, out)
            assert "handoff" in (out.get("codes") or [])
            assert "开放" in out["answer"] or "闲聊" in out["answer"] or "主观" in out["answer"]

    def test_讲个笑话原行为不变(self):
        out = ask_json("讲个笑话")
        assert out["action"] == "refuse" and out.get("mode") == "handoff"

    def test_直接调用handoff仍返回交接单(self):
        r = answer_handoff("讲个冷笑话")
        assert r is not None and r.action == "refuse"


class TestWaitHintBySlot:
    def test_模板等待提示按槽位给示例(self):
        p = Path(__file__).resolve().parents[1] / "tools" / "web_template.html"
        s = p.read_text(encoding="utf-8")
        assert "var askWaitEx" in s and 'train: "T1"' in s and 'speed_unit: "km/h 或 m/s"' in s
        assert "如 T1 占用 [0,8)，T2 占用 [3,11)）" not in s