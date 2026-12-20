"""N95（D-110）：把同一次确定性结果渲染成英文（判定 / 计算 / 澄清）。

**不是第二次推理**：英文正文只从 `Answer.detail` 里已有的结构化字段（`proof` / `compute` /
`status` / `codes`）派生，并与中文原答一起给出（中文原答作为可核对底稿）。结构化字段里没有
的东西（比如余量、路径、复算项），英文也不会多写一个字。
"""

from __future__ import annotations

import re

_TASK_EN = {
    "travel_time": "travel time (distance ÷ speed)",
    "speed_from_time": "average speed (distance ÷ time)",
    "headway_capacity": "trains per hour from minimum headway",
    "capacity_demand": "capacity vs demand",
    "speed_convert": "speed-unit conversion (km/h ↔ m/s)",
    "interval_overlap": "occupancy-window overlap",
    "unit_convert": "unit-conversion check",
    "sum": "sum of time quantities",
    "milp_order": "single-track ordering (minimum total delay)",
}

_SLOT_EN = {
    "window_fix": "occupancy window, written like `T1 [start, end)`",
    "train": "train id (e.g. T1)",
    "section": "section id (e.g. BC section)",
    "capacity": "capacity upper bound (number of trains)",
    "min_gap": "minimum headway threshold",
    "speed": "train speed (with unit, e.g. 120 km/h)",
    "limit": "speed limit (with unit, e.g. 80 km/h)",
    "distance": "distance (e.g. 120 km)",
    "time": "travel time (e.g. 2 hours)",
    "headway": "minimum headway (e.g. 3 minutes)",
    "demand": "demand quantity (e.g. 1950 veh/h)",
}


def _g(x) -> str:
    if isinstance(x, bool):
        return str(x).lower()
    if isinstance(x, (int, float)):
        return f"{x:g}"
    return str(x)


def _en_raw(x) -> str:
    """把从中文规范句带回来的单位写法换成英文（仅显示层，不改数值）。"""
    return str(x or "?").replace("小时", "h").replace("分钟", "min")


def _windows(bounds: dict | None) -> str:
    if not isinstance(bounds, dict) or not bounds:
        return ""
    return ", ".join(f"{k} {v}" for k, v in bounds.items())


def _overlaps(pairs) -> str:
    out = []
    for p in pairs or []:
        if isinstance(p, (list, tuple)) and len(p) == 4:
            out.append(f"{p[0]}∩{p[1]}=[{_g(p[2])},{_g(p[3])})")
    return ", ".join(out)


def _capacity_en(d: dict, proof: dict, status: str) -> list[str]:
    cap, peak, slack = proof.get("capacity"), proof.get("peak"), proof.get("slack")
    if status == "ENTAILED":
        verdict = f"ENTAILED — peak simultaneous occupancy {_g(peak)} does not exceed capacity {_g(cap)}."
    elif status == "CONFLICT":
        verdict = f"CONFLICT — peak simultaneous occupancy {_g(peak)} exceeds capacity {_g(cap)} (capacity constraint violated)."
    elif status == "NOT_APPLICABLE":
        verdict = "NOT_APPLICABLE — not judged; this is neither satisfied nor violated and must not be read as a pass."
    else:
        verdict = f"{status} — peak simultaneous occupancy {_g(peak)}, capacity {_g(cap)}."
    lines = ["Check: capacity.", f"Verdict: {verdict}"]
    if peak is not None and cap is not None:
        ov = _overlaps(proof.get("pairs"))
        extra = f"; overlapping pairs: {ov}" if ov else ""
        lines.append(f"Peak / capacity: {_g(peak)} / {_g(cap)}{extra}")
    if slack is not None:
        basis = "train(s)" if proof.get("slack_basis", "trains") == "trains" else "unit(s)"
        if slack < 0:
            lines.append(f"Margin: {_g(slack)} {basis} (over capacity by {_g(-slack)})")
        elif slack == 0:
            lines.append("Margin: 0 (exactly at capacity; one more simultaneous train would exceed it)")
        else:
            lines.append(f"Margin: {_g(slack)} {basis} (instantaneous empty slots—not equal to adding a train; "
                         "adding a train needs a continuous free slot)")
    b = _windows(proof.get("bounds"))
    if b:
        lines.append(f"Occupancy windows: {b}")
    src = proof.get("capacity_source")
    if src == "text":
        lines.append("Note: the capacity value comes from your question, not from a standard clause.")
    elif src == "kb":
        lines.append("Note: the capacity value comes from the knowledge base.")
    else:
        lines.append("Note: the capacity value and windows come from the values supplied in the question/facts.")
    if proof.get("as_of") is not None:
        lines.append(f"Note: evaluated at time {_g(proof['as_of'])} (not a historical peak).")
    return lines


def _gap_en(proof: dict, status: str) -> list[str]:
    min_gap, compared = proof.get("min_gap"), proof.get("compared")
    if status == "ENTAILED":
        verdict = f"ENTAILED — every compared cross-train pair satisfies the minimum headway {_g(min_gap)}."
    elif status == "REFUTED":
        verdict = f"REFUTED — at least one cross-train pair violates the minimum headway {_g(min_gap)}."
    elif status == "NOT_APPLICABLE":
        verdict = "NOT_APPLICABLE — not judged; this is neither satisfied nor violated and must not be read as a pass."
    else:
        verdict = f"{status} — minimum headway {_g(min_gap)}."
    lines = ["Check: minimum headway.", f"Verdict: {verdict}"]
    if compared is not None:
        lines.append(f"Required headway: {_g(min_gap)}; cross-train pairs compared: {_g(compared)}")
    viol = proof.get("violations") or []
    if viol:
        vs = ", ".join(f"{v[0]}→{v[1]} actual {_g(v[2])} < required {_g(v[3])}" for v in viol)
        lines.append(f"Violations: {vs}")
    if proof.get("min_slack") is not None:
        lines.append(f"Minimum slack: {_g(proof['min_slack'])}")
    tight = proof.get("tightest")
    if isinstance(tight, (list, tuple)) and len(tight) >= 3:
        lines.append(f"Tightest pair: {tight[0]}→{tight[1]} actual {_g(tight[2])}")
    b = _windows(proof.get("bounds"))
    if b:
        lines.append(f"Occupancy windows: {b}")
    if proof.get("min_gap_source") == "text":
        lines.append("Note: the headway threshold comes from your question, not from a standard clause.")
    return lines


def _speed_en(proof: dict, status: str, value) -> list[str]:
    limit = proof.get("limit_kmh")
    val = proof.get("value_kmh")
    margin = (val - limit) if isinstance(val, (int, float)) and isinstance(limit, (int, float)) else None
    if status == "REFUTED":
        verdict = f"REFUTED — speed {_g(val)} km/h exceeds the limit {_g(limit)} km/h" + (
            f" by {_g(margin)} km/h." if margin is not None else ".")
    elif status == "ENTAILED":
        verdict = f"ENTAILED — speed {_g(val)} km/h does not exceed the limit {_g(limit)} km/h."
    elif status == "NOT_APPLICABLE":
        verdict = "NOT_APPLICABLE — not judged; this is neither satisfied nor violated and must not be read as a pass."
    else:
        verdict = f"{status} — speed {_g(val)} km/h, limit {_g(limit)} km/h."
    lines = ["Check: speed limit.", f"Verdict: {verdict}"]
    if proof.get("unit_assumed"):
        lines.append("Note: the unit was not stated in the question; it was read as km/h by default "
                     "(the reflected m/s reading gives the same verdict).")
    else:
        lines.append("Unit: as stated in the question (converted to km/h for comparison).")
    return lines


def _topology_en(proof: dict, status: str) -> list[str]:
    from_lbl, to_lbl = proof.get("from"), proof.get("to")
    lines = ["Check: section topology."]
    if from_lbl is not None or proof.get("query_kind") == "reachability":
        if status == "ENTAILED":
            path = proof.get("path") or []
            hops = proof.get("hops", max(0, len(path) - 1))
            lines.append(f"Verdict: ENTAILED — {from_lbl} can reach {to_lbl} via path "
                         + "—".join(str(x) for x in path) + f" ({hops} hop(s)).")
        elif status == "REFUTED":
            lines.append(f"Verdict: REFUTED — {from_lbl} cannot reach {to_lbl}: no connected path exists "
                         "within the supplied edge list (searched only inside that list, no guessing).")
        elif status == "NOT_APPLICABLE":
            lines.append("Verdict: NOT_APPLICABLE — not judged (no running-section list supplied).")
        else:
            lines.append(f"Verdict: {status} — reachability from {from_lbl} to {to_lbl}.")
    else:
        edge = proof.get("edge") or []
        label = f"{edge[0]}—{edge[1]}" if len(edge) == 2 else "the declared edge"
        if status == "ENTAILED":
            lines.append(f"Verdict: ENTAILED — {label} is in the known running-section set.")
        elif status == "REFUTED":
            lines.append(f"Verdict: REFUTED — {label} is not in the known running-section set (topology hallucination).")
        elif status == "NOT_APPLICABLE":
            lines.append("Verdict: NOT_APPLICABLE — not judged; a running-section list is required and was not supplied.")
        else:
            lines.append(f"Verdict: {status} — declared edge {label}.")
    edges = proof.get("known_edges") or []
    if edges:
        lines.append("Known edges: " + ", ".join(f"{e[0]}—{e[1]}" for e in edges if len(e) == 2))
    return lines


def render_check(res) -> str | None:
    d = getattr(res, "detail", None) or {}
    kind = d.get("kind")
    if not kind:
        return None
    proof = d.get("proof") or {}
    status = str(d.get("status") or res.verdict or "")
    if kind == "capacity":
        lines = _capacity_en(d, proof, status)
    elif kind == "gap":
        lines = _gap_en(proof, status)
    elif kind in ("speed_unit", "speed"):
        lines = _speed_en(proof, status, getattr(res, "value", None))
    elif kind == "topology":
        lines = _topology_en(proof, status)
    else:
        lines = [f"Check: {kind}.", f"Verdict: {status}."]
    missing = list(getattr(res, "slots", ()) or ()) or list(d.get("missing") or [])
    if missing:
        names = []
        for s in missing:
            if isinstance(s, dict):
                key = s.get("slot")
                names.append(_SLOT_EN.get(str(key), f"required slot `{key}`"))
        if names:
            lines.append("Still needed: " + "; ".join(names) + ".")
    lines.append("Source: deterministic check on the supplied facts; machine-readable proof is in `check`.")
    return "\n".join(lines)


def render_compute(res) -> str | None:
    d = getattr(res, "detail", None) or {}
    c = d.get("compute")
    if not isinstance(c, dict):
        return None
    task, status = str(c.get("task") or ""), str(c.get("status") or "")
    value, inputs = c.get("value"), c.get("inputs") or {}
    lines = [f"Computation: {_TASK_EN.get(task, task or 'numeric task')}."]
    if task == "travel_time":
        lines.append(f"Verdict: {status} — travel time = {_g(value)} min "
                     f"({inputs.get('distance_raw', '?')} ÷ {inputs.get('speed_raw', '?')}).")
    elif task == "speed_from_time":
        lines.append(f"Verdict: {status} — average speed = {_g(value)} km/h "
                     f"({inputs.get('distance_raw', '?')} ÷ {_en_raw(inputs.get('time_raw'))}).")
    elif task == "headway_capacity":
        lines.append(f"Verdict: {status} — at most {_g(value)} trains per hour "
                     f"(minimum headway {_en_raw(inputs.get('headway_raw'))}, rounded down).")
    elif task == "capacity_demand":
        cap, dem = inputs.get("capacity"), inputs.get("demand")
        if status == "REFUTED":
            lines.append(f"Verdict: REFUTED — demand {_g(dem)} exceeds capacity {_g(cap)} by {_g(value)}.")
        else:
            lines.append(f"Verdict: {status} — demand {_g(dem)} does not exceed capacity {_g(cap)} "
                         f"(excess 0, margin {_g((cap or 0) - (dem or 0))}).")
    elif task == "speed_convert":
        lines.append(f"Verdict: {status} — {_g(inputs.get('value'))} {inputs.get('from_unit')} = "
                     f"{_g(inputs.get('result', value))} {inputs.get('to_unit')} (1 m/s = 3.6 km/h).")
    elif task == "interval_overlap":
        n1, n2 = inputs.get("n1", "window 1"), inputs.get("n2", "window 2")
        lo, hi, span = inputs.get("lo"), inputs.get("hi"), inputs.get("span", value)
        if status == "ENTAILED":
            lines.append(f"Verdict: ENTAILED — {n1} and {n2} overlap by {_g(span)} time unit(s) "
                         f"(overlap interval [{_g(lo)}, {_g(hi)})).")
        elif status == "REFUTED":
            extra = (f" The windows only touch at {_g(lo)}; under half-open windows that is not overlap."
                     if lo == hi else "")
            lines.append(f"Verdict: REFUTED — {n1} and {n2} do not overlap (overlap length 0).{extra}")
        else:
            lines.append(f"Verdict: {status} — overlap length {_g(span)}.")
    elif task == "unit_convert":
        if status == "ENTAILED":
            lines.append(f"Verdict: ENTAILED — {inputs.get('required', '?')} = {_g(inputs.get('expected_s'))} s, "
                         f"matching the declared {inputs.get('declared', '?')}.")
        elif status == "REFUTED":
            lines.append(f"Verdict: REFUTED — {inputs.get('required', '?')} = {_g(inputs.get('expected_s'))} s, "
                         f"but the question declared {inputs.get('declared', '?')} = {_g(inputs.get('declared_s'))} s.")
        else:
            lines.append(f"Verdict: {status} — conversion not judged.")
    elif task == "milp_order":
        lines.append(f"Verdict: {status} — minimum total delay = {_g(value)} "
                     f"(orderings evaluated: {inputs.get('orders_evaluated', '?')}).")
    else:
        lines.append(f"Verdict: {status} — value = {_g(value)}.")
    passed, n_checks = c.get("passed"), c.get("n_checks")
    if n_checks:
        if c.get("all_passed"):
            lines.append(f"Recomputation: {passed}/{n_checks} independent checks passed.")
        else:
            lines.append(f"Recomputation: only {passed}/{n_checks} checks passed—do NOT use this value.")
    lines.append("Source: deterministic numeric task with an independent recomputation card (`compute`).")
    return "\n".join(lines)


def wrap(en_body: str, res) -> str:
    """英文正文 + 中文原答（同一次运行，供核对）。"""
    return (en_body + "\n\nChinese original (same deterministic run, for verification):\n" + str(res.text))


def render_result_en(res) -> str:
    """把中文管线返回的结果渲染成英文；非判定/计算/澄清给诚实的通用说明。"""
    mode = getattr(res, "mode", None)
    if mode == "compute":
        body = render_compute(res)
        if body:
            return wrap(body, res)
    if getattr(res, "route", None) == "check":
        body = render_check(res)
        if body:
            return wrap(body, res)
    if mode == "bilingual":
        body = render_compute(res) or render_check(res)
        if body:
            return wrap(body, res)
    # 澄清 / 拒答 / 其它：说清状态，不把中文原答伪装成英文
    action = getattr(res, "action", None)
    verdict = getattr(res, "verdict", None)
    codes = list(getattr(res, "codes", ()) or ())
    lines: list[str] = []
    if action == "clarify":
        lines.append("Action: clarify — more information is needed before a checkable conclusion.")
        slots = list(getattr(res, "slots", ()) or ()) or list(
            ((getattr(res, "detail", None) or {}).get("missing") or []))
        names = []
        for s in slots:
            if isinstance(s, dict):
                key = s.get("slot")
                names.append(_SLOT_EN.get(str(key), f"required slot `{key}`"))
        if names:
            lines.append("Still needed: " + "; ".join(names) + ".")
        else:
            lines.append("Still needed: see the `clarify` field in the structured response.")
        lines.append("Verdict: none (NOT_APPLICABLE is not a pass).")
    elif action == "refuse":
        lines.append("Action: refuse — I cannot give a checkable answer for this wording or request.")
        if codes:
            lines.append("Reason code(s): " + ", ".join(str(c) for c in codes) + ".")
        if verdict:
            lines.append(f"Verdict: {verdict}.")
    else:
        lines.append(f"Action: {action}" + (f" — verdict {verdict}." if verdict else "."))
        if codes:
            lines.append("Code(s): " + ", ".join(str(c) for c in codes) + ".")
    lines.append("The Chinese detail below is the authoritative output of the same run.")
    return "\n".join(lines) + "\n\nChinese original:\n" + str(res.text)