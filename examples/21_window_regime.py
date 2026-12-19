"""N44 示例：窗的形态要分得清。

    $env:PYTHONPATH="src;."; python examples/21_window_regime.py

N40 修掉了「写反被说成缺窗」。这一轮修同一类错误的另外两张脸：
空窗被说成缺窗、跨零点被说成写反。
"""

from __future__ import annotations

from tfm.check.core import check_text, regime_of
from tfm.check.core import Interval


def cap(window: str):
    return check_text(f"T1 占用 {window}，T2 占用 [0,5)，B—C 区段容量为 1，是否超容量？")


def main() -> int:
    print("---- 一、五种写法，四种形态 ----\n")
    print(f"{'写法':12s}{'形态':10s}{'含义'}")
    rows = [
        ("[0,5)", Interval(0, 5, True, False), "有长度"),
        ("[0,0]", Interval(0, 0, True, True), "一个时刻，占一列车"),
        ("[0,0)", Interval(0, 0, True, False), "空窗，不占任何时刻"),
        ("(0,0]", Interval(0, 0, False, True), "空窗（另一头开）"),
        ("[23,1)", Interval(23, 1, True, False), "止小于起：写反 or 跨零点"),
    ]
    for text, iv, mean in rows:
        print(f"{text:12s}{regime_of(iv):10s}{mean}")

    print("\n---- 二、`[0,0]` 是一个时刻：判得下去，但要说出来 ----\n")
    r = cap("[0,0]")
    print(f"  结论：{r.status}　{r.note}")
    print(f"  证据里的 point_windows = {r.proof.get('point_windows')}")
    print(f"  峰值 {r.proof['peak']}（T1 占了一个时刻，T2 覆盖同一时刻，共 2 列）")

    print("\n---- 三、`[0,0)` 是空窗，不是缺窗 ----\n")
    for w in ["[0,0)", "(0,0]"]:
        r = cap(w)
        print(f"  {w:8s} → {r.codes[0]:14s} {r.note}")
    print("  ↑ 旧版说的是「缺占用区间」并让用户去补一条——补完那条空窗还在。")
    print(f"  现在让人改哪里：{cap('[0,0)').missing[0]['slot']} / {cap('[0,0)').missing[0]['ask']}")

    print("\n---- 四、空窗不打断已有结论，只留证 ----\n")
    q = "T1 占用 [0,0)，T2 占用 [0,5)，T3 占用 [1,2)，B—C 区段容量为 1，是否超容量？"
    r = check_text(q)
    print(f"  结论：{r.status}　{r.note}")
    print(f"  证据里的 empty_windows = {r.proof.get('empty_windows')}（不参与峰值）")

    print("\n---- 五、写反和跨零点：分不清就说分不清 ----\n")
    for w in ["[23,1)", "[20,10)"]:
        print(f"  {w:10s} → {cap(w).note}")
    print("  ↑ 同一个码、同一个动作，措辞承认两种可能，不替用户选。")

    print("\n---- 六、正常题的证据一个键都不多 ----\n")
    r = check_text("T1 占用 [0,5)，T2 占用 [1,2)，B—C 区段容量为 1，是否超容量？")
    extra = [k for k in r.proof if k in ("point_windows", "empty_windows")]
    print(f"  额外键：{extra or '（无）'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
