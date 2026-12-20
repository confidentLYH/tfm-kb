"""N89（D-104）：70 人真机试跑暴露的四处修补。

1. 同义问法直接走文本检查器时，上一轮也要可承接（「容量改成 1 呢」「为什么」不再说没有上一问）；
2. 超速题的第二句可以只改限速或只改速度（原话里的单位原样保留）；
3. 「换成 2000 veh/h 呢」在通行能力/需求两个量之间不猜，改为追问要改哪一个；
4. 非专业用户的口语化自述问法（「这系统是干嘛的」「你是什么」「这系统靠谱吗」）归能力自述；
   「翻译…」归转交，不再被误读成容量判定。
"""

from __future__ import annotations

import pytest

from tfm.explain import answer
from tfm.nlu import followup as F
from tfm.serve.handler import handle
from tfm.serve.session import SessionStore


Q_VARIANT = "BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗"
Q_SPEED = "限速 80 km/h，T1 跑 90 km/h，超速了吗"
Q_CAPDEM = "某路段通行能力 1800 veh/h，需求 1950 veh/h，超出多少"


def _ask(sid: str, q: str, store: SessionStore):
    out = handle({"id": "t", "question": q, "session": sid}, sessions=store)
    return out["response"], out["session"]


class TestVariantFollowable:
    """70 人试跑：S02 用「BC 区段容量 2，T1 占用…」被判对，下一句却被当成新题。"""

    def test_同义容量问法可承接(self):
        s = SessionStore()
        r1, s1 = _ask("a", Q_VARIANT, s)
        assert r1["verdict"] == "ENTAILED"
        assert s1["followable"] is True
        t = F.remember(answer(Q_VARIANT), Q_VARIANT)
        assert t is not None and t.kind == "capacity"
        assert "是否超容量" in t.canonical

    def test_容量改成1_真的重判(self):
        s = SessionStore()
        r1, _ = _ask("b", Q_VARIANT, s)
        assert r1["verdict"] == "ENTAILED"
        r2, s2 = _ask("b", "容量改成 1 呢", s)
        assert r2["action"] == "explain" and r2["verdict"] == "CONFLICT"
        assert s2["followed"] == "容量阈值改成 1"
        assert "容量 1" in r2["answer"]

    def test_为什么复述上一问(self):
        s = SessionStore()
        _ask("c", Q_VARIANT, s)
        r2, s2 = _ask("c", "为什么", s)
        assert "上一问是" in r2["answer"]
        assert s2["followed"]

    def test_KB路径不靠题面补上下文(self):
        """facts 给的容量题，题面自己没写窗——不能补出规范句（补了会换结论）。"""
        from types import SimpleNamespace

        fake = SimpleNamespace(action="explain", verdict="ENTAILED", text="", trace=("check:kind=capacity", "check:source=kb"))
        assert F._recover_direct_check(fake, "BC 区段容量 2，是否超容量？", {"kind": "capacity"}) is None


class TestSpeedRewrite:
    def test_改限速(self):
        s = SessionStore()
        r1, _ = _ask("d", Q_SPEED, s)
        assert r1["verdict"] == "REFUTED"
        r2, s2 = _ask("d", "限速改成 100 km/h 呢", s)
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert s2["followed"] and "限速" in s2["followed"]

    def test_改速度(self):
        s = SessionStore()
        _ask("e", Q_SPEED, s)
        r2, s2 = _ask("e", "速度改成 60 km/h 呢", s)
        assert r2["verdict"] == "ENTAILED"
        assert "60" in r2["answer"]

    def test_没写单位时改写不硬判(self):
        """原话没写单位：承接成立，但重判必须因单位不明而澄清，不许默认 km/h。"""
        s = SessionStore()
        _ask("f", "限速 80，T1 跑 90，超速了吗", s)
        r2, s2 = _ask("f", "限速改成 100 呢", s)
        assert s2["followed"]
        assert r2["action"] == "clarify"
        assert "单位" in r2["answer"]

    def test_速度题为什么(self):
        s = SessionStore()
        _ask("g", Q_SPEED, s)
        r2, _ = _ask("g", "为什么", s)
        assert "上一问是" in r2["answer"] and "REFUTED" in r2["answer"]


class TestCapacityDemandAmbiguity:
    def test_只给一个数时追问改哪一个(self):
        s = SessionStore()
        r1, _ = _ask("h", Q_CAPDEM, s)
        assert r1["verdict"] == "REFUTED"
        r2, s2 = _ask("h", "换成 2000 veh/h 呢", s)
        assert r2["action"] == "clarify"
        assert "通行能力" in r2["answer"] and "需求" in r2["answer"]
        assert "要改的是哪一个" in r2["answer"]

    def test_指明需求后按新数重算(self):
        s = SessionStore()
        _ask("i", Q_CAPDEM, s)
        r2, _ = _ask("i", "需求改成 2000 veh/h 呢", s)
        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert "200.0" in r2["answer"]

    def test_指明通行能力后按新数重算(self):
        s = SessionStore()
        _ask("j", Q_CAPDEM, s)
        r2, _ = _ask("j", "通行能力改成 1700 veh/h 呢", s)
        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert "250.0" in r2["answer"]


class TestColloquialCapability:
    @pytest.mark.parametrize("q", [
        "这系统是干嘛的", "这个系统是干什么的", "你是什么", "你是谁",
        "这系统靠谱吗", "你是干什么的", "这系统有什么用",
    ])
    def test_口语自述问法归能力自述(self, q):
        a = answer(q)
        assert a.action == "explain" and a.mode == "capability"
        assert "我能答三类问题" in a.text

    @pytest.mark.parametrize("q,term", [("交通量是什么", "交通量"), ("什么是列车", "列车")])
    def test_不抢术语释义(self, q, term):
        a = answer(q)
        assert a.mode == "definition"
        assert term in a.text

    @pytest.mark.parametrize("q", ["翻译一下 capacity", "translate capacity into Chinese", "把 capacity 翻译成中文"])
    def test_翻译请求转交而不是误判容量(self, q):
        a = answer(q)
        assert a.mode == "handoff" and a.verdict in ("NOT_APPLICABLE", None)
        # N95：纯英文问句用英文交接单（I do not do …）；中文问句仍是「不做」。
        assert "不做" in a.text or "I do not do" in a.text