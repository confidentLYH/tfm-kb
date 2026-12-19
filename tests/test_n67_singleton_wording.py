"""N67（D-82）：过滤后只剩一列时，措辞不能把「我剔掉了」说成「库里缺车」。

三层断言：

1. **措辞**：note 必须点明「过滤后只剩一列」，且不能再出现「库里只登记了」；
   提问必须贴着方向问（`下行还有别的车吗`），不能泛问全区段。
2. **判定没动**：`NOT_APPLICABLE` / `('unbound',)` / 槽位名仍 `other_trains`——
   一个措辞修复不该牵动补全链路。
3. **不误伤**：未过滤的单窗仍说「库里只登记了」（那里是准确的）；保留侧 2 列时不受影响。
"""

from __future__ import annotations

from tfm.bench.cases_direction import DIR3
from tfm.bench.verifiable import _facts
from tfm.explain.answer import answer

STORE = _facts(DIR3)
ONE = _facts(("Occupancy(T1, Section_BC, 10, 20)",))


def _res(text: str, store=None):
    return answer(text, store=store if store is not None else STORE)


def _ask(res) -> str:
    for m in (res.detail or {}).get("missing") or []:
        if m.get("slot") == "other_trains":
            return m.get("ask", "")
    return ""


# ---------------------------------------------------------------- 1. 措辞


def test_note_says_filter_left_one_not_kb_missing():
    r = _res("BC 区段容量 2，只算下行，是否超容量？")
    note = r.detail["note"]
    assert "过滤后只剩一列" in note
    assert "库里只登记了" not in note        # 这是 N67 之前的错误归因
    assert "T1、T2" in note and "已排除" in note


def test_ask_is_about_the_filtered_direction():
    r = _res("BC 区段容量 2，只算下行，是否超容量？")
    ask = _ask(r)
    assert "下行还有别的车吗" in ask
    assert "BC 区段上还有别的列车" not in ask   # 泛问全区段
    assert "T3" in ask


def test_wording_follows_via_exclude():
    """`上行不算` = 只留下行（T3 一列），走 exclude 分支的措辞。"""
    r = _res("BC 区段容量 2，上行不算，是否超容量？")
    note = r.detail["note"]
    assert "上行不算" in note and "只有 T3 一列" in note
    assert "过滤后只剩一列" in note


def test_wording_follows_via_both():
    """两种说法指向同一侧（都保留下行），走 both 分支。"""
    r = _res("BC 区段容量 2，只算下行，上行不算，是否超容量？")
    note = r.detail["note"]
    assert "两种说法一致" in note
    assert "T3 一列" in note


# ---------------------------------------------------------------- 2. 判定没动


def test_verdict_and_codes_unchanged():
    r = _res("BC 区段容量 2，只算下行，是否超容量？")
    assert r.verdict == "NOT_APPLICABLE"
    assert r.action == "clarify"
    assert r.codes == ("unbound",)
    slots = [m["slot"] for m in r.detail["missing"]]
    assert slots == ["other_trains"]


def test_proof_still_names_kept_and_excluded():
    r = _res("BC 区段容量 2，只算下行，是否超容量？")
    proof = r.detail["proof"]
    assert proof["kept_trains"] == ["T3"]
    assert proof["excluded_trains"] == ["T1", "T2"]
    assert proof["direction_filter"] == "down"


# ---------------------------------------------------------------- 3. 不误伤


def test_untouched_single_window_keeps_original_wording():
    """没有过滤器的单窗，说「库里只登记了」是准确的，不能改。"""
    r = _res("BC 区段容量 2，是否超容量？", store=ONE)
    assert r.verdict == "NOT_APPLICABLE"
    assert "库里只登记了" in r.detail["note"]


def test_two_kept_trains_unaffected():
    r = _res("BC 区段容量 2，只算上行，是否超容量？")
    assert r.verdict == "ENTAILED"
    assert "过滤后只剩一列" not in r.detail["note"]


def test_empty_filter_code_unchanged():
    """过滤后一条不剩仍走 `direction_filter_empty`。

    措辞在 N68（D-83）被重写过（要列出去哪了），所以这里**只钉码**，
    文本断言交给 `test_n68_empty_wording.py`——同一条话术不写两份断言。
    """
    r = _res("BC 区段容量 2，只算上行，是否超容量？",
             store=_facts(('Travels(T3, Section_BC, "down")',
                           "Occupancy(T3, Section_BC, 0, 10)")))
    assert "direction_filter_empty" in r.codes
    assert r.verdict == "NOT_APPLICABLE"
