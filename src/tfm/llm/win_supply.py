"""库空那一格的补事实通道：一次收一批占用窗（N71 / D-86）。

单独成模块只为一个理由：`dialog.py` 已经贴着 800 行护栏。真正要独立的不是行数，
是**职责**——"一批窗怎么收、怎么拒绝、怎么记账"和"多轮对话怎么推进"是两件事。

这里不 import `dialog`（会成环），`SupplyRejected` 在函数内取。
"""

from __future__ import annotations

from ..knowledge.facts import Fact
from ..tsrl import parse
from .winparse import WindowError, parse_batch, to_facts


def _section_name(target, question: str = ""):
    from .dialog import _section_name as _f
    return _f(target, question)


def supply_windows(session, slot: dict, answer_text: str) -> dict:
    """把「T1 占用 [0,5)，T2 占用 [3,8)」这类一批窗落成 `Occupancy/4`，再重判。

    与 `_supply_occupancy`（单条）的三点不同，都是「一批」带来的：

    1. 一次最多 8 条，全部合法才注入——半批注入比拒收更糟，用户会以为全收下了；
    2. 同一列车报两遍直接拒收：不知道该用哪条，替人挑一条等于编数据；
    3. **不改题面**：这一格的窗本来就不在用户的话里，往题面粘一句是伪造提问。

    它也不补方向：这一格的题面常常压根没说方向，替它认定一个就是替它下结论。
    """
    from .dialog import SupplyRejected

    name = "window_fix"
    section = _section_name(slot.get("target"), session.question)
    if section is None:
        exc = SupplyRejected(
            "no_train", name, answer_text,
            "这个槽位没带区段名，不知道该把窗补到哪个区段；请重新提问一次")
        session.turns.append(exc.as_dict())
        raise exc

    try:
        triples = parse_batch(answer_text)
    except WindowError as err:
        hints = {
            "no_window": (err.detail or
                          "请写成「T1 占用 [0,5)」：车次 + 半开区间；多条用逗号隔开"),
            "no_train": "这条窗没写车次：请写成「T1 占用 [0,5)」，"
                        "占用的主体是列车、不是区段",
            "too_many": err.detail + "；一次给几条就判几条，多了会让结论来源说不清",
            "bad_batch": f"有一条窗没认出来（「{err.detail.strip()}」）："
                         "每条都要是「车次 + [起,止)」",
        }
        hint = hints.get(err.reason, err.detail or "这一批窗里有不合法的")
        rej = SupplyRejected(err.reason, name, answer_text, hint)
        session.turns.append(rej.as_dict())
        raise rej

    base = session._facts_base()
    for train, _lo, _hi in triples:
        for f in base.facts():
            if str(f).startswith(f"Occupancy({train}, {section},"):
                exc = SupplyRejected(
                    "occupancy_conflict", name, answer_text,
                    f"库里已经有 {train} 在 {section} 的占用窗（{f.text}）；"
                    "不覆盖既有数据——要改这一条，请直接在数据源里改")
                session.turns.append(exc.as_dict())
                raise exc

    facts = to_facts(triples, section)
    caveats = [
        f"这 {len(facts)} 条占用窗是这一轮补进来的（{'；'.join(facts)}）："
        "只活在本次会话，换一个会话、换一个问题都会重新问起",
        "原库一个字节没动：补的是会话叠加层，不是数据源",
    ]
    if len(facts) == 1:
        caveats.append("只补了一条窗：接下来还会问「还有别的列车占用吗」，答完才能判")
    for t in facts:
        base.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return session._finish_supply(name, answer_text, base, facts, caveats)
