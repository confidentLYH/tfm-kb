"""N65（D-80）：把「文档是否说得准」变成测试，而不是靠每轮记得同步。

起因是 N64 收尾时自检发现的：HANDOFF 的限制清单自己打自己——
第 32 条写「`上行车` 不认」，第 33 条说「`上行车不算` 是认的」；
第 33 条又把「`不考虑下行方向`」列进「不认」，紧跟括注「其实认」。

问题不在三个字上，在**没人检查**：题库数、示例数、限制条数、每轮该有的设计/日志段落，
全靠写文档时手记。这个文件把它们变成断言，忘同步就红。

刻意**不测**测试总条数：那会让测试读自己（本次运行还没结束），
总条数仍由 `check_all.ps1` 自报 `TOTAL`，人工同步。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _handoff_rows() -> dict[int, str]:
    """HANDOFF 第 2 节的 `| N## | ... |` 行 → {编号: 整行}。"""
    rows = {}
    for line in _read("HANDOFF.md").splitlines():
        m = re.match(r"^\| N(\d+) \|(.+)\|\s*$", line)
        if m:
            rows[int(m.group(1))] = line
    return rows


def _limit_items() -> list[tuple[int, str]]:
    """HANDOFF 第 7 节「已知缺陷与未完成项」里的编号条目。

    注意别用 `^\\d+\\. \\*\\*` 去抓：第 1、2 条以 `~~` 开头、第 11 条不带粗体，
    那样会漏掉三条，反而让「编号连续」这条检查永远看不出缺号。
    """
    text = _read("HANDOFF.md")
    i = text.index("## 7 已知缺陷与未完成项")
    j = text.index("## 8 ", i)
    body = text[i:j]
    return [(int(m.group(1)), m.group(2))
            for m in re.finditer(r"^(\d+)\. (.+)$", body, re.M)]


# ======================================================== 题库与示例的计数
def test_readme_bench_count_matches_cases():
    from tfm.bench.verifiable import CASES
    m = re.search(r"\*\*(\d+) 题七族\*\*", _read("README.md"))
    assert m, "README 里找不到「**N 题七族**」"
    assert int(m.group(1)) == len(CASES)


def test_check_all_examples_match_disk():
    """`check_all.ps1` 跑的示例清单必须与 examples/ 目录完全一致：漏一个等于没测。"""
    script = _read("check_all.ps1")
    m = re.search(r"\$examples = @\(([^)]*)\)", script)
    assert m, "check_all.ps1 里找不到 $examples 列表"
    listed = re.findall(r'"([^"]+)"', m.group(1))
    on_disk = sorted(p.stem for p in (ROOT / "examples").glob("[0-9][0-9]_*.py"))
    assert sorted(listed) == on_disk, (
        f"check_all 与磁盘不一致：多了 {set(listed) - set(on_disk)}，"
        f"少了 {set(on_disk) - set(listed)}")


def test_readme_test_count_is_not_ahead_of_reality():
    """README 声明的测试数不能大于实际测函数个数（防「抄一个更大的数」）。"""
    declared = re.search(r"通过 (\d+) 项测试", _read("README.md"))
    assert declared, "README 里找不到「通过 N 项测试」"
    n_defs = 0
    for p in (ROOT / "tests").glob("test_*.py"):
        n_defs += len(re.findall(r"^def test_", p.read_text(encoding="utf-8"), re.M))
    assert int(declared.group(1)) >= n_defs


# ======================================================== 每轮的文档齐备
def test_recent_rounds_have_design_docs():
    """从 N37 起每轮都要有设计文档（更早的轮次是历史缺口，不追）。"""
    have = {int(p.stem.split("_")[0][1:]) for p in (ROOT / "docs").glob("N*_DESIGN.md")}
    rounds = {n for n in _handoff_rows() if n >= 37}
    assert rounds <= have, f"缺设计文档：{sorted(rounds - have)}"


def test_design_docs_are_filled_in():
    holes = []
    for p in (ROOT / "docs").glob("N*_DESIGN.md"):
        if "（本节在实现与自检后填写。）" in p.read_text(encoding="utf-8"):
            holes.append(p.name)
    assert not holes, f"这些设计文档的 §7 还没回填：{holes}"


def test_recent_rounds_have_devlog_sections():
    """从 N39 起每轮都要在 DEVELOPMENT_LOG 里留一段（更早的是历史缺口）。"""
    text = _read("docs/DEVELOPMENT_LOG.md")
    logged = {int(x) for x in re.findall(r"^## N(\d+)", text, re.M)}
    rounds = {n for n in _handoff_rows() if n >= 39}
    assert rounds <= logged, f"缺日志段：{sorted(rounds - logged)}"


def test_every_handoff_row_has_a_roadmap_row():
    road = {int(x) for x in re.findall(r"^\| N(\d+) \|",
                                       _read("docs/MODULE_ROADMAP.md"), re.M)}
    missing = sorted(set(_handoff_rows()) - road)
    assert not missing, f"ROADMAP 缺这些轮次：{missing}"


# ======================================================== 限制清单本身
def test_limit_list_numbering_is_contiguous():
    nums = [n for n, _ in _limit_items()]
    assert nums, "没找到限制条目"
    assert nums == list(range(1, len(nums) + 1)), f"编号不连续：{nums}"


def test_limits_do_not_contradict_themselves():
    """同一节里，一个说法不能既在「不认」清单里、又被注明「其实认」。"""
    body = "\n".join(t for _, t in _limit_items())
    assert "其实认" not in body, "限制清单里还有「列进不认、又注明其实认」的自相矛盾写法"
    assert "`上行车` 不认" not in body, "「上行车」是认的（实测返回 down），不能写成不认"


def test_no_superseded_claim_in_handoff():
    """已被 N64 推翻的说法不许留在交接文档里当现状。"""
    text = _read("HANDOFF.md")
    assert "`下行先不管`、`把下行放一边` 不认" not in text
