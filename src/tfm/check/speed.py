"""超速判定的知识库路径（N28 / 决策 D-36）。

为什么单独一个模块：`check/core.py` 的 `_check_speed_unit` 只读题面数值，
库里明明记着限速也只能答"缺限速"。这里把库接进来，但**只在题面缺值时**——
题面速度和限速都给全时，文本路径已经能答，切库只会把"题面 120、库 130"
变成一场冲突，把能答的问题变成拒答。

限速有两个来源，都是**必须满足的约束**，所以同时存在时取更严者（min），
而不是择一：区段限速说这条路限 120，列车临时限速说这台车限 100，
实际运行速度必须同时不超过两者。同源多值仍是冲突（沿用 D-29）。

无载运/无限速时的语义（N27 的封闭假设在此落地）：

- 未声明 `LimitsClosed(位置)`：`NOT_APPLICABLE`+`unbound`，措辞"可能还有限速未录入"；
- 已声明且列车确实占用该区段：`NOT_APPLICABLE`+`unbound`，`proof["closed"]=True`，
  措辞"该位置不设限速，超速命题不适用"。

两者状态一样、含义不同，靠 `proof["closed"]` 区分——不把"查了没有"说成"没查到"。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..knowledge.closure import closed_predicates
from .core import CheckResult, _slot
from .limits import CALLER, CONFLICT, KB, NONE, TEXT, Threshold, read_values

#: 列车速度谓词（标准 §6.2，`HasTrainSpeed`）
SPEED_PRED = "HasTrainSpeed"
#: 区段/位置级限速（本地扩展，N26 定名）
SECTION_LIMIT_PRED = "SectionSpeedLimit"
#: 列车级临时限速（本地扩展，N26 定名）
TRAIN_LIMIT_PRED = "Limit"
#: 占用关系（N12 拆出的二元时点态）
OCCUPIES_PRED = "Occupies"
#: 占用窗（N12 拆出的四元区间态，`Occupancy(车, 区段, 起, 止)`）
OCCUPANCY_PRED = "Occupancy"

#: 冲突码，与 `tfm.check.limits` 的其它阈值保持一致
CONFLICT_CODE = "threshold_conflict"


def _label(arg) -> str:
    from ..knowledge.windows import label

    return label(arg)


def sections_of(store, train: str) -> list[str]:
    """该列车出现过的区段（去重、保序），二元点态与四元窗都算。

    D-21 把占用拆成 `Occupies/2`（时点态）与 `Occupancy/4`（区间态）后，两种形态都可能
    是唯一存在的那一种（夹具用前者、编译产物两者都给）。只认一种就会漏段——
    这里两种都读，免得"有窗没点态"时被判成不占任何区段。
    """
    out: list[str] = []
    for fact in store.facts():
        atom = fact.atom
        if atom.name == OCCUPIES_PRED and len(atom.args) == 2:
            if _label(atom.args[0]) != train:
                continue
            sec = _label(atom.args[1])
        elif atom.name == OCCUPANCY_PRED and len(atom.args) == 4:
            if _label(atom.args[0]) != train:
                continue
            sec = _label(atom.args[1])
        else:
            continue
        if sec not in out:
            out.append(sec)
    return out


def sections_at(store, train: str, at: float) -> tuple[list[str], bool]:
    """在 `at` 时刻该列车所在的区段。

    返回 `(区段列表, 是否有时窗可依)`：

    - 库里有该车的 `Occupancy/4` 窗 → 只取**覆盖 `at`** 的窗（半开区间 `[start, end)`，
      止端未知视为一直到未来），并按库内顺序去重；`has_windows=True`。
    - 库里没有任何窗 → 退回 `Occupies/2`（无时间信息），`has_windows=False`。

    `has_windows=True` 且结果为空，是有意义的结论：那一刻它不在任何区段上。
    这个区分不能丢——把"不在轨道上"当成"没查到"会让超速问句答得含糊。
    """
    hits: list[str] = []
    has = False
    for fact in store.facts():
        atom = fact.atom
        if atom.name != OCCUPANCY_PRED or len(atom.args) != 4:
            continue
        if _label(atom.args[0]) != train:
            continue
        has = True
        sec = _label(atom.args[1])
        start = getattr(atom.args[2], "value", None)
        end = getattr(atom.args[3], "value", None)
        if not isinstance(start, (int, float)) or isinstance(start, bool):
            continue
        if at < float(start):
            continue
        if isinstance(end, (int, float)) and not isinstance(end, bool) and at >= float(end):
            continue
        if sec not in hits:
            hits.append(sec)
    if not has:
        return sections_of(store, train), False
    return hits, True


def trains_with_speed(store) -> list[str]:
    """库里有速度记录的列车（供调用方探测，不做推断）。"""
    out: list[str] = []
    for fact in store.facts():
        atom = fact.atom
        if atom.name != SPEED_PRED or len(atom.args) != 2:
            continue
        name = _label(atom.args[0])
        if name not in out:
            out.append(name)
    return out


@dataclass(frozen=True)
class _Limit:
    """限速解析结果：`value=None` 时 `source` 说明为什么没有。"""

    value: float | None
    source: str
    note: str
    detail: dict


def _pick(values: list[float], what: str) -> tuple[float | None, str, dict]:
    """同源多值 → 冲突；单值 → 取之；无值 → None。"""
    if len(values) == 1:
        return values[0], KB, {what: values[0]}
    if len(values) > 1:
        listed = "、".join(f"{v:g}" for v in values)
        return None, CONFLICT, {what: values, "note": f"{what} 有多个值（{listed}）"}
    return None, NONE, {}


def _resolve_limit(store, train: str, section: str | None, *,
                   explicit: float | None, text_value: float | None) -> _Limit:
    """限速来源：调用方 > 题面 > 库（区段级与列车级同时存在取更严者）。"""
    if explicit is not None:
        return _Limit(float(explicit), CALLER, "调用方显式传入", {"limit_kmh": float(explicit)})
    if text_value is not None:
        return _Limit(float(text_value), TEXT, "题面给出的限速", {"limit_kmh": float(text_value)})

    got: list[tuple[str, float]] = []
    detail: dict = {}
    if section is not None:
        sec_vals = read_values(store, SECTION_LIMIT_PRED, section)
        v, src, d = _pick(sec_vals, "section_limit")
        if src == CONFLICT:
            return _Limit(None, CONFLICT,
                          f"{SECTION_LIMIT_PRED}({section}) 有 {len(sec_vals)} 个不同值，"
                          "无法断定哪个成立", d)
        if v is not None:
            got.append((f"{SECTION_LIMIT_PRED}({section})", v))
            detail["section_limit"] = v

    train_vals = read_values(store, TRAIN_LIMIT_PRED, train)
    v, src, d = _pick(train_vals, "train_limit")
    if src == CONFLICT:
        return _Limit(None, CONFLICT,
                      f"{TRAIN_LIMIT_PRED}({train}) 有 {len(train_vals)} 个不同值，"
                      "无法断定哪个成立", d)
    if v is not None:
        got.append((f"{TRAIN_LIMIT_PRED}({train})", v))
        detail["train_limit"] = v

    if not got:
        return _Limit(None, NONE, "调用方未给、题面未给、库中无限速事实", detail)

    # 两个来源都是约束 → 取更严者；同时记两个值，别让人以为只有一个来源
    bound_src, bound_val = min(got, key=lambda kv: kv[1])
    detail["limit_kmh"] = bound_val
    detail["binding_source"] = bound_src
    note = "、".join(f"{s}={v:g}" for s, v in got)
    if len(got) > 1:
        note += f"；取更严者 {bound_val:g}（{bound_src}）"
    return _Limit(bound_val, KB, note, detail)


def _resolve_speed(store, train: str, *, explicit: float | None,
                   text_value: float | None) -> Threshold:
    """速度来源：调用方 > 题面 > 库。复用 `limits.resolve` 的同源冲突口径。"""
    from .limits import resolve

    return resolve(store, train, pred=SPEED_PRED, explicit=explicit,
                   text_value=text_value, on_conflict="refuse")


def check_speed_kb(store, *, train: str, section: str | None = None,
                   limit: float | None = None, speed: float | None = None,
                   text_limit: float | None = None,
                   text_speed: float | None = None,
                   speed_unit: str | None = "km/h",
                   as_of: float | None = None,
                   agent: str | None = None) -> CheckResult:
    """判"该列车是否超过限速"。速度与限速都可来自调用方 / 题面 / 库。

    `limit` / `speed` 是调用方显式值；`text_limit` / `text_speed` 是题面值。
    无速度或无（且未封闭的）限速时，一律 `NOT_APPLICABLE`+`unbound`，不猜。

    `speed_unit`（N39 / D-50）：`text_speed` 这个值的单位。默认 `"km/h"`——这是
    **接口约定**（Python 调用方传进来的数就是 km/h），不是对数据内容的假设，所以照旧不审。
    自然语言层把题面解析成数时，若题面根本没写单位，必须显式传 `None`——
    那才是"数据里没有单位"，此时两种读法结论相反就拒判。

    `as_of`（N29 / D-37）：给了时刻就用 `K_agent(as_of)` 视图读库（越权/未获知/过期一律不可见），
    并按占用窗 `Occupancy/4` 判断"那一刻在哪一段"，只取那一段的限速；
    另段限速再严也与本次判定无关——这是把 N15 的投影真正用在配速上。
    """
    if as_of is not None or agent is not None:
        from ..knowledge.view import knowledge_view

        store = knowledge_view(store, agent=agent, as_of=as_of).store

    sp = _resolve_speed(store, train, explicit=speed, text_value=text_speed)
    proof: dict = {
        "speed_kmh": sp.value, "speed_source": sp.source, "speed_note": sp.note,
        "train": train, "section": section, "as_of": as_of,
    }
    if sp.source == CONFLICT:
        return CheckResult("speed_unit", "NOT_APPLICABLE", (CONFLICT_CODE,), proof, sp.note)
    if sp.value is None:
        # 缺速度是"参数没绑上"，不是"数据自相矛盾"——两者码不同，不能混。
        return CheckResult("speed_unit", "NOT_APPLICABLE", ("unbound",), proof,
                           f"缺列车速度（{sp.note}）")

    # 定位区段：显式 > 时刻所在段（有时窗就按时窗，没有才退回 Occupies/2）> 全部占用段取最严
    timed = as_of is not None
    if section:
        sections, from_windows = [section], False
    elif timed:
        sections, from_windows = sections_at(store, train, as_of)
        if from_windows and not sections:
            proof["section"] = None
            return CheckResult("speed_unit", "NOT_APPLICABLE", ("time",), proof,
                               f"判定时刻 {as_of:g} 该列车不在任何区段的占用窗内："
                               "不在轨道上就谈不上超速")
    else:
        sections, from_windows = sections_of(store, train), False
    proof["sections"] = sections
    proof["sections_source"] = "window" if from_windows else "occupies"

    target = section or (sections[0] if len(sections) == 1 else None)
    proof["section"] = target

    lim = _resolve_limit(store, train, target, explicit=limit, text_value=text_limit)
    if lim.source == CONFLICT:
        return CheckResult("speed_unit", "NOT_APPLICABLE", (CONFLICT_CODE,),
                           proof | {"limit_source": lim.source, "limit_note": lim.note},
                           lim.note + "；不取平均、不取大")
    if lim.value is None and target is None and len(sections) > 1:
        # 同刻/多处占用：逐段解析，全部缺值才算缺；有值则取更严（最小）
        cands: list[tuple[str, float]] = []
        for sec in sections:
            one = _resolve_limit(store, train, sec, explicit=None, text_value=None)
            if one.value is not None:
                cands.append((sec, one.value))
        if cands:
            sec, val = min(cands, key=lambda kv: kv[1])
            why = "同刻多段占用" if timed else "多段占用"
            lim = _Limit(val, KB, f"{why}，取最严：{sec} 限 {val:g}",
                         {"limit_kmh": val, "binding_section": sec})

    proof["limit_source"] = lim.source
    if lim.value is not None:
        proof["limit_kmh"] = lim.value
        proof["limit_note"] = lim.note
        proof.update(lim.detail if isinstance(lim.detail, dict) else {})

    if lim.value is None:
        # 失败原因要分清：库里有值但被裁决为冲突 / 库里有值但视图外 / 库里真没有
        closure = closed_predicates(store, section=target or "", train=train) \
            if target else None
        closed = bool(closure and closure.ok)
        proof["closed"] = closed
        if closed:
            note = (f"限速来源已封闭（LimitsClosed({target})）且无限速记录："
                    "该位置不设限速，超速命题不适用")
        else:
            note = f"缺限速，且来源未封闭（{lim.note}）：可能还有限速未录入"
        return CheckResult("speed_unit", "NOT_APPLICABLE", ("unbound",), proof, note)

    kmh = sp.value
    limv = lim.value

    # N39（D-50）：库里的数**没有写单位**。旧版直接当 km/h 比，等于替用户
    # 决定了「30 是 30 km/h」这个前提，还说成是结论。这里先审口径：
    # 已声明就按声明换；未声明就把 km/h 与 m/s 两种读法都算，结论相反则拒判。
    if sp.source in (KB, TEXT):
        from ..semantics.caliber import FROM_KB, FROM_TEXT, audit_speed, declared_units

        units = declared_units(store, train)
        if len(units) > 1:
            listed = "、".join(units)
            proof["value_kmh"] = None
            proof["unit_declared"] = units
            return CheckResult("speed_unit", "NOT_APPLICABLE", ("unit_conflict",), proof,
                               f"{train} 的速度单位被声明成多个值（{listed}）："
                               "不挑一个当真相，请先统一数据",
                               missing=(_slot("speed_unit", train,
                                              f"{train} 的速度到底是哪个单位（km/h 还是 m/s）"),))
        if sp.source == KB:
            declared = units[0] if units else None
            declared_from = FROM_KB
        else:
            # 题面写了单位就用题面的；题面没写，才轮到库里的声明（`SpeedUnit`）。
            # 两者都没有 → None，交给审计去判断敏不敏感。
            if speed_unit is not None:
                declared, declared_from = speed_unit, FROM_TEXT
            elif units:
                declared, declared_from = units[0], FROM_KB
            else:
                declared, declared_from = None, None
        # N40（D-51）：`source` 记的是读法从哪来——题面原文、库内声明、还是默认约定
        cal = audit_speed(kmh, limv, declared=declared, declared_from=declared_from)
        proof["speed_caliber"] = cal.as_dict()
        if cal.sensitive:
            proof["value_kmh"] = None
            return CheckResult("speed_unit", "NOT_APPLICABLE", ("unit_ambiguous",), proof,
                               cal.note + "——口径不明时不下结论",
                               missing=(_slot("speed_unit", train,
                                              f"{train} 速度的单位（km/h 还是 m/s）"),))
        if cal.chosen is not None:
            kmh = cal.chosen.kmh
        proof["unit_assumed"] = cal.declared is None
        proof["value_kmh"] = round(kmh, 6)

    tag = f"来源：{sp.source}/{lim.source}"
    caliber = proof.get("speed_caliber", {})
    if caliber.get("chosen_unit") not in (None, "km/h"):
        # N40（D-51）：换算前的数在题面里还是在库里，措辞要跟来源一致
        where = "题面" if caliber.get("source") == "text" else "库内"
        tag += f"；{where} {sp.value:g} {caliber['chosen_unit']} 换算而来"
    if proof.get("unit_assumed"):
        # 默认不是事实。默认读法与另一种读法同结论时才允许用，且必须写在结论句里。
        tag += "；库内未声明单位，按默认 km/h 读（m/s 读法结论相同）"
    if kmh > limv + 1e-9:
        return CheckResult("speed_unit", "REFUTED", ("numeric",), proof,
                           f"{kmh:g} km/h 超过限速 {limv:g} km/h（{tag}）",
                           value=round(kmh - limv, 6))
    return CheckResult("speed_unit", "ENTAILED", (), proof,
                       f"{kmh:g} km/h 未超过限速 {limv:g} km/h（{tag}）")


__all__ = ["SPEED_PRED", "SECTION_LIMIT_PRED", "TRAIN_LIMIT_PRED", "OCCUPIES_PRED",
           "OCCUPANCY_PRED", "CONFLICT_CODE", "sections_of", "sections_at",
           "trains_with_speed", "check_speed_kb"]
