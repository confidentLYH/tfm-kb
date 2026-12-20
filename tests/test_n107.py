# -*- coding: utf-8 -*-
"""N107（D-122）：第 11 轮 90 人试用暴露的两处承接缺口。

1. 单线延误 / 速度换算 / 时间换算核对 / 同单位求和 四类计算题算完后，
   用户接着问「为什么」被答成「没有上一问」：现在这四类答复也记成可承接 Turn，
   「为什么」原样复述上一问；但它们暂不支持只改一个数重算，要如实说明并请重写整句。
2. 澄清等待态（window_fix / other_trains）收到一整句可独立判定的新问题时，
   原实现会把它当补格吞掉；现在先探针：若整句本身能独立判出真值结论
   （ENTAILED / REFUTED / CONFLICT），就放弃旧等待格按新问题判；
   单独补一项（如 T2 占用 [6,10) 或 80 km/h）仍按原补格流程走。
"""

from __future__ import annotations

import pytest

from tfm.serve.handler import handle
from tfm.serve.session import SessionStore


def _ask(store: SessionStore, q: str, sid: str = "s") -> tuple[dict, dict]:
    out = handle({"id": "t", "question": q, "session": sid}, sessions=store)
    assert out.get("ok") is True, out
    return out["response"], out["session"]


class TestComputeWhyFollowup:
    def test_单线延误计算后为什么复述上一问(self):
        st = SessionStore()
        r1, s1 = _ask(st, "单线延误怎么算")
        assert r1["mode"] == "meta"
        r2, s2 = _ask(st, "T1（计划 0 时进入，占用 2）、T2（计划 1 时进入，占用 2），最小间隔 1，最小总延误是多少")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED" and r2["mode"] == "compute"
        assert "milp_order" in " ".join(r2["trace"] or [])
        r3, s3 = _ask(st, "为什么")
        assert r3["action"] == "explain" and r3["verdict"] == "ENTAILED"
        assert "followup:why" in (r3["trace"] or [])
        assert "上一问是" in r3["answer"] and "最小总延误是多少" in r3["answer"]
        assert "原答复如下" in r3["answer"] and "数值 2" in r3["answer"]
        assert s3["turn"] == 3 and s3["waiting"] is None
        assert "复述上一问" in (s3["followed"] or "")

    @pytest.mark.parametrize("q,task", [
        ("90 km/h 等于多少 m/s", "speed_convert"),
        ("任务要求列车在站停留 45 s。系统输出停留时间为 0.75 min。问：换算是否正确？", "unit_convert"),
        ("T1 延误 2 分钟，T2 延误 3 分钟，总延误是多少", "sum"),
        ("T1（计划 0 时进入，占用 2）、T2（计划 1 时进入，占用 2），最小间隔 1，最小总延误是多少", "milp_order"),
    ])
    def test_四类计算题后为什么都能接上(self, q, task):
        st = SessionStore()
        r1, _ = _ask(st, q)
        assert r1["action"] == "explain" and r1["verdict"] == "ENTAILED" and r1["mode"] == "compute"
        assert f"numeric:task={task}" in " ".join(r1["trace"] or [])
        r2, s2 = _ask(st, "为什么")
        assert r2["action"] == "explain" and r2["verdict"] == r1["verdict"]
        assert "followup:why" in (r2["trace"] or [])
        assert "原答复如下" in r2["answer"] and "没有上一问" not in r2["answer"]
        assert s2["waiting"] is None and s2["turn"] == 2

    def test_英文单位换算后Why也能接上(self):
        st = SessionStore()
        r1, _ = _ask(st, "Convert 90 km/h to m/s")
        assert r1["verdict"] == "ENTAILED" and r1["mode"] == "compute"
        r2, s2 = _ask(st, "Why?")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert "followup:why" in (r2["trace"] or [])
        assert "Previous question" in r2["answer"] and "90 km/h" in r2["answer"]
        assert "repeat the previous answer" in (s2["followed"] or "")

    def test_额外计算题改一个数时如实说明(self):
        st = SessionStore()
        _ask(st, "90 km/h 等于多少 m/s")
        r2, s2 = _ask(st, "换成 108 km/h 呢")
        assert r2["action"] == "clarify" and r2["mode"] == "followup"
        assert r2["verdict"] is None and s2["waiting"] is None
        assert "速度单位换算" in r2["answer"]
        assert "暂不支持只改一个数重算" in r2["answer"]
        assert "为什么" in r2["answer"]
        assert "followup:notice" in (r2["trace"] or [])

    def test_额外计算题为什么之后仍能重写整句(self):
        st = SessionStore()
        _ask(st, "T1 延误 2 分钟，T2 延误 3 分钟，总延误是多少")
        r2, _ = _ask(st, "为什么")
        assert "原答复如下" in r2["answer"]
        r3, s3 = _ask(st, "T1 延误 4 分钟，T2 延误 5 分钟，总延误是多少")
        assert r3["action"] == "explain" and r3["verdict"] == "ENTAILED"
        assert "数值 9" in r3["answer"]
        assert s3["turn"] == 3 and s3["waiting"] is None

    def test_额外计算题后跨题型短句不吞下一句(self):
        st = SessionStore()
        _ask(st, "90 km/h 等于多少 m/s")
        r2, s2 = _ask(st, "容量改成 2 呢")
        assert r2["action"] == "clarify" and r2["mode"] == "followup"
        assert r2["verdict"] is None and s2["waiting"] is None
        assert "没有可沿用" in r2["answer"] or "请把新问题完整写出" in r2["answer"]
        r3, s3 = _ask(st, "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert r3["action"] == "explain" and r3["verdict"] == "ENTAILED"
        assert s3["turn"] == 3 and s3["waiting"] is None


class TestCompleteQuestionInClarify:
    def test_等待窗时整句容量新问题直接判(self):
        st = SessionStore()
        r1, s1 = _ask(st, "最小间隔 3 分钟，BC 段是否满足间隔")
        assert r1["action"] == "clarify" and s1["waiting"] == "window_fix"
        r2, s2 = _ask(st, "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert "资源容量" in r2["answer"] and "没收" not in r2["answer"]
        assert s2["turn"] == 2 and s2["waiting"] is None
        assert "nlu:canonical=" in " ".join(r2["trace"] or [])

    def test_等待窗时整句最小间隔新问题直接判(self):
        st = SessionStore()
        _ask(st, "最小间隔 3 分钟，BC 段是否满足间隔")
        r2, s2 = _ask(st, "BC 段最小间隔 3 分钟，T1 [0,3)，T2 [7,8)，满足最小间隔吗")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert "各跨车占用对均满足间隔" in r2["answer"]
        assert s2["waiting"] is None

    def test_等待窗时整句超速新问题切题(self):
        st = SessionStore()
        _ask(st, "最小间隔 3 分钟，BC 段是否满足间隔")
        r2, s2 = _ask(st, "限速 80 km/h，T1 速度 100 km/h，超速吗")
        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert "超过限速" in r2["answer"]
        assert s2["waiting"] is None

    def test_等待窗时正常补窗仍走补格(self):
        st = SessionStore()
        _ask(st, "最小间隔 3 分钟，BC 段是否满足间隔")
        r2, s2 = _ask(st, "T1 占用 [0,3)，T2 占用 [7,8)")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert "各跨车占用对均满足间隔" in r2["answer"]
        assert s2["waiting"] is None and s2["turn"] == 2

    def test_等待窗时乱答仍被没收保持等待(self):
        st = SessionStore()
        _ask(st, "最小间隔 3 分钟，BC 段是否满足间隔")
        r2, s2 = _ask(st, "我不知道")
        assert r2["action"] == "clarify" and r2["verdict"] == "NOT_APPLICABLE"
        assert s2["waiting"] is not None
        assert "我不知道" in r2["answer"] or "不是" in r2["answer"]

    def test_等待窗时取消仍按取消走(self):
        st = SessionStore()
        _ask(st, "最小间隔 3 分钟，BC 段是否满足间隔")
        r2, s2 = _ask(st, "取消")
        assert r2["action"] == "clarify" and "放弃" in r2["answer"]
        assert s2["waiting"] is None

    def test_删除一车后等待别的列车时整句切题(self):
        st = SessionStore()
        r1, _ = _ask(st, "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert r1["verdict"] == "ENTAILED"
        r2, s2 = _ask(st, "去掉 T2 呢")
        assert r2["action"] == "clarify" and s2["waiting"] == "other_trains"
        r3, s3 = _ask(st, "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert r3["action"] == "explain" and r3["verdict"] == "ENTAILED"
        assert s3["turn"] == 3 and s3["waiting"] is None
        assert "没收" not in r3["answer"]

    def test_删除一车后回答没有别的列车仍收格(self):
        st = SessionStore()
        _ask(st, "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        r2, s2 = _ask(st, "去掉 T2 呢")
        assert r2["action"] == "clarify" and s2["waiting"] == "other_trains"
        r3, s3 = _ask(st, "没有别的列车")
        assert r3["action"] == "explain" and r3["verdict"] == "ENTAILED"
        assert "峰值 1" in r3["answer"] and "partial_occupancy" in (r3.get("codes") or [])
        assert s3["waiting"] is None

    def test_英文等待速度时整句新问题直接算(self):
        st = SessionStore()
        r1, s1 = _ask(st, "120 km, how long?")
        assert r1["action"] == "clarify" and (s1["waiting"] or "").startswith("speed")
        r2, s2 = _ask(st, "120 km at 80 km/h, how long?")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED" and r2["mode"] == "compute"
        assert "90" in r2["answer"] and "[Not accepted]" not in r2["answer"]
        assert s2["turn"] == 2 and s2["waiting"] is None

    def test_英文等待速度时正常补速度仍收格(self):
        st = SessionStore()
        _ask(st, "120 km, how long?")
        r2, s2 = _ask(st, "80 km/h")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert "90" in r2["answer"]
        assert s2["waiting"] is None and s2["turn"] == 2