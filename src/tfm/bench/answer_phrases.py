"""单列追问（`other_trains`）的答语覆盖表 —— 唯一真值源（N69 / D-84）。

背景：N67 让系统在「过滤后只剩一列」时问一句
「只算下行的话，除了 T3，下行还有别的车吗？」。可用户并不会照着问句的字面回答。
实测 46 条否定答语里 19 条被拒收——「只有 T3」「就 T3 一辆」「就这些」「唯一的」
全是「没有别的车」，系统却答「不是『有』也不是『没有』」。

根因是 `_YES_RE` 里一颗裸「有」：「只有」里的「有」被认成肯定，
于是否定词和肯定词同时命中，两个分支都不进，落到拒收。

本表是**声明**，`outputs/n69_coverage.py` 拿它去实测并生成对照文档，
`tests/test_n69_answer_phrases.py` 断言「声明 == 实测」。
新增说法只改这里，别在测试里另写一份——两份断言早晚有一份跟不上。

`expect` 取值：
- `no`     读成「没有别的车」
- `yes`    读成「还有别的车」→ 要求给出那条窗
- `count:N` 读出列车数 N
- `window` 读成一条占用窗
- `reject` **故意拒收**（含糊表态不替用户做主，见 N46）
"""

from __future__ import annotations

import re

PHRS: tuple[dict, ...] = (
    # ---------------------------------------------------------------- 普通否定
    {"id": "no-01", "family": "plain_no", "text": "没有", "expect": "no"},
    {"id": "no-02", "family": "plain_no", "text": "没有了", "expect": "no"},
    {"id": "no-03", "family": "plain_no", "text": "没别的车", "expect": "no"},
    {"id": "no-04", "family": "plain_no", "text": "没有其他车", "expect": "no"},
    {"id": "no-05", "family": "plain_no", "text": "没别的", "expect": "no"},
    {"id": "no-06", "family": "plain_no", "text": "没", "expect": "no"},
    {"id": "no-07", "family": "plain_no", "text": "无", "expect": "no"},
    {"id": "no-08", "family": "plain_no", "text": "否", "expect": "no"},
    {"id": "no-09", "family": "plain_no", "text": "一辆都没有", "expect": "no"},
    {"id": "no-10", "family": "plain_no", "text": "一列也没有", "expect": "no"},
    {"id": "no-11", "family": "plain_no", "text": "再没有了", "expect": "no"},
    {"id": "no-12", "family": "plain_no", "text": "没了", "expect": "no"},
    {"id": "no-13", "family": "plain_no", "text": "没别的列车", "expect": "no"},
    {"id": "no-14", "family": "plain_no", "text": "没有别的列车", "expect": "no"},
    {"id": "no-15", "family": "plain_no", "text": "没其他列车", "expect": "no"},
    {"id": "no-16", "family": "plain_no", "text": "没有更多", "expect": "no"},
    {"id": "no-17", "family": "plain_no", "text": "没有别的车了", "expect": "no"},
    {"id": "no-18", "family": "plain_no", "text": "不是", "expect": "no"},
    {"id": "no-19", "family": "plain_no", "text": "不多了", "expect": "no"},

    # ---------------------------------------------------------------- 只剩一列（N69 新认）
    {"id": "one-01", "family": "only_one", "text": "只有它", "expect": "no"},
    {"id": "one-02", "family": "only_one", "text": "只有这一辆", "expect": "no"},
    {"id": "one-03", "family": "only_one", "text": "就只有它", "expect": "no"},
    {"id": "one-04", "family": "only_one", "text": "只有 T3", "expect": "no"},
    {"id": "one-05", "family": "only_one", "text": "只有 T3 一辆", "expect": "no"},
    {"id": "one-06", "family": "only_one", "text": "就 T3", "expect": "no"},
    {"id": "one-07", "family": "only_one", "text": "就 T3 一辆", "expect": "no"},
    {"id": "one-08", "family": "only_one", "text": "就它一个", "expect": "no"},
    {"id": "one-09", "family": "only_one", "text": "就它", "expect": "no"},
    {"id": "one-10", "family": "only_one", "text": "就这一列", "expect": "no"},
    {"id": "one-11", "family": "only_one", "text": "就这一趟", "expect": "no"},
    {"id": "one-12", "family": "only_one", "text": "就那一列", "expect": "no"},
    {"id": "one-13", "family": "only_one", "text": "就这么一列", "expect": "no"},
    {"id": "one-14", "family": "only_one", "text": "就一列", "expect": "no"},
    {"id": "one-15", "family": "only_one", "text": "就一趟", "expect": "no"},
    {"id": "one-16", "family": "only_one", "text": "就一列车", "expect": "no"},
    {"id": "one-17", "family": "only_one", "text": "只此一列", "expect": "no"},
    {"id": "one-18", "family": "only_one", "text": "只这一列", "expect": "no"},
    {"id": "one-19", "family": "only_one", "text": "仅此一列", "expect": "no"},
    {"id": "one-20", "family": "only_one", "text": "仅一列", "expect": "no"},
    {"id": "one-21", "family": "only_one", "text": "唯一的", "expect": "no"},
    {"id": "one-22", "family": "only_one", "text": "就这些", "expect": "no"},
    {"id": "one-23", "family": "only_one", "text": "就这么多", "expect": "no"},
    {"id": "one-24", "family": "only_one", "text": "全在这了", "expect": "no"},

    # ---------------------------------------------------------------- 不止一辆（含否定字却是肯定）
    {"id": "more-01", "family": "not_more", "text": "不止一列", "expect": "yes"},
    {"id": "more-02", "family": "not_more", "text": "不止一辆", "expect": "yes"},
    {"id": "more-03", "family": "not_more", "text": "不只一列", "expect": "yes"},
    {"id": "more-04", "family": "not_more", "text": "不仅一列", "expect": "yes"},

    # ---------------------------------------------------------------- 明确肯定
    {"id": "yes-01", "family": "plain_yes", "text": "有", "expect": "yes"},
    {"id": "yes-02", "family": "plain_yes", "text": "是的", "expect": "yes"},
    {"id": "yes-03", "family": "plain_yes", "text": "还有", "expect": "yes"},
    {"id": "yes-04", "family": "plain_yes", "text": "有别的", "expect": "yes"},
    {"id": "yes-05", "family": "plain_yes", "text": "有，T5", "expect": "yes"},
    {"id": "yes-06", "family": "plain_yes", "text": "还有一列", "expect": "yes"},
    {"id": "yes-07", "family": "plain_yes", "text": "还有 T5", "expect": "yes"},
    {"id": "yes-08", "family": "plain_yes", "text": "有车", "expect": "yes"},
    {"id": "yes-09", "family": "plain_yes", "text": "别的也有", "expect": "yes"},
    {"id": "yes-10", "family": "plain_yes", "text": "存在", "expect": "yes"},
    {"id": "yes-11", "family": "plain_yes", "text": "有一列车", "expect": "yes"},

    # ---------------------------------------------------------------- 整句表态（不做子串）
    {"id": "bare-01", "family": "bare_yes", "text": "对", "expect": "yes"},
    {"id": "bare-02", "family": "bare_yes", "text": "嗯", "expect": "yes"},
    {"id": "bare-03", "family": "bare_yes", "text": "好", "expect": "yes"},
    {"id": "bare-04", "family": "bare_yes", "text": "行", "expect": "yes"},
    {"id": "bare-05", "family": "bare_yes", "text": "可以", "expect": "yes"},
    {"id": "bare-06", "family": "bare_yes", "text": "是", "expect": "yes"},
    {"id": "bare-07", "family": "bare_yes", "text": "对不上", "expect": "reject"},

    # ---------------------------------------------------------------- 报列车数
    {"id": "cnt-01", "family": "count", "text": "2", "expect": "count:2"},
    {"id": "cnt-02", "family": "count", "text": "共 2 列车", "expect": "count:2"},
    {"id": "cnt-03", "family": "count", "text": "3 趟", "expect": "count:3"},
    {"id": "cnt-04", "family": "count", "text": "1", "expect": "count:1"},
    {"id": "cnt-05", "family": "count", "text": "两列", "expect": "count:2"},
    {"id": "cnt-06", "family": "count", "text": "三趟", "expect": "count:3"},
    {"id": "cnt-07", "family": "count", "text": "一辆", "expect": "count:1"},

    # ---------------------------------------------------------------- 直接给窗
    {"id": "win-01", "family": "window", "text": "T5 占用 [7,8)", "expect": "window"},
    {"id": "win-02", "family": "window", "text": "[7,8)", "expect": "window"},
    {"id": "win-03", "family": "window", "text": "T5 占用 [7,8) 和 T6 占用 [8,9)",
     "expect": "window"},

    # ---------------------------------------------------------------- 故意拒收（N46 的边界）
    {"id": "rej-01", "family": "reject", "text": "不", "expect": "reject"},
    {"id": "rej-02", "family": "reject", "text": "不确定", "expect": "reject"},
    {"id": "rej-03", "family": "reject", "text": "可能", "expect": "reject"},
    {"id": "rej-04", "family": "reject", "text": "也许", "expect": "reject"},
    {"id": "rej-05", "family": "reject", "text": "看情况", "expect": "reject"},
    {"id": "rej-06", "family": "reject", "text": "不敢说", "expect": "reject"},
)

_WIN = re.compile(r"[\[\(]\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*[\]\)]")


def read(text: str, target: str = "BC") -> str:
    """把一句答语读成 `no` / `yes` / `count:N` / `window` / `reject`。

    判据只看 `_sentence` 的产物与它抛的 `SupplyRejected.reason`——
    不复制词表逻辑，否则测的就不是实现本身了。
    """
    from ..llm.dialog import SupplyRejected, _sentence

    try:
        s = _sentence("other_trains", target, text)
    except SupplyRejected as e:
        return "yes" if e.reason == "need_window" else "reject"
    if "只有这一列车" in s:
        return "no"
    if "列车占用" in s and "共 " in s:
        m = re.search(r"共 (\d+) 列车占用", s)
        return f"count:{m.group(1)}" if m else "count:?"
    if _WIN.search(s):
        return "window"
    return f"?{s}"


def by_family() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for row in PHRS:
        out.setdefault(row["family"], []).append(row)
    return out


def question(text: str) -> str:
    """把一条答语还原成它要回答的那句追问（示例用）。"""
    return f"BC 区段容量 2，只算下行，是否超容量？-> 答「{text}」"
