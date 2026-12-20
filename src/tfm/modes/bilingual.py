"""N95（D-110）：中英文双语兼容层——纯英文问句走同一套确定性管线。

## 做法（与 N73 问法归一同一立场）

英文**不是**另起一套推理，也不是调翻译模型：
1. 已登记的英文问法（定义 / 能力 / 元信息 / 转交 / 四类判定 / 数值题）先归一成系统既认的
   中文规范句，再交给 `explain.answer.answer()` 判一次——判定逻辑一个字不动；
2. 英文正文只从同一次结果的 `detail` 里渲染（`render_en.py`），并附中文原答供核对；
3. 认不出的英文问法明确说边界，**不猜、不套默认口径、不编答案**；
4. 诚信护栏（N93/N94）在 `answer()` 最前面先跑，英文诱导同样被拒；这里不绕过它。

## 支持的英文问法（规则级，写死在 `translate()` 里）

- 定义：`What is X? / What's X? / Define X / What does X mean? / difference between A and B`
- 能力：`What can you do? / Who are you?`
- 元信息：`How many clauses/terms...? / What is your schema/API/license? / Where does your data come from?`
- 转交：`Will it be congested tomorrow? / Optimize the timetable / Real-time status / Give me provincial data`
- 判定：`BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?` 等四类
- 计算：`120 km at 80 km/h, how long?` 等 `numeric/tasks.py` 已支持的题型
- 可达性：`Running sections: A—B, B—C; can A reach C?`

未登记的英文句子（如整段英文闲聊、未给数字却问「够不够」）一律回边界说明。
"""

from __future__ import annotations

import re
from dataclasses import replace

from . import capability, lang, lexicon_en, meta, meta_en, render_en, terms_en

# N96（D-111）：同义说法全部来自 `data/lexicon/en_vocabulary.jsonl`，此处只引用槽位。
_SEC = lexicon_en.alt("section_noun")
_CAP = lexicon_en.alt("capacity")
_DEM = lexicon_en.alt("demand")
_HDW = lexicon_en.alt("headway")
_SPD = lexicon_en.alt("speed")
_LIM = lexicon_en.alt("limit")
_WINV = lexicon_en.alt("window_verb")
_OVL = lexicon_en.alt("overlap_verb")
_EDGE = lexicon_en.alt("edge_noun")

# ------------------------------------------------------------ 通用小工具
_WINDOW_RE = re.compile(
    rf"(T\d+)\s*(?:{_WINV})?\s*(?:from\s*)?[:=]?\s*"
    r"([\[(])\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*([\])])",
    re.I,
)
_WINDOW_RANGE_RE = re.compile(
    rf"\b(T\d+)\b\s*(?:(?:{_WINV})\s*)?(\d+(?:\.\d+)?)\s*(?:to|until|through|–|—|-)\s*(\d+(?:\.\d+)?)\b",
    re.I,
)
_SECTION_RE = re.compile(
    rf"\b(?:{_SEC})\s+((?-i:[A-Z]{{1,2}}))\b|\b((?-i:[A-Z]{{1,2}}))\s+(?:{_SEC})\b", re.I)
_TRAIN_RE = re.compile(r"\b(T\d+)\b")
_EDGE_RE = re.compile(r"\b([A-Z]\d?)\s*(?:—|–|-|--|→|to)\s*([A-Z]\d?)\b")


def _windows(t: str) -> list[str]:
    out = []
    for m in _WINDOW_RE.finditer(t):
        train, left, a, b, right = m.groups()
        out.append(f"{train} {left}{a},{b}{right}")
    if not out:
        for m in _WINDOW_RANGE_RE.finditer(t):
            out.append(f"{m.group(1)} [{m.group(2)},{m.group(3)})")
    return out


def _norm_units(t: str) -> str:
    """把常见速度单位拼写归一成 km/h 与 m/s（只改单位记号，不改数字/语序）。"""
    s = t
    s = re.sub(r"\b(?:kilomet(?:er|re)s?\s+per\s+hour|km\s+per\s+hour|km/hr|kmph|kph)\b", "km/h", s, flags=re.I)
    s = re.sub(r"\b(?:met(?:er|re)s?\s+per\s+second|m\s+per\s+second|m/sec|mps)\b", "m/s", s, flags=re.I)
    return s


def _section(t: str) -> str | None:
    m = _SECTION_RE.search(t)
    if not m:
        return None
    return m.group(1) or m.group(2)


def _unit_en(u: str | None, default: str = "") -> str:
    if not u:
        return default
    u = u.lower()
    if u in ("kmh", "km/h"):
        return "km/h"
    if u in ("mps", "m/s"):
        return "m/s"
    return u


def _minutes_value(n: float, unit: str | None) -> float | None:
    if unit is None:
        return n
    u = unit.lower()
    if u.startswith("min"):
        return n
    if u in ("h", "hr", "hrs", "hour", "hours"):
        return n * 60.0
    if u in ("s", "sec", "secs", "second", "seconds"):
        return n / 60.0
    return None


def _fmt(v: float) -> str:
    return f"{v:g}"


# ------------------------------------------------------------ 可达性 / 拓扑
_RUN_HEAD = re.compile(
    rf"(?:(?:running|available|known|open|given)\s+)?(?:{_EDGE})\s*[:=]\s*"
    r"(.+?)(?:[;.]|\s+(?:can|could|is|are|does|do|how)\b|$)"
    rf"|(?:{_EDGE})\s+(?:are|is)\s+(.+?)(?:[;.]|\s+(?:can|could|is|are|does|do|how)\b|$)"
    rf"|(?:running|available|known|open|given)\s+(?:sections?|segments?|edges?|links?|tracks?)\s+"
    r"(.+?)(?:[;.]|\s+(?:can|could|is|are|does|do|how)\b|$)", re.I)
_REACH_QUERY = (
    (re.compile(r"\b(?:can|could)\s+([A-Z]\d?)\s+reach\s+([A-Z]\d?)\b", re.I), False),
    (re.compile(r"\bis\s+([A-Z]\d?)\s+reachable\s+from\s+([A-Z]\d?)\b", re.I), True),
    (re.compile(r"\b(?:can|could)\s+([A-Z]\d?)\s+be\s+reached\s+from\s+([A-Z]\d?)\b", re.I), True),
    (re.compile(r"\b(?:a\s+)?path\s+from\s+([A-Z]\d?)\s+to\s+([A-Z]\d?)\b", re.I), False),
    (re.compile(r"\b(?:a\s+)?route\s+from\s+([A-Z]\d?)\s+to\s+([A-Z]\d?)\b", re.I), False),
    (re.compile(r"\b(?:is\s+there|does\s+(?:a\s+)?(?:path|route|way|connection|link)|"
                r"is\s+(?:a\s+)?(?:path|route|way|connection|link))\s+(?:exist\s+)?(?:a\s+)?"
                r"(?:path|route|way|connection|link)?\s*from\s+([A-Z]\d?)\s+to\s+([A-Z]\d?)\b", re.I), False),
    (re.compile(r"\breachability\s+from\s+([A-Z]\d?)\s+to\s+([A-Z]\d?)\b", re.I), False),
    (re.compile(r"\b(?:can|could)\s+([A-Z]\d?)\s+(?:get|go|travel|access)\s+to\s+([A-Z]\d?)\b", re.I), False),
    (re.compile(r"\b(?:can|could)\s+([A-Z]\d?)\s+(?:reach|access|arrive\s+at)\s+([A-Z]\d?)\b", re.I), False),
    (re.compile(r"\b(?:is|are)\s+([A-Z]\d?)\s+(?:connected|linked)\s+(?:to|with)\s+([A-Z]\d?)\b", re.I), False),
)
_DECLARED_RE = re.compile(
    rf"\b(?:is\s+)?([A-Z]\d?)\s*(?:[—–-]|→|to)\s*([A-Z]\d?)\s+(?:a\s+)?(?:declared|known|valid|open)\s+(?:{_SEC})\b",
    re.I)


def _tr_topology(t: str):
    head = _RUN_HEAD.search(t)
    edges: list[tuple[str, str]] = []
    if head:
        span = head.group(1) or head.group(2) or head.group(3) or ""
        edges = [(m.group(1), m.group(2)) for m in _EDGE_RE.finditer(span)]
    reach = None
    for pat, rev in _REACH_QUERY:
        m = pat.search(t)
        if m:
            # 「is A reachable from B」的方向是 B→A；其余按文字顺序
            reach = (m.group(2), m.group(1)) if rev else (m.group(1), m.group(2))
            break
    dec = _DECLARED_RE.search(t)
    if dec:
        a, b = dec.group(1), dec.group(2)
        prefix = "运行区段：" + "、".join(f"{u}—{v}" for u, v in edges) + "；" if edges else ""
        return prefix + f"申报在 {a}—{b} 区段", None
    if reach and edges:
        prefix = "运行区段：" + "、".join(f"{u}—{v}" for u, v in edges) + "；"
        return prefix + f"{reach[0]} 能到 {reach[1]} 吗", None
    if reach and not edges:
        # 没给清单：交给中文管线的 handoff.reachability，再由英文层渲染成交接单
        return f"{reach[0]} 能到 {reach[1]} 吗", None
    return None


# ------------------------------------------------------------ 计算题
_DIST_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(km|kilomet(?:er|re)s?|m|met(?:er|re)s?)\b(?!\s*(?:/|per\b))", re.I)
_SPEED_UNIT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(km/h|m/s)\b", re.I)
_TIME_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(hours?|hrs?|h|minutes?|mins?|min)\b", re.I)
_TRAVEL_ASK_RE = re.compile(rf"(?<![A-Za-z0-9])(?:{lexicon_en.alt('travel_time_ask')})(?![A-Za-z0-9])", re.I)
_AVG_SPEED_RE = re.compile(rf"(?<![A-Za-z0-9])(?:{lexicon_en.alt('avg_speed_ask')})(?![A-Za-z0-9])", re.I)


def _dist_raw(t: str) -> str | None:
    m = _DIST_RE.search(t)
    if not m:
        return None
    val, unit = m.group(1), m.group(2).lower()
    u = "km" if unit.startswith("kilo") else ("km" if unit == "km" else "m")
    return f"{val} {u}"


def _speed_raw(t: str) -> str | None:
    m = _SPEED_UNIT_RE.search(t)
    if not m:
        return None
    return f"{m.group(1)} {_unit_en(m.group(2))}"


def _time_raw_zh(t: str) -> str | None:
    m = _TIME_RE.search(t)
    if not m:
        return None
    val, unit = m.group(1), m.group(2).lower()
    u = "小时" if unit.startswith("h") else "分钟"
    return f"{val} {u}"


def _tr_speed_convert(t: str):
    t = _norm_units(t)
    if re.search(r"\b(?:convert|change|express|how\s+many|what\s+is|what's|turn)\b", t, re.I):
        rev = re.search(
            r"\b(?:how\s+many|what\s+is|what's|convert|turn)\s+(?:the\s+value\s+)?(km/h|m/s)\s+"
            r"(?:is\s+in|is|=|in|of|are\s+in|equals?)\s*(\d+(?:\.\d+)?)\s*(km/h|m/s)\b", t, re.I)
        if rev:
            v, u1, u2 = rev.group(2), _unit_en(rev.group(3)), _unit_en(rev.group(1))
            return f"{v} {u1} 换算成 {u2}", None
    m = re.search(
        r"(?:convert\s+)?(\d+(?:\.\d+)?)\s*(km/h|m/s)\s*(?:to|into|=|in|as)\s*(km/h|m/s)\b",
        t, re.I)
    if not m:
        return None
    if not re.search(r"\b(convert|change|express|turn|to|into|as|equals?|how many|what is|what's)\b", t, re.I):
        return None
    v, u1, u2 = m.group(1), _unit_en(m.group(2)), _unit_en(m.group(3))
    return f"{v} {u1} 换算成 {u2}", None


def _tr_travel_time(t: str):
    if not _TRAVEL_ASK_RE.search(t):
        return None
    dist, speed = _dist_raw(t), _speed_raw(t)
    if dist and speed:
        return f"{dist}，{speed}，多久到", None
    if not dist and not speed:
        return None  # 一个量都没有：可能是「travel duration 是什么」，不抢
    missing = []
    if not dist:
        missing.append("distance (e.g. 120 km)")
    if not speed:
        missing.append("speed (e.g. 80 km/h)")
    return None, {"kind": "travel time", "missing": missing, "verb": "compute"}


def _tr_speed_from_time(t: str):
    if not _AVG_SPEED_RE.search(t):
        return None
    dist, tm = _dist_raw(t), _time_raw_zh(t)
    if dist and tm:
        return f"{dist}，{tm}，平均速度是多少", None
    if not dist and not tm:
        return None
    missing = []
    if not dist:
        missing.append("distance (e.g. 120 km)")
    if not tm:
        missing.append("time (e.g. 2 hours)")
    return None, {"kind": "average speed", "missing": missing, "verb": "compute"}


_HEADWAY_FWD_RE = re.compile(
    rf"(?:{_HDW})\s*(?:is|of|=|:|at|equals?)?\s*"
    r"(\d+(?:\.\d+)?)\s*(minutes?|mins?|min|hours?|hrs?|h|seconds?|secs?|s)?\b", re.I)
_HEADWAY_REV_RE = re.compile(
    rf"(\d+(?:\.\d+)?)\s*[- ]?\s*(minutes?|mins?|min|hours?|hrs?|h|seconds?|secs?|s)\s+"
    rf"(?:{_HDW})\b", re.I)


def _parse_headway(t: str) -> tuple[float, str | None] | None:
    m = _HEADWAY_FWD_RE.search(t)
    unit = m.group(2) if m else None
    if not m:
        m = _HEADWAY_REV_RE.search(t)
        unit = m.group(2) if m else None
    if not m:
        return None
    mins = _minutes_value(float(m.group(1)), unit)
    if mins is None:
        return None
    return mins, unit


def _tr_headway_capacity(t: str):
    if not lexicon_en.has("hourly_output", t):
        return None
    got = _parse_headway(t)
    if got is None:
        return None, {"kind": "hourly throughput", "verb": "compute",
                      "missing": ["minimum headway (e.g. 3 minutes)"]}
    mins, _ = got
    return f"最小间隔 {_fmt(mins)} 分钟，每小时最多开几列", None


def _tr_capacity_demand(t: str):
    has_cap = lexicon_en.has("capacity", t)
    has_dem = lexicon_en.has("demand", t)
    if not (has_cap or has_dem):
        return None
    # 只有真的在谈流量（出现 demand 或 veh/h 等单位）才可能是「通行能力 vs 需求」数值题；
    # 否则 `capacity 2, ... is it over capacity?` 会被 `over` 误抢成缺 demand。
    if not (has_dem or re.search(r"\b(?:veh/h|vehicles?/h|pcu/h|vph)\b", t, re.I)):
        return None
    # N108：只要同时给出带流量单位的 capacity 与 demand 两个值，就直接转成确定性
    # 计算题（不再要求句尾有 compare/exceed 等比较词；「is it enough?」也认）。
    mc = re.search(rf"(?:{_CAP})\s*(?:is\s+at|is\s+of|is|of|=|:|at|equals?)?\s*"
                   r"(?:at\s+most\s+|up\s+to\s+|no\s+more\s+than\s+|maximum\s+of\s+)?(\d+(?:\.\d+)?)\s*"
                   r"(veh/h|pcu/h|trains?/h)?", t, re.I)
    md = re.search(rf"(?:{_DEM})\s*(?:is\s+at|is\s+of|is|of|=|:|at|equals?)?\s*"
                   r"(\d+(?:\.\d+)?)\s*(veh/h|pcu/h|trains?/h)?", t, re.I)
    if mc and md:
        c_unit = f" {mc.group(2)}" if mc.group(2) else ""
        d_unit = f" {md.group(2)}" if md.group(2) else ""
        return f"通行能力 {mc.group(1)}{c_unit}，需求 {md.group(1)}{d_unit}，超出多少", None
    if not re.search(r"\b(exceed\w*|shortfall|deficit|surplus|margin|difference|compare|over|more\s+than|"
                     r"above|by\s+how\s+much|how\s+much|gap|enough|sufficient|satisfied?|meets?)\b",
                     t, re.I):
        return None
    if not (mc or md):
        return None  # 一个数都没给：不把概念问题硬转成计算澄清
    missing = []
    if not mc:
        missing.append("capacity value (veh/h, e.g. capacity 1800 veh/h)")
    if not md:
        missing.append("demand value (veh/h, e.g. demand 1950 veh/h)")
    return None, {"kind": "capacity versus demand", "missing": missing, "verb": "compute"}


# ------------------------------------------------------------ 四类判定
def _tr_overlap(t: str):
    if not lexicon_en.has("overlap_verb", t):
        return None
    ws = _windows(t)
    if len(ws) < 2:
        return None, {"kind": "overlap", "missing": ["two occupancy windows"]}
    return f"{ws[0]} 和 {ws[1]} 重叠吗", None


def _tr_gap(t: str):
    if not lexicon_en.has("headway", t):
        return None
    if re.search(r"\b(?:per\s+hour|hourly|each\s+hour|an\s+hour)\b", t, re.I):
        return None  # 已由 _tr_headway_capacity 处理
    if not lexicon_en.has("gap_verb", t):
        return None
    sec = _section(t)
    got = _parse_headway(t)
    if got is None:
        if sec:
            return None, {"kind": "minimum headway", "missing": ["minimum separation (e.g. 3 minutes)"]}
        return None
    mins, _ = got
    if not sec:
        return None, {"kind": "minimum headway", "missing": ["section (e.g. BC section)"]}
    ws = _windows(t)
    wpart = ("，".join(ws) + "，") if ws else ""
    return f"{sec} 段最小间隔 {_fmt(mins)} 分钟，{wpart}满足最小间隔吗", None


def _tr_capacity(t: str):
    if not lexicon_en.has("capacity", t) or lexicon_en.has("demand", t):
        return None
    if not lexicon_en.has("capacity_verb", t):
        return None
    mc = re.search(rf"(?:{_CAP})\s*(?:is\s+at|is\s+of|is|of|=|:|at|equals?)?\s*"
                   rf"(?:at\s+most\s+|up\s+to\s+|no\s+more\s+than\s+|maximum\s+of\s+)?(\d+(?:\.\d+)?)\b", t, re.I)
    if not mc:
        # 「Capacity of track section BC is 2」「Capacity for BC section is 2」
        mc = re.search(rf"(?:{_CAP})\s+(?:of|for|on)\s+[\w\s-]{{1,30}}?\bis\s+"
                       r"(\d+(?:\.\d+)?)\b", t, re.I)
    if not mc:
        mc = re.search(rf"(?:at\s+most|up\s+to|no\s+more\s+than)?\s*(\d+(?:\.\d+)?)\s*(?:trains?\s+)?(?:{_CAP})\b",
                       t, re.I)
    if not mc:
        return None, {"kind": "capacity", "missing": ["capacity upper bound (number of trains)"]}
    sec = _section(t)
    if not sec:
        return None, {"kind": "capacity", "missing": ["section (e.g. BC section)"]}
    ws = _windows(t)
    wpart = ("，".join(ws) + "，") if ws else ""
    return f"{sec} 段容量 {mc.group(1)}，{wpart}超容量吗", None


def _tr_speed_check(t: str):
    if not (lexicon_en.has("speed_verb", t) or lexicon_en.has("limit", t)):
        return None
    ml = re.search(rf"(?:{_LIM})\s*(?:is|of|=|:|at|was|equals?|say|says)?\s*"
                   r"(?:at\s+|of\s+|to\s+|set\s+to\s+)?(\d+(?:\.\d+)?)\s*(km/h|m/s)?", t, re.I)
    if not ml:
        ml = re.search(r"\b(?:in|on|under|within)\s+(?:a|an)\s+(\d+(?:\.\d+)?)\s*(km/h|m/s)\s+(?:speed\s+)?zone\b",
                       t, re.I)
    ms = re.search(rf"\b(?:{_SPD})\s+(?!limit\b|cap\b)"
                   r"(?:is\b|of\b|=|:|at\b|was\b|equals?|of\s+)?\s*(\d+(?:\.\d+)?)\s*(km/h|m/s)?", t, re.I)
    if not ms:
        ms = re.search(r"\b(?:is\s+)?(?:running|runs?|travels?|traveling|travelling|goes?|going|moving|operates?|operating|at)\s+"
                       r"(?:a\s+)?(?:speed\s+of\s+|at\s+)?(\d+(?:\.\d+)?)\s*(km/h|m/s)?", t, re.I)
    if not (ml and ms):
        return None
    train = _TRAIN_RE.search(t)
    if not train:
        return None, {"kind": "speed limit", "missing": ["train id (e.g. T1)"]}
    s_val, s_unit = ms.group(1), _unit_en(ms.group(2), "")
    l_val, l_unit = ml.group(1), _unit_en(ml.group(2), "")
    spart = f"{s_val} {s_unit}" if s_unit else s_val
    lpart = f"{l_val} {l_unit}" if l_unit else l_val
    return f"{train.group(1)} 速度 {spart}，限速 {lpart}，超速吗", None


def translate(text: str) -> tuple[str | None, dict | None]:
    """纯英文问句 → 中文规范句 `(zh, None)`；认得出但缺必填项 → `(None, {kind, missing})`；不认 → `(None, None)`。"""
    t = _norm_units((text or "").strip())
    for fn in (_tr_topology, _tr_speed_convert, _tr_travel_time, _tr_speed_from_time,
               _tr_headway_capacity, _tr_capacity_demand, _tr_overlap, _tr_gap,
               _tr_capacity, _tr_speed_check):
        got = fn(t)
        if got is not None:
            return got
    return None, None


# ------------------------------------------------------------ 澄清与边界
def _clarify_en(kind: str, missing: list[str], example: str, Answer, verb: str = "judge"):
    lines = [
        f"I recognise this as a question about {kind}, but I need the following before I can {verb}: "
        + "; ".join(missing) + ".",
        "I will not assume values for you; reply with the missing item in your next message "
        "(or ask again with the complete question).",
        f"Example: {example}",
        "Verdict: none (not enough information—this is not a pass).",
    ]
    slots = tuple({"slot": m, "ask": f"Please provide: {m}"} for m in missing)
    return Answer("clarify", "\n".join(lines), "NOT_APPLICABLE", None,
                  ("unbound",), (), "bilingual", 0,
                  ("bilingual:clarify", "lang:en", f"kind:{kind}"),
                  {"bilingual": {"lang": "en", "kind": kind, "missing": list(missing)}},
                  slots, "bilingual", None)


_UNSUPPORTED_TEMPLATE = """I only handle a registered set of English question patterns, and this sentence did not match any of them. I will not guess a conclusion from it.

English patterns currently supported:
  · Definition: "What is capacity?", "Define occupancy window", "What is the difference between capacity and train capacity?"
  · Capability / meta: "What can you do?", "How many terms do you have?", "How do I call your API?", "What is your license?"
  · Checks: "BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?"; "BC section minimum headway 3 minutes, T1 [0,3), T2 [4,8), is the minimum headway satisfied?"; "Train T1 speed 120 km/h, speed limit 80 km/h, is it speeding?"; "Do T1 [0,8) and T2 [6,10) overlap?"; "Running sections: A—B, B—C; can A reach C?"
  · Numeric: "120 km at 80 km/h, how long?"; "180 km in 2 hours, what is the average speed?"; "capacity 1800 veh/h, demand 1950 veh/h, by how much is demand exceeded?"; "minimum headway 3 minutes, how many trains per hour?"; "90 km/h to m/s"
  · Handoff: prediction / optimisation / real-time / provincial data / creative writing / transfer time

Unregistered English wording receives this boundary reply instead of a guessed answer. Chinese questions are supported by the full Chinese pipeline; you can also ask in Chinese."""


def _unsupported_en(Answer):
    return Answer("refuse", _UNSUPPORTED_TEMPLATE, None, None, ("en_unsupported",), (),
                  "bilingual", 0, ("bilingual:unsupported", "lang:en"),
                  {"bilingual": {"lang": "en", "supported": False}}, (),
                  "bilingual", "D")


# ------------------------------------------------------------ 总入口
def answer_english(text: str, *, store=None, rules=None, ontology=None,
                   as_of: float | None = None, agent: str | None = None,
                   allow_repair: bool = True):
    """纯英文问句的总入口。返回 `Answer`（绝不抛给用户）。"""
    from ..explain.answer import Answer, answer as _answer  # 延迟 import 防循环

    t = str(text or "").strip()
    if meta_en.looks_capability_en(t):
        return Answer("explain", meta_en.render_capability_en(), None, None, (), (),
                      "capability", 0, ("capability:self-report", "lang:en"),
                      {"capability": True, "lang": "en"}, (), "capability", "P")
    if meta_en.looks_meta_en(t):
        got = meta_en.answer_meta_en(t, Answer)
        if got is not None:
            return got
    pending_definition = None
    if terms_en.split_pair(t) is not None or terms_en.target_of(t) is not None:
        got = terms_en.answer(t, Answer)
        if got is not None:
            if got.action == "refuse" and "no_term" in (got.codes or ()):
                # 整句可能是伪装成「What is …?」的闲聊/转交（如 What is the weather like?）：
                # 先把未收录答复挂起，等转交/翻译/边界都不认时再如实说「术语未收录」。
                pending_definition = got
            else:
                return got
    zh, info = translate(t)
    if zh is not None:
        # N112：英文题的槽位渲染与追问等待态由双语层自己管；中文简写窗的规范化追问只用于中文整句。
        res = _answer(zh, store=store, rules=rules, ontology=ontology,
                      as_of=as_of, agent=agent, allow_repair=allow_repair, shorthand_windows=False)
        if getattr(res, "mode", None) == "handoff":
            hk = ((res.detail or {}).get("handoff") or {}).get("kind")
            if hk in meta_en._HANDOFF_EN:
                return meta_en.answer_handoff_en(hk, t, Answer)
        if getattr(res, "mode", None) == "integrity":
            # 中文规范句不会凭空出现诱导词；保守起见仍交回英文诚信层（若有）
            return res
        body = render_en.render_result_en(res)
        return replace(res, text=body, trace=tuple(res.trace) + ("lang:en", "bilingual:translated"))
    # 先翻译判定/数值题，再判转交：带数字的转交（line 1 / 8:00）不再被数字护栏挡掉。
    kind = meta_en.detect_handoff_en(t)
    if kind is not None:
        return meta_en.answer_handoff_en(kind, t, Answer)
    if info is not None:
        examples = {
            "capacity": "BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?",
            "minimum headway": "BC section minimum headway 3 minutes, T1 [0,3), T2 [4,8), is the minimum headway satisfied?",
            "speed limit": "Train T1 speed 120 km/h, speed limit 80 km/h, is it speeding?",
            "overlap": "Do T1 [0,8) and T2 [6,10) overlap?",
            "travel time": "At 80 km/h, 120 km, what is the travel duration?",
            "average speed": "120 km in 2 hours, what is the average speed?",
            "hourly throughput": "With a 3-minute headway, how many trains per hour?",
            "capacity versus demand": "capacity 1800 veh/h, demand 1950 veh/h, what is the shortfall?",
        }
        return _clarify_en(info["kind"], info["missing"], examples.get(info["kind"], ""), Answer,
                           verb=info.get("verb", "judge"))
    if pending_definition is not None:
        return pending_definition
    return _unsupported_en(Answer)