"""N16：占用窗只允许有**一份**读取实现。

`check/kb.py`（N13）与 `knowledge/project.py`（N15）各写过一遍"读 `Occupancy/4`"，
两份实现各自判断"非数值端点怎么办"。这类重复是 D-20 的同一种坏味道：同一个问题两处
答案，改一处忘另一处，谁也不知道对方存在。

这个文件钉三件事：

1. `windows.read_windows` 的状态分类（`ok` / `open` / `malformed`）正确；
2. 检查层与投影层**吃同一份读取**，逐窗状态一致；
3. 源码里不再出现第二份解析实现（静态闸门，防止第三份长出来）。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tfm.check import occupancy_windows
from tfm.knowledge.facts import Fact, FactStore
from tfm.knowledge.project import project_occupancy
from tfm.knowledge.windows import (MALFORMED, OK, OPEN, Window, occupancy_map,
                                   read_windows, sections)
from tfm.tsrl import parse

ROOT = Path(__file__).resolve().parents[1]


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


MIXED = ("Occupancy(T1, Section_BC, 10, 20)",
         "Occupancy(T2, Section_BC, 18, 23)",
         'Occupancy(T3, Section_BC, 12, "open")',
         'Occupancy(T4, Section_XY, "x", 30)')


def test_states_are_classified_once():
    ws = read_windows(_store(*MIXED))
    got = {w.train: w.state for w in ws}
    assert got == {"T1": OK, "T2": OK, "T3": OPEN, "T4": MALFORMED}


def test_usable_only_when_both_ends_numeric():
    ws = {w.train: w for w in read_windows(_store(*MIXED))}
    assert ws["T1"].usable and ws["T2"].usable
    assert not ws["T3"].usable and not ws["T4"].usable
    assert ws["T3"].start == 12.0 and ws["T3"].end is None


def test_section_filter_and_sections():
    ws = read_windows(_store(*MIXED), "Section_BC")
    assert {w.train for w in ws} == {"T1", "T2", "T3"}
    assert sections(_store(*MIXED)) == {"Section_BC", "Section_XY"}


def test_three_arity_legacy_fact_is_ignored():
    s = _store(*MIXED, "Occupies(T9, Section_BC, 10)")
    assert "T9" not in {w.train for w in read_windows(s)}


def test_check_layer_and_projection_layer_read_the_same_windows():
    s = _store(*MIXED)
    viewed = occupancy_windows(s)                 # 检查层入口
    m = occupancy_map(s)                          # 同一份读取的字典形态
    assert viewed == m
    assert m["T1"] == (10.0, 20.0) and m["T3"] == (12.0, None)

    rows = {r["train"]: r for r in project_occupancy(s, 15.0).rows}
    assert rows["T1"]["state"] == "projected"
    assert rows["T2"]["state"] == "outside"
    assert rows["T3"]["state"] == "open"
    assert rows["T4"]["state"] == "malformed"


def test_window_is_frozen_and_self_describing():
    w = read_windows(_store("Occupancy(T1, Section_BC, 10, 20)"))[0]
    assert isinstance(w, Window)
    with pytest.raises(Exception):
        w.train = "T9"  # type: ignore[misc]
    assert w.as_dict()["state"] == OK and w.fact == "Occupancy(T1, Section_BC, 10, 20)"


def test_no_second_window_parser_exists():
    """静态闸门：读窗只许在 `knowledge/windows.py` 里实现。"""
    kb = (ROOT / "src" / "tfm" / "check" / "kb.py").read_text(encoding="utf-8")
    proj = (ROOT / "src" / "tfm" / "knowledge" / "project.py").read_text(encoding="utf-8")
    assert "def occupancy_windows" in kb          # 兼容入口仍在
    assert "occupancy_map(store" in kb            # 但实现是转调
    assert "getattr(atom.args" not in kb and "atom.args" not in kb
    assert "def _num" not in proj.split("def _num")[0]  # 只许保留兼容别名
    assert "read_windows(" in proj
