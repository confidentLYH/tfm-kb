"""N97（D-112）：英文多轮追问承接与英文澄清补答。

覆盖：
- 英文判定/计算题第一轮能被 `remember` 收成可承接的 `Turn`；
- 英文第二句 `Why?` / `What if capacity is 1?` / `Add T3 ...` / `Remove T2` /
  `What if the speed limit is ...?` / 计算题改一个数，补出的完整英文问句走同一条管线；
- 英文澄清缺项（缺窗 / 缺容量）可用英文补答（`T1 [0,3), T2 [7,8)` / `capacity 2`）收敛；
- 不劫持完整的新英文问题；认不出不猜；英文提示不混中文；
- 中文追问旧行为不回归；并钉住 N96 遗留的 `At 80 km/h` 误把速度当距离的修复。
"""

from __future__ import annotations

import re

import pytest

from tfm.explain import answer
from tfm.nlu import followup as F
from tfm.serve.request import Request
from tfm.serve.session import SessionStore

_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")

Q_CAP = "BC track segment capacity 2, T1 occupies [0,8), T2 uses [6,10), does it exceed capacity?"
Q_GAP = ("BC section minimum separation 3 minutes, T1 [0,3), T2 [7,8), "
         "does it comply with the headway requirement?")
Q_SPEED = "Train T1 is running at 120 km/h in an 80 km/h speed zone, is it speeding?"
Q_TIME = "120 km at 80 km/h, what is the travel duration?"
Q_HEADWAY = "With a 3-minute headway, what is the hourly throughput?"
Q_CAPDEM = "capacity 1800 veh/h, demand 1950 veh/h, what is the shortfall?"
Q_OV = "Do T1 [0,8) and T2 [6,10) intersect?"


def _turn(q: str) -> F.Turn:
    t = F.remember(answer(q), q)
    assert t is not None, q
    return t


def _session(*qs: str):
    ss = SessionStore()
    out = []
    for q in qs:
        r = ss.step(Request(question=q, session="s"), None)
        out.append((r["response"], r["session"]))
    return out


class TestEnglishTurnAndWhy:
    @pytest.mark.parametrize("q,kind", [(Q_CAP, "capacity"), (Q_GAP, "gap"), (Q_SPEED, "speed")])
    def test_英文判定题可承接(self, q, kind):
        t = _turn(q)
        assert t.kind == kind and t.canonical and not t.is_compute

    @pytest.mark.parametrize("q,task", [(Q_TIME, "travel_time"), (Q_HEADWAY, "headway_capacity"),
                                        (Q_CAPDEM, "capacity_demand"), (Q_OV, "interval_overlap")])
    def test_英文计算题可承接(self, q, task):
        t = _turn(q)
        assert t.is_compute and t.task == task

    def test_英文Why是复述不是重判(self):
        t = _turn(Q_CAP)
        p = F.plan("Why?", t)
        assert p.kind == "why" and p.question is None and "repeat" in p.note.lower()
        text = F.why_text(t, english=True)
        assert text.startswith("You are asking for the basis")
        assert t.verdict in text and t.question in text and t.canonical in text
        assert "Original answer follows" in text

    def test_英文Why的多种说法(self):
        t = _turn(Q_CAP)
        for q in ("why", "Why is that?", "How do you know?", "How so?", "Explain that", "Basis?"):
            p = F.plan(q, t)
            assert p is not None and p.kind == "why", q

    def test_英文孤儿Why说清缺上文且是英文(self):
        p = F.plan("Why?", None)
        assert p.kind == "orphan" and p.question is None
        assert "no previous question" in p.note
        assert not _CJK.search(p.note)


class TestJudgmentFollowups:
    def test_改容量并真的改变结论(self):
        t = _turn(Q_CAP)
        p = F.plan("What if capacity is 1?", t)
        assert p.kind == "set_capacity" and "capacity 1" in p.question
        assert answer(p.question).verdict == "CONFLICT"
        p2 = F.plan("capacity is 2 again", t)
        assert p2 is not None and p2.kind == "set_capacity"

    def test_换区段(self):
        t = _turn(Q_CAP)
        for q in ("What if section is XY?", "What if the section is XY?",
                  "What about section XY?", "XY section?"):
            p = F.plan(q, t)
            assert p is not None and p.kind == "set_section", q
            assert p.question.startswith("XY") and "XY track segment" in p.question

    def test_加窗_带提示或裸窗(self):
        t = _turn(Q_CAP)
        for q in ("Add T3 occupying [10,12)", "What if we add T3 [10,12)?",
                  "Also T3 [10,12)", "What if T3 [10,12)?"):
            p = F.plan(q, t)
            assert p is not None and p.kind == "add_window", q
            assert "T3 occupies [10,12)" in p.question
            assert answer(p.question).verdict == "ENTAILED"

    def test_改已有列车的窗是替换不是叠加(self):
        t = _turn(Q_CAP)
        p = F.plan("What if T2 occupies [8,11)?", t)
        assert p.kind == "set_window"
        assert p.question.count("T2") == 1
        assert "T2 occupies [8,11)" in p.question and "T2 uses [6,10)" not in p.question
        # 改成不重叠后峰值从 2 降到 1，结论仍 ENTAILED
        assert answer(p.question).verdict == "ENTAILED"

    def test_去掉一段(self):
        t = _turn(Q_CAP)
        p = F.plan("Remove T2", t)
        assert p.kind == "drop_window" and "T2" not in p.question and "T1" in p.question

    def test_全删光不硬判(self):
        t = _turn(Q_CAP)
        p = F.plan("Remove T1 and T2", t)
        assert p.kind == "drop_window" and p.question is None
        assert "Keep at least one window" in p.note and not _CJK.search(p.note)

    def test_要加但没给全就问(self):
        t = _turn(Q_CAP)
        p = F.plan("What if we add T3 from 10?", t)
        assert p.kind == "need_window" and p.question is None
        assert "train ID" in p.note
        p2 = F.plan("What if [10,12)?", t)
        assert p2.kind == "need_window" and "Which train" in p2.note

    def test_跨题型不硬改(self):
        assert F.plan("What if capacity is 1?", _turn(Q_GAP)) is None
        assert F.plan("What if minimum separation is 9 minutes?", _turn(Q_CAP)) is None

    def test_完整新问题不被劫持(self):
        t = _turn(Q_CAP)
        assert F.plan(Q_OV, t) is None
        assert F.plan("BC track segment capacity 1, T1 occupies [0,8), T2 uses [6,10), "
                      "does it exceed capacity?", t) is None
        # 但改了区段/容量后的完整英文问句本身能被判
        assert answer("BC track segment capacity 1, T1 occupies [0,8), T2 uses [6,10), "
                      "does it exceed capacity?").verdict == "CONFLICT"

    def test_改间隔(self):
        t = _turn(Q_GAP)
        p = F.plan("What if minimum separation is 9 minutes?", t)
        assert p.kind == "set_gap" and "minimum separation 9 minutes" in p.question
        assert answer(p.question).verdict == "REFUTED"

    def test_超速改限速与改车速(self):
        t = _turn(Q_SPEED)
        p1 = F.plan("What if the speed limit is 130 km/h?", t)
        assert p1.kind == "set_limit" and "130 km/h" in p1.question
        assert answer(p1.question).verdict == "ENTAILED"
        p2 = F.plan("What if T1 speed is 140 km/h?", t)
        assert p2.kind == "set_speed" and "140 km/h" in p2.question
        assert answer(p2.question).verdict == "REFUTED"
        # 改后再接着改：上一次改过的限速要保留
        t2 = _turn(p1.question)
        p3 = F.plan("What if T1 is running at 140 km/h?", t2)
        assert p3 is not None and "140 km/h" in p3.question and "130 km/h" in p3.question
        assert answer(p3.question).verdict == "REFUTED"


class TestComputeFollowups:
    def test_行程时间改速度与距离(self):
        t = _turn(Q_TIME)
        p = F.plan("What if the speed is 100 km/h?", t)
        assert p.kind == "compute_rewrite" and "100 km/h" in p.question
        a = answer(p.question)
        assert a.mode == "compute" and a.detail["compute"]["value"] == 72.0
        p2 = F.plan("What if the distance is 240 km?", t)
        assert p2.kind == "compute_rewrite" and "240 km" in p2.question
        assert answer(p2.question).detail["compute"]["value"] == 180.0

    def test_平均速度改用时(self):
        q = "180 km in 2 hours, how fast was the train on average?"
        t = _turn(q)
        p = F.plan("What if the time is 3 hours?", t)
        assert p.kind == "compute_rewrite" and "3 hours" in p.question
        assert answer(p.question).detail["compute"]["value"] == 60.0

    def test_每小时能力改间隔(self):
        t = _turn(Q_HEADWAY)
        p = F.plan("What if the headway is 4 minutes?", t)
        assert p.kind == "compute_rewrite" and "4 minutes headway" in p.question
        a = answer(p.question)
        assert a.mode == "compute" and a.detail["compute"]["value"] == 15.0

    def test_容量需求改一个数(self):
        t = _turn(Q_CAPDEM)
        p1 = F.plan("What if demand is 2000 veh/h?", t)
        assert p1.kind == "compute_rewrite" and "demand 2000 veh/h" in p1.question
        assert answer(p1.question).detail["compute"]["value"] == 200.0
        p2 = F.plan("What if capacity is 1600 veh/h?", t)
        assert p2.kind == "compute_rewrite" and "capacity 1600 veh/h" in p2.question
        assert answer(p2.question).detail["compute"]["value"] == 350.0
        # 只给一个 veh/h 数，不说改哪一个：不猜
        p3 = F.plan("What if it is 2000 veh/h?", t)
        assert p3.kind == "compute_need" and p3.question is None
        assert "capacity and demand" in p3.note

    def test_重叠改一段与两段(self):
        t = _turn(Q_OV)
        p = F.plan("What if T2 occupies [8,11)?", t)
        assert p.kind == "compute_rewrite" and "T2 [8,11)" in p.question
        assert answer(p.question).detail["compute"]["value"] == 0.0
        p2 = F.plan("What if T1 [0,8) and T2 [7,10)?", t)
        assert p2.kind == "compute_rewrite" and "T2 [7,10)" in p2.question
        assert answer(p2.question).detail["compute"]["value"] == 1.0

    def test_计算题不给单位不猜(self):
        t = _turn(Q_TIME)
        assert F.plan("What if the speed is 100?", t) is None

    def test_At_80kmh不再是距离(self):
        """N96 遗留：`At 80 km/h, what is the travel duration?` 曾把 80 km/h 当距离算出 60 min；
        N98 起改为英文澄清缺距离（仍不产生伪结论）。"""
        a = answer("At 80 km/h, what is the travel duration?")
        assert a.action == "clarify" and a.verdict == "NOT_APPLICABLE"
        assert a.mode == "bilingual" and a.value is None
        assert "distance" in a.text and "not a pass" in a.text


class TestEnglishClarifySupply:
    def test_缺窗用英文补窗后收敛(self):
        (r1, s1), (r2, s2), (r3, s3) = _session(
            "BC section minimum separation 3 minutes, is it satisfied?",
            "T1 [0,3), T2 [7,8)",
            "Why?")
        assert r1["action"] == "clarify" and s1["waiting"] == "window_fix"
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert s2["waiting"] is None and s2["followed"]
        assert "T1 occupies [0,3)" in s2["question"]
        assert r3["verdict"] == "ENTAILED" and "Original answer follows" in r3["answer"]

    def test_补窗后继续追问(self):
        outs = _session(
            "BC section minimum separation 3 minutes, is it satisfied?",
            "T1 occupies [0,3), T2 occupies [7,8)",
            "What if minimum separation is 9 minutes?")
        r3, s3 = outs[2]
        assert r3["verdict"] == "REFUTED" and s3["followed"]

    def test_缺容量用英文补数后收敛(self):
        (r1, s1), (r2, s2), (r3, _s3) = _session(
            "BC track segment capacity, T1 occupies [0,8), T2 uses [6,10), does it exceed capacity?",
            "capacity 2",
            "What if capacity is 1?")
        assert r1["action"] == "clarify"
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert s2["waiting"] is None
        assert r3["verdict"] == "CONFLICT"

    def test_英文补答认不出时明确拒收并保持等待(self):
        (r1, _s1), (r2, s2), (r3, s3), (r4, _s4) = _session(
            "BC track segment capacity 2, T1 occupies [0,8), does it exceed capacity?",
            "I do not know",
            "T2 [6,10)",
            "What if capacity is 1?")
        assert r2["action"] == "clarify" and s2["waiting"] == "window_fix"
        assert "[Not accepted]" in r2["answer"] and not _CJK.search(r2["answer"])
        assert r3["verdict"] == "ENTAILED"
        assert r4["verdict"] == "CONFLICT"

    def test_英文取消补格(self):
        (r1, s1), (r2, s2), (r3, _s3) = _session(
            "BC section minimum separation 3 minutes, is it satisfied?",
            "cancel",
            "BC section minimum separation 3 minutes, T1 [0,3), T2 [7,8), "
            "does it comply with the headway requirement?")
        assert r1["action"] == "clarify"
        assert s2["waiting"] is None and "Cancelled" in r2["answer"]
        assert r3["action"] == "explain" and r3["verdict"] == "ENTAILED"


class TestSessionMultiTurn:
    def test_英文多轮闭环(self):
        outs = _session(
            Q_CAP,
            "Why?",
            "What if capacity is 1?",
            "What if section is XY?",
            "Add T3 occupying [10,12)",
            "Remove T2",
        )
        verdicts = [r["verdict"] for r, _s in outs]
        assert verdicts[:3] == ["ENTAILED", "ENTAILED", "CONFLICT"]
        assert "Change the section to XY" in outs[3][1]["followed"]
        assert "Append 1 occupancy window" in outs[4][1]["followed"]
        assert "Remove T2" in outs[5][1]["followed"]
        assert outs[5][0]["verdict"] == "ENTAILED"
        # 最后一轮问句应保留之前改过的 XY、容量 1、T3，且不再有 T2
        q = outs[5][1]["question"]
        assert "XY" in q and "capacity 1" in q and "T3" in q and "T2" not in q

    def test_英文计算题多轮(self):
        outs = _session(
            Q_TIME,
            "What if the speed is 100 km/h?",
            "What if the distance is 240 km?",
        )
        assert outs[0][0]["compute"]["value"] == 90.0
        assert outs[1][0]["compute"]["value"] == 72.0
        assert outs[2][0]["compute"]["value"] == 144.0

    def test_英文超速多轮(self):
        outs = _session(
            Q_SPEED,
            "What if the speed limit is 130 km/h?",
            "What if T1 speed is 140 km/h?",
        )
        assert [r["verdict"] for r, _ in outs] == ["REFUTED", "ENTAILED", "REFUTED"]

    def test_英文孤儿Why不落兜底(self):
        (r, s), = _session("Why?")
        assert r["mode"] == "followup" and r["verdict"] is None
        assert "no previous question" in r["answer"]
        assert r["caveats"] == ["This is a follow-up notice, not a verdict"]

    def test_中文追问旧行为不回归(self):
        outs = _session(
            "BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗",
            "为什么",
            "容量改成 1",
            "再加 T3 [10,12) 呢",
        )
        assert outs[0][0]["verdict"] == "ENTAILED"
        assert "你在问上一问的依据" in outs[1][0]["answer"]
        assert outs[2][0]["verdict"] == "CONFLICT"
        assert outs[3][0]["verdict"] == "CONFLICT"
        assert "T3 占用 [10,12)" in outs[3][1]["question"]

    def test_英文首轮后中文追问仍可接(self):
        outs = _session(Q_CAP, "为什么")
        assert "你在问上一问的依据" in outs[1][0]["answer"]
        assert outs[1][0]["verdict"] == "ENTAILED"