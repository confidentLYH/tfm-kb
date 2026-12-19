"""N33：间隔余量（D-41）的验收测试。

「过没过」和「还剩多少」是两件事。前者只需一个布尔，后者才回答调度真正的问题：
后车还能提前多少仍然合规、前车还能晚走多少、最紧的那一对是谁。

三条硬约定：
1. 余量 = 实际 − 要求，**保留符号**。负数不是错误，是"违规模"；
2. 没有可比的对时报 `None`，**不报 0**（0 会被读成"刚好卡住"，那是完全不同的结论）；
3. 余量不改变判定：判定仍由 `actual < 要求 − EPS` 决定，余量只是它的另一种说法。
"""

from __future__ import annotations

from tfm.check import check_gap_kb, check_text
from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

SEC = "Section_BC"


def _store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def _occ(train: str, frm: float, to) -> str:
    end = f'"{to}"' if isinstance(to, str) else to
    return f"Occupancy({train}, {SEC}, {frm}, {end})"


# ---------------------------------------------------------------- 符号

def test_slack_is_actual_minus_required_when_passing():
    s = _store(_occ("T1", 10, 20), _occ("T2", 25, 30))
    r = check_gap_kb(s, section=SEC, min_gap=3)
    assert r.status == "ENTAILED"
    assert r.proof["min_slack"] == 2.0
    assert r.proof["tightest"] == ["T1#1", "T2#1", 5.0]


def test_slack_is_negative_when_violated():
    s = _store(_occ("T1", 10, 20), _occ("T2", 22, 30))
    r = check_gap_kb(s, section=SEC, min_gap=3)
    assert r.status == "REFUTED"
    assert r.proof["min_slack"] == -1.0


def test_exactly_at_threshold_is_a_pass_with_zero_slack():
    """恰好等于门槛：判定通过，但余量为 0——这不是"有余地"，是"一点都没有"。"""
    s = _store(_occ("T1", 10, 20), _occ("T2", 23, 30))
    r = check_gap_kb(s, section=SEC, min_gap=3)
    assert r.status == "ENTAILED"
    assert r.proof["min_slack"] == 0.0


# ---------------------------------------------------------------- 取最紧

def test_tightest_is_the_minimum_not_the_first():
    s = _store(_occ("T1", 10, 20), _occ("T2", 30, 40), _occ("T3", 42, 50))
    r = check_gap_kb(s, section=SEC, min_gap=3)
    # T1→T2 实际 10（余量 7），T2→T3 实际 2（余量 −1）；最紧的是后者
    assert r.proof["min_slack"] == -1.0
    assert r.proof["tightest"][2] == 2.0
    assert "T3" in r.proof["tightest"][1]


# ---------------------------------------------------------------- 无定义

def test_same_train_segments_give_no_slack_at_all():
    """同车分段不算间隔（D-25），于是"无可比的对"，余量必须是 None 而不是 0。"""
    s = _store(_occ("T1", 10, 20), _occ("T1", 25, 30))
    r = check_gap_kb(s, section=SEC, min_gap=3)
    assert r.status == "ENTAILED"
    assert r.proof["compared"] == 0
    assert r.proof["min_slack"] is None
    assert r.proof["tightest"] is None


def test_unknown_end_never_yields_a_slack():
    """端点未知 → 不判，也就没有余量；不许把 unknown 当成某个数算出余量。"""
    s = _store(_occ("T1", 10, "open"), _occ("T2", 30, 40))
    r = check_gap_kb(s, section=SEC, min_gap=3)
    assert r.status == "NOT_APPLICABLE"
    assert "min_slack" not in r.proof


# ---------------------------------------------------------------- 方向

def test_direction_aware_compares_only_within_direction():
    """复线上行/下行互不干扰：分方向比，余量按方向各自算，不跨向配对。"""
    s = _store(_occ("T1", 10, 20), _occ("T2", 21, 30),
               'Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "down")')
    both = check_gap_kb(s, section=SEC, min_gap=3)
    per_dir = check_gap_kb(s, section=SEC, min_gap=3, direction_aware=True)
    assert both.status == "REFUTED"          # 混算：21−20=1 < 3
    assert per_dir.proof["compared"] == 0     # 分方向：各方向只有一列车，无可比的对
    assert per_dir.proof["min_slack"] is None


# ---------------------------------------------------------------- 文本路径同一口径

def test_text_path_reports_the_same_slack():
    text = ("T1 占用 [10,20)，T2 占用 [22,30)，该区段最小间隔 3，是否满足？")
    r = check_text(text)
    assert r.kind == "gap"
    assert r.proof["min_slack"] == -1.0
    assert r.proof["tightest"][2] == 2.0


# ---------------------------------------------------------------- 渲染

def test_render_says_how_much_is_left():
    text = answer("BC 区段最小间隔 3，还剩多少余量？",
                  store=_store(_occ("T1", 10, 20), _occ("T2", 25, 30))).text
    assert "最小余量 2" in text
    # N48：只有一段的车不再显示 `#1` 段号（编号只为区分同车多段而存在）
    assert "最紧：T1→T2 实际 5" in text


def test_render_marks_the_edge_case():
    text = answer("BC 区段最小间隔 3，是否满足？",
                  store=_store(_occ("T1", 10, 20), _occ("T2", 23, 30))).text
    assert "最小余量 0" in text
    assert "恰好卡在门槛" in text


def test_render_says_no_slack_rather_than_zero():
    text = answer("BC 区段最小间隔 3，还剩多少余量？",
                  store=_store(_occ("T1", 10, 20), _occ("T1", 25, 30))).text
    assert "无可比的对" in text
    assert "最小余量 0" not in text


def test_zero_pairs_is_never_reported_as_a_blanket_pass():
    """一对都没比，就不许写"均满足"——空真（vacuous truth）读起来像真查过了。"""
    s = _store(_occ("T1", 10, 20), _occ("T1", 25, 30))
    r = check_gap_kb(s, section=SEC, min_gap=3)
    assert "未作比较" in r.note and "均满足" not in r.note
    text = answer("BC 区段最小间隔 3，是否满足？", store=s).text
    assert "没有可比的跨车占用对" in text
    assert "均满足间隔" not in text
