"""N39 示例：口径不明时，系统敢不敢停。

    $env:PYTHONPATH="src;."; python examples/16_caliber.py

看四件事：

1. 题面写 `(10,20]` 不再被当成"缺占用区间"——括号只是写法，不是缺数据；
2. 端点共享时如实计数：`[0,5]` 与 `[5,10)` 在 5 这一刻是 2 列，`[0,5)` 与 `[5,10)` 是 1 列；
3. 库里的 `HasTrainSpeed(T1, 30)` 没写单位时不硬答：两种读法结论相反就拒判，
   并说清"按 km/h 是 30、按 m/s 是 108"；
4. 一旦声明 `SpeedUnit(T1, "m/s")`，就能判出 108 > 80，且结论句里写明换算了。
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
    for line in result.note.split("；"):
        print(f"  · {line.strip()}")
    print()


def brackets() -> None:
    print("---- 一、括号写法 ----")
    cases = [
        ("半开首尾相接（老约定）", "T1 占用 [0,5)，T2 占用 [5,10)，容量为 1，是否够用？"),
        ("前一条全闭：5 这一刻两条都在", "T1 占用 [0,5]，T2 占用 [5,10)，容量为 1，是否够用？"),
        ("反向写法 (10,20]（旧版会报缺区间）", "T1 占用 (10,20]，T2 占用 [12,16)，容量为 1，是否够用？"),
        ("两条全开：20 这一刻谁都不在", "T1 占用 (10,20)，T2 占用 (20,30)，容量为 1，是否够用？"),
        ("右括号没写：不自动补", "T1 占用 [0,5，T2 占用 [5,10)，容量为 1，是否够用？"),
    ]
    for title, q in cases:
        r = check_text(q)
        peak = r.proof.get("peak")
        print(f"== {title} ==")
        print(f"  题面：{q}")
        print(f"  结论：{r.status}   峰值：{peak if peak is not None else '—'}")
        print(f"  边界：{r.proof.get('bounds') or '—'}")
        print(f"  说明：{r.note}")
        print()


def caliber() -> None:
    print("---- 二、单位口径 ----")
    raw = ("HasTrainSpeed(T1, 30)", "SectionSpeedLimit(Section_BC, 80)")

    show("库里没写单位：两种读法结论相反 → 拒判",
         check_speed_kb(_store(*raw), train="T1", section="Section_BC"))

    show("声明 SpeedUnit(T1, \"m/s\")：30 m/s = 108 km/h > 80",
         check_speed_kb(_store(*raw, 'SpeedUnit(T1, "m/s")'),
                        train="T1", section="Section_BC"))

    show("声明 SpeedUnit(T1, \"km/h\")：30 km/h 未超",
         check_speed_kb(_store(*raw, 'SpeedUnit(T1, "km/h")'),
                        train="T1", section="Section_BC"))

    show("没写单位但两种读法同结论：允许判，且写明是按默认读",
         check_speed_kb(_store("HasTrainSpeed(T1, 20)", "SectionSpeedLimit(Section_BC, 120)"),
                        train="T1", section="Section_BC"))

    show("同一台车声明了两个单位：不挑一个当真相",
         check_speed_kb(_store(*raw, 'SpeedUnit(T1, "m/s")', 'SpeedUnit(T1, "km/h")'),
                        train="T1", section="Section_BC"))


def main() -> int:
    brackets()
    caliber()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
