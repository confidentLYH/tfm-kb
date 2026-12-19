"""N68 / D-83：过滤后一列都不剩时，别把「真有车被我剔了」说成「这个方向没车」。

对照 N67（只剩一列）：那一轮修的是「把剔除说成缺失」，这一轮修的是
「连剔除都不提」——库里明明有车，答复只说「这个方向一条都没有」。
"""

from __future__ import annotations

from tfm.bench.verifiable import _facts
from tfm.explain.answer import answer

DOWN_ONE = _facts((
    'Travels(T3, Section_BC, "down")',
    "Occupancy(T3, Section_BC, 6, 12)",
))
DOWN_TWO = _facts((
    'Travels(T3, Section_BC, "down")',
    'Travels(T4, Section_BC, "down")',
    "Occupancy(T3, Section_BC, 6, 12)",
    "Occupancy(T4, Section_BC, 7, 9)",
))
EMPTY = _facts(())


def _ask(text, store):
    r = answer(text, store=store)
    return r, (r.detail.get("note") or "")


# ---------------------------------------------------------------- 措辞：点出被剔的车
def test_names_the_dropped_train_singular():
    r, note = _ask("BC 区段容量 2，只算上行，是否超容量？", DOWN_ONE)
    assert "库里 1 条占用窗是下行（T3）" in note
    assert "按方向剔掉后一列都不剩" in note


def test_names_the_dropped_trains_plural():
    r, note = _ask("BC 区段容量 2，只算上行，是否超容量？", DOWN_TWO)
    assert "库里 2 条占用窗都是下行（T3、T4）" in note


def test_says_neither_over_nor_not_over():
    r, note = _ask("BC 区段容量 2，只算上行，是否超容量？", DOWN_ONE)
    assert "既不能说「超了容量」，也不能说「没超」" in note


def test_no_internal_jargon():
    """「空真」是逻辑学词汇，不该出现在给用户的答复里。"""
    for store in (DOWN_ONE, DOWN_TWO):
        _, note = _ask("BC 区段容量 2，只算上行，是否超容量？", store)
        assert "空真" not in note
        assert "不这么说" not in note


# ---------------------------------------------------------------- 措辞跟 via 走
def test_exclude_wording():
    _, note = _ask("BC 区段容量 2，下行不算，是否超容量？", DOWN_ONE)
    assert note.startswith("题面说下行不算")
    # 用户说的是「下行不算」，不能回过来复述成「题面要求只算上行」
    assert "题面要求只算上行" not in note


def test_both_wording():
    _, note = _ask("BC 区段容量 2，只算上行，下行不算，是否超容量？", DOWN_ONE)
    assert note.startswith("题面两种说法一致（只算上行）")


# ---------------------------------------------------------------- 题面窗被剔空
def test_question_windows_all_dropped():
    r, note = _ask("BC 区段容量 2，只算上行，T3 占用 [6,12)，是否超容量？", DOWN_ONE)
    assert "你题面里写的窗都是下行（T3）" in note
    assert r.detail["proof"]["empty_from"] == "question"


# ---------------------------------------------------------------- 不谎称可补
def test_ask_says_how_to_supply():
    """N70（D-85）：这一格现在真的能补了（`[起,止)` 形式），话术跟着改口。

    N68 当时写的是「这一格只能改数据源，补一句话不会生效」——那句话在 N70 之前是诚实的，
    之后就不对了。断言跟着实现走，但**必须仍然说清怎么补、以及只活在本次会话**。
    """
    r, _ = _ask("BC 区段容量 2，只算上行，是否超容量？", DOWN_ONE)
    ask = r.detail["missing"][0]["ask"]
    assert "写成「T5 占用 [8,9)」就能补" in ask
    assert "只活在本次会话" in ask


# ---------------------------------------------------------------- 判定与证据不动
def test_verdict_and_codes_unchanged():
    r, _ = _ask("BC 区段容量 2，只算上行，是否超容量？", DOWN_ONE)
    assert r.verdict == "NOT_APPLICABLE"
    assert r.codes == ("direction_filter_empty",)
    assert r.action == "clarify"


def test_proof_records_who_was_dropped():
    r, _ = _ask("BC 区段容量 2，只算上行，是否超容量？", DOWN_TWO)
    p = r.detail["proof"]
    assert p["kept_trains"] == []
    assert p["excluded_trains"] == ["T3", "T4"]
    assert p["empty_from"] == "library"
    assert p["direction_filter"] == "up"


def test_slot_name_unchanged():
    r, _ = _ask("BC 区段容量 2，只算上行，是否超容量？", DOWN_ONE)
    assert r.detail["missing"][0]["slot"] == "occupancy"


# ---------------------------------------------------------------- 不误伤
def test_singleton_wording_untouched():
    """N67 的「只剩一列」措辞不能被这轮改回去。"""
    from tfm.bench.cases_direction import DIR3
    r = answer("BC 区段容量 2，只算下行，是否超容量？", store=_facts(DIR3))
    note = r.detail["note"]
    assert "过滤后只剩一列" in note
    assert "不是库里缺车" in note


def test_empty_library_keeps_own_wording():
    """库里本来一条窗都没有，走的是 unbound，不是过滤造成的——不能套用新话术。"""
    r, note = _ask("BC 区段容量 2，只算上行，是否超容量？", EMPTY)
    assert "还没有任何占用窗" in note
    assert "direction_filter_empty" not in r.codes


def test_two_columns_unaffected():
    from tfm.bench.cases_direction import DIR3
    r = answer("BC 区段容量 2，只算上行，是否超容量？", store=_facts(DIR3))
    assert r.verdict == "ENTAILED"
    assert "过滤后" not in (r.detail.get("note") or "")


# ---------------------------------------------------------------- gap 分支不崩
def test_gap_branch_also_wordinged():
    r = answer("BC 区段最小间隔 3 分钟，只算上行，是否满足？", store=DOWN_ONE)
    assert "direction_filter_empty" in (r.codes or ()) or r.verdict != "ENTAILED"
    assert "空真" not in (r.detail.get("note") or "")
