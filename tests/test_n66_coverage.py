"""N66（D-81）：方向性说法覆盖表 + 「X 之外」读反的钉住测试。

两类断言：

1. **表 vs 实测**：`PHRS` 里每条声明的 `(keep, via, verdict)` 必须与实测一致。
   这条保证「表不是手写的」——改了模式忘了同步表，这里就红。
2. **反向三件套**：`上行之外不算` / `除了下行` / `除了下行外` 三句，
   前两句保留上行、第三句保留下行。少测一句就会漏掉整类反向错误（这正是 D-81 的来由）。
"""

from __future__ import annotations

import pytest

from tfm.bench.cases_direction import DIR3
from tfm.bench.direction_phrases import PHRS, by_family, question
from tfm.bench.verifiable import _facts
from tfm.explain.answer import answer
from tfm.explain.direction_text import direction_filter, direction_filter_detail, filter_unclear

STORE = _facts(DIR3)


def probe(text: str) -> tuple:
    q = question(text)
    keep, via = direction_filter_detail(q)
    return keep, via, answer(q, store=STORE).verdict


# ---------------------------------------------------------------- 1. 表 vs 实测


@pytest.mark.parametrize("row", PHRS, ids=[r["id"] for r in PHRS])
def test_phrase_matches_declaration(row):
    keep, via, verdict = probe(row["text"])
    assert (keep, via) == (row["keep"], row["via"]), f"{row['id']} {row['text']}"
    assert verdict == row["verdict"], f"{row['id']} {row['text']}"


def test_phrase_table_is_not_empty_and_covers_all_families():
    fams = by_family()
    assert len(PHRS) >= 70, f"清单只有 {len(PHRS)} 条，太薄"
    for need in ("正只说", "否定把字", "处置式", "排除动词", "方向+尾巴",
                 "连词反例", "口径", "冲突", "含糊", "X之外"):
        assert need in fams, f"缺族：{need}"


# ---------------------------------------------------------------- 2. 「X 之外」读反


@pytest.mark.parametrize("text,keep", [
    ("上行之外不算", "up"),
    ("上行以外都不算", "up"),
    ("下行之外不算", "down"),
    ("除下行外", "down"),
])
def test_outside_means_only_that_side(text, keep):
    """`X 之外` = 只算 X（不是剔掉 X）。"""
    got, via = direction_filter_detail(question(text))
    assert got == keep
    assert via == "only"


@pytest.mark.parametrize("text,keep", [
    ("除了下行", "up"),
    ("除去下行", "up"),
    ("除了上行", "down"),
])
def test_except_means_drop_that_side(text, keep):
    """`除了 X` = 剔掉 X（保留另一边），与 `X 之外` 方向相反。"""
    got, via = direction_filter_detail(question(text))
    assert got == keep
    assert via == "exclude"


def test_except_with_trailing_wai_flips_back_to_only():
    """`除了下行外` 只差一个「外」字，方向就翻过来——这是最容易读反的一对。"""
    assert direction_filter_detail(question("除了下行"))[0] == "up"
    assert direction_filter_detail(question("除了下行外"))[0] == "down"


def test_outside_side_is_blanked_before_exclusion_rules():
    """挖空的直接证据：`上行之外不算` 里那半句不能再被尾巴规则读成「剔掉上行」。"""
    keep, via = direction_filter_detail(question("上行之外不算"))
    assert (keep, via) == ("up", "only")


# ---------------------------------------------------------------- 3. 不该认的


@pytest.mark.parametrize("text", [
    "不管下行怎样",
    "无论下行如何",
    "不管怎样",
    "不管下行有多少车",
])
def test_conjunction_not_treated_as_exclusion(text):
    assert direction_filter_detail(question(text)) == (None, None)


def test_no_direction_word_means_no_filter():
    """`区段之外不算` 没有方向词，不该被「之外」规则吃掉。"""
    assert direction_filter_detail(question("区段之外不算"))[0] is None


# ---------------------------------------------------------------- 4. 旧说法不回归


@pytest.mark.parametrize("text,keep", [
    ("只算上行", "up"),
    ("不把下行算进来", "up"),
    ("把下行放一边", "up"),
    ("排除下行", "up"),
    ("下行先不管", "up"),
    ("下行不算", "up"),
    ("忽略下行", "up"),
])
def test_earlier_phrases_still_work(text, keep):
    """N62–N64 的老说法一条都不能坏。"""
    assert direction_filter_detail(question(text))[0] == keep


def test_filter_convenience_wrapper_still_returns_side():
    assert direction_filter(question("只算上行")) == "up"
    assert direction_filter(question("上行之外不算")) == "up"


def test_conflict_still_wins_over_outside():
    """`只算下行` + `上行之外不算` 指向相反 → conflict，不是随便挑一个。"""
    keep, via = direction_filter_detail(question("只算下行，上行之外不算"))
    assert keep is None
    assert via == "conflict"


# ---------------------------------------------------------------- 5. 含糊兜底没被新词挤掉


def test_unclear_still_fires_when_no_side_is_parseable():
    assert filter_unclear(question("先不管那些车，上行这边")) == "先不管"


def test_unclear_does_not_fire_after_outside_resolved():
    """`上行之外不算` 已经读出来了，就不该再追问。"""
    assert filter_unclear(question("上行之外不算")) is None


# ---------------------------------------------------------------- 6. 覆盖表文件存在


def test_coverage_report_matches_table_size(tmp_path):
    """生成物与清单条数一致（防止有人手改 md 后忘了重生成）。"""
    from pathlib import Path

    md = Path("outputs/n66_coverage.md")
    assert md.exists(), "先跑 python outputs/n66_coverage.py"
    text = md.read_text(encoding="utf-8")
    assert f"共 **{len(PHRS)}** 条" in text
    assert "不一致 **0** 条" in text
