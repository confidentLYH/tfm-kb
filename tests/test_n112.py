# -*- coding: utf-8 -*-
"""N112（D-127）：第 13 轮边界的自查收口——简写占用窗 + 反序窗拒答说清。

起因（可复现的自查发现，不是新功能扩张）：
1. 中文整句判定只写了单条简写窗 `T1 [0,2)`（「占用」省略）时，结构检查认不出，
   原追问会说「还没有任何占用窗」——把用户明明写了的窗说成没写；两条简写窗
   只是因为触发过同义归一才碰巧走通，口径不一致。现在同义归一读出窗而原追问
   声称零条窗时，改用规范化追问（「只看到 T1 一条占用窗」），补第二条可判。
2. 数值重叠题窗写反（`[12,8)`）只带诊断码 `reversed`，该码原先不在拒答策略表，
   拒答退化成「本次不作答：没有可交付的结论」。现在 `reversed` 登记为 refuse，
   拒答明确说清「止点早于起点、写反了、改成起 < 止」，任务名显示中文。
"""

from __future__ import annotations

from tfm.explain.policy import CODE_POLICY, action_for, reasons_for
from tfm.explain.render import task_zh
from tfm.llm.contract import ask_json
from tfm.serve.handler import handle
from tfm.serve.session import SessionStore


def _ask(store: SessionStore, q: str, sid: str = "n112") -> tuple[dict, dict]:
    out = handle({"id": "t", "question": q, "session": sid}, sessions=store)
    assert out.get("ok") is True, out
    return out["response"], out["session"]


class TestSingleShorthandWindow:
    def test_单条简写窗不再被说成没写_间隔(self):
        a = ask_json("DE 区段最小间隔 3 分钟，T1 [0,2)，是否满足间隔？")
        assert a["action"] == "clarify" and a["verdict"] == "NOT_APPLICABLE"
        assert "只看到 T1 一条占用窗" in a["answer"]
        assert "还没有任何占用窗" not in a["answer"]
        assert "已按同义说法归一为" in a["answer"]
        assert "signature" not in (a.get("codes") or ())

    def test_单条简写窗不再被说成没写_容量(self):
        a = ask_json("DE 区段容量 2，T1 [0,2)，超容量吗")
        assert a["action"] == "clarify" and a["verdict"] == "NOT_APPLICABLE"
        assert "只看到 T1 一条占用窗" in a["answer"]
        assert "还没有任何占用窗" not in a["answer"]
        assert "已按同义说法归一为" in a["answer"]

    def test_单条简写窗等待态补第二条后收敛_间隔(self):
        st = SessionStore()
        r1, s1 = _ask(st, "DE 区段最小间隔 3 分钟，T1 [0,2)，是否满足间隔？", "w1")
        assert r1["action"] == "clarify" and s1.get("waiting") == "other_trains"
        assert "还没有任何占用窗" not in r1["answer"]
        r2, s2 = _ask(st, "T2 占用 [5,8)", "w1")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert "DE 区段最小间隔为 3" in r2["answer"] and "T1 占用 [0,2)" in r2["answer"]
        assert s2.get("waiting") is None

    def test_单条简写窗等待态补第二条后收敛_容量(self):
        st = SessionStore()
        r1, s1 = _ask(st, "DE 区段容量 1，T1 [0,2)，超容量吗", "w2")
        assert r1["action"] == "clarify" and s1.get("waiting") == "other_trains"
        r2, _ = _ask(st, "T2 占用 [1,3)", "w2")
        assert r2["action"] == "explain" and r2["verdict"] == "CONFLICT"
        assert "超员 1 列" in r2["answer"]

    def test_无空格简写窗两条可直接判(self):
        a = ask_json("DE 区段容量 2，T1[0,2)，T2[5,8)，超容量吗")
        assert a["action"] == "explain" and a["verdict"] == "ENTAILED"
        assert "T1 占用 [0,2)，T2 占用 [5,8)" in a["answer"]

    def test_带左全角括号的简写窗两条可直接判(self):
        a = ask_json("DE 区段容量 2，T1（0,2)，T2（5,8)，超容量吗")
        assert a["action"] == "explain" and a["verdict"] == "ENTAILED"
        assert "T1 占用 [0,2)，T2 占用 [5,8)" in a["answer"]

    def test_泛指区段简写窗保留X区段(self):
        a = ask_json("某段最小间隔 4 分钟，T1 [0,3)，T2 [6,10)，满足最小间隔吗")
        assert a["action"] == "explain" and a["verdict"] == "REFUTED"
        assert "X 区段" in a["answer"] and "未命名" not in a["answer"]

    def test_英文单窗路径不被中文规范追问污染(self):
        out = ask_json("BC section capacity 2, T1 [0,8), is it over capacity?")
        assert out["action"] == "clarify"
        assert "occupancy window" in out["answer"]
        assert "只看到" not in out["answer"] and "已按同义说法归一" not in out["answer"]


class TestReversedRefusalExplained:
    def test_reversed已登记为拒答且有理由(self):
        assert CODE_POLICY["reversed"][0] == "refuse"
        assert action_for({"reversed"}) == "refuse"
        assert any("止点早于起点" in s for s in reasons_for({"reversed"}))

    def test_反序重叠窗拒答说清怎么改(self):
        st = SessionStore()
        _ask(st, "T1 [0,8) 和 T2 [3,10) 重叠吗", "rv1")
        r2, s2 = _ask(st, "T2 占用改成 [12,8) 呢", "rv1")
        assert r2["action"] == "refuse" and "reversed" in (r2.get("codes") or ())
        text = r2["answer"]
        assert "本次不作答（占用窗是否重叠）" in text
        assert "止点早于起点" in text and "写反了" in text and "起 < 止" in text
        assert "interval_overlap" not in text and "没有可交付的结论" not in text
        # 仍不自动交换端点，但保留上一问供改正
        assert s2.get("waiting") is None
        r3, s3 = _ask(st, "T2 占用改成 [8,12) 呢", "rv1")
        assert r3["action"] == "explain" and r3["verdict"] == "REFUTED"
        assert "把 T2 的占用窗换成 [8,12)" in (s3.get("followed") or "")

    def test_任务名人读映射(self):
        assert task_zh("interval_overlap") == "占用窗是否重叠"
        assert task_zh("milp_order") == "单线区段顺序占用最小总延误"
        assert task_zh("unknown_task") == "unknown_task"