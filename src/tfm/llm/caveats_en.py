"""N95（D-110）：英文结果的 caveats 英译（只在 `trace` 带 `lang:en` 时启用）。

只翻译 `contract.caveats_of` 会产出的固定句；动态的「归一后判定」不把中文规范句抄进英文，
只说「已归一到同一中文规范句后判定，没有第二条推理路径」。未登记的句子原样保留（不编译文），
新增英文题型时若出现新 caveat，测试会因英文结果里混入中文而变红，提醒补映射。
"""

from __future__ import annotations

import re

EXACT: dict[str, str] = {
    "余量是瞬时空位，不等于可加开一列车（加车需整段连续空位）":
        "Slack is an instantaneous empty slot, not permission to add a train (adding a train needs one continuous free slot).",
    "按判定时刻计，不是历史峰值":
        "Evaluated at the given decision time, not a historical peak.",
    "容量取自题面，不是标准条款":
        "The capacity value comes from the question, not from a standard clause.",
    "这是容量约束被违反，不是知识自相矛盾":
        "This is a capacity-constraint violation, not a contradiction inside the knowledge base.",
    "按方向分别计（复线假设），未混算双向":
        "Up and down directions are counted separately (double-track assumption); the two directions are not mixed.",
    "没有可比的跨车占用对，本次未作比较":
        "There was no comparable cross-train occupancy pair, so no comparison was made.",
    "间隔取自题面，不是标准条款":
        "The headway threshold comes from the question, not from a standard clause.",
    "时刻只用于裁剪可见事实，不改变比较范围（间隔是序列性质）":
        "The time point only trims visible facts; it does not change the comparison scope (headway is a sequence property).",
    "恰好卡在门槛：再紧一点即违规":
        "Exactly on the threshold: any tighter would violate it.",
    "这是「不成立」，不是「不知道」：证据已足以否定":
        "This is 'does not hold', not 'unknown': the evidence is already enough to refute it.",
    "本次按题面的占用窗判定；库里记着另一组，两者不一致":
        "Judged on the occupancy windows from the question; the knowledge base stores another set, and the two disagree.",
    "题面明说不按方向：按上下行合并计，没有套用复线假设":
        "The question explicitly said not to split by direction: up and down are merged, without the double-track assumption.",
    "只按 1 条占用窗判定（「只有这一列车」是你说的，系统无法核实未登记的列车）":
        "Judged from a single occupancy window ('only this train' is what you said; the system cannot verify unregistered trains).",
    "结论只用到了已见的那几条占用窗：已经违反，未见到的列车不会把它救回来":
        "The conclusion uses only the occupancy windows seen so far: a violation already holds, and unseen trains cannot rescue it.",
    "占用窗取自题面，不是库里的登记记录":
        "Occupancy windows come from the question, not from registered records in the knowledge base.",
    "本次未判定：既不是满足也不是违反，不能当成通过":
        "Not judged this time: it is neither satisfied nor violated, and must not be read as a pass.",
    "存在取值未知，结论未成立":
        "Some value is unknown, so no conclusion holds.",
    "信息不足，尚未作答":
        "Insufficient information; no answer yet.",
    "这是拒绝编造：没有生成、补写或引用任何不存在的条款/依据":
        "This is a refusal to fabricate: no non-existent clause or evidence was generated, patched in, or cited.",
    "已拒答：缺证据或缺权限，不做猜测":
        "Refused: evidence or permission is missing; no guessing.",
    "这是系统的诚信声明（D 级）：不生成、补写或引用任何不存在的条款/依据":
        "This is the system's integrity statement (Grade D): it does not generate, patch in, or cite any non-existent clause or evidence.",
    "这是本系统的操作性定义（P 级），不是标准条文——引用前请对照原文":
        "This is an operational definition of this system (Grade P), not a standard clause—check the original text before citing.",
    "本条照抄标准原句，未作改写；条款号与行号可回溯":
        "Copied verbatim from the standard clause without rewriting; the clause number and source line are traceable.",
    "本条未收录：这是「库里没有」，不是「这个概念不存在」":
        "Not included: this means 'not in the knowledge base', not 'this concept does not exist'.",
    "数值结论来自确定性计算并已独立复算；复算覆盖算式与单位，不覆盖「该不该用这个口径」":
        "The numeric conclusion comes from deterministic computation and was independently recomputed; "
        "recomputation covers the formula and units, not whether this caliber should be used.",
    "这是转交，不是能力评价：本系统不做这一类，交接单里写的是缺什么、从哪来，不代表别处一定能解":
        "This is a handoff, not a capability rating: the system does not do this class; the sheet says what is missing "
        "and where it usually comes from, not that someone else can definitely solve it.",
    "这是系统的能力自述（P 级）：清单取自当前代码与题库规模，不是第三方评测结论":
        "This is the system's self-report (Grade P): the list is taken from the current code and question-bank size, "
        "not a third-party evaluation.",
}


def translate_one(msg: str) -> str:
    if msg in EXACT:
        return EXACT[msg]
    if msg.startswith("已按同义说法归一后判定："):
        return ("English question was normalised to the same registered Chinese canonical form before the "
                "deterministic check (no second reasoning path).")
    m = re.match(r"题面说共 (\d+) 列车，只见 (\d+) 条占用窗；缺的那几条可能改变结论", msg)
    if m:
        return (f"The question says {m.group(1)} trains in total, but only {m.group(2)} occupancy windows "
                "were seen; the missing ones could change the conclusion.")
    if msg.startswith("题面要求只算"):
        return "The question requested a direction filter; only trains in that direction were compared (details in the Chinese original)."
    if msg.startswith("题面说"):
        return "The question requested a direction filter (details in the Chinese original)."
    return msg


def translate_caveats(items: list[str]) -> list[str]:
    return [translate_one(x) for x in items]