"""N14：结构题优先走知识库（`answer(..., store=...)` → `check_*_kb`）。

N13 只是让 `check_*_kb` "可被调用"；这一层把它接进 `explain.answer` 的路由，
于是"库里有事实"才真的会改变回答。这里钉住四件事：

1. 库里有该区段的占用窗 → 走 KB，且 trace 明确标注来源；
2. **题面没写窗**、库里说"止未知（open）" → 答澄清，不能编一个端点；
3. 库里没有该区段的窗 → 回落题面正则，答案不变；
4. **N45（D-58）反转了权威顺序**：题面自己写了窗时以**题面**为准，库里的窗不参与，
   写法不同则加 `kb_disagrees` 并说明库里是什么。N14 的"库为准"只保留给
   「题面没写窗」的情形——理由是答的必须是用户问的那组数据，且题面窗带开闭、
   库窗没有。这是有意的反转，不是回归。
"""

from __future__ import annotations

from tfm.explain import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

Q_CAPACITY = "区段 B—C 容量为 1。T1 占用 [10,20)，T2 占用 [18,23)。是否存在资源冲突？"
Q_GAP = ("区段 B—C 容量为 1。规则要求同一区段相邻占用之间至少间隔 2 个时间单位。"
         "T1 占用 [10,20)，T2 占用 [20,23)。是否满足最小间隔？")


def _store(*facts: str) -> FactStore:
    s = FactStore()
    for f in facts:
        s.add(Fact.from_ast(parse(f"fact {f};")[0].atom))
    return s


CLOSED = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 18, 23)")
TOUCHING = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 20, 23)")


def test_capacity_uses_kb_route():
    a = answer(Q_CAPACITY, store=_store(*CLOSED))
    assert a.action == "explain" and a.route == "check"
    assert a.verdict == "CONFLICT"
    assert "check:source=kb" in a.trace
    assert "峰值 2" in a.text


def test_open_window_turns_into_clarification():
    """题面**没写窗**、库里止未知 → 只能追问，不能编一个端点。

    N45（D-58）之前这条题的题面里是带窗的，靠"库为准"压住；现在题面窗优先，
    所以要验"库里 open 必须追问"就得让题面真的不写窗。
    """
    a = answer("区段 B—C 容量为 1，是否存在资源冲突？",
               store=_store('Occupancy(T1, Section_BC, 10, "open")',
                            "Occupancy(T2, Section_BC, 18, 23)"))
    assert a.action == "clarify" and a.codes == ("unbound",)
    assert "check:source=kb" in a.trace
    assert "T1" in a.text and "端点未知" in a.text
    assert "峰值 2" not in a.text


def test_open_in_kb_does_not_block_question_windows():
    """题面写了完整窗、库里那条止未知 → 按题面算，并说出库里不完整（D-58）。"""
    a = answer(Q_CAPACITY, store=_store('Occupancy(T1, Section_BC, 10, "open")',
                                       "Occupancy(T2, Section_BC, 18, 23)"))
    assert a.action == "explain" and a.verdict == "CONFLICT"
    assert "kb_disagrees" in a.codes
    assert "峰值 2" in a.text


def test_missing_section_falls_back_to_text_path():
    """库里只有别的区段的窗 → 回落题面正则，结论仍是 CONFLICT。"""
    a = answer(Q_CAPACITY, store=_store("Occupancy(T1, Section_XY, 10, 20)",
                                       "Occupancy(T2, Section_XY, 18, 23)"))
    assert a.action == "explain" and a.verdict == "CONFLICT"
    assert "check:source=text" in a.trace


def test_no_store_keeps_old_behaviour():
    a = answer(Q_CAPACITY)
    assert a.action == "explain" and a.verdict == "CONFLICT"
    assert "check:source=text" in a.trace


def test_gap_uses_kb_route():
    a = answer(Q_GAP, store=_store(*TOUCHING))
    assert a.action == "explain" and a.route == "check"
    assert a.verdict == "REFUTED"
    assert "check:source=kb" in a.trace


def test_question_windows_win_over_conflicting_kb():
    """题面说交叠、库里说不交叠 → 按**题面**算（D-58 反转 N14 的权威顺序）。

    用户写了两段交叠的窗问"有没有冲突"，答"没有"是答另一道题。
    库里的写法必须说出来，否则用户不知道自己的数据被替换过。
    """
    a = answer(Q_CAPACITY, store=_store(*TOUCHING))
    assert a.verdict == "CONFLICT"
    assert "峰值 2" in a.text
    assert "kb_disagrees" in a.codes
    assert "20" in a.text and "23" in a.text      # 库里的窗被念出来
    assert "check:source=kb" in a.trace


def test_text_without_section_stays_on_text_path():
    a = answer("容量为 1。T1 占用 [10,20)，T2 占用 [18,23)。是否存在资源冲突？",
               store=_store(*CLOSED))
    assert a.verdict == "CONFLICT"
    assert "check:source=text" in a.trace
