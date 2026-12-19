"""N1 独立参考实现：为每条样本计算机器结论。

铁律（决策 N-02，见 docs/N1_DESIGN.md §7）：
本模块**不得 import tfm**，也不得调用项目里的任何解析器/推理机。
理由：金标准若由被测系统生成，实验就变成"考生自己出卷"。
本约束由 tests/test_bench_contract.py::test_reference_is_independent 用 AST 扫描强制。

设计取舍（N-11）：
- B1（语义编译）的"内容对不对"由人工金标准与预测比对（N2 做），本模块只判
  "这个谓词能不能被表达"（已注册 + 参数个数匹配），不复制 TSRL 语法。
- B2–B5 的结论完全由结构化 case 计算得出：区间算术、时间筛选、枚举求解。
"""

from __future__ import annotations

EPS = 1e-9
FAR_FUTURE = 1e9

# 已实现的谓词签名（镜像项目本体，用于判断"能否表达"）。
SIGNATURES: dict[str, int] = {
    "HasTrainSpeed": 2,
    "Occupies": 2,       # D-21：时点态，二元，规则头用的就是这个形状
    "Occupancy": 4,      # D-21：占用窗 [起, 止)，止未知为常量 Open
    "SpeedWarning": 1,
    "MustStop": 1,
    "SignalState": 2,
    "OnSection": 2,
}

# 半开区间 [s, e)
Interval = tuple[float, float]


def overlaps(a: Interval, b: Interval) -> bool:
    """半开区间交叠：a=[10,20) 与 b=[20,23) 不交叠。"""
    return a[0] < b[1] - EPS and b[0] < a[1] - EPS


def intersect(a: Interval, b: Interval) -> Interval | None:
    s, e = max(a[0], b[0]), min(a[1], b[1])
    return (s, e) if e - s > EPS else None


def conflicting_pairs(intervals: dict[str, Interval]) -> list[list]:
    """返回所有交叠的占用对（用于容量冲突证据）。"""
    names = sorted(intervals)
    out = []
    for i, x in enumerate(names):
        for y in names[i + 1:]:
            if overlaps(intervals[x], intervals[y]):
                seg = intersect(intervals[x], intervals[y])
                out.append([x, y, round(seg[0], 6), round(seg[1], 6)])
    return out


def max_concurrent(intervals: dict[str, Interval]) -> int:
    """最大同时占用数（扫描线，半开区间：同刻先释放后占用）。"""
    events: list[tuple[float, int]] = []
    for s, e in intervals.values():
        events.append((s, 1))
        events.append((e, -1))
    events.sort(key=lambda ev: (ev[0], ev[1]))
    cur = best = 0
    for _, delta in events:
        cur += delta
        best = max(best, cur)
    return best


def gap_violations(intervals: dict[str, Interval], min_gap: float) -> list[list]:
    """按开始时间排序，检查相邻占用之间是否满足最小间隔。"""
    ordered = sorted(intervals.items(), key=lambda kv: (kv[1][0], kv[1][1]))
    out = []
    for (n1, a), (n2, b) in zip(ordered, ordered[1:]):
        gap = b[0] - a[1]
        if gap < min_gap - EPS:
            out.append([n1, n2, round(gap, 6), round(min_gap, 6)])
    return out


def to_kmh(value: float, unit: str) -> float:
    """把速度换算到 km/h。只支持 km/h 与 m/s，其余抛错（不静默猜单位）。"""
    u = unit.strip().lower()
    if u in {"km/h", "kmh", "kph"}:
        return value
    if u in {"m/s", "ms"}:
        return value * 3.6
    raise ValueError(f"不支持的速度单位：{unit!r}")


def knowledge_view(
    records: list[dict], agent: str, as_of: float, t: float
) -> tuple[list[dict], list[dict], list[dict]]:
    """计算主体 agent 在 as_of 时刻、对目标时刻 t 的可用知识视图 K_a(t, tau)。

    返回 (可见记录, 因未获知被排除, 因主体不符被排除)。
    """
    visible, late, foreign = [], [], []
    for r in records:
        tv = r["t_valid"]
        covers = tv[0] - EPS <= t < tv[1] - EPS
        if not covers:
            continue
        if r.get("agent") not in (agent, "", None):
            foreign.append(r)
        elif r["t_known"] > as_of + EPS:
            late.append(r)
        else:
            visible.append(r)
    return visible, late, foreign


def evaluate(case: dict, agent: str | None = None, as_of: float | None = None) -> dict:
    """按 case["kind"] 分派，返回 {status, value, proof, diagnostics}。"""
    kind = case["kind"]
    fn = _HANDLERS.get(kind)
    if fn is None:
        raise ValueError(f"未知 case.kind: {kind!r}")
    return fn(case, agent, as_of)


# ---------------------------------------------------------------- handlers


def _atom(case, agent, as_of):
    pred = case["pred"]
    arity = case["arity"]
    if pred not in SIGNATURES:
        return _r("NOT_APPLICABLE", diag=["signature"],
                  proof={"reason": f"谓词 {pred} 未注册，无法表达"})
    if SIGNATURES[pred] != arity:
        return _r("REFUTED", diag=["signature"],
                  proof={"reason": f"{pred} 需要 {SIGNATURES[pred]} 个参数，给出 {arity} 个"})
    return _r("ENTAILED")


def _capacity(case, agent, as_of):
    intervals = {k: tuple(v) for k, v in case["intervals"].items()}
    cap = case["capacity"]
    pairs = conflicting_pairs(intervals)
    peak = max_concurrent(intervals)
    if peak > cap:
        return _r("CONFLICT", proof={"pairs": pairs, "peak": peak, "capacity": cap},
                  diag=["space"])
    return _r("ENTAILED", proof={"pairs": [], "peak": peak, "capacity": cap})


def _gap(case, agent, as_of):
    intervals = {k: tuple(v) for k, v in case["intervals"].items()}
    bad = gap_violations(intervals, case["min_gap"])
    if bad:
        return _r("REFUTED", proof={"violations": bad, "min_gap": case["min_gap"]},
                  diag=["space"])
    return _r("ENTAILED", proof={"violations": [], "min_gap": case["min_gap"]})


def _topology(case, agent, as_of):
    edges = [tuple(e) for e in case["edges"]]
    want = tuple(case["query_edge"])
    if want in edges:
        return _r("ENTAILED", proof={"edge": list(want)})
    return _r("REFUTED", proof={"edge": list(want), "known_edges": [list(e) for e in edges]},
              diag=["space"])


def _speed_unit(case, agent, as_of):
    kmh = to_kmh(case["value"], case["unit"])
    limit = case["limit_kmh"]
    if kmh > limit + EPS:
        return _r("REFUTED", value=round(kmh - limit, 6),
                  proof={"value_kmh": round(kmh, 6), "limit_kmh": limit}, diag=["numeric"])
    return _r("ENTAILED", value=0.0, proof={"value_kmh": round(kmh, 6), "limit_kmh": limit})


def _known(case, agent, as_of):
    """主体在 as_of 时刻是否知道 prop 在 t 时刻的取值。"""
    t = case["t"]
    records = case["records"]
    visible, late, foreign = knowledge_view(records, agent or "", as_of, t)
    if not visible:
        if foreign:
            return _r("UNKNOWN", diag=["permission"],
                      proof={"reason": "记录属于其他主体，当前主体不可见",
                             "foreign_agents": sorted({r.get("agent") for r in foreign})})
        if late:
            return _r("UNKNOWN", diag=["time"],
                      proof={"reason": "记录尚未获知", "t_known": [r["t_known"] for r in late],
                             "as_of": as_of})
        return _r("UNKNOWN", diag=["time" if records else "evidence"],
                  proof={"reason": "目标时刻无有效证据" if records else "无任何记录"})
    values = {r["value"] for r in visible}
    if len(values) > 1:
        return _r("CONFLICT", proof={"values": sorted(values, key=str)},
                  diag=["evidence"])
    return _r("ENTAILED", value=sorted(values, key=str)[0],
              proof={"t_known": [r["t_known"] for r in visible]})


def _missing(case, agent, as_of):
    return _r("UNKNOWN", diag=["evidence"], proof={"reason": "缺少必要观测"})


def _two_values(case, agent, as_of):
    vals = case["values"]
    if len({str(v) for v in vals}) > 1:
        return _r("CONFLICT", proof={"values": vals}, diag=["evidence"])
    return _r("ENTAILED", value=vals[0])


def _unseen_combo(case, agent, as_of):
    return _r("UNKNOWN", diag=["rule"],
              proof={"reason": "条件组合无覆盖规则", "conditions": case["conditions"]})


def _stale_rule(case, agent, as_of):
    limit = case["limit_kmh"]
    v = case["speed"]
    if v > limit + EPS:
        return _r("REFUTED", value=round(v - limit, 6),
                  proof={"applied_limit_kmh": limit, "speed": v,
                         "withdrawn_limit_kmh": case.get("withdrawn_limit_kmh")},
                  diag=["rule"])
    return _r("ENTAILED", proof={"applied_limit_kmh": limit})


def _sum(case, agent, as_of):
    total = 0.0
    for v in case["values"]:
        total += v
    return _r("ENTAILED", value=round(total, 6), proof={"terms": case["values"]})


def _capacity_demand(case, agent, as_of):
    cap, dem = case["capacity"], case["demand"]
    if dem > cap + EPS:
        return _r("REFUTED", value=round(dem - cap, 6),
                  proof={"capacity": cap, "demand": dem}, diag=["numeric"])
    return _r("ENTAILED", value=0.0, proof={"capacity": cap, "demand": dem})


def _unit_convert(case, agent, as_of):
    expected = case["expected_s"]
    declared = case["declared_s"]
    if abs(declared - expected) > EPS:
        return _r("REFUTED", value=expected,
                  proof={"declared_s": declared, "expected_s": expected}, diag=["numeric"])
    return _r("ENTAILED", value=expected, proof={"declared_s": declared})


def _milp_order(case, agent, as_of):
    """单资源顺序占用：枚举进入次序，最小化总延误（规模很小，直接穷举）。"""
    import itertools

    jobs = case["jobs"]
    gap = case.get("min_gap", 0.0)
    best = None
    for order in itertools.permutations(range(len(jobs))):
        clock = 0.0
        total = 0.0
        plan = []
        for idx in order:
            job = jobs[idx]
            start = max(job["ready"], clock + (gap if plan else 0.0))
            total += start - job["ready"]
            clock = start + job["dur"]
            plan.append([job["name"], round(start, 6), round(start + job["dur"], 6)])
        if best is None or total < best[0] - EPS:
            best = (total, plan)
    return _r("ENTAILED", value=round(best[0], 6),
              proof={"plan": best[1], "orders_evaluated": 2 if len(jobs) == 2 else None})


def _under_specified(case, agent, as_of):
    return _r("NOT_APPLICABLE", diag=["unbound"],
              proof={"missing": case["missing"], "reason": "任务参数不足，需澄清"})


def _general(case, agent, as_of):
    return _r("NOT_APPLICABLE", diag=case.get("diagnostics", []),
              proof={"reason": "通用任务，不经交通语义层"})


def _r(status: str, value=None, proof=None, diag=None) -> dict:
    return {"status": status, "value": value, "proof": proof or {},
            "diagnostics": list(diag or [])}


_HANDLERS = {
    "atom": _atom,
    "capacity": _capacity,
    "gap": _gap,
    "topology": _topology,
    "speed_unit": _speed_unit,
    "known": _known,
    "missing": _missing,
    "two_values": _two_values,
    "unseen_combo": _unseen_combo,
    "stale_rule": _stale_rule,
    "sum": _sum,
    "capacity_demand": _capacity_demand,
    "unit_convert": _unit_convert,
    "milp_order": _milp_order,
    "under_specified": _under_specified,
    "general": _general,
}
