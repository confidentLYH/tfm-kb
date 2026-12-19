"""占用窗的窄格式解析（N71 / D-86）。

一条窗长这样：

    T5 占用 [8,9)
    T5 [8,9)
    T5占用[8,9)

为什么单独成模块：`occupancy`（补一条）与 `window_fix`（补一批）必须用**同一套**语法，
否则同一个「T5 占用 [8,9)」在两个槽位上会有两种命运。而 `dialog.py` 已经接近行数护栏，
解析放这里、编排留在那里。

为什么只认 `[起,止)`：`Occupancy/4` 只存两个数，**没有开闭位**。`[8,9]` 含 9、
`[8,9)` 不含——差一个点就可能把「刚好接上」判成「重叠」，结论会翻。宁可拒收让人重写。
"""

from __future__ import annotations

import re

#: 一批窗的上限。超过就整批拒收，不做「先到先得」截断——
#: 截断会让人以为全收下了。
MAX_WINDOWS = 8

#: 一条窗：车次 + 「占用」等字样（可省）+ `[起,止)`。
#: 起端必须是 `[`（半开），止端必须是 `)`；`[8,9]`/`(8,9)` 都不匹配。
#: `\D{0,8}` 留给「占用」「的占用窗」这类连接词。
WIN_RE = re.compile(
    r"([A-Za-z]\d+)\D{0,8}\[\s*(-?\d+(?:\.\d+)?)\s*[,，]\s*(-?\d+(?:\.\d+)?)\s*\)")

#: 有区间形状但没有车次：用来把「没写车次」和「根本没写窗」分开报
_LOOSE_RANGE = re.compile(r"[\[\(][^\[\]\(\)]*[,，][^\[\]\(\)]*[\]\)]")
#: 车次 + 任意开闭的区间：说明写了车次也写了窗，只是**窗的形状不对**
#: （`[0,5]` 闭区间、`(0,5)` 全开、少个右括号……）。不报 `no_train`——
#: 那是另一回事，报错了会把人往错的方向改。
_ANY_RANGE = re.compile(
    r"[A-Za-z]\d+\D{0,8}[\[\(][^\[\]\(\)]*[,，][^\[\]\(\)]*[\]\)]")
#: 去掉已识别窗之后还能看见的括号 = 有一条没认出来
_RESIDUE = re.compile(r"[\[\(]")


class WindowError(ValueError):
    """一条窗解析失败。`reason` 是给 `SupplyRejected` 的码。"""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def fmt_num(x: float) -> str:
    """8.0 → 「8」，8.5 → 「8.5」。拼回事实文本时不能出现 `8.0`。"""
    return str(int(x)) if float(x).is_integer() else str(x)


def _check_order(train: str, lo: float, hi: float) -> None:
    if hi <= lo:
        raise WindowError(
            "bad_window",
            f"{train} 的区间 {fmt_num(lo)}–{fmt_num(hi)} 不是正向的：止时刻要大于起时刻")


def parse_one(text: str) -> tuple[str, float, float]:
    """只认第一条窗（`occupancy` 通道用）。

    与 `parse_batch` 共用 `WIN_RE`；区别只是允不允许后面还有第二条。
    找不到窗一律报 `no_window`——`occupancy` 那格的拒收码从 N70 起就是这两个，
    不在这轮改码。
    """
    m = WIN_RE.search(text or "")
    if m is None:
        raise WindowError("no_window", text or "")
    train, lo, hi = m.group(1), float(m.group(2)), float(m.group(3))
    _check_order(train, lo, hi)
    return train, lo, hi


def parse_batch(text: str, *, limit: int = MAX_WINDOWS) -> list[tuple[str, float, float]]:
    """认一批窗（`window_fix` 库空那一格用）。全合法才返回；任一条坏则整批拒收。

    为什么整批：半批注入会让人以为全收下了，然后拿着一个自己都不知道缺了哪条的库
    去判——那比拒收更糟。
    """
    raw = (text or "").strip()
    if not raw:
        raise WindowError("no_window", "空")
    found = list(WIN_RE.finditer(raw))
    if not found:
        # 先看是不是「有车次、有区间，只是形状不对」（闭区间最常见）
        if _ANY_RANGE.search(raw):
            raise WindowError(
                "no_window",
                "区间只收 `[起,止)`：方括号起、圆括号止。闭区间 `[0,5]` 含 5、"
                "`[0,5)` 不含——差一个点就可能改结论，不替你选")
        # 有区间形状、没车次：这是「没写车次」，不是「没写窗」，得分开说
        if _LOOSE_RANGE.search(raw):
            raise WindowError("no_train", raw)
        raise WindowError("no_window", raw)
    if len(found) > limit:
        raise WindowError(
            "too_many", f"一次给了 {len(found)} 条，上限是 {limit} 条")
    if _RESIDUE.search(WIN_RE.sub(" ", raw)):
        # 剩下还有方括号：说明有一条没被认出来（闭区间、少车次、少了右括号……）
        raise WindowError(
            "bad_batch", WIN_RE.sub(" ", raw))

    out: list[tuple[str, float, float]] = []
    seen: dict[str, tuple[float, float]] = {}
    for m in found:
        train, lo, hi = m.group(1), float(m.group(2)), float(m.group(3))
        _check_order(train, lo, hi)
        if train in seen:
            raise WindowError(
                "duplicate_train",
                f"{train} 在这一次回答里出现了两遍，不知道该用哪条")
        seen[train] = (lo, hi)
        out.append((train, lo, hi))
    return out


def to_facts(triples, section: str) -> list[str]:
    """转成 `Occupancy(train, section, lo, hi)` 文本。`section` 用全名 `Section_BC`。"""
    return [f"Occupancy({t}, {section}, {fmt_num(lo)}, {fmt_num(hi)})"
            for t, lo, hi in triples]
