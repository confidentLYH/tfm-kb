"""N97（D-112）：英文多轮追问承接——第二句只说「为什么 / 改一个数」也接得住。

英文单轮问句在 N95/N96 已经归一成中文规范句再走同一条确定性管线；但追问
（`Why?` / `What if capacity is 1?` / `Add T3 occupying [10,12)`）此前全落
`en_unsupported`。本模块只做**定点改写**：在上一轮英文原话上改一格（或复述），
补出来的完整英文问句仍交回 `answer()` → `bilingual.answer_english()` 同一条管线，
所以「承接 = 重打一遍」的约束不变，不新增判定规则、不猜数。

边界：
- 只承接上一轮是英文判定题（容量/间隔/超速）或计算题（行程时间/平均速度/每小时能力/
  通行能力与需求/重叠）的轮次；释义、元信息、转交不接；
- 认不出或改不了时返回 `None`（交回普通新问题）或明确要信息，不编一段窗/不猜改哪个数；
- 所有提示语与复述均为英文，不混中文。
"""

from __future__ import annotations

import re

_N = r"\d+(?:\.\d+)?"
_SPEED_UNIT = r"(?:km/h|kph|kmph|km\s+per\s+hour|m/s|m\s+per\s+second)"
_TIME_UNIT = r"(?:hours?|hrs?|h|minutes?|mins?|min|seconds?|secs?|s)"
_DIST_UNIT = r"(?:km|kilometers?|kilometres?|m|meters?|metres?)"

#: 追问改写口气（没有这些词的长句可能是全新问题，不能劫持）。
_REWRITE_HEAD = re.compile(
    r"^\s*(?:what\s+if|what\s+about|how\s+about|if\b|suppose\b|assume\b|"
    r"change\b|set\b|update\b|make\b|try\b|replace\b|now\b|then\b|also\b|"
    r"and\b|still\b)", re.I)
_WH_QUESTION = re.compile(
    r"\b(?:does|do|is\s+it|are\s+they|will|can|should|why|how|when|where|which|who|what\s+is|what\s+are)\b",
    re.I)

_TRAIN = re.compile(r"\b(T\d+)\b", re.I)
_CONVERT_Q = re.compile(r"^\s*convert\b", re.I)
_WIN_RAW = re.compile(rf"[\[(]\s*(-?{_N})\s*,\s*(-?{_N})\s*[\])]")
_WIN_NAMED = re.compile(
    rf"\b(T\d+)\b\s*(?:occup(?:y|ies|ying)|us(?:e|es|ing)|reserv(?:e|es|ing)|"
    rf"is\s+at|\bis\b|at|[:=])?\s*([\[(])\s*(-?{_N})\s*,\s*(-?{_N})\s*([\])])", re.I)

#: 为什么 / 孤儿追问：整句短说法。
_WHY = re.compile(
    r"^(?:why(?:\s+(?:is\s+that|so|not|is\s+it\s+\w+))?|how\s+so|how\s+come|"
    r"how\s+do\s+you\s+know|what(?:'s|\s+is)\s+the\s+(?:basis|reason|evidence)|"
    r"show\s+(?:me\s+)?(?:the\s+)?(?:basis|reason|evidence)|"
    r"explain(?:\s+(?:that|why|the\s+answer))?|evidence|basis)[?.! ]*$", re.I)
_ORPHAN_EXTRA = re.compile(
    r"^(?:and\s+then|what\s+next|meaning|what\s+do\s+you\s+mean|say\s+it\s+again|"
    r"rephrase(?:\s+that)?)[?.! ]*$", re.I)

_ORPHAN_NOTE = (
    "A phrase like \"{say}\" only works as a follow-up, and this session has no previous "
    "question yet. Ask a complete question first, for example: "
    "\"BC track segment capacity 2, T1 occupies [0,8), T2 uses [6,10), does it exceed capacity?\" "
    "Then ask \"Why?\" and I will repeat the verdict and the evidence from that same run."
)
_WHY_NOTE = (
    "This is asking for the basis of the previous answer; I do not re-judge—I repeat the "
    "previous answer verbatim (verdict and evidence are both inside)."
)
_NEED_WINDOW_NOTE = (
    "To add an occupancy window I need the train ID and the start/end times; I will not invent one. "
    "Say something like \"Add T3 [10,12)\" or \"T3 occupies [10,12)\"."
)
_NEED_TRAIN_NOTE = (
    "Which train does this window belong to? Give the train ID so I can attach it—without a train ID "
    "I cannot tell one train occupying twice (contradictory data) from two trains. "
    "Say something like \"T3 [10,12)\" or \"Add T3 [10,12)\"."
)
_DROP_ALL_NOTE = (
    "Removing those trains leaves no occupancy window to check—I cannot judge without a window. "
    "Keep at least one window."
)

_TASK_LABEL = {
    "travel_time": "travel time (distance ÷ speed)",
    "speed_from_time": "average speed (distance ÷ time)",
    "headway_capacity": "hourly throughput from a minimum headway",
    "capacity_demand": "capacity versus demand",
    "interval_overlap": "whether two occupancy windows overlap",
}
_TASK_PARAMS = {
    "travel_time": {"distance": "distance", "speed": "speed"},
    "speed_from_time": {"distance": "distance", "time": "time"},
    "headway_capacity": {"headway": "minimum headway"},
    "capacity_demand": {"capacity": "capacity", "demand": "demand"},
    "interval_overlap": {"window": "occupancy window"},
}


def _fmt(n: str) -> str:
    return f"{float(n):g}"


def _is_rewrite(t: str) -> bool:
    """带着改写口气，或整句就是一句短碎片（如 `Capacity 1?` / `Speed 140?`）。"""
    s = t.strip()
    if _REWRITE_HEAD.match(s):
        return True
    if len(s) <= 40 and not _WH_QUESTION.search(s):
        return True
    return False


def _split_tail(q: str) -> tuple[str, str, str] | None:
    """`head, sep, tail`：把最后的问句部分（`; do ...?` 或 `, does ...?`）分开。"""
    m = re.match(r"^(.*?)([,;]\s*[^,;?]*\?\s*)$", q, re.S)
    if m:
        return m.group(1), m.group(2).split()[0].strip(), m.group(2)[len(m.group(2).split()[0]):]
    idx = max(q.rfind(","), q.rfind(";"))
    if idx <= 0:
        return None
    return q[:idx], q[idx], q[idx + 1:]


def _add_windows(q: str, wins: list[tuple[str, str, str]]) -> str | None:
    parts = _split_tail(q)
    if parts is None:
        return None
    body, sep, tail = parts
    added = ", ".join(f"{name} occupies [{_fmt(a)},{_fmt(b)})" for name, a, b in wins)
    # 统一用逗号接在题面条件后面，再接原来的收尾问句（原来可能是分号）。
    return f"{body.rstrip()}, {added}{sep}{tail}"


def _train_window_re(name: str) -> re.Pattern:
    return re.compile(
        rf"\s*(?:,\s*)?\b{re.escape(name)}\b\s*"
        rf"(?:occup(?:y|ies|ying|ied)|us(?:e|es|ing)|reserv(?:e|es|ing)|"
        rf"is\s+at|\bis\b|at|[:=])?\s*[\[(]\s*-?{_N}\s*,\s*-?{_N}\s*[\])]", re.I)


def _windows_in(q: str) -> list[tuple[str, str, str]]:
    return [(m.group(1).upper(), m.group(3), m.group(4))
            for m in _WIN_NAMED.finditer(q or "")]


# ------------------------------------------------------------------ compute
_Q_SPEED = re.compile(rf"({_N})\s*{_SPEED_UNIT}\b", re.I)
_Q_DIST = re.compile(rf"({_N})\s*{_DIST_UNIT}\b(?!\s*(?:/|per\b))", re.I)
_Q_TIME = re.compile(rf"({_N})[\s-]*{_TIME_UNIT}\b", re.I)
_ORIG_SPEED = re.compile(rf"{_N}\s*{_SPEED_UNIT}\b", re.I)
_ORIG_DIST = re.compile(rf"{_N}\s*{_DIST_UNIT}\b(?!\s*(?:/|per\b))", re.I)
_ORIG_TIME = re.compile(rf"{_N}[\s-]*{_TIME_UNIT}\b", re.I)
_ORIG_HEADWAY_PHRASE = re.compile(
    rf"(?:{_N}[\s-]*{_TIME_UNIT}\s+(?:headway|separation|interval|gap)|"
    rf"(?:headway|minimum\s+headway|separation|minimum\s+separation|gap)\s*"
    rf"(?:is|of|=|:)?\s*{_N}\s*{_TIME_UNIT}?)", re.I)
_ORIG_CAP_DEM = {
    "capacity": re.compile(
        rf"\b(?:capacity(?:\s+limit)?|cap)\b\s*(?:is|of|=|:)?\s*{_N}\s*(?:veh/h|vehicles?/h|pcu/h|vph)?",
        re.I),
    "demand": re.compile(
        rf"\bdemand\b\s*(?:is|of|=|:)?\s*{_N}\s*(?:veh/h|vehicles?/h|pcu/h|vph)?", re.I),
}


def _unsupported_compute(turn) -> str:
    labels = "、".join(_TASK_PARAMS.get(turn.task, {}).values()) or "(none)"
    return (f"The previous question is about {_TASK_LABEL.get(turn.task, turn.task)}; "
            f"the only values you can change are: {labels}. Other values are computed results and "
            f"cannot be used as inputs directly.\nChange one of those, for example \"What if the "
            f"speed is 100 km/h?\", or ask a complete new question.")


def _rewrite_interval_overlap(t: str, turn) -> tuple[str, str | None, str] | None:
    wins = list(_WIN_NAMED.finditer(t))
    if not wins:
        if _WIN_RAW.search(t):
            return ("compute_need", None,
                    "Which train's window do you want to change? Include the train ID, "
                    "for example \"T2 occupies [8,11)\".")
        return None
    if not _is_rewrite(t):
        return None
    # 两段窗一起换：按出现顺序替换上一问的两段窗
    if len(wins) >= 2:
        two = wins[:2]
        if any(not m.group(1) for m in two):
            return ("compute_need", None,
                    "Which two windows? Include both train IDs, for example "
                    "\"T1 [0,8) and T2 [7,10)\".")
        originals = list(_WIN_NAMED.finditer(turn.question or ""))
        if len(originals) != 2:
            return ("compute_unsupported", None,
                    f"The previous question does not have two occupancy windows to replace: {turn.question}")
        out, pos = [], 0
        for om, nm in zip(originals, two):
            name = nm.group(1).upper()
            out.append(turn.question[pos:om.start()])
            out.append(f"{name} {nm.group(2)}{_fmt(nm.group(3))},{_fmt(nm.group(4))}{nm.group(5)}")
            pos = om.end()
        out.append(turn.question[pos:])
        new_q = "".join(out)
        said = ", ".join(f"{m.group(1).upper()} {m.group(2)}{_fmt(m.group(3))},{_fmt(m.group(4))}{m.group(5)}"
                         for m in two)
        return ("compute_rewrite", new_q, f"Replace both occupancy windows with {said}; everything else unchanged.")
    m = wins[0]
    name = m.group(1).upper()
    pat = _train_window_re(name)
    if not pat.search(turn.question or ""):
        return ("compute_unsupported", None,
                f"The previous question has no window for train {name}: {turn.question}")
    raw = f"{name} {m.group(2)}{_fmt(m.group(3))},{_fmt(m.group(4))}{m.group(5)}"
    new_q, n = pat.subn(lambda _old: f" {raw}", turn.question, count=1)
    if not n:
        return None
    return ("compute_rewrite", new_q,
            f"Replace {name}'s occupancy window with {m.group(2)}{_fmt(m.group(3))},{_fmt(m.group(4))}{m.group(5)}; "
            "everything else unchanged.")


def _rewrite_capacity_demand(t: str, turn) -> tuple[str, str | None, str] | None:
    if not _is_rewrite(t):
        return None
    key = None
    if re.search(r"\bcapacity\b|\bcap\b", t, re.I):
        key = "capacity"
    elif re.search(r"\bdemand\b", t, re.I):
        key = "demand"
    # 只给一个 veh/h 数、没说改哪一个：不猜
    qty = re.search(rf"({_N})\s*(veh/h|vehicles?/h|pcu/h|vph)\b", t, re.I)
    if key is None:
        if qty:
            return ("compute_need", None,
                    "The previous question has two veh/h quantities: capacity and demand. "
                    "Which one do you want to change? Say \"demand is 2000 veh/h\" or "
                    "\"capacity is 1600 veh/h\", and I will re-compute.")
        return None
    if key not in _TASK_PARAMS.get(turn.task, {}):
        return ("compute_unsupported", None, _unsupported_compute(turn))
    m = re.search(rf"\b{key}\b[^0-9]{{0,30}}?({_N})\s*(veh/h|vehicles?/h|pcu/h|vph)?", t, re.I)
    if not m:
        return None
    num, unit = _fmt(m.group(1)), (m.group(2) or "")
    if not unit:
        mu = re.search(r"(veh/h|vehicles?/h|pcu/h|vph)", turn.question or "", re.I)
        unit = mu.group(1) if mu else ""
    raw = f"{key} {num}" + (f" {unit}" if unit else "")
    pat = _ORIG_CAP_DEM[key]
    new_q, n = pat.subn(lambda _old: raw, turn.question, count=1)
    if not n:
        return ("compute_unsupported", None, _unsupported_compute(turn))
    return ("compute_rewrite", new_q, f"Change {key} to {num}" + (f" {unit}" if unit else "") +
            "; everything else unchanged.")


def _plan_compute(t: str, turn) -> tuple[str, str | None, str] | None:
    if turn.task == "interval_overlap":
        return _rewrite_interval_overlap(t, turn)
    if turn.task == "capacity_demand":
        return _rewrite_capacity_demand(t, turn)
    if not _is_rewrite(t):
        return None
    # 按出现顺序判断这句话在改哪一类量（速度 / 距离 / 时间）
    cands: list[tuple[str, re.Match]] = []
    for cat, rx in (("speed", _Q_SPEED), ("distance", _Q_DIST), ("time", _Q_TIME)):
        m = rx.search(t)
        if m:
            cands.append((cat, m))
    # `80 km/h` 里的 `80 km` 不算距离（`_Q_DIST` 已排除，这里再兜一层包含关系）
    if len(cands) == 2:
        s0, s1 = cands[0][1].span(), cands[1][1].span()
        if s0[0] <= s1[0] and s1[1] <= s0[1]:
            cands = [cands[0]]
    if len(cands) != 1:
        # 时间题里 "headway is 4" 可能没写单位：要求带单位，避免猜
        return None
    cat, m = cands[0]
    params = _TASK_PARAMS.get(turn.task, {})
    key = "headway" if turn.task == "headway_capacity" and cat == "time" else cat
    if key not in params:
        return ("compute_unsupported", None, _unsupported_compute(turn))
    raw = re.sub(r"\s+", " ", m.group(0)).strip()
    if key == "speed":
        new_q, n = _ORIG_SPEED.subn(lambda _old: raw, turn.question, count=1)
    elif key == "distance":
        new_q, n = _ORIG_DIST.subn(lambda _old: raw, turn.question, count=1)
    elif key == "time":
        new_q, n = _ORIG_TIME.subn(lambda _old: raw, turn.question, count=1)
    else:  # headway
        new_q, n = _ORIG_HEADWAY_PHRASE.subn(lambda _old: f"{raw} headway", turn.question, count=1)
    if not n or new_q == turn.question:
        return ("compute_unsupported", None, _unsupported_compute(turn))
    return ("compute_rewrite", new_q, f"Change {params[key]} to {raw}; everything else unchanged.")


# ------------------------------------------------------------------ judgment
def _section_span(q: str) -> tuple[int, int] | None:
    sec = re.compile(
        r"\b(?:track\s+section|track\s+segment|line\s+section|line\s+segment|"
        r"rail\s+section|rail\s+segment|section|segment|block|zone)\s+([A-Z]{1,2})\b|"
        r"\b([A-Z]{1,2})\s+(?:track\s+section|track\s+segment|line\s+section|line\s+segment|"
        r"rail\s+section|rail\s+segment|section|segment|block|zone)\b")
    m = sec.search(q)
    if not m:
        return None
    return m.span(1) if m.group(1) else m.span(2)


def _limit_span(q: str) -> tuple[int, int, str] | None:
    """上一问里「限速值 + 单位」的 span 与单位（单位可为空）。"""
    pats = (
        re.compile(rf"\b(?:posted\s+)?speed\s+limit\b\s*(?:is|of|were|was|be|=|:|at)?\s*({_N})\s*({_SPEED_UNIT})?", re.I),
        re.compile(rf"\b(?:the\s+)?limit\b\s*(?:is|of|were|was|be|=|:|at)?\s*({_N})\s*({_SPEED_UNIT})?", re.I),
        re.compile(rf"\bin\s+(?:an?|the)?\s*({_N})\s*({_SPEED_UNIT})\s*(?:speed\s+)?zone\b", re.I),
        re.compile(rf"\bzone\s*(?:limit\s*)?(?:is|of|=|:)?\s*({_N})\s*({_SPEED_UNIT})?", re.I),
    )
    for pat in pats:
        m = pat.search(q)
        if not m:
            continue
        start = m.start(1)
        end = m.end(2) if m.group(2) else m.end(1)
        return start, end, (m.group(2) or "")
    return None


def _speed_span(q: str, limit_span: tuple[int, int] | None) -> tuple[int, int, str] | None:
    """上一问里「实测速度 + 单位」的 span；排除落进限速片段里的那个数。"""
    pat = re.compile(
        rf"(?:at|is|of|runs?\s+at|running\s+at|travel(?:l)?ing\s+at|speed(?:\s+is)?|"
        rf"runs?|goes?)\s*(?:a\s+speed\s+of\s+|at\s+)?({_N})\s*({_SPEED_UNIT})\b", re.I)
    for m in pat.finditer(q):
        start, end = m.start(1), m.end(2)
        if limit_span and start >= limit_span[0] and end <= limit_span[1]:
            continue
        return start, end, m.group(2)
    # 兜底：任意「数字 + 速度单位」，同样排除限速片段
    for m in re.finditer(rf"({_N})\s*({_SPEED_UNIT})\b", q, re.I):
        start, end = m.start(1), m.end(2)
        if limit_span and start >= limit_span[0] and end <= limit_span[1]:
            continue
        return start, end, m.group(2)
    return None


def _replace_span(q: str, span: tuple[int, int], new: str) -> str:
    return q[: span[0]] + new + q[span[1]:]


def _plan_speed(t: str, turn) -> tuple[str, str | None, str] | None:
    if not _is_rewrite(t):
        return None
    lim_span = _limit_span(turn.question or "")
    spd_span = _speed_span(turn.question or "", lim_span[:2] if lim_span else None)
    if not lim_span and not spd_span:
        return None

    # 限速改写：句子带 limit/zone + 数字
    if re.search(r"\b(?:speed\s+limit|limit|zone)\b", t, re.I):
        m = re.search(rf"({_N})\s*({_SPEED_UNIT})?", t, re.I)
        if not m:
            return None
        num = _fmt(m.group(1))
        unit = m.group(2) or (lim_span[2] if lim_span else "") or "km/h"
        if not lim_span:
            return ("compute_unsupported", None,
                    "I could not find a speed limit in the previous question to replace.")
        old = turn.question[lim_span[0]:lim_span[1]]
        new_q = _replace_span(turn.question, lim_span[:2], f"{num} {unit}")
        return ("set_limit", new_q,
                f"Change the speed limit from \"{old}\" to \"{num} {unit}\"; everything else unchanged.")

    # 实测速度改写：带 speed 关键词或速度单位 + 数字，且句子里没有 limit
    m = re.search(rf"({_N})\s*({_SPEED_UNIT})", t, re.I)
    if not m:
        if re.search(r"\bspeed\b", t, re.I):
            m = re.search(rf"({_N})\b", t)
    if not m:
        return None
    if not (m.group(2) if m.lastindex and m.lastindex >= 2 else None) and not re.search(r"\bspeed\b", t, re.I):
        return None
    num = _fmt(m.group(1))
    unit = (m.group(2) if m.lastindex and m.lastindex >= 2 and m.group(2) else "") \
        or (spd_span[2] if spd_span else "") or "km/h"
    if not spd_span:
        return ("compute_unsupported", None,
                "I could not find a train speed in the previous question to replace.")
    who = (turn.question or "").split()[0] if (turn.question or "").split() else "the train"
    mtr = _TRAIN.search(turn.question or "")
    if mtr:
        who = mtr.group(1).upper()
    old = turn.question[spd_span[0]:spd_span[1]]
    new_q = _replace_span(turn.question, spd_span[:2], f"{num} {unit}")
    return ("set_speed", new_q,
            f"Change {who}'s speed from \"{old}\" to \"{num} {unit}\"; everything else unchanged.")


_CAP_FOLLOW = re.compile(rf"\b(?:capacity(?:\s+limit)?|cap)\b[^0-9]{{0,30}}?({_N})", re.I)
_CAP_ORIG = re.compile(
    r"(\b(?:capacity(?:\s+limit)?|cap)\b\s*(?:is|of|were|was|be|to|=|:)?\s*)(\d+(?:\.\d+)?)", re.I)
_GAP_WORD = re.compile(
    r"\b(?:minimum\s+separation|minimum\s+headway|safety\s+headway|minimum\s+spacing|"
    r"min(?:imum)?\s+gap|headway|separation|spacing|gap)\b", re.I)
_GAP_FOLLOW = re.compile(
    rf"\b(?:minimum\s+separation|minimum\s+headway|safety\s+headway|minimum\s+spacing|"
    rf"min(?:imum)?\s+gap|headway|separation|spacing|gap)\b[^0-9]{{0,30}}?({_N})"
    rf"(\s*{_TIME_UNIT})?", re.I)
_GAP_ORIG = re.compile(
    rf"(\b(?:minimum\s+separation|minimum\s+headway|safety\s+headway|minimum\s+spacing|"
    rf"min(?:imum)?\s+gap|headway|separation|spacing|gap)\b)"
    rf"(\s*(?:is|of|were|was|be|to|=|:)?\s*)({_N}){_TIME_UNIT}?", re.I)

_ADD_CUE = re.compile(
    r"(?:^\s*and\b|\b(?:add|adding|also|include|including|plus|what\s+if\s+(?:we\s+)?add)\b)", re.I)
_ADD_FILLERS = (
    "what if", "what about", "suppose", "assume", "then", "now", "next", "also", "too",
    "add", "adds", "include", "including", "plus", "with", "the", "and", "if", "we", "a", "an",
    "is", "at", "occupies", "occupy", "occupying", "uses", "use", "using", "reserves", "reserve",
    "what", "about", "how", "then", "too", "please",
)
_DROP_CUE = re.compile(r"\b(?:remove|removing|drop|dropping|delete|deleting|without|exclude|excluding|ignore|take\s+out)\b", re.I)
_STOP_2 = r"(?:is|be|to|in|on|at|of|it|we|the|an|a|if|so|no|do|my|by|or|as|up|us|he|me)"
_SECTION_FOLLOW = re.compile(
    rf"\b(?:section\s+(?:is\s+|were\s+|be\s+|to\s+|=|:)?(?!{_STOP_2}\b)([A-Za-z]{{1,2}})\b|"
    rf"(?!{_STOP_2}\b)([A-Za-z]{{1,2}})\s+section\b)", re.I)
_SECTION_STOP = {"is", "be", "to", "in", "on", "at", "of", "it", "we", "the", "an", "a",
                 "if", "so", "no", "do", "my", "by", "or", "as", "up", "us", "he", "me"}


def _plan_judgment(t: str, turn) -> tuple[str, str | None, str] | None:
    kind = str(getattr(turn, "kind", "") or "")
    q = turn.question or ""

    if kind == "speed":
        return _plan_speed(t, turn)

    # ① 加一段窗 / 改已有列车的窗：
    #    `Add T3 [10,12)` / `T3 [10,12)?` / `What if T2 occupies [8,11)?`
    if _WIN_NAMED.search(t) and not _DROP_CUE.search(t):
        named = list(_WIN_NAMED.finditer(t))
        has_cue = bool(_ADD_CUE.search(t))
        # 去掉窗和语气词后若什么都不剩，也算补窗（对齐中文 `T3 [10,12) 呢`）
        rest = t
        for m in named:
            rest = rest[:m.start()] + " " + rest[m.end():]
        rest = re.sub(r"[\s,?.!]+", " ", rest).lower()
        for w in _ADD_FILLERS:
            rest = re.sub(rf"\b{re.escape(w)}\b", " ", rest)
        rest = re.sub(r"\s+", " ", rest).strip()
        if has_cue or rest == "":
            wins = [(m.group(1).upper(), m.group(3), m.group(4)) for m in named]
            origin = _windows_in(q)
            existing = {n for n, _, _ in origin}
            if not has_cue and all(n in existing for n, _, _ in wins):
                # 不是「加」，而是把已有列车的窗换掉：原位替换，不制造同一列车两段窗
                new_q = q
                for n, a, b in wins:
                    new_q = _train_window_re(n).sub(
                        lambda m, n=n, a=a, b=b: (", " if "," in m.group(0) else " ")
                        + f"{n} occupies [{_fmt(a)},{_fmt(b)})",
                        new_q, count=1)
                said = ", ".join(f"{n} occupies [{_fmt(a)},{_fmt(b)})" for n, a, b in wins)
                return ("set_window", new_q, f"Replace the window of {said}; everything else unchanged.")
            new_q = _add_windows(q, wins)
            if new_q:
                added = ", ".join(f"{n} occupies [{_fmt(a)},{_fmt(b)})" for n, a, b in wins)
                return ("add_window", new_q, f"Append {len(wins)} occupancy window(s): {added}; everything else unchanged.")
        # 只有一段裸窗、没写车次
        raw_m = _WIN_RAW.search(t)
        if raw_m and not _WIN_NAMED.search(t):
            return ("need_window", None, _NEED_TRAIN_NOTE)

    # ② 去掉一段窗：`Remove T2` / `Drop T2 and T3` / `What if we remove T2?`
    if _DROP_CUE.search(t):
        names = [x.upper() for x in _TRAIN.findall(t)]
        if not names and _WIN_RAW.search(t):
            return ("need_window", None, _NEED_TRAIN_NOTE)
        if names:
            new_q = q
            for name in names:
                new_q = _train_window_re(name).sub("", new_q, count=1)
            if new_q == q:
                return None
            if not _windows_in(new_q):
                return ("drop_window", None, _DROP_ALL_NOTE)
            new_q = re.sub(r"\s{2,}", " ", new_q).replace(" ,", ",")
            return ("drop_window", new_q, f"Remove {', '.join(names)}; everything else unchanged.")
        return ("need_window", None, _NEED_WINDOW_NOTE)

    # ③ 改容量 / 改间隔（话题要对应，不跨题型硬改）
    if kind == "capacity":
        if re.search(r"\b(?:capacity|cap)\b", t, re.I):
            m = _CAP_FOLLOW.search(t)
            if m and _is_rewrite(t):
                num = _fmt(m.group(1))
                new_q, n = _CAP_ORIG.subn(lambda mm: mm.group(1) + num, q, count=1)
                if n:
                    return ("set_capacity", new_q, f"Change the capacity threshold to {num}; everything else unchanged.")
        if _GAP_WORD.search(t) and not re.search(r"\b(?:capacity|cap)\b", t, re.I):
            return None
    elif kind == "gap":
        if _GAP_WORD.search(t):
            m = _GAP_FOLLOW.search(t)
            if m and _is_rewrite(t):
                num = _fmt(m.group(1))
                unit = m.group(2) or ""
                def _rep(mm):
                    return mm.group(1) + mm.group(2) + num
                new_q, n = _GAP_ORIG.subn(_rep, q, count=1)
                if n:
                    if unit:
                        new_q = re.sub(rf"({re.escape(num)})(?!\s*{_TIME_UNIT})", rf"\1{unit}", new_q, count=1)
                    return ("set_gap", new_q, f"Change the minimum separation to {num}{unit}; everything else unchanged.")
        if re.search(r"\b(?:capacity|cap)\b", t, re.I) and not _GAP_WORD.search(t):
            return None

    # ④ 换区段：`What about section XY?` / `What if the section is XY?` / `XY section?`
    if re.search(r"\bsection\b", t, re.I):
        m = _SECTION_FOLLOW.search(t)
        if m:
            sid = (m.group(1) or m.group(2)).upper()
            if sid.lower() not in _SECTION_STOP and _is_rewrite(t):
                span = _section_span(q)
                if span:
                    new_q = _replace_span(q, span, sid)
                    return ("set_section", new_q, f"Change the section to {sid}; everything else unchanged.")

    # ⑤ 要加但没给全：`Add a window` / `Add T3 from 10` / `[10,12)?`
    if re.search(r"\b(?:add|another|one\s+more|extra)\b", t, re.I) and not _WIN_NAMED.search(t):
        return ("need_window", None, _NEED_WINDOW_NOTE)
    if re.search(r"\bfrom\s+\d", t, re.I) and not _WIN_RAW.search(t):
        return ("need_window", None, _NEED_WINDOW_NOTE)
    if _WIN_RAW.search(t) and not _WIN_NAMED.search(t) and _is_rewrite(t):
        return ("need_window", None, _NEED_TRAIN_NOTE)

    return None


def is_why(text: str) -> bool:
    """整句是不是英文的「为什么 / 依据」追问（不做子串匹配）。"""
    return bool(_WHY.match((text or "").strip()))


def plan(text: str, turn) -> tuple[str, str | None, str] | None:
    """英文追问 → `(kind, rewritten_question_or_None, note)`；不认返回 None。"""
    t = (text or "").strip()
    if not t:
        return None
    if turn is None:
        if _WHY.match(t) or _ORPHAN_EXTRA.match(t):
            return ("orphan", None, _ORPHAN_NOTE.format(say=t))
        return None
    if _WHY.match(t):
        return ("why", None, _WHY_NOTE)
    # N111：`Convert 36 km/h to m/s` 是完整的新换算题，不是上一问的改数追问。
    if _CONVERT_Q.match(t):
        return None
    if getattr(turn, "is_compute", False):
        return _plan_compute(t, turn)
    return _plan_judgment(t, turn)


def why_text(turn) -> str:
    lines = [f"You are asking for the basis of the previous answer. Previous question: {turn.question}",
             f"Verdict: {turn.verdict or 'none'}"
             + (f" ({turn.note})" if turn.note else "")]
    if getattr(turn, "canonical", ""):
        lines.append(f"Normalized judgment sentence: {turn.canonical}")
    lines.append("Original answer follows ————")
    lines.append(turn.answer)
    return "\n".join(lines)


__all__ = ["plan", "why_text", "is_why"]