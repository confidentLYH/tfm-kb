"""N19（D-27）：阈值来源必须可审计。

这组测试钉的是**"数字从哪来"**，不是"检查算得对不对"（那是 N13–N18 的事）。
四条铁律：
1. 优先级：调用方 > 题面 > 库 > 无；
2. 无来源必须拒判（`NOT_APPLICABLE` + `unbound`），不许默认 1；
3. 来源要写进 `proof`，下游能查；
4. 库里多条取**最大**（保守），并说明取了几条。
"""

from __future__ import annotations

from tfm.check import check_capacity_kb, check_gap_kb
from tfm.check.limits import (CAPACITY_PRED, GAP_PRED, Threshold, read_threshold,
                              resolve_capacity, resolve_min_gap)
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BC = "Section_BC"
OVERLAP = ("Occupancy(T1, Section_BC, 10, 20)",
           "Occupancy(T2, Section_BC, 18, 23)")


def _store(*facts: str) -> FactStore:
    s = FactStore()
    for f in facts:
        s.add(Fact.from_ast(parse(f"fact {f};")[0].atom))
    return s


# ------------------------------------------------------------------ 优先级

def test_priority_caller_wins_over_all():
    s = _store(f"{CAPACITY_PRED}({BC}, 3)", *OVERLAP)
    t = resolve_capacity(s, BC, explicit=1, text_value=5)
    assert t.value == 1.0 and t.source == "caller"


def test_priority_text_beats_kb():
    s = _store(f"{CAPACITY_PRED}({BC}, 3)", *OVERLAP)
    t = resolve_capacity(s, BC, text_value=2)
    assert t.value == 2.0 and t.source == "text"


def test_priority_kb_used_when_nothing_else():
    s = _store(f"{CAPACITY_PRED}({BC}, 2)", *OVERLAP)
    t = resolve_capacity(s, BC)
    assert t.value == 2.0 and t.source == "kb"


def test_no_source_anywhere():
    t = resolve_capacity(_store(*OVERLAP), BC)
    assert not t.known and t.source == "none"
    assert CAPACITY_PRED in t.note


# ------------------------------------------------------------------ 保守取值

def test_duplicate_same_value_is_not_conflict():
    """同值重复声明只是冗余，不是冲突：仍给 2。"""
    s = _store(f"{CAPACITY_PRED}({BC}, 2)", f"{CAPACITY_PRED}({BC}, 2)",
               f"{CAPACITY_PRED}(Section_XY, 9)")
    t = resolve_capacity(s, BC)
    assert t.value == 2.0 and t.source == "kb"


def test_distinct_values_conflict_by_default():
    """N21（D-29）：两个不同值 → 不选，报冲突。"""
    s = _store(f"{CAPACITY_PRED}({BC}, 2)", f"{CAPACITY_PRED}({BC}, 3)")
    t = resolve_capacity(s, BC)
    assert t.value is None and t.source == "conflict"
    assert "2" in t.note and "3" in t.note


def test_conflict_can_be_downgraded_to_max_explicitly():
    """旧行为保留但必须显式要：`on_conflict="max"`。"""
    s = _store(f"{CAPACITY_PRED}({BC}, 2)", f"{CAPACITY_PRED}({BC}, 3)")
    t = resolve_capacity(s, BC, on_conflict="max")
    assert t.value == 3.0 and t.source == "kb" and "max" in t.note


def test_values_are_deduped_and_sorted():
    from tfm.check.limits import read_values
    s = _store(f"{CAPACITY_PRED}({BC}, 3)", f"{CAPACITY_PRED}({BC}, 2)",
               f"{CAPACITY_PRED}({BC}, 3)")
    assert read_values(s, CAPACITY_PRED, BC) == [2.0, 3.0]


def test_other_section_fact_not_borrowed():
    """别的区段的容量不得被借用——否则就是"最像的那条"猜法。"""
    s = _store(f"{CAPACITY_PRED}(Section_XY, 3)", *OVERLAP)
    assert not resolve_capacity(s, BC).known


# ------------------------------------------------------------------ 拒判与来源

def test_capacity_without_source_refuses():
    r = check_capacity_kb(_store(*OVERLAP), section=BC)
    assert r.status == "NOT_APPLICABLE" and r.codes == ("unbound",)
    assert r.proof["capacity"] is None and r.proof["capacity_source"] == "none"


def test_capacity_source_recorded_from_kb():
    r = check_capacity_kb(_store(f"{CAPACITY_PRED}({BC}, 1)", *OVERLAP), section=BC)
    assert r.status == "CONFLICT"
    assert r.proof["capacity"] == 1.0 and r.proof["capacity_source"] == "kb"
    assert r.proof["peak"] == 2


def test_kb_capacity_two_covers_two_trains():
    """容量 2 对两列车交叠应当放行——别把"有值"当"必违规"。"""
    r = check_capacity_kb(_store(f"{CAPACITY_PRED}({BC}, 2)", *OVERLAP), section=BC)
    assert r.status == "ENTAILED" and r.proof["peak"] == 2


def test_gap_without_source_refuses():
    r = check_gap_kb(_store(*OVERLAP), section=BC)
    assert r.status == "NOT_APPLICABLE" and "unbound" in r.codes
    assert r.proof["min_gap_source"] == "none"


def test_gap_uses_kb_fact_and_records_source():
    s = _store(f"{GAP_PRED}({BC}, 2)", *OVERLAP)
    r = check_gap_kb(s, section=BC)
    assert r.status == "REFUTED"
    assert r.proof["min_gap"] == 2.0 and r.proof["min_gap_source"] == "kb"
    assert r.proof["violations"] == [["T1#1", "T2#1", -2.0, 2.0]]


# ------------------------------------------------------------------ 冲突拒判（N21）

def test_capacity_conflict_refuses_with_own_code():
    s = _store(f"{CAPACITY_PRED}({BC}, 1)", f"{CAPACITY_PRED}({BC}, 3)", *OVERLAP)
    r = check_capacity_kb(s, section=BC)
    assert r.status == "NOT_APPLICABLE" and r.codes == ("threshold_conflict",)
    assert r.proof["capacity_source"] == "conflict" and "1" in r.proof["why"]


def test_gap_conflict_refuses_with_own_code():
    s = _store(f"{GAP_PRED}({BC}, 2)", f"{GAP_PRED}({BC}, 4)", *OVERLAP)
    r = check_gap_kb(s, section=BC)
    assert r.status == "NOT_APPLICABLE" and r.codes == ("threshold_conflict",)


def test_conflict_beaten_by_explicit_value():
    """调用方给了值，库里再乱也不影响——优先级高于冲突检测。"""
    s = _store(f"{CAPACITY_PRED}({BC}, 1)", f"{CAPACITY_PRED}({BC}, 3)", *OVERLAP)
    r = check_capacity_kb(s, section=BC, capacity=2)
    assert r.status == "ENTAILED" and r.proof["capacity_source"] == "caller"


def test_policy_max_restores_old_behaviour():
    s = _store(f"{CAPACITY_PRED}({BC}, 1)", f"{CAPACITY_PRED}({BC}, 3)", *OVERLAP)
    r = check_capacity_kb(s, section=BC, threshold_policy="max")
    assert r.status == "ENTAILED" and r.proof["capacity"] == 3.0


def test_explicit_still_wins_over_kb_in_check():
    s = _store(f"{CAPACITY_PRED}({BC}, 3)", *OVERLAP)
    r = check_capacity_kb(s, section=BC, capacity=1)
    assert r.status == "CONFLICT" and r.proof["capacity_source"] == "caller"


# ------------------------------------------------------------------ 标准语料事实

def test_threshold_conflict_asks_instead_of_refusing_vaguely():
    """`threshold_conflict` 的动作必须是"问清"，不能落到"谓词未实现"这类误判。"""
    from tfm.explain.policy import action_for
    assert action_for(("threshold_conflict",)) == "clarify"


def test_standard_has_no_section_capacity_clause():
    """登记一个负面结论：T/ITS 0293 原文里没有"区段容量/最小间隔"的数值条款。

    这不是实现问题，是语料事实。钉住它，免得以后有人再来一次"从标准抽容量"的空转；
    真要改这个断言，必须先在 `docs/_sources/` 里找到对应条文。
    """
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "docs" / "_sources"
    texts = [p.read_text(encoding="utf-8") for p in sorted(src.glob("*.txt"))]
    joined = "\n".join(texts)
    # 标准只定义了"车的容量"，没有定义"区段的容量"
    assert "HasTrainCapacity" in joined
    assert f"{CAPACITY_PRED}(" not in joined
    assert f"{GAP_PRED}(" not in joined
