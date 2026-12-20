# -*- coding: utf-8 -*-
"""N111（D-126）：第 13 轮 90 人模拟试用收口。

覆盖本轮真实网页试用暴露的 8 处窄缺口：
1. 泛指区段容量题后 `加 T3 占用 [8,12) 呢` 追加承接；
2. 单线最小延误口语写法（无括号/无「时」）可算，改数明确提示完整重写；
3. 重叠式 `T2 占用改成 [8,12) 呢` 承接；
4. 缺容量不再被「占用」编译分支误报成缺窗，乱答被没收后可补对；
5. 超速题补单位双写后仍记住车次，`为什么` 可复述；
6. 英文平均速度后 `Convert 36 km/h to m/s` 当新换算题，不被当追问拒收；
7. 中英混写「capacity 是 Occupancy 吗」给术语 vs 谓词辨析；
8. 「早上好」问候走 meta；`DE 段` 保留区段人话名。
"""

from __future__ import annotations

from tfm.llm.contract import ask_json
from tfm.modes import meta
from tfm.serve.handler import handle
from tfm.serve.session import SessionStore


def _ask(store: SessionStore, q: str, sid: str = "n111") -> tuple[dict, dict]:
    out = handle({"id": "t", "question": q, "session": sid}, sessions=store)
    assert out.get("ok") is True, out
    return out["response"], out["session"]


class TestAddWindowBareJia:
    def test_泛指区段容量后加车承接(self):
        st = SessionStore()
        r1, _ = _ask(st, "该区段容量 3，T1 占用 [0,6)，T2 占用 [4,9)，超容量吗", "a1")
        assert r1["action"] == "explain" and r1["verdict"] == "ENTAILED"
        r2, s2 = _ask(st, "加 T3 占用 [8,12) 呢", "a1")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert "T2∩T3=[8,9)" in r2["answer"]
        assert "追加 1 段占用" in (s2.get("followed") or "")
        r3, s3 = _ask(st, "为什么", "a1")
        assert "T3 占用 [8,12)" in r3["answer"] and "复述上一问" in (s3.get("followed") or "")

    def test_已有写法再加仍正常(self):
        st = SessionStore()
        _ask(st, "BC 区段容量 2，T1 占用 [0,4)，T2 占用 [5,8)，超容量吗", "a2")
        r, s = _ask(st, "再加 T3 占用 [2,3) 呢", "a2")
        assert r["action"] == "explain" and r["verdict"] == "ENTAILED"
        assert "T1∩T3=[2,3)" in r["answer"]
        assert "追加 1 段占用" in (s.get("followed") or "")


class TestMilpPlainWording:
    def test_无括号口语单线延误可算(self):
        a = ask_json("T1 计划 0 进入占用 3，T2 计划 2 进入占用 2，最小间隔 1，最小总延误是多少")
        assert a["action"] == "explain" and a["verdict"] == "ENTAILED" and a.get("mode") == "compute"
        assert "最小总延误" in a["answer"] and "数值 2" in a["answer"]

    def test_单线延误改单数明确提示重写(self):
        st = SessionStore()
        r1, _ = _ask(st, "T1 计划 0 进入占用 3，T2 计划 2 进入占用 2，最小间隔 1，最小总延误是多少", "m1")
        assert r1["action"] == "explain"
        r2, s2 = _ask(st, "T2 占用改成 3 呢", "m1")
        assert r2["action"] == "clarify" and r2.get("mode") == "followup"
        assert "暂不支持只改一个数" in r2["answer"]
        assert "不支持只改一个数" in (s2.get("followed") or "")


class TestOverlapRewriteWithOccupancyWord:
    def test_T2占用改成承接(self):
        st = SessionStore()
        r1, _ = _ask(st, "T1 占用 [0,8) 和 T2 占用 [3,10) 重叠吗", "o1")
        assert r1["action"] == "explain" and r1["verdict"] == "ENTAILED"
        r2, s2 = _ask(st, "T2 占用改成 [8,12) 呢", "o1")
        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert "把 T2 的占用窗换成 [8,12)" in (s2.get("followed") or "")
        assert "在 8 这一点相接" in r2["answer"]

    def test_不带占用旧写法仍承接(self):
        st = SessionStore()
        _ask(st, "T1 [0,8) 和 T2 [3,10) 重叠吗", "o2")
        r, _ = _ask(st, "T2 改成 [8,12) 呢", "o2")
        assert r["action"] == "explain" and r["verdict"] == "REFUTED"


class TestMissingCapacityNotMisreported:
    def test_缺容量只问容量不问窗(self):
        st = SessionStore()
        r, s = _ask(st, "DE 区段，T1 占用 [0,5)，T2 占用 [4,7)，超容量吗", "c1")
        assert r["action"] == "clarify" and r["verdict"] == "NOT_APPLICABLE"
        assert "容量上限" in r["answer"] and "缺占用起始时刻" not in r["answer"]
        assert "还没有任何占用窗" not in r["answer"]
        assert s.get("waiting") == "capacity"
        assert "signature" not in (r.get("codes") or ())

    def test_乱答没收后可补对(self):
        st = SessionStore()
        _ask(st, "DE 区段，T1 占用 [0,5)，T2 占用 [4,7)，超容量吗", "c2")
        r2, s2 = _ask(st, "我猜大概三列吧", "c2")
        assert r2["action"] == "clarify" and "没从" in r2["answer"] and "读到数" in r2["answer"]
        assert s2.get("waiting") == "capacity"
        r3, s3 = _ask(st, "容量是 1", "c2")
        assert r3["action"] == "explain" and r3["verdict"] == "CONFLICT"
        assert "超员 1 列" in r3["answer"] and s3.get("waiting") is None


class TestMisoperationRecovery:
    def test_反序窗被拒后改对仍承接(self):
        st = SessionStore()
        _ask(st, "T1 占用 [0,8) 和 T2 占用 [3,10) 重叠吗", "r1")
        r2, _ = _ask(st, "T2 占用改成 [12,8) 呢", "r1")
        assert r2["action"] == "refuse" and "reversed" in (r2.get("codes") or ())
        r3, s3 = _ask(st, "T2 占用改成 [8,12) 呢", "r1")
        assert r3["action"] == "explain" and r3["verdict"] == "REFUTED"
        assert "把 T2 的占用窗换成 [8,12)" in (s3.get("followed") or "")

    def test_加车漏窗先追问再补窗(self):
        st = SessionStore()
        _ask(st, "BC 区段容量 2，T1 占用 [0,4)，T2 占用 [5,8)，超容量吗", "r2")
        r2, s2 = _ask(st, "加 T3 呢", "r2")
        assert r2["action"] == "clarify" and r2.get("mode") == "followup"
        assert "哪列车" in r2["answer"] and "不会替你编" in r2["answer"]
        assert "要加一段占用" in (s2.get("followed") or "")
        r3, s3 = _ask(st, "T3 占用 [2,3)", "r2")
        assert r3["action"] == "explain" and r3["verdict"] == "ENTAILED"
        assert "T1∩T3=[2,3)" in r3["answer"]
        assert "追加 1 段占用" in (s3.get("followed") or "")


class TestSpeedUnitRewriteAndWhy:
    def test_补单位双写后为什么可复述(self):
        st = SessionStore()
        r1, _ = _ask(st, "限速 70，T3 跑 85，超速吗", "s1")
        assert r1["action"] == "explain" and r1["verdict"] == "REFUTED"
        r2, s2 = _ask(st, "速度是 85 km/h，限速 70 km/h 呢", "s1")
        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert "85 km/h" in (s2.get("followed") or "")
        assert "T3 跑 85" in r2["answer"] or "T3 速度记为 85" in r2["answer"]
        r3, s3 = _ask(st, "为什么", "s1")
        assert "T3 跑 85 km/h" in r3["answer"] and "复述上一问" in (s3.get("followed") or "")


class TestEnglishConvertIsNewQuestion:
    def test_平均速度后换算不被当追问(self):
        st = SessionStore()
        _ask(st, "What is the formula for average speed?", "e1")
        _ask(st, "240 km in 3 hours, what is the average speed?", "e1")
        r, s = _ask(st, "Convert 36 km/h to m/s", "e1")
        assert r["action"] == "explain" and r["verdict"] == "ENTAILED" and r.get("mode") == "compute"
        assert "36 km/h = 10 m/s" in r["answer"] and "2/2" in r["answer"]
        assert not (s.get("followed") or "")


class TestTermVsPredicate:
    def test_capacity对Occupancy给辨析(self):
        a = ask_json("capacity 是 Occupancy 吗")
        assert a["action"] == "explain" and a.get("mode") == "definition"
        assert "不是同一个东西" in a["answer"] and "容量" in a["answer"]
        assert "Occupancy" in a["answer"] and "元数 4" in a["answer"]
        assert "未读准" not in a["answer"] and "signature" not in (a.get("codes") or ())

    def test_普通概念区别仍走pair(self):
        a = ask_json("容量和占用窗有什么区别")
        assert a["action"] == "explain" and a.get("mode") == "definition"
        assert "两条都在库里" in a["answer"]

    def test_未知右边不乱比(self):
        a = ask_json("capacity 是 FooBar 吗")
        assert a["action"] != "explain" or a.get("mode") != "definition" or "不是同一个东西" not in a["answer"]


class TestGreetingAndSectionLabel:
    def test_早上好不再落签名拒答(self):
        assert meta.looks_meta("早上好") is True
        a = ask_json("早上好")
        assert a["action"] == "explain" and a.get("mode") == "meta"
        assert "你好。" in a["answer"] and "signature" not in (a.get("codes") or ())

    def test_DE段保留人话名(self):
        a = ask_json("DE 段最小间隔 3 分钟，满足最小间隔吗")
        assert a["action"] == "clarify" and a["verdict"] == "NOT_APPLICABLE"
        assert "DE 区段" in a["answer"] and "该区段" not in a["answer"]