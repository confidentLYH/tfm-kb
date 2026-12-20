"""N82（D-97）追问承接：第二句只补一格，也要答得像第一句一样有据。

这组断言全部来自「真人不会一次把话说全」这一条观察：
第一句给全，第二句只说 `为什么` / `再加 T3 [10,12) 呢` / `容量改成 1` / `那 XY 段呢`。

关键约束（不许越过）：
1. **只承接判定题**。释义、元信息、转交、计算这几类没有规范句，第二句一律当新问题。
2. **承接 = 重打一遍**。补出来的那句话必须能单独粘进系统里跑出同一个结论，
   正文里印给用户看，可核。
3. **补不出来就不补**。全删光、两段变一段判不了，都要说清楚，不许猜一个数。
"""

from __future__ import annotations

import pytest

from tfm.explain import answer
from tfm.nlu import followup as F

Q_CAP = "BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗"
Q_GAP = "AB 段最小间隔 3，T1 [0,10)，T2 [8,20)，满足最小间隔吗"


def _turn(q: str) -> F.Turn:
    t = F.remember(answer(q), q)
    assert t is not None, f"判定题应当产生可承接的一轮：{q}"
    return t


class TestRemember:
    """能承接的只有判定题。"""

    def test_判定题产生规范句(self):
        t = _turn(Q_CAP)
        assert t.kind == "capacity"
        assert t.section in ("BC", "Section_BC")
        assert "是否超容量" in t.canonical
        assert t.verdict == "ENTAILED"

    def test_释义题不产生上下文(self):
        q = "进路是什么"
        assert F.remember(answer(q), q) is None

    def test_元信息题不产生上下文(self):
        q = "你们有多少条术语"
        assert F.remember(answer(q), q) is None

    def test_计算题缺参数产生的澄清不产生上下文(self):
        """N84 起「算完了」的计算题可以承接；但还没算出来的（clarify）仍然不产生上下文。"""
        q = "距离 120 公里，要跑多久"
        assert answer(q).action == "clarify"
        assert F.remember(answer(q), q) is None

    def test_没有上一轮就不承接(self):
        assert F.plan("再加 T3 [10,12) 呢", None) is None


class TestPlan:
    """四种承接动作，各自补出一句可独立运行的话。"""

    def test_再加一段(self):
        p = F.plan("再加 T3 [10,12) 呢", _turn(Q_CAP))
        assert p.kind == "add_window"
        assert p.question == (
            "BC 区段容量为 2。T1 占用 [0,8)，T2 占用 [6,10)，T3 占用 [10,12)，是否超容量？"
        )

    def test_去掉一段(self):
        p = F.plan("去掉 T2", _turn(Q_CAP))
        assert p.kind == "drop_window"
        assert "T2" not in p.question
        assert "T1 占用 [0,8)" in p.question

    def test_改容量(self):
        p = F.plan("容量改成 1", _turn(Q_CAP))
        assert p.kind == "set_capacity"
        assert "容量为 1" in p.question
        assert "容量为 2" not in p.question

    def test_改间隔(self):
        p = F.plan("间隔改成 5", _turn(Q_GAP))
        assert p.kind == "set_gap"
        assert "最小间隔为 5" in p.question

    def test_换区段(self):
        p = F.plan("那 XY 段呢", _turn(Q_CAP))
        assert p.kind == "set_section"
        assert p.question.startswith("XY 区段")

    def test_全删光不硬补(self):
        # 两段窗删掉两段 → 一句占用都不剩，这时不能编一段窗出来
        p = F.plan("去掉 T1，还去掉 T2", _turn(Q_CAP))
        assert p.kind == "drop_window"
        assert p.question is None
        assert "至少留一段" in p.note

    def test_改容量接在间隔题后按N103跨题型承接(self):
        # N103（D-118）：上一轮是间隔题，下一句「容量改成 1」沿用同区段与占用窗按容量改判；
        # 这里两段窗重叠，峰值 2 > 容量 1，应落 CONFLICT（旧行为是整句不承接，用户要重写全题）。
        p = F.plan("容量改成 1", _turn(Q_GAP))
        assert p is not None
        assert p.kind == "cross_to_capacity"
        assert "AB 区段容量为 1" in p.question
        assert "T1 占用 [0,10)，T2 占用 [8,20)" in p.question
        assert "超容量" in p.question
        assert "跨题型承接" in p.note

    def test_没关系的话不当承接(self):
        assert F.plan("进路是什么", _turn(Q_CAP)) is None


class TestWhy:
    def test_为什么复述上一轮不重判(self):
        t = _turn(Q_CAP)
        p = F.plan("为什么", t)
        assert p.kind == "why"
        assert p.question is None
        text = F.why_text(t)
        assert t.canonical in text          # 把判定用的那句话念出来
        assert t.verdict in text            # 结论照抄，不重新判
        assert t.question in text           # 也带上一轮原话

    def test_为什么不算新问题(self):
        t = _turn(Q_CAP)
        assert F.plan("为什么", t).question is None
        assert F.plan("怎么说", t).question is None


class Test承接等于重打:
    """这是整个 N82 的正确性判据：承接出来的句子必须自己站得住。"""

    @pytest.mark.parametrize("follow", ["再加 T3 [10,12) 呢", "去掉 T2", "容量改成 1", "那 XY 段呢"])
    def test_补全句独立可判(self, follow):
        t = _turn(Q_CAP)
        p = F.plan(follow, t)
        assert p is not None and p.question
        direct = answer(p.question)
        assert direct.verdict in ("ENTAILED", "REFUTED", "CONFLICT", "NOT_APPLICABLE")
        # 只补一格，其余不许动：原始窗必须都还在（去掉 T2 的那条除外）
        if p.kind != "drop_window":
            assert "T1 占用 [0,8)" in p.question
        # 去掉 T2 只剩一段窗 → 正确的行为是反问，不是硬判；其余三类都应给出结论
        assert direct.action in ("explain", "clarify")

    def test_补全之后结论确实会变(self):
        # 容量 2 下两段窗只是首尾相接（峰值 2，不超）；容量改成 1 就该判冲突。
        # 若承接把别的东西也改了，这条会先炸。
        base = answer(Q_CAP)
        p = F.plan("容量改成 1", _turn(Q_CAP))
        after = answer(p.question)
        assert base.verdict == "ENTAILED"
        assert after.verdict == "CONFLICT"


class TestOrphan:
    """第一句就是「为什么」：这不是没读准，是缺上一句。"""

    @pytest.mark.parametrize("text", ["为什么", "然后呢", "什么意思", "凭什么"])
    def test_孤儿追问说清缺上文(self, text):
        p = F.plan(text, None)
        assert p is not None and p.kind == "orphan"
        assert p.question is None
        assert "接着上一句" in p.note
        assert "BC 段容量 2" in p.note          # 给一句能直接照抄的话

    @pytest.mark.parametrize("text", ["BC 段超容量吗", "进路是什么", "你们有多少条术语"])
    def test_正常问句不被当孤儿(self, text):
        assert F.plan(text, None) is None


class Test要加但没给全:
    """「再来一段」这种话，缺的是数据不是理解——问清楚，别回「我没读准」。"""

    def test_只说再来一段就问要车次和起止(self):
        p = F.plan("再来一段", _turn(Q_CAP))
        assert p.kind == "need_window" and p.question is None
        assert "哪列车" in p.note and "几点到几点" in p.note

    def test_只给起点就问止点(self):
        p = F.plan("如果 T3 从 10 点开始呢", _turn(Q_CAP))
        assert p.kind == "need_window" and p.question is None

    def test_只给区间不给车次就问车次(self):
        p = F.plan("[10,12) 会不会超", _turn(Q_CAP))
        assert p.kind == "need_window" and p.question is None
        assert "哪列车" in p.note

    def test_裸给一段窗且带车次就当追加(self):
        # 「T3 [10,12) 呢」是人最自然的补法：不带「再加」也要接住
        p = F.plan("T3 [10,12) 呢", _turn(Q_CAP))
        assert p.kind == "add_window"
        assert p.question.endswith("T3 占用 [10,12)，是否超容量？")

    def test_窗后面还跟着别的问题就不猜(self):
        assert F.plan("T3 [10,12) 为什么不算重叠", _turn(Q_CAP)) is None


class TestAdopt:
    """规范句再喂回去时 `nlu` 不再出现，靠 `adopt` 接力，否则链路只走一跳。"""

    def test_规范句输入没有nlu(self):
        t = _turn(Q_CAP)
        assert answer(t.canonical).detail.get("nlu") in (None, {})

    def test_adopt接力使第三句仍能承接(self):
        t1 = _turn(Q_CAP)
        p1 = F.plan("再加 T3 [10,12) 呢", t1)
        a2 = answer(p1.question)
        # N89（D-104）：规范句直接走文本检查器时不再"丢上下文"——remember 从 NLU 补回规范句。
        # 这是对旧行为（返回 None、必须靠 adopt）的**有意收紧**，第三句因此不依赖 adopt 也接得上。
        t2 = F.remember(a2, p1.question)
        assert t2 is not None and t2.canonical == p1.question
        t2b = F.adopt(t1, p1, a2, p1.question)
        assert t2b.canonical == p1.question
        p2 = F.plan("容量改成 1", t2)                    # 第三句仍然接得上
        assert p2 is not None and p2.kind == "set_capacity"
        assert "T3 占用 [10,12)" in p2.question          # 第二句加的那段还在
