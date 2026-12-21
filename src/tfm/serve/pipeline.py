"""四段式流程视图（N114）：自然语言 → TSRL/规范表示 → 逻辑推理 → 自然语言。

只做**展示层装配**：输入是同一份 `ask` 响应（15 个契约字段）与会话壳，不另跑第二套推理，
因此界面上的四段与答案正文不会互相矛盾。各段如实标注：
- 判定/计算题：给出实际编译的 TSRL 事实（`Occupancy(...)` 等）或数值公式与输入；
- 术语/元信息/资料题：明确说「没有进入判定编译」并展示查表/检索词，绝不假造逻辑式；
- 澄清/拒答：展示停在哪个阶段、缺什么或为何拒答。
"""
from __future__ import annotations

import re
from typing import Any

from ..modes.branches import model_info_from_trace

_MAX_LINES = 12


def _str(v: Any, limit: int = 500) -> str:
    s = str(v if v is not None else "")
    return s if len(s) <= limit else s[:limit - 1] + "…"


def _facts_from_check(check: dict) -> list[str]:
    out: list[str] = []
    if not isinstance(check, dict):
        return out
    proof = check.get("proof") if isinstance(check.get("proof"), dict) else {}
    for key in ("segments", "windows", "facts", "occupancies", "evidence"):
        val = proof.get(key) or check.get(key)
        if isinstance(val, (list, tuple)):
            for item in val:
                if isinstance(item, dict):
                    f = item.get("fact") or item.get("text") or ""
                    if f and f not in out:
                        out.append(str(f))
                elif isinstance(item, str) and item not in out:
                    out.append(item)
    for k in ("fact", "goal_fact"):
        if isinstance(proof.get(k), str) and proof[k] and proof[k] not in out:
            out.append(proof[k])
    return out[:_MAX_LINES]


def _compile_lines(question: str) -> tuple[str, list[str], dict]:
    """尝试把问句编译成 TSRL 语句；失败不抛，返回空并说明。"""
    try:
        from ..compile import compile_text, to_tsrl
    except Exception as exc:  # pragma: no cover
        return "unavailable", [], {"error": str(exc)}
    try:
        c = compile_text(question)
        code = ""
        try:
            code = to_tsrl(c) or ""
        except Exception:
            code = ""
        lines: list[str] = []
        if code.strip():
            lines.extend([ln.rstrip() for ln in code.strip().splitlines() if ln.strip()][:_MAX_LINES])
        else:
            for f in getattr(c, "facts", ()) or ():
                t = getattr(f, "text", None) or str(f)
                if t and t not in lines:
                    lines.append(str(t))
            for cl in getattr(c, "claims", ()) or ():
                t = str(cl)
                if t not in lines:
                    lines.append(f"?{t}")
            lines = lines[:_MAX_LINES]
        info = {"pattern": getattr(c, "pattern", None),
                "expressible": bool(getattr(c, "expressible", False)),
                "status": str(getattr(c, "status", "") or "")}
        return ("tsrl" if lines else "none"), lines, info
    except Exception as exc:
        return "none", [], {"error": str(exc)}


def _stage_nl(question: str, resp: dict, session: dict | None) -> dict:
    lines = [question]
    body = "用户原话进入路由：先判断这是判定/计算/术语/资料/元信息/英文哪一类。"
    if session and session.get("question") and session.get("question") != question:
        lines.append("承接/补格后的整句：" + str(session["question"]))
        body = "这句话是对上一轮的承接或补格；会话层先把它补成完整问句，再交给同一套内核。"
    if session and session.get("followed"):
        body += f"（{session['followed']}）"
    return {"key": "nl", "no": "1", "title": "自然语言", "subtitle": "用户输入 / 承接补格",
            "kind": "nl", "body": body, "lines": lines, "items": []}


def _stage_tsrl(resp: dict, question: str) -> dict:
    mode = resp.get("mode")
    route = resp.get("route")
    check = resp.get("check") if isinstance(resp.get("check"), dict) else {}
    compute = resp.get("compute") if isinstance(resp.get("compute"), dict) else None
    lines: list[str] = []
    items: list[str] = []
    kind = "nonformal"

    if compute or mode == "compute":
        kind = "numeric"
        c = compute or check.get("compute") or {}
        formula = str(c.get("formula") or "")
        if formula:
            lines.append("公式：" + formula)
        inputs = c.get("inputs") if isinstance(c.get("inputs"), dict) else {}
        for k, v in list(inputs.items())[:_MAX_LINES]:
            if isinstance(v, (str, int, float, bool)) or v is None:
                lines.append(f"{k} = {v}")
        body = "数值层把自然语言转成可复算的公式与输入（不是自由生成）。"
        items.append(f"任务：{c.get('task_cn') or c.get('task') or '数值计算'}")
    elif mode == "material":
        kind = "retrieval"
        ret = check.get("retrieval") if isinstance(check.get("retrieval"), dict) else {}
        toks = ret.get("tokens") or []
        phr = ret.get("phrases") or []
        sf = ret.get("source_filter") or []
        if phr:
            lines.append("主题短语：" + " / ".join(str(x) for x in phr[:_MAX_LINES]))
        if toks:
            lines.append("检索词：" + " · ".join(str(x) for x in toks[:14]))
        if sf:
            lines.append("来源过滤：" + ", ".join(str(x) for x in sf))
        body = "资料检索分支：自然语言 → 关键词/来源过滤 → 片段匹配；不做逻辑判定，只逐字引用原文。"
        items.append("表示类型：关键词检索（非 TSRL 判定式）")
    elif mode == "definition":
        kind = "lookup"
        term = check.get("term") or ""
        src = check.get("source") if isinstance(check.get("source"), dict) else {}
        lines.append(f"term = {term}")
        if src:
            lines.append(f"source = {src.get('kind') or '—'} / {src.get('ref') or '—'}")
        body = "释义分支：自然语言 → 术语表精确查词；不进入判定编译。"
        items.append("表示类型：术语表查词")
    elif mode in ("meta", "capability", "handoff", "integrity", "followup") or route in ("define", "followup"):
        kind = "nonformal"
        lines.append(f"route = {route or '—'}")
        if mode:
            lines.append(f"mode = {mode}")
        body = "这类问题不编译成 TSRL 判定式：由能力自述 / 元信息 / 转交 / 诚信边界分支直接处理。"
        items.append("表示类型：非判定问句")
    else:
        ckind, clines, cinfo = _compile_lines(question)
        for t in (resp.get("trace") or ()):
            ts = str(t)
            if ts.startswith("nlu:canonical="):
                canon = ts.split("=", 1)[1].strip()
                if canon and canon != question:
                    lines.append("canonical = " + _str(canon, 300))
                break
        facts = _facts_from_check(check)
        proof = check.get("proof") if isinstance(check.get("proof"), dict) else {}
        # 判定分支的 proof 里常带每列车占用区间（bounds）：把它还原成可读的 TSRL 事实。
        bsec = proof.get("section")
        if not bsec:
            mm = re.search(r"([A-Za-z][A-Za-z0-9_]*)\s*(?:区段|段)", question)
            bsec = f"Section_{mm.group(1)}" if mm else "Section_?"
        bounds = proof.get("bounds") if isinstance(proof.get("bounds"), dict) else {}
        fact_lines: list[str] = []
        for tr, rng in list(bounds.items())[:_MAX_LINES]:
            mg = re.search(r"([\[(])\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*([\])])", str(rng))
            if mg:
                fact_lines.append(f"Occupancy({tr}, {bsec}, {mg.group(2)}, {mg.group(3)})")
        if fact_lines and not clines:
            kind = "tsrl"
            for fl in fact_lines:
                if fl not in lines:
                    lines.append(fl)
        if clines:
            kind = "tsrl"
            lines.extend(clines)
        if facts:
            kind = "tsrl"
            for f in facts:
                line = f if f.startswith(("fact ", "Occupancy", "Speed", "Has", "Is")) else f"fact {f}"
                if line not in lines:
                    lines.append(line)
        proof = check.get("proof") if isinstance(check.get("proof"), dict) else {}
        # 没有编出 TSRL 语句时，把检查器实际用到的结构化输入如实摊开（不冒充 TSRL 语法）
        if not lines:
            kind = "structured"
            for k in ("kind", "section", "capacity", "min_gap", "limit_kmh", "speed_kmh",
                      "direction_aware", "occupancy_source", "source"):
                if k in proof and isinstance(proof[k], (str, int, float, bool)):
                    lines.append(f"{k} = {proof[k]}")
            if not lines and check.get("kind"):
                lines.append(f"constraint = {check.get('kind')}")
        else:
            # 结构化要点跟在 TSRL 后
            for k in ("capacity", "min_gap", "limit_kmh", "direction_aware"):
                if k in proof and isinstance(proof[k], (str, int, float, bool)):
                    items.append(f"{k} = {proof[k]}")
        body = ("编译器/检查器把问句转成 TSRL 事实与约束；后续只对这份规范表示做检查。"
                if kind == "tsrl" else
                "检查器把问句转成结构化约束输入（该题没有可打印的 TSRL 语句）；不生成自由文本推理。")
        if ckind == "none" and not facts and resp.get("action") == "refuse":
            body = "问句未能编译成可核验的规范表示，因此系统在推理前停下（不猜）。"
    return {"key": "tsrl", "no": "2", "title": "TSRL / 规范表示",
            "subtitle": "自然语言 → 逻辑事实 / 公式 / 检索词", "kind": kind,
            "body": body, "lines": lines[:_MAX_LINES], "items": items[:_MAX_LINES]}


def _stage_reason(resp: dict) -> dict:
    action = resp.get("action") or "—"
    verdict = resp.get("verdict") or "—"
    mode = resp.get("mode") or "—"
    codes = resp.get("codes") or []
    check = resp.get("check") if isinstance(resp.get("check"), dict) else {}
    compute = resp.get("compute") if isinstance(resp.get("compute"), dict) else None
    items: list[str] = [f"action = {action}", f"verdict = {verdict}"]
    if mode != "—":
        items.append(f"mode = {mode}")
    if codes:
        items.append("codes = " + ", ".join(str(c) for c in codes))
    body = "确定性规则/检查器/复算器执行；结论与证据同源。"
    lines: list[str] = []

    if compute or mode == "compute":
        c = compute or check.get("compute") or {}
        body = "数值层执行独立复算；逐项校验全部可复核。"
        checks = c.get("checks") if isinstance(c.get("checks"), list) else []
        for chk in checks[:_MAX_LINES]:
            ok = "✓" if chk.get("ok") else "✗"
            items.append(f"{ok} {chk.get('name') or '复算'}：{chk.get('detail') or ''}")
        if c.get("passed") is not None:
            items.append(f"复算通过：{c.get('passed')}/{c.get('n_checks')}")
        if c.get("reproduce"):
            lines.append(str(c.get("reproduce")))
    elif mode == "material":
        body = "检索层按得分排序并截取原文片段；没有推理外推，也没有改写。"
        hits = check.get("hits") if isinstance(check.get("hits"), list) else []
        for h in hits[:_MAX_LINES]:
            items.append(f"命中 {h.get('id')}（{h.get('short')} § {h.get('section')}）score={h.get('score')}")
    elif check:
        note = check.get("note")
        if note:
            lines.append(str(note))
        proof = check.get("proof") if isinstance(check.get("proof"), dict) else {}
        for k in ("peak", "slack", "min_slack", "compared", "speed_kmh", "limit_kmh",
                  "direction_aware", "occupancy_source", "capacity_source", "source"):
            if k in proof and isinstance(proof[k], (str, int, float, bool)):
                items.append(f"proof.{k} = {proof[k]}")
        missing = check.get("missing")
        if isinstance(missing, list):
            for m in missing[:4]:
                if isinstance(m, dict):
                    items.append(f"待补：{m.get('slot') or m.get('label') or m.get('ask')}")
        if action == "clarify":
            body = "核验在信息补齐前停住：缺什么就列什么，不假设取值。"
        elif action == "refuse":
            body = "核验条件不满足：系统拒答/转交，不把未判定当成通过。"
        else:
            body = "检查器按规则/约束求值；结论、余量与边界来自同一份检查结果。"
    tr = [str(x) for x in (resp.get("trace") or []) if not str(x).startswith("branch:")]
    if tr:
        lines.extend(tr[:_MAX_LINES])
    caveats = resp.get("caveats") or []
    if caveats:
        items.extend("边界：" + str(c) for c in caveats[:6])
    return {"key": "reason", "no": "3", "title": "逻辑推理 / 核验",
            "subtitle": "规则 · 约束 · 复算（TSRL 内核）", "kind": "reason",
            "body": body, "lines": lines[:_MAX_LINES], "items": items[:_MAX_LINES]}


def _stage_render(resp: dict) -> dict:
    answer = str(resp.get("answer") or "")
    action = resp.get("action") or "—"
    body = "最终答复由同一次结果渲染：结论、证据与边界不出二门。"
    if action == "clarify":
        body = "把待补信息渲染成可回答的问题（未给出结论）。"
    elif action == "refuse":
        body = "把拒答/转交原因渲染清楚（未给出结论）。"
    return {"key": "render", "no": "4", "title": "自然语言输出",
            "subtitle": "规范结果 → 人话答复", "kind": "render",
            "body": body, "lines": [answer], "items": []}


def build_pipeline(question: str, resp: dict, *, requested_model: str | None = None,
                   session: dict | None = None, elapsed_ms: float | None = None) -> dict:
    """由一份 ask 响应装配四段流程；供 `/api/ask` 在 `explain:true` 时附加。"""
    if not isinstance(resp, dict):
        resp = {}
    trace = resp.get("trace") or []
    minfo = model_info_from_trace(trace, requested_model)
    if elapsed_ms is not None:
        minfo["elapsed_ms"] = round(max(0.0, float(elapsed_ms)), 2)
    return {
        "model": minfo,
        "stages": [
            _stage_nl(question, resp, session),
            _stage_tsrl(resp, question),
            _stage_reason(resp),
            _stage_render(resp),
        ],
    }


__all__ = ["build_pipeline"]