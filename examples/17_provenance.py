"""N40 示例：读法从哪来，以及「写反」不是「没给」。

    $env:PYTHONPATH="src;."; python examples/17_provenance.py

看三件事：

1. 同一个 `[10,20)`，题面写出来和库内约定读出来的，`bounds` 一模一样、
   `bounds_source` 一个是 `text` 一个是 `convention`，结论句的说法也必须不同——
   库内窗没有开闭字段，说「按题面括号计」是错话。
2. 速度单位的来源三态：题面写了（`text`）、库声明了（`kb`）、都没有（`default`）。
   只有 `default` 是我们替数据做的决定。
3. 窗写反（`[20,10)`）是**数据错**：报 `inverted`、槽位是「改端点」；
   不是「缺一条窗」——让人去补一条已经存在的窗，补完还是错。
"""

from __future__ import annotations

from tfm.check.core import check_text
from tfm.check.speed import check_speed_kb
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def show(title: str, result) -> None:
    print(f"== {title} ==")
    print(f"  结论：{result.status}   码：{'、'.join(result.codes) or '—'}")
    print(f"  说明：{result.note}")
    if result.missing:
        print(f"  要人做：{result.missing[0]['ask']}")
    print()


def same_bounds_different_source() -> None:
    print("---- 一、同一个 [10,20)，两种来源 ----")
    r = check_text("T1 占用 [10,20)，T2 占用 [12,16)，容量为 1，是否够用？")
    print("  · 题面路径")
    print(f"    bounds        = {r.proof['bounds']}")
    print(f"    bounds_source = {r.proof['bounds_source']}")
    print(f"    note          = {r.note}")

    from tfm.check.kb import check_capacity_kb

    store = _store("HasSectionCapacity(Section_BC, 1)",
                   "Occupancy(T1, Section_BC, 10, 20)",
                   "Occupancy(T2, Section_BC, 12, 16)")
    k = check_capacity_kb(store, section="Section_BC")
    print("  · 库路径（Occupancy/4 没有开闭字段，没有括号可读）")
    print(f"    segments      = {k.proof['segments']}")
    print(f"    bounds_source = {k.proof['bounds_source']}")
    print(f"    note          = {k.note}")
    print()


def unit_source() -> None:
    print("---- 二、单位来源三态 ----")
    base = ("HasTrainSpeed(T1, 30)", "SectionSpeedLimit(Section_BC, 80)")
    for title, store, kw in [
        ("题面写了（text）", _store(*base), {"text_speed": 30, "speed_unit": "m/s"}),
        ("库内声明（kb）", _store(*base, 'SpeedUnit(T1, "m/s")'), {"speed_unit": None}),
        ("都没有（default，且结论敏感）", _store(*base), {"speed_unit": None}),
    ]:
        r = check_speed_kb(store, train="T1", section="Section_BC", **kw)
        src = r.proof.get("speed_caliber", {}).get("source")
        print(f"  == {title} ==")
        print(f"  结论：{r.status}   来源：{src}   选定读法："
              f"{r.proof.get('speed_caliber', {}).get('chosen_unit') or '—'}")
        print(f"  说明：{r.note}")
        print()


def inverted_windows() -> None:
    print("---- 三、窗写反：数据错，不是数据缺 ----")
    show("容量题里有一条窗写反",
         check_text("T1 占用 [0,5)，T2 占用 [20,10)，容量为 1，是否够用？"))
    show("间隔题里有一条窗写反",
         check_text("T1 占用 [0,5)，T2 占用 [20,10)，间隔至少 2，是否满足？"))
    show("只差 1 也是写反：差多少不是判据，方向才是",
         check_text("T1 占用 [0,5)，T2 占用 [30,29)，容量为 1，是否够用？"))
    show("零长度但两端皆闭：一个时刻，不算写反，正常判",
         check_text("T1 占用 [0,0]，T2 占用 [1,2)，容量为 1，是否够用？"))


def main() -> int:
    same_bounds_different_source()
    unit_source()
    inverted_windows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
