"""N97（D-112）：英文澄清补答——上一句缺一格，下一句用英文补上也能收敛。

英文问句被归一成中文规范句后若缺项（例如缺第二段占用窗），`answer_english()` 返回
`action=clarify`；中文管线那边靠 `ClarifySession` 收「T1 占用 [0,3)」。本模块给英文
会话一个同形状态对象：把用户的英文补充（`T1 [0,3), T2 [7,8)` / `capacity 2` /
`minimum separation 3 minutes` / `section XY`）拼回**原来的英文问句**，再交回
`ask_json()` → `bilingual.answer_english()` 同一条管线重判。

只做拼接与格式检查，不猜值、不编窗：认不出就明确拒收并给英文提示。
"""

from __future__ import annotations

import re

from .followup_en import _WIN_NAMED, _WIN_RAW, _fmt, _split_tail

_N = r"\d+(?:\.\d+)?"
_SPEED_UNIT = r"(?:km/h|kph|kmph|km\s+per\s+hour|kilomet(?:er|re)s?\s+per\s+hour|m/s|mps|m\s+per\s+second|met(?:er|re)s?\s+per\s+second)"
_TIME_UNIT = r"(?:hours?|hrs?|h|minutes?|mins?|min|seconds?|secs?|s)"
_RANGE = re.compile(
    rf"\b(T\d+)\b\s*(?:from\s+|occup(?:y|ies|ying)\s+)?(-?{_N})\s*(?:to|until|through|-|–|—)\s*(-?{_N})\b",
    re.I)
#: N98：数值题补项——距离/速度/用时/流量都必须带单位，裸数不收（不猜单位）。
_DIST_Q = re.compile(
    rf"({_N})\s*(km|kilomet(?:er|re)s?|m|met(?:er|re)s?)\b(?!\s*(?:/|per\b))", re.I)
_SPEED_Q = re.compile(rf"({_N})\s*({_SPEED_UNIT})\b", re.I)
_TIME_Q = re.compile(rf"({_N})\s*(hours?|hrs?|h|minutes?|mins?|min)\b", re.I)
_FLOW_UNIT = r"(?:vehicles?\s+per\s+hour|vehicles?/h|veh/h|vph|pcu/h|trains?\s+per\s+hour|trains?/h)"
_FLOW_Q = re.compile(rf"({_N})\s*{_FLOW_UNIT}\b", re.I)


def _insert_before_tail(q: str, cond: str) -> str:
    parts = _split_tail(q)
    if parts is None:
        return f"{q.rstrip('? ')} , {cond}?"
    body, sep, tail = parts
    return f"{body.rstrip()}, {cond}{sep}{tail}"


def _windows(line: str) -> list[tuple[str, str, str]]:
    out = [(m.group(1).upper(), m.group(3), m.group(4)) for m in _WIN_NAMED.finditer(line or "")]
    if not out:
        out = [(m.group(1).upper(), m.group(2), m.group(3)) for m in _RANGE.finditer(line or "")]
    return out


def _slot_kind(slot_name: str) -> str:
    s = (slot_name or "").lower()
    if "window" in s or "occupancy" in s or "占用" in slot_name:
        return "window_fix"
    if "demand" in s or "需求" in slot_name:
        return "demand"
    if "capacity" in s or "upper bound" in s or "容量" in slot_name:
        if "value" in s or "veh/h" in s or "flow" in s:
            return "capacity_flow"
        return "capacity"
    if "headway" in s or "separation" in s or "spacing" in s or "gap" in s or "间隔" in slot_name:
        return "min_gap"
    if "speed limit" in s or "limit" in s or "限速" in slot_name:
        return "speed_limit"
    if "speed" in s or "速度" in slot_name:
        return "speed"
    if "distance" in s or "距离" in slot_name:
        return "distance"
    if "time" in s or "用时" in slot_name:
        return "time"
    if "section" in s or "区段" in slot_name:
        return "section"
    return ""


def _condition(kind: str, line: str, slot: dict) -> tuple[str | None, str]:
    """英文补答 → 拼回问句的一句条件；认不出返回 (None, 英文提示)。"""
    text = (line or "").strip()
    if kind == "window_fix":
        wins = _windows(text)
        if not wins:
            return None, ("Please give the occupancy window with a train ID and start/end, "
                          "for example: T1 [0,3), T2 [7,8).")
        return (", ".join(f"{n} occupies [{_fmt(a)},{_fmt(b)})" for n, a, b in wins),
                "occupancy window(s)")
    if kind == "capacity":
        m = re.search(rf"({_N})", text)
        if not m:
            return None, "Please give one number for the capacity upper bound, for example: capacity 2."
        return f"capacity {_fmt(m.group(1))}", "capacity upper bound"
    if kind in ("capacity_flow", "demand"):
        m = _FLOW_Q.search(text)
        key = "capacity" if kind == "capacity_flow" else "demand"
        other = "demand" if key == "capacity" else "capacity"
        example = "capacity 1800 veh/h" if key == "capacity" else "demand 1950 veh/h"
        has_key = bool(re.search(r"\b(?:capacity|cap)\b" if key == "capacity" else r"\bdemand\b", text, re.I))
        has_other = bool(re.search(r"\bcap(?:acity)?\b" if other == "capacity" else r"\bdemand\b", text, re.I))
        if has_other and not has_key:
            return None, (f"You mentioned {other}, but the missing item is {key}. "
                          f"Please give {key} with a flow unit, for example: {example}.")
        if not m:
            return None, f"Please give the {key} with a flow unit, for example: {example}."
        return f"{key} {_fmt(m.group(1))} veh/h", key
    if kind == "distance":
        m = _DIST_Q.search(text)
        if not m:
            return None, "Please give the distance with a unit, for example: 120 km."
        unit = "km" if m.group(2).lower().startswith("k") else "m"
        return f"{_fmt(m.group(1))} {unit}", "distance"
    if kind == "speed":
        m = _SPEED_Q.search(text)
        if not m:
            return None, "Please give the speed with a unit, for example: 80 km/h."
        unit = "km/h" if m.group(2).lower().startswith("k") else "m/s"
        return f"{_fmt(m.group(1))} {unit}", "speed"
    if kind == "time":
        m = _TIME_Q.search(text)
        if not m:
            return None, "Please give the travel time with a unit, for example: 2 hours or 90 minutes."
        unit = "hours" if m.group(2).lower().startswith("h") else "minutes"
        return f"{_fmt(m.group(1))} {unit}", "time"
    if kind == "min_gap":
        m = re.search(rf"({_N})\s*({_TIME_UNIT})?", text, re.I)
        if not m:
            return None, ("Please give the minimum separation with a number and time unit, "
                          "for example: minimum separation 3 minutes.")
        unit = m.group(2) or "minutes"
        return f"minimum separation {_fmt(m.group(1))} {unit}", "minimum separation"
    if kind == "speed_limit":
        m = re.search(rf"({_N})\s*({_SPEED_UNIT})?", text, re.I)
        if not m:
            return None, "Please give the speed limit with a number and unit, for example: 80 km/h."
        unit = m.group(2) or "km/h"
        return f"speed limit {_fmt(m.group(1))} {unit}", "speed limit"
    if kind == "section":
        m = re.search(r"\b(?:section\s+)?([A-Za-z]{1,2})(?:\s+section)?\b", text)
        if not m or m.group(1).lower() in {"is", "be", "to", "in", "on", "at", "of", "it", "a", "an"}:
            return None, "Please give a section name such as BC, for example: section BC."
        return f"{m.group(1).upper()} section", "section"
    return None, "Please supply the missing item in English."


class EnglishClarify:
    """英文澄清会话：接口与 `ClarifySession` 对齐，供 `serve/session.py` 直接挂上。"""

    lang = "en"

    def __init__(self, question: str, out: dict, *, store=None):
        self.question = question
        self.store = store
        self.out = dict(out or {})
        self.clarify_slots = list(self.out.get("clarify") or [])
        self.last_note = ""

    def ask(self):  # 与 ClarifySession 同形：首轮已经问过，这里不需动作
        return self.out

    def _store_now(self):
        return self.store

    def _have_no_slots(self) -> bool:
        return not self.clarify_slots

    def supply(self, line: str) -> dict:
        from ..llm.contract import ask_json
        from ..llm.dialog import SupplyRejected

        if not self.clarify_slots:
            raise ValueError("no pending slot to supply")
        slot = self.clarify_slots[0]
        name = str(slot.get("slot") or "")
        kind = _slot_kind(name)
        cond, label = _condition(kind, line, slot)
        if cond is None:
            raise SupplyRejected("need_format", name, line, label)
        # 如果原问句里已经有同名条件（例如口语重复），仍拼回去由同一条管线读取，不静默覆盖。
        new_q = _insert_before_tail(self.question, cond)
        self.question = new_q
        self.last_note = f"Supplied {label}; re-judging the complete question."
        out = ask_json(new_q, store=self.store)
        out = dict(out)
        self.out = out
        self.clarify_slots = list(out.get("clarify") or [])
        return out


__all__ = ["EnglishClarify"]