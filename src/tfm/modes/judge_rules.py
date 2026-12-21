# -*- coding: utf-8 -*-
"""N105：四类判定规则的说明出口（中英双语）。

只复述本系统判定器真正执行的步骤与所需输入，不替具体题下结论；
带具体数值/占用窗的判定题在 `meta.looks_meta` / `meta_en.looks_meta_en` 的
数字护栏处已放回判定管线，不会进入这里。
"""

from __future__ import annotations

CUES_ZH = (
    "超速怎么判", "超速怎么判断", "怎么判断超速", "怎么判超速", "如何判断超速", "如何判超速",
    "超速判定规则", "超速判断规则", "超速判定标准",
    "容量怎么判", "容量怎么判断", "怎么判断容量", "怎么判容量", "如何判断容量", "如何判容量",
    "容量判定规则", "容量判断规则", "超容量怎么判",
    "最小间隔怎么判", "最小间隔怎么判断", "怎么判断最小间隔", "怎么判最小间隔",
    "如何判断最小间隔", "如何判最小间隔", "最小间隔判定规则", "最小间隔判断规则",
    "可达性怎么判", "可达性怎么判断", "怎么判断可达性", "拓扑怎么判", "连通怎么判",
    "可达性判定规则", "拓扑连通怎么判",
    "判定规则是什么", "判定规则", "四类怎么判", "怎么判定",
)

CUES_EN = (
    "how do you judge speeding", "how is speeding judged", "how to judge speeding", "speeding rule",
    "how do you judge capacity", "how is capacity judged", "how to judge capacity", "capacity rule",
    "how do you judge minimum gap", "how is minimum gap judged", "how to judge minimum gap",
    "minimum gap rule", "headway rule",
    "how do you judge minimum separation", "how is minimum separation judged",
    "how to judge minimum separation", "minimum separation rule",
    "how do you judge reachability", "how is reachability judged", "how to judge reachability",
    "reachability rule", "how do you judge topology", "topology rule",
    "judging rules", "judge rules", "how do you judge", "how do you decide", "four checks",
)


def topic_zh(text: str):
    """把「XX 怎么判」归到四类判定之一；不是这类问法返回 None。"""
    t = (text or "").strip()
    if not t:
        return None
    if any(k in t for k in ("超速", "限速", "速度")) and any(k in t for k in ("判", "规则")):
        return "speeding"
    if any(k in t for k in ("容量", "超容量")) and any(k in t for k in ("判", "规则")):
        return "capacity"
    if "间隔" in t and any(k in t for k in ("判", "规则")):
        return "gap"
    if any(k in t for k in ("可达性", "拓扑", "连通", "可达")) and any(k in t for k in ("判", "规则")):
        return "topology"
    if any(k in t for k in ("判定规则", "四类怎么判", "怎么判定")):
        return "all"
    return None


def topic_en(text: str):
    """Map an English "how do you judge X" question to one of the four checks."""
    low = (text or "").lower()
    if not low.strip():
        return None
    if ("speed" in low or "speeding" in low) and any(
            k in low for k in ("judge", "rule", "decide", "check")):
        return "speeding"
    if "capacity" in low and any(k in low for k in ("judge", "rule", "decide", "check")):
        return "capacity"
    if ("minimum gap" in low or "min gap" in low or "minimum separation" in low
            or "min separation" in low or "headway" in low) and any(
            k in low for k in ("judge", "rule", "decide", "check")):
        return "gap"
    if any(k in low for k in ("reach", "topolog", "connected", "connectivity")) and any(
            k in low for k in ("judge", "rule", "decide", "check")):
        return "topology"
    if any(k in low for k in ("judging rules", "judge rules", "how do you judge",
                              "how do you decide", "four checks")):
        return "all"
    return None


def answer_zh(topic: str) -> str:
    head = "下面是本系统判定器实际执行的规则（只是规则说明，不是对某道题的结论）："
    if topic == "speeding":
        return "\n".join([
            head,
            "超速怎么判：",
            "  1. 需要：列车速度、区段限速（带单位最好，如 100 km/h）。",
            "  2. 判法：先把速度和限速换算到同一单位（km/h 或 m/s），再比较 速度 > 限速；"
            "大于判「超过限速」，小于或等于判「未超过限速」（结论行直接写中文，不用代码标签）。",
            "  3. 单位边界：题面没写单位时按 km/h 读；若按 km/h 和 m/s 两种读法会得出相反结论，"
            "先追问速度单位（unit_ambiguous），不硬判。",
            "  4. 缺速度或限速时只追问缺的那一项，不替你假设数值。",
            "带具体数值来问，例如：「T1 速度 132 km/h，限速 120 km/h，是否超速？」",
        ])
    if topic == "capacity":
        return "\n".join([
            head,
            "容量怎么判：",
            "  1. 需要：区段（如 B—C）、该区段容量上限（整数列车数）、各列车占用窗 [起,止)（左闭右开）。",
            "  2. 判法：在同一区段上统计任一时刻同时占用的列车数，峰值 > 容量判「超容量」；"
            "峰值等于容量算满员、不算超；首尾相接（前车止 = 后车起）不计重叠。",
            "  3. 缺区段、容量上限或占用窗时逐项追问；逆序窗（止 ≤ 起）先澄清，不静默接受。",
            "带具体数值来问，例如：「BC 区段容量为 2，T1 占用 [0,8)，T2 占用 [6,10)，是否超容量？」",
        ])
    if topic == "gap":
        return "\n".join([
            head,
            "最小间隔怎么判：",
            "  1. 需要：区段（如 B—C）、该区段要求的最小间隔（分钟）、各列车占用窗 [起,止)。",
            "  2. 判法：比较同一区段上各对占用窗之间的间隔是否达到阈值（前车离开到后车进入的空档 ≥ 最小间隔）；"
            "存在不足判「间隔不足」，全部满足判「满足最小间隔」。",
            "  3. 边界：两车占用窗重叠属于同时占用同一区段（space），不是「间隔不足」；"
            "只在已给区段上比较，不跨区段推算。",
            "带具体数值来问，例如：「BC 区段最小间隔为 3，T1 占用 [0,10)，T2 占用 [12,20)，是否满足最小间隔？」",
        ])
    if topic == "topology":
        return "\n".join([
            head,
            "可达性怎么判：",
            "  1. 需要：运行区段清单（如 A—B、B—C，A—B 视为无向连通边）、起点、终点。",
            "  2. 判法：只在已给区段清单内找路径；存在路径判「可达」并给出路径，找不到判「不可达」。",
            "  3. 边界：只列 A—B、B—C 时，A 到 C 可达（路径 A—B—C）；但把 A—C 当成一条已知直达边申报，"
            "会被判「区段不存在」（拓扑幻觉）。",
            "带具体区段来问，例如：「运行区段 A—B、B—C；A 能到 C 吗？」",
        ])
    return "\n".join([
        head,
        "本系统只判四类，规则分别是：",
        "  ① 超速：速度与限速换算到同一单位后比较 速度 > 限速；单位两读法结论相反时追问单位。",
        "  ② 容量：同一区段任一时刻同时占用的列车数峰值 > 容量判超容量；首尾相接不重叠。",
        "  ③ 最小间隔：同一区段各对占用窗之间的空档是否达到阈值；占用窗重叠按同时占用处理。",
        "  ④ 拓扑连通：在已给区段清单（无向边）内找起点到终点的路径；申报不存在的直达边判不成立。",
        "想看单条细则，可以问「超速怎么判 / 容量怎么判 / 最小间隔怎么判 / 可达性怎么判」。",
    ])


def answer_en(topic: str) -> str:
    head = ("These are the rules the deterministic checker actually runs (rule explanation only, "
            "not a verdict on a specific case):")
    if topic == "speeding":
        return "\n".join([
            head,
            "How speeding is judged:",
            "  1. Need: train speed and section speed limit (units preferred, e.g. 100 km/h).",
            "  2. Method: convert both to the same unit (km/h or m/s), then compare speed > limit; "
            "greater is reported as exceeding the limit, less or equal as not exceeding.",
            "  3. Unit boundary: if no unit is written, read as km/h; if km/h and m/s readings give opposite "
            "results, ask for the speed unit (unit_ambiguous) instead of guessing.",
            "  4. If speed or limit is missing, ask only for the missing item; never assume a value.",
            "Ask with concrete values, e.g. \"T1 speed 132 km/h, limit 120 km/h, is it speeding?\"",
        ])
    if topic == "capacity":
        return "\n".join([
            head,
            "How capacity is judged:",
            "  1. Need: section (e.g. B-C), capacity limit (integer number of trains), occupancy windows "
            "[start,end) for each train (left-closed, right-open).",
            "  2. Method: on the same section, count trains occupying at the same instant; if the peak > "
            "capacity, report over-capacity; peak equal to capacity is full but not over; touching windows "
            "(end == next start) do not overlap.",
            "  3. Missing section, capacity, or windows are asked one by one; inverted windows (end <= start) "
            "are clarified, never silently accepted.",
            "Ask with concrete values, e.g. \"BC section capacity 2, T1 [0,8), T2 [6,10), over capacity?\"",
        ])
    if topic == "gap":
        return "\n".join([
            head,
            "How minimum gap is judged:",
            "  1. Need: section (e.g. B-C), required minimum gap (minutes), and occupancy windows [start,end).",
            "  2. Method: compare the gap between each pair of occupancy windows on the same section against "
            "the threshold (previous train leaves to next train enters >= minimum gap); any shortfall is "
            "reported as insufficient gap, all satisfied as meeting the minimum gap.",
            "  3. Boundary: overlapping windows are simultaneous occupancy (space), not an insufficient gap; "
            "checks stay within the listed sections.",
            "Ask with concrete values, e.g. \"BC section minimum gap 3, T1 [0,10), T2 [12,20), satisfied?\"",
        ])
    if topic == "topology":
        return "\n".join([
            head,
            "How reachability is judged:",
            "  1. Need: a list of running sections (e.g. A-B, B-C; each pair is an undirected edge), an origin, "
            "and a destination.",
            "  2. Method: search for a path only inside the listed sections; a path means reachable and the path "
            "is shown, no path means unreachable.",
            "  3. Boundary: with only A-B and B-C listed, A reaches C via A-B-C; declaring A-C itself as a known "
            "direct edge is rejected as a nonexistent section (topology hallucination).",
            "Ask with concrete sections, e.g. \"Sections A-B, B-C; can A reach C?\"",
        ])
    return "\n".join([
        head,
        "This system checks four things only:",
        "  1. Speeding: speed > limit after unit conversion; ask for the unit when the two readings disagree.",
        "  2. Capacity: peak simultaneous occupancy on one section > capacity; touching windows do not overlap.",
        "  3. Minimum gap: gap between occupancy windows on one section meets the threshold; overlaps count as "
        "simultaneous occupancy.",
        "  4. Topology reachability: find a path inside the listed undirected section edges; a declared direct "
        "edge that is not listed is rejected.",
        "For details ask \"how do you judge speeding / capacity / minimum gap / reachability\".",
    ])