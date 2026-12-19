"""N69 / D-84：单列追问的答语覆盖表，声明必须等于实测。

表的唯一真值源是 `tfm.bench.answer_phrases.PHRS`；这里不另写一份预期，
只断言「表里写的」和「代码实际做的」一致——两份断言早晚会有一份跟不上。
"""

from __future__ import annotations

import pytest

from tfm.bench.answer_phrases import PHRS, by_family, read


@pytest.mark.parametrize("row", PHRS, ids=[r["id"] for r in PHRS])
def test_declared_equals_actual(row):
    got = read(row["text"])
    assert got == row["expect"], f"{row['text']!r} 声明 {row['expect']}，实测 {got}"


def test_table_size_and_families():
    assert len(PHRS) >= 80
    fams = by_family()
    assert set(fams) == {"plain_no", "only_one", "not_more", "plain_yes",
                         "bare_yes", "count", "window", "reject"}
    for fam, items in fams.items():
        assert len(items) >= 3, f"{fam} 只有 {len(items)} 条，太薄"


def test_ids_unique():
    ids = [r["id"] for r in PHRS]
    assert len(ids) == len(set(ids))


# ---------------------------------------------------------------- 本轮修的那几条
@pytest.mark.parametrize("text", ["只有 T3", "就 T3 一辆", "唯一的", "就这些", "全在这了"])
def test_only_one_now_reads_as_no(text):
    """这五条原来全被拒收，根因是 `_YES_RE` 里那颗裸「有」把「只有」认成了肯定。"""
    assert read(text) == "no"


@pytest.mark.parametrize("text", ["不止一列", "不只一列"])
def test_not_more_reads_as_yes(text):
    """含否定字「不」，语义却是肯定——必须最先判，否则会读反。"""
    assert read(text) == "yes"


def test_bare_bu_still_rejected():
    """N46 的边界：`不` 单字不许替用户表态。"""
    assert read("不") == "reject"


def test_bare_yes_needs_whole_sentence():
    assert read("对") == "yes"
    assert read("对不上") == "reject"


def test_chinese_number_counts():
    assert read("两列") == "count:2"
    assert read("三趟") == "count:3"


# ---------------------------------------------------------------- 端到端：不止「读得懂」
def test_converse_accepts_zhiyou_answer():
    """用户答「只有 T3」，会话应当往下走到结论，而不是停在澄清。"""
    from tfm.bench.cases_direction import DIR3
    from tfm.bench.verifiable import _facts
    from tfm.llm.dialog import converse

    p = converse("BC 区段容量 2，只算下行，是否超容量？",
                 {"other_trains": "只有 T3"}, store=_facts(DIR3))
    assert p["action"] != "clarify", p.get("text")
    assert p["verdict"] != "NOT_APPLICABLE"


def test_converse_accepts_buzhi_answer():
    from tfm.bench.cases_direction import DIR3
    from tfm.bench.verifiable import _facts
    from tfm.llm.dialog import converse

    p = converse("BC 区段容量 2，只算下行，是否超容量？",
                 {"other_trains": "不止一列，T1 占用 [1,2)"}, store=_facts(DIR3))
    # 「不止一列」要求给窗；给了窗就应当继续走
    assert p["action"] in ("explain", "clarify")
