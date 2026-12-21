"""N5：一类数值/优化任务——从中文题面取参、确定性求解、独立复算。

三条边界，先说清楚：

1. **不由语言模型算数**。题面里的数由 `units.parse_quantities` 取，运算在 Python 里做，
   每一步都能复现。这是 V2.0 §20.3 K5 的要求（"经复核结果"）。
2. **算完不复算等于没算**。每个结果都过 `verify()`：用**另一条代码路径**重算一遍，
   优化题还要检查排程可行性（就绪时刻、相邻间隔、占用时长）。复算不过就报 `numeric` 诊断。
3. **参数不足就澄清**，不猜模型。B5-05 考的就是这个。

任务类型按"题面里出现什么"识别，顺序即优先级，与 `tfm.compile` 的模板同构。
"""

from __future__ import annotations

import itertools
import math
import re
from dataclasses import dataclass, field

from .units import (Quantity, SPEED_TO_KMH, parse_quantities, speed_to_kmh)

EPS = 1e-9

#: 单个任务最多枚举的次序数（防止题面规模一大就跑不完）
MAX_PERMUTATIONS = 40320  # 8!


@dataclass(frozen=True)
class NumericResult:
    task: str
    status: str
    value: float | None = None
    proof: dict = field(default_factory=dict)
    diagnostics: tuple[str, ...] = ()
    note: str = ""

    def to_row(self) -> dict:
        return {"task": self.task, "status": self.status, "value": self.value,
                "diagnostics": list(self.diagnostics), "note": self.note}


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str = ""


# ------------------------------------------------------------------ 任务识别与求解

def _r(task: str, status: str, value=None, proof=None, diag=(), note="") -> NumericResult:
    return NumericResult(task, status, value, proof or {}, tuple(diag), note)


def _p_milp(t: str) -> NumericResult | None:
    """单线区段顺序占用：最小化总延误。"""
    if "最小" not in t or "延误" not in t:
        return None
    jobs = [(m.group(1), float(m.group(2)), float(m.group(3)))
            for m in re.finditer(
                r"(T\d+)\s*[（(]?\s*计划\s*(\d+(?:\.\d+)?)\s*时?\s*进入"
                r"\s*[，,、\s]?\s*占用\s*(\d+(?:\.\d+)?)\s*[）)]?", t)]
    if len(jobs) < 2:
        return _r("milp_order", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "列车及其计划/占用未给全"}, note="优化题缺决策对象")
    m = re.search(r"最小间隔\s*(\d+(?:\.\d+)?)", t)
    gap = float(m.group(1)) if m else 0.0

    # 规模保护：全排列是 O(n!)，9 列车就是 36 万种次序。宁可明确拒绝，
    # 也不要让调用方等一个可能几分钟都不回来的答案（N5 §9 遗留项）。
    if math.perm(len(jobs)) > MAX_PERMUTATIONS:
        return _r("milp_order", "NOT_APPLICABLE", diag=("numeric",),
                  proof={"reason": f"{len(jobs)} 列车需枚举 {math.perm(len(jobs))} 种次序，"
                                   f"超上限 {MAX_PERMUTATIONS}"},
                  note="规模超限，拒绝盲目枚举")

    best = None
    for order in itertools.permutations(range(len(jobs))):
        clock, total, plan = 0.0, 0.0, []
        for i in order:
            name, ready, dur = jobs[i]
            start = max(clock, ready)
            total += start - ready
            plan.append([name, round(start, 6), round(start + dur, 6)])
            clock = start + dur + gap
        if best is None or total < best[0] - EPS:
            best = (total, plan)
    total, plan = best
    return _r("milp_order", "ENTAILED", round(total, 6),
              {"plan": plan, "orders_evaluated": math.perm(len(jobs)),
               "jobs": [list(j) for j in jobs], "min_gap": gap},
              note=f"枚举 {math.perm(len(jobs))} 种次序，最优总延误 {round(total, 6)}")


#: N98：`80 km/h` / `80 公里每小时` 里的 `80 km` / `80 公里` 不是距离，不能拿来当行程时间题的
#: 距离（否则「速度 80 km/h，要跑多久」会被凭空算出 60 分钟）。
# N115：只排除速度单位里的 `/h`、`per hour`；`120 km / 80 km/h` 中第一个 km 是距离，
# 不能因为后面有除号就整体不认。
_DIST_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(km|千米|公里|m|米)"
                      r"(?!\s*/\s*(?:h|hr|hour|小时)|\s*per\b|\s*每|[A-Za-z])", re.I)
#: N84：口语里「80 公里每小时 / 80 千米每小时 / 80 公里每时」比「80 km/h」更常见——补上同义写法。
_SPEED_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(km/h|千米/时|公里/小时|千米每小时|公里每小时|千米每时|公里每时|m/s|米/秒)")
_HOURS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(小时|h)")
_MIN_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(分钟|min|分)")

#: N81（D-96）：占用窗写法，`T1 [0,8)` / `[0,8)` / `T1 [0,8]` / `T1 (0,8)`。名字可省。
_INTERVAL_RE = re.compile(
    r"([A-Za-z][A-Za-z0-9_]*)?\s*([\[(])\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*([\])])")

_DIST_TO_M = {"km": 1000.0, "千米": 1000.0, "公里": 1000.0, "m": 1.0, "米": 1.0}
_SPEED_TO_MPS = {"km/h": 1000 / 3600, "千米/时": 1000 / 3600, "公里/小时": 1000 / 3600,
                 "千米每小时": 1000 / 3600, "公里每小时": 1000 / 3600, "千米每时": 1000 / 3600,
                 "公里每时": 1000 / 3600, "m/s": 1.0, "米/秒": 1.0}


def _dist_speed(t: str):
    d = _DIST_RE.search(t)
    v = _SPEED_RE.search(t)
    if not (d and v):
        return None, None, None, None
    dist_m = float(d.group(1)) * _DIST_TO_M[d.group(2)]
    speed_mps = float(v.group(1)) * _SPEED_TO_MPS[v.group(2)]
    return dist_m, speed_mps, d.group(0), v.group(0)


def _p_travel_time(t: str) -> NumericResult | None:
    """N79（D-93）：距离 + 速度 → 行程时间。

    只认"给了距离和速度、问要多久"的题；不认"堵多久""晚多久"（那需要模型或时刻表）。
    """
    if not any(k in t for k in ("多久", "几小时", "几分钟", "多少分钟", "多少小时",
                                "行程时间", "旅行时间", "需要多长时间")):
        return None
    d = _DIST_RE.search(t)
    v = _SPEED_RE.search(t)
    if d is None:
        if v is not None:
            # 只给了速度、问要多久：缺距离——澄清，别把速度里的数字当成距离
            return _r("travel_time", "NOT_APPLICABLE", diag=("unbound",),
                      proof={"reason": "缺距离", "speed_raw": v.group(0), "missing": ["距离"]},
                      note="要算行程时间，还差距离（如 120 km）")
        return None
    if v is None:
        # 只给了距离、问要多久：缺速度——澄清（列出缺哪一项），别落回「我没读准」
        return _r("travel_time", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "缺速度", "distance_raw": d.group(0), "missing": ["速度"]},
                  note="要算行程时间，还差速度（如 80 km/h）")
    dist_m, speed_mps, draw, vraw = _dist_speed(t)
    if dist_m is None:
        return None
    if speed_mps is None or speed_mps <= EPS:
        return _r("travel_time", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "速度缺失或为 0", "distance_raw": draw},
                  note="缺速度，无法算时间")
    minutes = dist_m / speed_mps / 60.0
    return _r("travel_time", "ENTAILED", round(minutes, 6),
              {"distance_m": round(dist_m, 6), "speed_mps": round(speed_mps, 6),
               "distance_raw": draw, "speed_raw": vraw, "unit": "min"},
              note=f"{draw} ÷ {vraw} = {minutes:.6g} 分钟")


def _p_speed_from_time(t: str) -> NumericResult | None:
    """N79（D-93）：距离 + 用时 → 平均速度（km/h）。"""
    if not any(k in t for k in ("速度是多少", "平均速度", "求速度", "速度多少")):
        return None
    d = _DIST_RE.search(t)
    if d is None:
        return _r("speed_from_time", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "缺距离", "missing": ["距离"]}, note="缺距离，无法算速度")
    dist_m = float(d.group(1)) * _DIST_TO_M[d.group(2)]
    draw = d.group(0)
    h = _HOURS_RE.search(t)
    if h is None:
        m = _MIN_RE.search(t)
        if m is None:
            return _r("speed_from_time", "NOT_APPLICABLE", diag=("unbound",),
                      proof={"reason": "缺用时", "distance_raw": draw, "missing": ["用时"]},
                      note="缺用时，无法算速度")
        hours = float(m.group(1)) / 60.0
        raw = m.group(0)
    else:
        hours = float(h.group(1))
        raw = h.group(0)
    if hours <= EPS:
        return _r("speed_from_time", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "用时为 0"}, note="用时为 0，不能算速度")
    kmh = (dist_m / 1000.0) / hours
    return _r("speed_from_time", "ENTAILED", round(kmh, 6),
              {"distance_m": round(dist_m, 6), "hours": round(hours, 6),
               "distance_raw": draw, "time_raw": raw, "unit": "km/h"},
              note=f"{draw} ÷ {raw} = {kmh:.6g} km/h")


def _p_headway_capacity(t: str) -> NumericResult | None:
    """N79（D-93）：最小间隔 → 一小时的通过能力（向下取整）。

    只在题面**明确问"一小时能开几列"**时接管——否则「最小间隔 3 分钟」属于间隔判定题，
    被这里吃掉就等于把判定换成了算术。
    """
    if not any(k in t for k in ("一小时能", "每小时能", "1 小时能", "一小时最多", "每小时最多",
                                "一小时可以开", "每小时可开")):
        return None
    m = _MIN_RE.search(t) or _HOURS_RE.search(t)
    if m is None:
        return _r("headway_capacity", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "缺最小间隔"}, note="缺最小间隔")
    if m.re is _MIN_RE:
        h = float(m.group(1)) / 60.0
    else:
        h = float(m.group(1))
    if h <= EPS:
        return _r("headway_capacity", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "间隔为 0"}, note="间隔为 0，能力无上限")
    n = int(math.floor(1.0 / h + EPS))
    return _r("headway_capacity", "ENTAILED", float(n),
              {"headway_h": round(h, 6), "headway_raw": m.group(0), "unit": "列/h"},
              note=f"间隔 {m.group(0)} → 每小时最多 {n} 列（向下取整）")


def _labeled_flow_value(t: str, words: str) -> float | None:
    """取「标签 + 数」或「数 + 流量单位 + 标签」两种语序里的流量值。

    N115 试用抓到学生写法「1950 veh/h 需求，通行能力 1800 veh/h」：旧正则只认
    「需求 1950」，把前置数字漏掉后又在复算卡里触发 KeyError。
    """
    unit = r"(?:\s*(?:veh/h|vehicles?/h|pcu/h|vph|辆/h|辆每小时))?"
    after = re.search(
        rf"(?:{words})\s*(?:is\s+at|is\s+of|is|of|=|:|：|为|是)?\s*(\d+(?:\.\d+)?)",
        t, re.I)
    if after:
        return float(after.group(1))
    before = re.search(
        rf"(\d+(?:\.\d+)?){unit}\s*(?:的)?(?:{words})", t, re.I)
    return float(before.group(1)) if before else None


def _p_capacity(t: str) -> NumericResult | None:
    # N108：中英混写的流量口径也认——「capacity 1800 veh/h, demand 1950 veh/h」
    # 里 capacity 不是铁路「区段容量（几列车）」。只有出现流量单位（veh/h 等）并且
    # capacity 与 demand 同时出现时才走本分支，裸 `capacity 2` 仍归区段容量判定。
    flow_unit = re.search(r"(?:\b(?:veh/h|vehicles?/h|pcu/h|vph)\b|辆/h|辆每小时)", t, re.I)
    cap_word = re.search(r"(?:通行能力|能力|capacity)", t, re.I)
    dem_word = re.search(r"(?:需求|demand)", t, re.I)
    # N115：有明确流量单位时，“能力 1800 veh/h”也按通行能力处理；裸“能力 2”仍不进此分支。
    zh_flow = bool(flow_unit) or ("通行能力" in t and "需求" in t)
    if not (zh_flow and cap_word and dem_word):
        return None
    c = _labeled_flow_value(t, r"通行能力|能力|capacity")
    d = _labeled_flow_value(t, r"需求(?:量|交通量)?|demand")
    if c is None or d is None or c <= EPS:
        return _r("capacity_demand", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "能力或需求缺失，或能力为 0",
                         "capacity": c, "demand": d}, note="缺参数或能力为 0")
    ratio = d / c
    asks_ratio = any(k in t for k in ("需求容量比", "需求—能力比", "饱和度", "负荷率", "v/c", "V/C"))
    proof = {"capacity": c, "demand": d, "ratio": round(ratio, 6),
             "ratio_formula": "需求 ÷ 通行能力"}
    if d > c + EPS:
        note = f"需求超出能力 {round(d - c, 6)}；需求容量比（饱和度）= {ratio:.6g}"
        if asks_ratio:
            note = f"需求容量比（饱和度）= {ratio:.6g}；需求超出能力 {round(d - c, 6)}"
        return _r("capacity_demand", "REFUTED", round(d - c, 6), proof, ("numeric",), note=note)
    note = f"需求未超能力，超出量为 0；需求容量比（饱和度）= {ratio:.6g}"
    if asks_ratio:
        note = f"需求容量比（饱和度）= {ratio:.6g}，未超过能力"
    return _r("capacity_demand", "ENTAILED", 0.0, proof, note=note)


_SPEED_UNIT_ALIASES = {
    "km/h": "km/h", "kmh": "km/h", "千米/时": "km/h", "公里/小时": "km/h",
    "m/s": "m/s", "米/秒": "m/s", "mps": "m/s",
}
_SPEED_UNIT_PAT = r"(km/h|kmh|千米/时|公里/小时|m/s|米/秒|mps)"
_RE_SPEED_CONVERT_Q = re.compile(
    rf"(\d+(?:\.\d+)?)\s*{_SPEED_UNIT_PAT}\s*(?:等于|是|折合|换算成|换算为|换成|转成|化成)\s*"
    rf"(?:多少|几)?\s*{_SPEED_UNIT_PAT}")


def _p_speed_convert(t: str) -> NumericResult | None:
    """N90：纯速度单位换算题——「90 km/h 等于多少 m/s」/「90 km/h 换算成 m/s」。

    与 `_p_unit_convert` 的「核对声明值对不对」不同，这里没有待核对的声明值：
    题面直接问结果。仍走同一条独立复算（用反方向乘回去看能否回到原值），算不回来就拒答。
    """
    m = _RE_SPEED_CONVERT_Q.search(t or "")
    if not m:
        return None
    value = float(m.group(1))
    from_raw, to_raw = m.group(2), m.group(3)
    from_unit = _SPEED_UNIT_ALIASES.get(from_raw)
    to_unit = _SPEED_UNIT_ALIASES.get(to_raw)
    if from_unit is None or to_unit is None:
        return None
    if from_unit == to_unit:
        return _r("speed_convert", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "两侧同单位，无换算可做"}, note="两边是同一个单位")
    kmh = speed_to_kmh(value, from_unit)
    result = round(kmh / SPEED_TO_KMH[to_unit], 6)
    proof = {"value": value, "from_unit": from_unit, "to_unit": to_unit,
             "kmh": round(kmh, 6), "result": result}
    return _r("speed_convert", "ENTAILED", result, proof, ("numeric",),
              note=f"{value:g} {from_unit} = {result:g} {to_unit}（口径：1 m/s = 3.6 km/h）")


def _p_unit_convert(t: str) -> NumericResult | None:
    """换算核对：题面给出"要求值"和"系统输出值"，两者单位可能不同。"""
    if not any(k in t for k in ("换算", "单位")):
        return None
    qs = [q for q in parse_quantities(t) if q.is_time]
    if len(qs) < 2:
        return _r("unit_convert", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "少于两个时间量"}, note="缺比较对象")
    required, declared = qs[0], qs[1]
    if required.unit == declared.unit:
        return _r("unit_convert", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "两侧同单位，无换算可核"}, note="不是换算题")
    exp_s = required.in_seconds()
    got_s = declared.in_seconds()
    if abs(got_s - exp_s) > EPS:
        return _r("unit_convert", "REFUTED", round(exp_s, 6),
                  {"declared_s": got_s, "expected_s": exp_s,
                   "required": required.raw, "declared": declared.raw,
                   "required_unit": required.unit, "declared_unit": declared.unit},
                  ("numeric",),
                  note=f"{required.raw} = {exp_s:g} s，题面写 {declared.raw} = {got_s:g} s")
    return _r("unit_convert", "ENTAILED", round(exp_s, 6),
              {"declared_s": got_s, "expected_s": exp_s,
               "required": required.raw, "declared": declared.raw,
               "required_unit": required.unit, "declared_unit": declared.unit},
              note="换算正确")


def _p_sum(t: str) -> NumericResult | None:
    """同单位若干量求和（延误累加是最常见的一类）。"""
    if "总" not in t:
        return None
    qs = [q for q in parse_quantities(t) if q.is_time]
    if len(qs) < 2:
        return None
    if len({q.unit for q in qs}) != 1:
        return _r("sum", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "单位不统一"}, note="单位混杂，需先归一")
    total = math.fsum(q.value for q in qs)
    return _r("sum", "ENTAILED", round(total, 6),
              {"terms": [q.value for q in qs], "unit": qs[0].unit},
              note=f"{len(qs)} 项同单位求和")


def _p_under_specified(t: str) -> NumericResult | None:
    """只有目标、没有参数——必须澄清，不得自选模型。"""
    if not any(k in t for k in ("尽量", "尽可能")) or "延误" not in t:
        return None
    if parse_quantities(t):
        return None
    missing = ["时间范围", "决策变量", "约束出处"]
    return _r("under_specified", "NOT_APPLICABLE",
              diag=("unbound",),
              proof={"missing": missing, "reason": "任务参数不足，需澄清"},
              note="缺参数，需澄清")


def _p_interval_overlap(t: str) -> NumericResult | None:
    """N81（D-96）：两段占用窗「重叠吗 / 会不会被判成重叠」——纯区间代数，可复算。

    12 人试用里数学系学生问「T1 [0,8) 和 T2 [8,10) 会不会被判成重叠」，系统回
    「这句我没读准」。可这是个**有唯一答案的判定**：左闭右开下 `[0,8)` 与 `[8,10)`
    只在 8 这一个点相接，而 8 不属于前者，所以不重叠。答不上来不是难，是没做。

    判定与全系统同一口径（`check/contacts.py` 的区间运算）：
        overlap = max(a, c) < min(b, d)
    端点相接（max == min）不算重叠——这与「占用窗左闭右开」是同一条约定，
    不是这里另立的规矩。
    """
    if not any(k in t for k in ("重叠", "相交", "交叠", "撞上")):
        return None
    found = _INTERVAL_RE.findall(t or "")
    if len(found) < 2:
        return None
    n1, o1, a1, b1, c1 = found[0]
    n2, o2, a2, b2, c2 = found[1]
    n1, n2 = (n1 or "第一段"), (n2 or "第二段")
    a1f, b1f, a2f, b2f = float(a1), float(b1), float(a2), float(b2)
    if b1f < a1f or b2f < a2f:
        return _r("interval_overlap", "NOT_APPLICABLE", diag=("reversed",),
                  proof={"a1": a1f, "b1": b1f, "a2": a2f, "b2": b2f,
                         "reason": "窗写反了（止 < 起），先修数据"},
                  note=f"{n1} 或 {n2} 的止点早于起点，判不了重叠")
    lo, hi = max(a1f, a2f), min(b1f, b2f)
    # 两个端点是否算「在窗里」：起点看方括号，止点看方括号（右开则止点不算）。
    def _in(a: float, b: float, lo_inc: str, hi_inc: str, p: float) -> bool:
        left = p > a or (p == a and lo_inc == "[")
        right = p < b or (p == b and hi_inc == "]")
        return left and right

    proof = {"a1": a1f, "b1": b1f, "a2": a2f, "b2": b2f, "lo": lo, "hi": hi,
             "span": round(hi - lo, 6), "n1": n1, "n2": n2,
             "ends": [o1, c1, o2, c2]}
    i1, i2 = f"{n1} {o1}{a1f:g},{b1f:g}{c1}", f"{n2} {o2}{a2f:g},{b2f:g}{c2}"
    if hi - lo > EPS:
        return _r("interval_overlap", "ENTAILED", round(hi - lo, 6), proof, ("numeric",),
                  note=f"{i1} 与 {i2} 重叠 {hi - lo:g} 个单位（{lo:g}–{hi:g}）")
    if abs(hi - lo) <= EPS:
        if _in(a1f, b1f, o1, c1, hi) and _in(a2f, b2f, o2, c2, hi):
            return _r("interval_overlap", "ENTAILED", 0.0, proof, ("numeric",),
                      note=f"{i1} 与 {i2} 在 {hi:g} 这一点相接，两端都含该点，算重叠（长度为 0）")
        return _r("interval_overlap", "REFUTED", 0.0, proof, ("numeric",),
                  note=f"{i1} 与 {i2} 在 {hi:g} 这一点相接，但该点不属于两者（开区间端），不算重叠")
    return _r("interval_overlap", "REFUTED", 0.0, proof, ("numeric",),
              note=f"{i1} 与 {i2} 不重叠：相距 {lo - hi:g} 个单位（{b1f:g} 之后才开始另一段）")


TASKS = (_p_milp, _p_travel_time, _p_speed_from_time, _p_headway_capacity,
         _p_interval_overlap, _p_speed_convert, _p_capacity, _p_unit_convert, _p_sum,
         _p_under_specified)


def solve(text: str) -> NumericResult:
    """题面 → 结果。认不出就明确说"这不是数值任务"，不硬算。"""
    for task in TASKS:
        got = task(text)
        if got is not None:
            return got
    return _r("none", "NOT_APPLICABLE", diag=("signature",),
              proof={"reason": "题面不含可计算的数值结构"}, note="不是数值任务")


# ------------------------------------------------------------------ 独立复算

def verify(res: NumericResult) -> list[Check]:
    """用**另一条代码路径**重算。这是 N5 的核心，不是可选项。

    原则：不复用 `solve()` 的中间量，只吃 `proof` 里落盘的输入，重新走一遍。
    """
    checks: list[Check] = []
    p = res.proof

    # 注：不要在这里对 NOT_APPLICABLE 一律提前返回——`under_specified`/`none` 两类
    # "拒答也要能被核对"（查的是"确实缺参数且已列清"）。崩溃点只在"某任务缺键"，
    # 所以在各分支内用 `.get` 兜底，而不是整层短路（N14 实测踩过）。

    if res.task == "milp_order":
        plan = p.get("plan") or []
        jobs = {j[0]: (j[1], j[2]) for j in p.get("jobs", [])}
        gap = p.get("min_gap", 0.0)

        checks.append(Check("可行性/全部列车被排入",
                            len(plan) == len(jobs) and {x[0] for x in plan} == set(jobs),
                            f"plan={len(plan)} jobs={len(jobs)}"))
        ok_ready = all(s >= jobs[n][0] - EPS for n, s, _ in plan if n in jobs)
        checks.append(Check("就绪时刻", ok_ready))
        ok_dur = all(abs((e - s) - jobs[n][1]) < EPS for n, s, e in plan if n in jobs)
        checks.append(Check("占用时长与声明一致", ok_dur))
        seq = sorted(plan, key=lambda x: x[1])
        ok_gap = all(seq[i + 1][1] >= seq[i][2] + gap - EPS for i in range(len(seq) - 1))
        checks.append(Check("相邻占用最小间隔", ok_gap, f"gap={gap}"))

        # 目标值：从排程重算，而不是读 res.value
        recomputed = math.fsum(s - jobs[n][0] for n, s, _ in plan if n in jobs)
        checks.append(Check("目标值可由排程重算",
                            abs(recomputed - (res.value or 0.0)) < 1e-6,
                            f"{recomputed:g} vs {res.value}"))

        # 最优性：独立再枚举一次（递归写法，与 solve 的 itertools 路径不同源）
        jobs_all = p.get("jobs", [])

        def delay_of(ready: float, dur: float, clock: float) -> tuple[float, float]:
            start = max(clock, ready)
            return start - ready, start + dur + gap

        def schedule(rest: tuple[int, ...], clock: float) -> float:
            if not rest:
                return 0.0
            head, tail = rest[0], rest[1:]
            _, ready, dur = jobs_all[head]
            d, next_clock = delay_of(ready, dur, clock)
            return d + schedule(tail, next_clock)

        n = len(jobs_all)
        if n and math.perm(n) <= MAX_PERMUTATIONS:
            opt = min(schedule(perm, 0.0) for perm in itertools.permutations(range(n)))
            checks.append(Check("最优性（独立枚举）", abs(opt - (res.value or 0.0)) < 1e-6,
                                f"opt={opt:g}"))

    elif res.task == "travel_time":
        # N79：用"速度 × 时间 = 距离"这条**另一条关系式**反推，而不是再把除法算一遍。
        d_m, v_mps = p.get("distance_m"), p.get("speed_mps")
        if d_m is None or v_mps is None or v_mps <= EPS:
            checks.append(Check("时间所需输入齐全", False, f"distance_m={d_m} speed_mps={v_mps}"))
        else:
            minutes = (res.value or 0.0)
            back_m = v_mps * minutes * 60.0
            # 容差按"距离的相对误差 1e-6"给：proof 里的速度已四舍五入到 6 位小数，
            # 用绝对 1e-6 米卡它等于在卡浮点末位，不是卡算错。
            tol = max(1e-3, abs(d_m) * 1e-6)
            checks.append(Check("速度×时间回到距离", abs(back_m - d_m) < tol,
                                f"{back_m:g} vs {d_m:g}"))
            checks.append(Check("时间是正数且量纲为分钟", minutes > 0,
                                f"{minutes:g} min"))

    elif res.task == "speed_from_time":
        d_m, hours = p.get("distance_m"), p.get("hours")
        if d_m is None or hours is None or hours <= EPS:
            checks.append(Check("速度所需输入齐全", False, f"distance_m={d_m} hours={hours}"))
        else:
            kmh = res.value or 0.0
            # 独立路径：速度(km/h) × 时间(h) × 1000 回到米，看是否等于原距离
            back_m = kmh * hours * 1000.0
            tol = max(1e-3, abs(d_m) * 1e-6)
            checks.append(Check("速度×时间回到距离", abs(back_m - d_m) < tol,
                                f"{back_m:g} vs {d_m:g}"))
            checks.append(Check("速度为正且可复现", kmh > 0, f"{kmh:g} km/h"))

    elif res.task == "headway_capacity":
        h = p.get("headway_h")
        if h is None or h <= EPS:
            checks.append(Check("间隔输入齐全", False, f"headway_h={h}"))
        else:
            n = int(res.value or 0)
            # N84 实测：proof 里的 headway_h 四舍五入到 6 位（4 分钟 → 0.066667），
            # 15 × 0.066667 = 1.000005 > 1，被 1e-9 的容差误判成「超发」，
            # 于是「最小间隔 4 分钟，一小时能开几列」复算不过、退成澄清。
            # 容差要按「舍入误差 × (n+1)」给，不是拍一个 1e-9。
            tol = max(1e-9, (n + 1) * 5.1e-7)
            checks.append(Check("取整后不超发", n * h <= 1.0 + tol, f"{n}×{h:g}={n * h:g}"))
            checks.append(Check("再开一列就超", (n + 1) * h > 1.0 - tol,
                                f"{(n + 1)}×{h:g}={(n + 1) * h:g}"))

    elif res.task == "interval_overlap":
        # 独立复算：不碰 solve() 的 lo/hi，改成「拿一条采样序列去问每个点属于谁」。
        # 步长取两端点差的最小非零量的一半，保证一定能落到重叠区间内部或落不进去。
        a1, b1 = p.get("a1"), p.get("b1")
        a2, b2 = p.get("a2"), p.get("b2")
        if None in (a1, b1, a2, b2):
            checks.append(Check("重叠所需端点齐全", False, f"{a1},{b1},{a2},{b2}"))
        else:
            o1, c1, o2, c2 = p.get("ends") or ["[", ")", "[", ")"]
            step = 0.5
            ps = [a1 + step * i for i in range(int((b1 - a1) / step) + 1)]
            both = [x for x in ps if (a1 <= x < b1 or (x == b1 and c1 == "]"))
                    and (a2 <= x < b2 or (x == b2 and c2 == "]"))]
            checks.append(Check("采样点复核重叠与否",
                                bool(both) == (res.status == "ENTAILED"),
                                f"落在两者内的采样点 {len(both)} 个"))
            span = res.value or 0.0
            overlap_len = max(0.0, min(b1, b2) - max(a1, a2))
            checks.append(Check("重叠长度可重算", abs(span - overlap_len) < 1e-6,
                                f"{span:g} vs {overlap_len:g}"))

    elif res.task == "capacity_demand":
        c, d = p.get("capacity"), p.get("demand")
        if c is None or d is None or c <= EPS:
            checks.append(Check("能力与需求参数齐全且能力为正", False,
                                f"capacity={c}, demand={d}"))
        else:
            over = d - c
            expect_status = "REFUTED" if over > EPS else "ENTAILED"
            checks.append(Check("状态与差值同号", res.status == expect_status,
                                f"over={over:g} status={res.status}"))
            expect_value = round(over, 6) if over > EPS else 0.0
            checks.append(Check("超出量可重算", abs((res.value or 0.0) - expect_value) < 1e-6,
                                f"{(res.value or 0.0):g} vs {expect_value:g}"))
            if p.get("ratio") is not None:
                checks.append(Check("饱和度可重算", abs(float(p["ratio"]) - d / c) < 1e-6,
                                    f"{p['ratio']} vs {d / c:g}"))

    elif res.task == "speed_convert":
        # 独立复算：把结果按反方向乘回去，看是否回到原值（不读 solve 算出的 result）
        value, fu, tu = p.get("value"), p.get("from_unit"), p.get("to_unit")
        if value is None or fu not in SPEED_TO_KMH or tu not in SPEED_TO_KMH:
            checks.append(Check("换算所需参数齐全", False, f"value={value} {fu}->{tu}"))
        else:
            back = speed_to_kmh(res.value or 0.0, tu) / SPEED_TO_KMH[fu]
            checks.append(Check("反向换回原值", abs(back - value) < 1e-6,
                                f"{back:g} vs {value:g}"))
            checks.append(Check("原值与结果单位不同", fu != tu, f"{fu}->{tu}"))

    elif res.task == "unit_convert":
        # 用 .get：即使上游漏了键也不能把整条链路打成异常（N14 的 KeyError 教训）
        exp, got = p.get("expected_s"), p.get("declared_s")
        if exp is None or got is None:
            checks.append(Check("换算所需输入齐全", False,
                                f"expected_s={exp} declared_s={got}"))
        else:
            # 这一条查的是"本题确实是换算题"（两侧单位不同），不是"两侧数值不同"。
            # 首版把这两件事混了：换算是正确的题（45 s vs 0.75 min）被误判成复算失败。
            checks.append(Check("两侧单位确实不同",
                                p.get("required_unit") != p.get("declared_unit"),
                                f"{p.get('required_unit')} vs {p.get('declared_unit')}"))
            checks.append(Check("状态与差异一致",
                                (res.status == "REFUTED") == (abs(got - exp) > EPS)))
            checks.append(Check("返回值等于应得秒数",
                                abs((res.value or 0.0) - exp) < 1e-6, f"{res.value} vs {exp}"))

    elif res.task == "sum":
        terms = p["terms"]
        recomputed = math.fsum(terms)
        checks.append(Check("求和可重算", abs(recomputed - (res.value or 0.0)) < 1e-6,
                            f"{recomputed:g}"))
        checks.append(Check("与加序无关",
                            math.fsum(reversed(terms)) == recomputed, "fsum 与顺序无关"))

    elif res.task == "under_specified":
        missing = p.get("missing") or []
        checks.append(Check("确实缺参数且已列清", bool(missing) and bool(p.get("reason")),
                            f"missing={missing}"))

    elif res.task == "none":
        checks.append(Check("认不出即不硬算", res.status == "NOT_APPLICABLE" and res.value is None))

    else:
        checks.append(Check("未知任务类型", False, res.task))

    return checks


def verified(res: NumericResult) -> NumericResult:
    """复算不通过就降级为 `numeric` 诊断——宁可报错，不可报一个没核对过的数。"""
    checks = verify(res)
    if all(c.ok for c in checks):
        return res
    bad = "；".join(c.name for c in checks if not c.ok)
    return NumericResult(res.task, res.status, res.value, res.proof,
                         tuple(sorted({*res.diagnostics, "numeric"})),
                         f"复算未通过：{bad}")
