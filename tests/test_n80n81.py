"""N80（D-95）元信息模式 + N81（D-96）区间重叠题型。

这两轮都是**12 人试用试出来的**，所以断言写法也跟着试用走：
每条断言对应一位模拟用户的一句原话，防止以后改词表时"这个问题又答不上了"。

背景数字：试用 12 人 × 3 问 = 36 问，改前 11 问落到兜底「这句我没读准」，改后 0 问。
"""

from __future__ import annotations

import pytest

from tfm.explain import answer
from tfm.modes import meta
from tfm.numeric import tasks
from tfm.numeric.card import card


class TestMetaMode:
    """N80：问「系统自己」不许回「我没读准」。"""

    @pytest.mark.parametrize("q,kind", [
        ("Occupancy 是哪个条款定义的", "clause_of_pred"),        # 师-1
        ("你们的谓词和标准怎么对齐的", "alignment"),              # 师-2
        ("同一列车两段窗重叠了会怎样", "overlap_rule"),           # 师-2
        ("怎么调用你的接口", "api"),                              # 生-2
        ("你的接口返回什么字段", "schema"),                       # 企-3
        ("schema 版本是多少", "schema"),                          # 企-3
        ("你们的数据从哪来", "corpus"),                           # 外-3
        ("有多少条标准条款", "scale"),                            # 外-3
        ("能不能私有化部署", "deploy"),                           # 企-3
        ("这算拥堵吗", "not_judged"),                             # 企-2
    ])
    def test_试用里的原话都能落到具体类别(self, q, kind):
        a = answer(q)
        assert a.mode == "meta", f"{q} 掉回了 {a.mode}"
        assert a.detail["meta"]["kind"] == kind
        assert a.grade == "P"

    def test_条款出处给到条款号与行号(self):
        a = answer("HasTrainSpeed 是哪个条款定义的")
        assert "6.2" in a.text
        assert "506" in a.text

    def test_标准没有的谓词如实说是自造(self):
        """Occupancy 不是标准词——不能说「出自某条」，那是编。"""
        a = answer("Occupancy 是哪个条款定义的")
        assert "查不到条款号" in a.text
        assert "自造" in a.text
        assert "alignment.json" in a.text

    def test_规模数字是现场数的而不是写死的(self):
        from tfm.bench.verifiable import CASES  # noqa: PLC0415

        a = answer("有多少条标准条款")
        assert f"条款 {len(meta._standards())} 条" in a.text
        assert f"题库 {len(CASES)} 题" in a.text

    def test_契约字段取自契约模块(self):
        from tfm.llm import contract  # noqa: PLC0415

        a = answer("schema 版本是多少")
        assert contract.SCHEMA_VERSION in a.text

    def test_带数字或窗的句子不进元信息(self):
        """护栏：判定题里有「多少」「条」这类词，不能被元信息抢走。"""
        assert meta.looks_meta("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗") is False
        assert answer("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗").verdict == "ENTAILED"

    def test_判定与释义仍走原路(self):
        assert answer("什么是占用窗").mode == "definition"
        assert answer("你能干什么").mode == "capability"
        assert answer("帮我排个运行图").mode == "handoff"


class TestIntervalOverlap:
    """N81：两段窗「重叠吗」是唯一答案的判定，不该拒答。"""

    def test_端点相接不算重叠(self):
        r = tasks.solve("T1 [0,8) 和 T2 [8,10) 会不会被判成重叠")
        assert r.task == "interval_overlap"
        assert r.status == "REFUTED"
        assert "开区间端" in r.note

    def test_真重叠给长度(self):
        r = tasks.solve("T1 [10,20) 和 T2 [12,16) 重叠吗")
        assert r.status == "ENTAILED"
        assert r.value == 4.0

    def test_不相交且不接触(self):
        r = tasks.solve("T1 [0,5) 与 T2 [10,15) 重叠吗")
        assert r.status == "REFUTED"
        assert "相距 5" in r.note

    def test_两端都闭时单点算重叠(self):
        r = tasks.solve("T1 [0,8] 和 T2 [8,10] 重叠吗")
        assert r.status == "ENTAILED"
        assert r.value == 0.0

    def test_写反的窗拒判(self):
        r = tasks.solve("T1 [8,0) 和 T2 [8,10) 重叠吗")
        assert r.status == "NOT_APPLICABLE"

    @pytest.mark.parametrize("q", [
        "T1 [0,8) 和 T2 [8,10) 会不会被判成重叠",
        "T1 [10,20) 和 T2 [12,16) 重叠吗",
        "T1 [0,5) 与 T2 [10,15) 重叠吗",
        "T1 [0,8] 和 T2 [8,10] 重叠吗",
    ])
    def test_每条都可独立复算(self, q):
        assert all(c.ok for c in tasks.verify(tasks.solve(q)))

    def test_端到端是_可复算_B_级(self):
        a = answer("T1 [0,8) 和 T2 [8,10) 会不会被判成重叠")
        assert (a.mode, a.grade, a.verdict) == ("compute", "B", "REFUTED")
        box = card("T1 [0,8) 和 T2 [8,10) 会不会被判成重叠")
        assert box["all_passed"] is True and box["grade"] == "B"
        assert box["task_cn"] == "两段占用窗是否重叠"

    def test_不抢判定题的判定(self):
        """带「重叠」但不是区间题（如只是问超容量）不能被这个题型吃掉。"""
        r = tasks.solve("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert r.task != "interval_overlap"


class TestHandoffCues:
    """N80 顺带补的转交触发词——试用里 3 句原本掉兜底。"""

    @pytest.mark.parametrize("q,family", [
        ("能不能做方案比选", "optimization"),
        ("以后能替代调度员吗", "boundary"),   # N83 起单列「能力边界」一族
        ("啥时候晚点", "prediction"),
    ])
    def test_补词后都进转交(self, q, family):
        a = answer(q)
        assert a.mode == "handoff"
        assert a.detail["handoff"]["kind"] == family
