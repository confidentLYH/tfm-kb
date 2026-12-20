"""把结构化结果渲染成中文。**每一句都必须能指回一个码、一条事实或一个步骤**。

不为好看牺牲可追溯性：宁句子生硬，也不写"根据相关规定"这种无法核对的话。
"""

from __future__ import annotations

from .policy import CODE_POLICY, PRECEDENCE
from ..check.core import _base, _seg_label

_VERDICT_ZH = {
    "ENTAILED": "可证成立",
    "REFUTED": "可证不成立",
    "UNKNOWN": "证据不足以判定",
    "CONFLICT": "知识自相矛盾",
    "NOT_APPLICABLE": "不在本系统语义范围内",
    "TIMEOUT": "预算内未算完",
}

#: 明确告知能力的边界，避免用户以为"不知道"等于"没有这件事"
SCOPE_NOTE = ("本系统只判定规则与证据能推出什么；它说「不知道」，意思是「我的证据不足以判定」，"
              "不是「这件事不成立」。")


def verdict_zh(verdict) -> str:
    raw = getattr(verdict, "value", verdict)
    return _VERDICT_ZH.get(str(raw), str(raw))


def render_decision(d, store=None) -> str:
    """Gate.Decision → 解释。verdict + 依据事实 + 推理链 + 诊断。

    `store` 给了就把事实键翻成人读文本（`f1` → `HasTrainSpeed(T1, 132)`），
    否则只能给键——**键也是可追溯的**，但不如文本好核对。
    """
    raw = getattr(d.verdict, "value", d.verdict)
    lines = [f"判定：{verdict_zh(d.verdict)}（{raw}）。"]
    if d.reason and str(d.reason) not in (str(raw), verdict_zh(d.verdict)):
        lines.append(f"理由：{d.reason}")
    used = list(getattr(d, "used", ()) or ())
    if used:
        shown_list = []
        for key in used:
            fact = store.get(key) if store is not None and hasattr(store, "get") else None
            shown_list.append(fact.text if fact is not None else str(key))
        shown = "、".join(shown_list[:6]) + ("…" if len(shown_list) > 6 else "")
        lines.append(f"依据事实（{len(used)} 条）：{shown}")
    steps = getattr(d, "steps", None)
    if isinstance(steps, (list, tuple)) and steps:
        chain = " → ".join(
            f"{s.get('rule_id') or '事实'}:{s.get('goal')}" if isinstance(s, dict) else str(s)
            for s in steps)
        lines.append(f"推理链（{len(steps)} 步）：{chain}")
    elif steps:
        lines.append(f"推理步数：{steps}")
    findings = list(getattr(d, "findings", ()) or ())
    if findings:
        lines.append("诊断：" + "；".join(f"[{f.code}] {f.message}" for f in findings))
    if raw in ("UNKNOWN", "CONFLICT"):
        lines.append(SCOPE_NOTE)
    return "\n".join(lines)


#: 数值任务名的人读写法；`render_numeric` 的标题与拒答里的任务名共用一张表。
_NUMERIC_TASK_ZH = {
    "sum": "求和", "capacity_demand": "通行能力与需求比较",
    "unit_convert": "单位换算核对", "speed_convert": "速度单位换算",
    "milp_order": "单线区段顺序占用最小总延误", "travel_time": "行程时间",
    "speed_from_time": "平均速度", "headway_capacity": "按间隔算通过能力",
    "interval_overlap": "占用窗是否重叠", "under_specified": "参数不足",
    "none": "非数值任务",
}


def task_zh(task: str) -> str:
    """数值任务名 → 人读中文；未登记的任务名原样返回（不猜）。"""
    return _NUMERIC_TASK_ZH.get(task, task)


def render_numeric(res, checks=None) -> str:
    """数值结果 → 解释。必须把"用了哪些数、复算过没有"说出来。"""
    head = task_zh(res.task)
    body = f"任务：{head}。结论：{verdict_zh(res.status)}"
    if res.value is not None:
        body += f"，数值 {res.value:g}"
    body += "。"
    lines = [body]
    if res.proof:
        lines.append("输入/依据：" + "；".join(f"{k}={v}" for k, v in res.proof.items()))
    if checks:
        ok = sum(1 for c in checks if c.ok)
        lines.append(f"独立复算：{ok}/{len(checks)} 项通过"
                     + ("。" if ok == len(checks) else
                        "，未通过：" + "、".join(c.name for c in checks if not c.ok) + "。"))
    if res.note:
        lines.append(f"说明：{res.note}")
    return "\n".join(lines)


def _check_conclusion(res) -> str:
    """结构检查的结论措辞（N32 / D-40）。

    `verdict_zh` 的 `CONFLICT → 知识自相矛盾` 对守门器是对的（库里两条事实互相打脸），
    但**容量超限不是知识矛盾**：它是"同时占用超过容量"，库里的数据彼此一致。
    以前这里直接套 `verdict_zh`，于是"这条线此刻挤了 2 列"被说成"知识自相矛盾"——
    错把"约束被违反"读成"数据不成立"，是要出错的。
    """
    raw = str(getattr(res.status, "value", res.status))
    p = getattr(res, "proof", None) or {}
    if res.kind == "gap" and raw == "ENTAILED" and p.get("compared") == 0:
        # N33：0 对比过就别写"均满足"——空真读起来像真查过了
        return "没有可比的跨车占用对，未作比较"
    # N52（D-66）：全靠交叠时，结论句不能说「间隔不足」——那是同时占用
    if res.kind == "gap" and raw == "REFUTED" and p.get("overlaps") and not p.get("tight"):
        # 「约束被违反」这句要留着：重叠同样违反间隔约束，只是原因不是「挨太近」
        return "存在同时占用同一区段的占用对，间隔约束被违反（不是间隔不足）"
    # N92：拓扑可达性（在已给运行区段清单上做确定性路径搜索）结论措辞
    if res.kind == "topology" and p.get("query_kind") == "reachability":
        if raw == "ENTAILED":
            path = "—".join(p.get("path") or [])
            return f"从 {p.get('from')} 到 {p.get('to')} 可达（路径 {path}）"
        if raw == "REFUTED":
            return f"从 {p.get('from')} 到 {p.get('to')} 不可达（不存在连通路径）"
    specific = {
        ("capacity", "CONFLICT"): "同时占用超过容量，容量约束被违反",
        ("capacity", "ENTAILED"): "未超过容量",
        ("gap", "REFUTED"): "存在间隔不足的占用对，间隔约束被违反",
        ("gap", "ENTAILED"): "各跨车占用对均满足间隔",
        ("speed_unit", "REFUTED"): "超过限速",
        ("speed_unit", "ENTAILED"): "未超过限速",
        ("topology", "REFUTED"): "申报的区段连接关系不成立",
        ("topology", "ENTAILED"): "申报的区段连接关系成立",
    }
    return specific.get((res.kind, raw), verdict_zh(raw))


def _capacity_slack_line(p: dict) -> str | None:
    """N34（D-42）：容量余量＝容量−占用。0 是满员、负数是超员。

    "还剩 N 列"不等于"可以加开 N 列车"：加车要它整段运行都有连续空位，
    而余量只说明此刻/峰值口径下的瞬时空位。这句话必须跟在数字后面，否则会被当成排班建议。
    """
    s = p.get("slack")
    if s is None:
        return None
    if s < 0:
        return f"余量 {s:g} 列（超员 {abs(s):g} 列）"
    if s == 0:
        return "余量 0 列（满员，再多一列即超）"
    return f"余量 {s:g} 列（瞬时还剩这么多空位，不等于可加开一列车）"


def _seg_mapper(res):
    """N48 / R4：段名转人话，但**只有一段**的车不编号。

    库里每条占用都带段号（`T1#1`），若这列车在本题里只有一段，说「第 1 段」
    是噪声——编号本来是为了区分同一列车的多段。所以先看全集：某个车主名
    只出现 `#1`，就按原名显示。
    """
    p = res.proof or {}
    names: set[str] = set()
    for a, b, *_ in p.get("pairs") or ():
        names.update((a, b))
    for row in p.get("violations") or ():
        names.update((row[0], row[1]))
    for a, b, _at in p.get("touches") or ():
        names.update((a, b))
    tight = p.get("tightest")
    if tight:
        names.update((tight[0], tight[1]))
    names.update(p.get("bounds") or {})
    seen: dict[str, set[str]] = {}
    for n in names:
        base, _, idx = str(n).partition("#")
        seen.setdefault(base, set()).add(idx)
    solo = {b for b, idxs in seen.items() if idxs == {"1"}}

    def label(n: str) -> str:
        base, _, idx = str(n).partition("#")
        if idx and base in solo:
            return base
        return _seg_label(n)

    return label


def render_check(res) -> str:
    """结构检查结果 → 解释。必须把"比了哪几条"说出来，否则无法核对。"""
    seg = _seg_mapper(res)
    head = {"capacity": "资源容量", "gap": "最小间隔",
            "topology": "区段拓扑存在性", "speed_unit": "速度单位一致性"}.get(res.kind, res.kind)
    _p0 = res.proof or {}
    if res.kind == "topology" and _p0.get("query_kind") == "reachability":
        head = "区段拓扑可达性"
    body = f"检查：{head}。结论：{_check_conclusion(res)}"
    if res.value is not None:
        body += f"，差值 {res.value:g}"
    body += "。"
    lines = [body]
    p = res.proof or {}
    if res.kind == "capacity" and "as_of" in p and "count" in p:
        # N31 的时刻口径：先说"这一刻几列"，别拿"峰值"冒充（峰值永远 ≥ 时刻值）
        who = "、".join(
            f"{o['train']}[{o['from']:g},{'?' if o['to'] is None else format(o['to'], 'g')})"
            for o in p.get("occupied_by") or [])
        lines.append(f"判定时刻 {p['as_of']:g} 时同时占用 {p['count']} 列，容量 {p['capacity']}；"
                     f"占用：{who or '无'}")
        extra = _capacity_slack_line(p)
        if extra:
            lines.append(extra)
    elif res.kind == "capacity" and "peak" in p:
        pairs = p.get("pairs") or []
        touch = p.get("touches") or []
        same = p.get("same_train_overlap") or []
        # N50（D-63）：同一列车自己的两段不算「两列车相撞」，下面单列，不混进交叠
        cross = [x for x in pairs if _base(x[0]) != _base(x[1])]
        touch_cross = [x for x in touch if _base(x[0]) != _base(x[1])]
        # N52（D-67）：`peak_trains` 在两条检查路径上都恒写；只有手工拼的旧证据可能缺，
        # 缺了才退回 `peak`——生产路径不会走到这个分支。
        pk = p["peak_trains"] if "peak_trains" in p else p["peak"]
        detail = "、".join(f"{seg(a)}∩{seg(b)}=[{lo:g},{hi:g})"
                          for a, b, lo, hi in cross)
        head = f"同时占用峰值 {pk}，容量 {p['capacity']}"
        if touch_cross:
            # N49（D-62）：有长度 / 零长度分开说，别让「峰值 2、交叠无」同时出现
            # 同一时刻可能好几条一起撞上：按时刻聚合说「T1、T2、T3 在 7 这一刻」
            by_time: dict[float, list[str]] = {}
            for a, b, at_t in touch_cross:
                for n in (a, b):
                    if n not in by_time.setdefault(at_t, []):
                        by_time[at_t].append(n)
            at = "、".join(
                f"{'、'.join(sorted(seg(n) for n in ns))} 在 {at_t:g} 这一刻"
                for at_t, ns in sorted(by_time.items()))
            lines.append(f"{head}；有长度的交叠：{detail or '无'}；单点重合：{at}")
        else:
            lines.append(f"{head}；交叠：{detail or '无交叠'}")
        if same:
            pts = "；".join(
                (f"{seg(a)} 与 {seg(b)} 在 [{lo:g},{hi:g}) 上重叠" if hi > lo
                 else f"{seg(a)} 与 {seg(b)} 在 {lo:g} 这一刻重合")
                for a, b, lo, hi in same)
            lines.append(f"同一列车重复占用：{pts}"
                         f"（按段算 {p['peak']} 段，按列车算 {pk} 列）——数据自相矛盾")
        if pk >= 2 and not cross and not same:
            # 理论上不该发生：峰值来自覆盖判定，必然有交叠或接触。说出来别吞掉。
            lines.append("（峰值来源未能列出明细：内部不一致，请报告）")
        extra = _capacity_slack_line(p)
        if extra:
            lines.append(extra)
    elif res.kind == "gap" and "min_gap" in p:
        bad = p.get("violations") or []
        lines.append(f"要求间隔 {p['min_gap']:g}，比较 {p.get('compared')} 对")
        # N52（D-66）：重叠是「同时占用」，不是「挨太近」；两件事分行说
        ov, tg = p.get("overlaps") or [], p.get("tight") or []
        # N56（D-71）：交叠长度从证据里的接触图读，不再用「间隔的负值」当长度
        # （包含关系下 −15 会被读成「重叠 15」，真值是 5）
        spans = {(x[0], x[1]): (x[2], x[3]) for x in (p.get("pairs") or [])}
        at_once = {(x[0], x[1]): x[2] for x in (p.get("touches") or [])}
        if ov:
            parts = []
            for a, b, g, _ in ov:
                if (a, b) in spans:
                    lo, hi = spans[(a, b)]
                    parts.append(f"{seg(a)} 与 {seg(b)} 重叠 {hi - lo:g}")
                elif (a, b) in at_once:
                    parts.append(f"{seg(a)} 与 {seg(b)} 在 {at_once[(a, b)]:g} 这一刻相接")
                else:
                    parts.append(f"{seg(a)} 与 {seg(b)} 交叠（长度未记录）")
            lines.append("同时占用（不是间隔不足）：" + "、".join(parts))
        if tg:
            lines.append("间隔不足：" + "、".join(
                f"{seg(a)}→{seg(b)} 实际 {g:g}" for a, b, g, _ in tg))
        if bad and not ov and not tg:
            # 旧证据（没有分类键）照原样说，不丢信息
            lines.append("不足：" + "、".join(
                f"{seg(a)}→{seg(b)} 实际 {g:g}" for a, b, g, _ in bad))
        if "min_slack" in p:
            # N33（D-41）：不只要"过没过"，还要"还剩多少"。没有可比的对时明说，
            # 不拿 0 冒充"刚好卡住"。
            ms, tight = p.get("min_slack"), p.get("tightest")
            if ms is None:
                lines.append("余量：无可比的对，不计算余量")
            else:
                a, b, actual = tight
                edge = "（恰好卡在门槛，没有余地）" if ms == 0 else ""
                lines.append(f"最小余量 {ms:g}（最紧：{seg(a)}→{seg(b)} "
                             f"实际 {actual:g}，要求 {p['min_gap']:g}）{edge}")
    elif res.kind == "topology" and p.get("query_kind") == "reachability":
        known = "、".join("—".join(e) for e in p.get("known_edges") or [])
        lines.append(f"查询：从 {p.get('from')} 到 {p.get('to')}；已知边 {known}")
        if p.get("path"):
            lines.append("可达路径：" + "—".join(p["path"]) + f"（共 {p.get('hops')} 段）")
        else:
            lines.append("可达路径：无（已知边里找不到连通路径）")
    elif res.kind == "topology" and "edge" in p:
        known = "、".join("—".join(e) for e in p.get("known_edges") or [])
        lines.append(f"申报边 {'—'.join(p['edge'])}；已知边 {known}")
    elif res.kind == "speed_unit" and "value_kmh" in p:
        lines.append(f"换算后 {p['value_kmh']:g} km/h，限速 {p['limit_kmh']:g} km/h")
    if res.note:
        lines.append(f"说明：{res.note}")
    return "\n".join(lines)


def render_slots(slots, *, context: str = "") -> str:
    """按槽位渲染澄清（N38 / D-47）。

    与 `render_questions` 的区别只有一个，但是关键的一个：**问的是具体那一格**。
    旧版列的是通用清单（"容量取值、占用区间或已知区段集合"），人读完仍不知道该填什么；
    这里逐条写"谁 + 缺什么 + 填进来长什么样"，且槽位名与 `check.missing[].slot` 一一对应，
    上游大模型可以照着槽位名去追问，不必再解析中文。
    """
    slots = [s for s in (slots or ()) if s]
    if not slots:
        return render_questions([], context=context)
    lines = []
    if context:
        lines.append(context)
    lines.append("为给出可核验的结论，还需要下列信息（逐项回答即可，我不替你假设取值）：")
    for i, s in enumerate(slots, 1):
        # 知识库里的区段名是 `Section_BC`，给人看的时候去掉前缀；判定用的仍是原名
        text = str(s.get("ask") or s.get("slot")).replace("Section_", "")
        lines.append(f"{i}. {text}")
    lines.append("这些信息没到齐之前，本系统不会给出「成立 / 不成立」的结论。")
    return "\n".join(lines)


def render_questions(missing: list[str], *, context: str = "") -> str:
    """澄清不是"再问一遍"，而是把缺的槽位逐条列出来。"""
    if not missing:
        return "需要补充信息才能作答，但当前无法确定缺哪一项，请把问题说得更具体。"
    lines = []
    if context:
        lines.append(context)
    lines.append("为给出可核验的结论，还需要：" + "、".join(missing) + "。")
    lines.append("在这些信息补齐之前，我不会替你假设取值。")
    return "\n".join(lines)


def render_refusal(codes, *, what: str = "") -> str:
    """拒答要把"为什么不能答"说清楚，而不是一句"无法回答"。"""
    ordered = [c for c in PRECEDENCE if c in set(codes)]
    if not ordered:
        return "本次不作答：没有可交付的结论。"
    why = "；".join(CODE_POLICY[c][1] for c in ordered)
    head = f"本次不作答{('（' + what + '）') if what else ''}：{why}。"
    tail = "如需继续，请补充或更正输入；我不会用猜测填补缺口。"
    return head + "\n" + tail
