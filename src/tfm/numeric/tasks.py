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

from .units import Quantity, parse_quantities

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
            for m in re.finditer(r"(T\d+)\s*[（(]\s*计划\s*(\d+(?:\.\d+)?)\s*时进入[，,]\s*占用\s*(\d+(?:\.\d+)?)\s*[）)]", t)]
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


def _p_capacity(t: str) -> NumericResult | None:
    if "通行能力" not in t or "需求" not in t:
        return None
    cap = re.search(r"通行能力\s*(\d+(?:\.\d+)?)", t)
    dem = re.search(r"需求\s*(\d+(?:\.\d+)?)", t)
    if not (cap and dem):
        return _r("capacity_demand", "NOT_APPLICABLE", diag=("unbound",),
                  proof={"reason": "能力或需求缺失"}, note="缺参数")
    c, d = float(cap.group(1)), float(dem.group(1))
    if d > c + EPS:
        return _r("capacity_demand", "REFUTED", round(d - c, 6),
                  {"capacity": c, "demand": d}, ("numeric",),
                  note=f"需求超出能力 {round(d - c, 6)}")
    return _r("capacity_demand", "ENTAILED", 0.0, {"capacity": c, "demand": d},
              note="需求未超能力，超出量为 0")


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


TASKS = (_p_milp, _p_capacity, _p_unit_convert, _p_sum, _p_under_specified)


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

    elif res.task == "capacity_demand":
        c, d = p["capacity"], p["demand"]
        over = d - c
        expect_status = "REFUTED" if over > EPS else "ENTAILED"
        checks.append(Check("状态与差值同号", res.status == expect_status,
                            f"over={over:g} status={res.status}"))
        expect_value = round(over, 6) if over > EPS else 0.0
        checks.append(Check("超出量可重算", abs((res.value or 0.0) - expect_value) < 1e-6,
                            f"{(res.value or 0.0):g} vs {expect_value:g}"))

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
