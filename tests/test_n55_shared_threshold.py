"""N55（D-70）：库路径与文本路径必须用同一个阈值正则。

N54 修了「阈值说不清却被拿去算」，但留下一条更隐蔽的分裂：两条路径各写一条正则。

    answer.py  `_GAP_RE  = 间隔\\s*(\\d+)`      ← 只认「间隔 3」
    core       `GAP_VALUE_RE = 间隔\\s*(?:为|是|…)?\\s*(?:不少于|…)?\\s*(\\d+)`

于是「最小间隔不少于 3」：

- 题面写了占用窗 → 走文本路径 → 能判（`REFUTED`）；
- 题面没写窗、靠库 → `_GAP_RE` 匹配不上 → 库里没值 → `unbound`（「题面未给间隔值」）。

用户明明给了。这是同一类错（把给了说成没给），只是触发条件不同。
"""

from __future__ import annotations

import importlib

import pytest

from tfm.check.core import CAP_VALUE_RE, GAP_VALUE_RE
from tfm.explain import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json
from tfm.tsrl import parse

#: 间隔 2 的库（阈值 3 时必违反）
SHORT = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 22, 30)")
#: 间隔恰好 3
EDGE = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 23, 30)")
#: 两段重叠（峰值 2）
TWO = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ---------------------------------------------------------------- 1 正则就是同一条
class TestSingleSourceOfTruth:
    def test_gap_regex_is_shared(self):
        mod = importlib.import_module("tfm.explain.answer")
        assert mod._GAP_RE is GAP_VALUE_RE

    def test_cap_regex_is_shared(self):
        mod = importlib.import_module("tfm.explain.answer")
        assert mod._CAP_RE is CAP_VALUE_RE

    def test_core_uses_the_same_cap_regex(self):
        """`_check_capacity` 的内联正则已换成常量：`容量≥2` 这种写法两边都得认。"""
        from tfm.check import check_text
        r = check_text("BC 区段容量＝2，T1 占用 [10,20)，T2 占用 [12,16)，是否超容量？")
        assert r.status == "ENTAILED"


# ---------------------------------------------------------------- 2 同一句话两条路同结论
class TestSameVerdictBothRoutes:
    """这正是修之前分裂的地方：题面写窗能判，靠库说「没给」。"""

    @pytest.mark.parametrize("head", ["最小间隔不少于 3", "最小间隔是 3 分钟",
                                      "最小间隔为 3", "最小间隔 3 以上"])
    def test_text_route_judges(self, head):
        text = f"B—C 区段{head}。T1 占用 [10,20)，T2 占用 [22,30)，是否满足？"
        r = answer(text)
        assert r.verdict == "REFUTED", (head, r.text)
        assert r.action == "explain", head

    @pytest.mark.parametrize("head", ["最小间隔不少于 3", "最小间隔是 3 分钟"])
    def test_kb_route_judges_too(self, head):
        payload = ask_json(f"BC 区段{head}，是否满足？", store=_store(*SHORT))
        assert payload["verdict"] == "REFUTED", (head, payload["codes"])
        assert "unbound" not in payload["codes"], head

    @pytest.mark.parametrize("head", ["最小间隔不少于 3", "最小间隔是 3 分钟"])
    def test_routes_agree(self, head):
        text = f"B—C 区段{head}。T1 占用 [10,20)，T2 占用 [22,30)，是否满足？"
        kb = f"BC 区段{head}，是否满足？"
        assert answer(text).verdict == ask_json(kb, store=_store(*SHORT))["verdict"], head


# ---------------------------------------------------------------- 3 词表剩下的词
class TestRemainingVagueWords:
    def test_nearly_three(self):
        p = ask_json("BC 区段最小间隔将近 3，是否满足？", store=_store(*SHORT))
        assert p["verdict"] == "NOT_APPLICABLE"
        assert "vague_threshold" in p["codes"]

    def test_three_and_a_bit(self):
        p = ask_json("BC 区段最小间隔 3 余分钟，是否满足？", store=_store(*EDGE))
        assert p["verdict"] == "NOT_APPLICABLE"
        assert "vague_threshold" in p["codes"]


# ---------------------------------------------------------------- 4 不误伤
class TestNoFalsePositive:
    def test_plain_gap_still_judged(self):
        p = ask_json("BC 区段最小间隔 3，是否满足？", store=_store(*SHORT))
        assert p["verdict"] == "REFUTED"
        assert "vague_threshold" not in p["codes"]

    def test_plain_capacity_still_judged(self):
        p = ask_json("BC 区段容量为 1，是否超容量？", store=_store(*TWO))
        assert p["verdict"] == "CONFLICT"
        assert "vague_threshold" not in p["codes"]

    def test_at_least_form_is_not_vague(self):
        """`不少于 3` 是明确下界，不能被模糊表误伤。"""
        p = ask_json("BC 区段最小间隔不少于 3，是否满足？", store=_store(*EDGE))
        assert "vague_threshold" not in p["codes"]
        assert p["verdict"] == "ENTAILED"
