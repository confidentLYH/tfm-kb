"""结构约束检查的 **知识库入口**（N13）。

N8 的 `check_text` 只吃题面文字（`T1 占用 [10,20)` 这样的自然语言），
而 N12 之后知识库里已经有了 `Occupancy(Train, Section, From, To)` 事实。
两条路各自成立、彼此看不见——这在本项目里是熟悉的坏味道（D-20 就是这么来的）。
本模块把 KB 里的占用窗读出来，交给与 `core` **同一套区间算术**，产出同一种 `CheckResult`。

四条铁律：

1. **端点未知就不判**：`To` 为 `"open"` 或任何非数值 → `NOT_APPLICABLE`，
   绝不把"没有结束时刻"当作"永不过期"，也不当作"零时长"放行；
2. **跨区段不混算**：给 `section` 时只取该区段；不给时把多个区段合并视为配置错误，
   直接 `NOT_APPLICABLE`（容量 1 是"每区段"的约束，混算会凭空造出冲突）；
3. **映射与 core 一致**：容量违规 `CONFLICT`、间隔违规 `REFUTED`，不改语义；
4. **元数不对的事实直接忽略并记录**，不做"猜一个解释"的补全。

与 `core.py` 的分工：`core` 负责"从文字里读出结构"，本模块负责"从知识库读出结构"，
两者共用 `_overlaps` / `_peak` / `EPS`，因此同一题在两条路上必须给同一个结论——这条由
`tests/test_check_kb.py` 的对照测试钉住。
"""

from __future__ import annotations

from ..knowledge.windows import WINDOW_PRED, label as _label, number as _num
from ..knowledge import direction as _dir
from .limits import resolve_capacity, resolve_min_gap
from ..knowledge.windows import occupancy_map, read_windows, sections as _sections_of
from ..knowledge.windows import segments as _segments
from ..knowledge.windows import Segment
from .core import (EPS, CheckResult, Interval, _base, _seg_label, _slot)
from .segments import contacts, gap_note


def occupancy_windows(store, section: str | None = None) -> dict:
    """从事实库取占用窗。返回 `{列车: (起, 止)}`，未知端点记为 `None`。

    N16：实现搬到 `tfm.knowledge.windows`（与投影层共用同一份读取），
    这里保留同名函数是为了不动既有调用方（`explain.answer`、测试）。
    """
    return occupancy_map(store, section)


def _sections(store) -> set[str]:
    return _sections_of(store)


def _human(section: str | None) -> str:
    """`Section_BC` → `BC 区段`。内部标识符不许出现在问句里（N46 / R1）。"""
    if not section:
        return "该区段"
    s = section[len("Section_"):] if section.startswith("Section_") else section
    return f"{s} 区段"


def _fill_known(proof: dict, known_trains: int | None, seen: int) -> bool:
    """把「题面说共 N 列车 / 只见 k 条」写进证据，返回是否窗数不足。

    N47（D-60）：证伪可以只用部分（已见即足够），证成不行。
    """
    if not known_trains:
        return False
    proof["known_trains"] = known_trains
    proof["windows_seen"] = seen
    return seen < known_trains


def _short_windows(section: str | None, known_trains: int, seen: int,
                   kind: str) -> CheckResult:
    """已知列车数多于库里窗数：不判，并说清缺几条、缺的是库里的记录。"""
    need = known_trains - seen
    return CheckResult(
        kind, "NOT_APPLICABLE", ("unbound",),
        {"reason": "已知列车未全部给出", "occupancy_count": seen,
         "known_trains": known_trains, "windows_seen": seen},
        f"题面说共 {known_trains} 列车，库里只有 {seen} 条占用窗，判不了",
        missing=(_slot("occupancy", _human(section),
                       f"库里 {_human(section)}还缺 {need} 条占用窗"
                       "（这条是补进事实库的事，补一句话解决不了）",
                       label=_human(section)),))


def _precheck(store, section: str | None, *, sole_train: bool = False,
              known_trains: int | None = None):
    """公共前置：区段明确、段数够、端点全已知。返回 (段列表, 失败结果|None)。

    N17：这里返回的是**段**（同车多段各算一段），不是"一车一条窗"。旧实现按车压成
    一条窗，同车两段交叠时峰值会被算成 1，直接漏报冲突。
    """
    if section is None:
        secs = _sections_of(store)
        if len(secs) > 1:
            return [], CheckResult(
                "capacity", "NOT_APPLICABLE", ("unbound",),
                {"sections": sorted(secs)},
                f"库里有 {len(secs)} 个区段的占用窗，容量是每区段约束，必须指定区段",
                missing=(_slot("section", None,
                               f"要判的是哪一个区段（库里现有 {'、'.join(sorted(secs))}）"),))
    wins = [w for w in read_windows(store, section)]
    # N46（D-59）：一条窗时不再要"至少两条"。先问"还有没有别的车"——
    # 用户说没有，单窗就能判（结论带 `partial_occupancy`）；不说就还是问。
    if not wins:
        return [], CheckResult(
            "capacity", "NOT_APPLICABLE", ("unbound",),
            {"windows": [], "section": section, "occupancy_count": 0},
            f"{_human(section)}在库里没有任何占用窗，判不了容量/间隔",
            missing=(_slot("window_fix", None,
                           f"{_human(section)}上一列车的占用起止时刻"
                           "（写成 T1 占用 [起,止)，或补进事实库）",
                           label=_human(section),
                           # N71（D-86）：窗该在库里、库里却没有——这一格补的是**事实**，
                           # 不是题面里的一句话，补全层按 `source` 分流。
                           source="library"),))
    if len(wins) == 1 and not sole_train:
        # N47（D-60）：题面说共 N 列车，库里只有 1 条窗 → 库里登记不全。
        # 这是**改事实库**的事，不是补一句话能解决的，所以给 NEEDS_LIBRARY 的槽位。
        if known_trains and known_trains > 1:
            return [], CheckResult(
                "capacity", "NOT_APPLICABLE", ("unbound",),
                {"windows": [w.as_dict() for w in wins], "section": section,
                 "occupancy_count": 1, "known_trains": known_trains},
                f"题面说共 {known_trains} 列车，库里只登记了 {wins[0].train} 一条占用窗，"
                "判不了重叠",
                missing=(_slot("occupancy", wins[0].train,
                               f"库里 {_human(section)}还缺 {known_trains - 1} 条占用窗"
                               "（这条是补进事实库的事，补一句话解决不了）",
                               label=_human(section)),))
        return [], CheckResult(
            "capacity", "NOT_APPLICABLE", ("unbound",),
            {"windows": [w.as_dict() for w in wins], "section": section,
             "occupancy_count": 1},
            f"库里只登记了 {wins[0].train} 一条占用窗，判不了重叠",
            missing=(_slot("other_trains", _human(section),
                           f"除 {wins[0].train} 之外，{_human(section)}上还有别的列车占用吗？"
                           "有就说车次，没有就说「没有」", label=_human(section)),))
    # N37（D-45）：先报"写反了"，再报"端点未知"。两者都会让区间算术失效，但性质不同：
    # 逆序是数据错（要人改），open 是信息不足（要人补）。混成一句话就分不出该改还是该补。
    inverted = [w for w in wins if w.state == "inverted"]
    if inverted:
        detail = "、".join(f"{w.train} {w.start:g}→{w.end:g}" for w in inverted)
        return [], CheckResult(
            "capacity", "NOT_APPLICABLE", ("unbound",),
            {"inverted_windows": [w.as_dict() for w in inverted],
             "windows": [w.as_dict() for w in wins], "section": section},
            f"占用窗止端早于起端（{detail}）：这条窗无法参与区间算术，"
            "请先确认两个端点哪个写反了",
            missing=(_slot("occupancy_fix", inverted[0].train,
                           f"{inverted[0].train} 的占用窗端点哪个写反了"
                           f"（现在写成 {inverted[0].start:g}→{inverted[0].end:g}）"),))
    unknown = sorted({w.train for w in wins if w.state in ("open", "malformed")})
    if unknown:
        return [], CheckResult(
            "capacity", "NOT_APPLICABLE", ("unbound",),
            {"open_end_windows": unknown,
             "windows": [w.as_dict() for w in wins], "section": section},
            f"占用窗端点未知（open）：{', '.join(unknown)}；端点未知不得按无上限放行",
            missing=(_slot("occupancy_end", unknown[0],
                           f"{unknown[0]} 那条占用窗的止端时刻"),))
    return _segments(store, section), None

def _capacity_at(store, *, section: str | None, capacity: float | None,
                 text_value: float | None, threshold_policy: str,
                 as_of: float) -> CheckResult:
    """N31：某一时刻的同时占用数 vs 容量。

    与峰值口径的区别：峰值问"这条线最挤的时候几列"，时刻问"15 时此刻几列"。
    峰值永远 ≥ 时刻值，所以两者不能互相替代——15 时只有 1 列，不代表这条线没超员过。

    端点处理（与峰值口径**故意不同**）：

    | 窗口形态 | 时刻判断 | 理由 |
    |---|---|---|
    | `[已知, 已知)` | 正常比较 | — |
    | `[已知, 未知)` 且 `start <= as_of` | **算占用** | "从 start 起就在段内"是确定的，止端未知不影响此刻在不在 |
    | `[未知, …]`（畸形） | 拒判 `unbound` | 起点都没有，此刻在不在无从判断 |

    峰值口径下 `[已知, 未知)` 一律拒判，因为它要算"重叠多久"，止端未知就不能算；
    这里只问"在不在"，不必知道止端。两处规则不同是有意的，别当成不一致去"统一"。
    """
    if section is None:
        secs = _sections_of(store)
        return CheckResult(
            "capacity", "NOT_APPLICABLE", ("unbound",), {"sections": sorted(secs),
                                                         "as_of": as_of},
            "容量是每区段约束，按时刻判也必须指定区段",
            missing=(_slot("section", None,
                           f"要判的是哪一个区段（库里现有 {'、'.join(sorted(secs))}）"),))

    wins = read_windows(store, section)
    proof = {"section": section, "as_of": as_of, "source": "kb"}
    if not wins:
        return CheckResult("capacity", "NOT_APPLICABLE", ("unbound",),
                           {**proof, "windows": 0},
                           f"区段 {section} 没有任何占用窗：此刻是否有人占用无从判断",
                           missing=(_slot("occupancy", section,
                                          f"{section} 区段的占用窗（起止时刻）；"
                                          "一个窗都没有时，「没人占用」与「没记录」分不开"),))

    malformed = [w for w in wins if w.start is None]
    if malformed:
        return CheckResult(
            "capacity", "NOT_APPLICABLE", ("unbound",),
            {**proof, "malformed_windows": [w.train for w in malformed]},
            f"有占用窗端点无法解析（{', '.join(sorted({w.train for w in malformed}))}）："
            "此刻在不在段内无从判断",
            missing=(_slot("occupancy_end", malformed[0].train,
                           f"{malformed[0].train} 那条占用窗的起止时刻"),))

    # N37（D-45）：逆序窗在时刻口径下同样不能当"不在段内"。`start <= as_of < end`
    # 对 `20→10` 恒为假，覆盖判断会静默漏掉这条窗——比峰值口轻看更危险。
    inverted = [w for w in wins if w.state == "inverted"]
    if inverted:
        detail = "、".join(f"{w.train} {w.start:g}→{w.end:g}" for w in inverted)
        return CheckResult(
            "capacity", "NOT_APPLICABLE", ("unbound",),
            {**proof, "inverted_windows": [w.as_dict() for w in inverted]},
            f"占用窗止端早于起端（{detail}）：此刻在不在段内无从判断，"
            "请先确认两个端点哪个写反了",
            missing=(_slot("occupancy_fix", inverted[0].train,
                           f"{inverted[0].train} 的占用窗端点哪个写反了"
                           f"（现在写成 {inverted[0].start:g}→{inverted[0].end:g}）"),))

    cover = [w for w in wins if w.start <= as_of and (w.end is None or as_of < w.end)]
    cap = resolve_capacity(store, section, explicit=capacity, text_value=text_value,
                           on_conflict=threshold_policy)
    if not cap.known:
        codes = ("threshold_conflict",) if cap.source == "conflict" else ("unbound",)
        return CheckResult("capacity", "NOT_APPLICABLE", codes,
                           {**proof, "capacity": None, "capacity_source": cap.source,
                            "why": cap.note},
                           f"容量{'取值冲突' if cap.source == 'conflict' else '来源不明'}"
                           f"：{cap.note}；不得凭空假定容量",
                           missing=(_slot("capacity", section,
                                          f"{section} 区段的容量上限（同时可容纳几列车）"),))

    count = len(cover)
    proof.update({
        "capacity": cap.value, "capacity_source": cap.source, "capacity_note": cap.note,
        "count": count, "peak": count,
        "occupied_by": [{"train": w.train, "from": w.start, "to": w.end}
                        for w in sorted(cover, key=lambda w: (w.start, w.train))],
        "windows_considered": len(wins),
        "coverage": "occupied" if cover else "none",
        # N34（D-42）：容量余量＝容量−此刻占用。0 是满员、负数是超员，
        # 不是"还能加几列车"（加车要一整段连续空位，见 docs/N34_DESIGN.md §5）
        "slack": round(cap.value - count, 6),
    })
    label = f"{as_of:g} 时刻该区段同时占用 {count} 列"
    if count > cap.value:
        return CheckResult("capacity", "CONFLICT", ("space",), proof,
                           f"{label}，超过容量 {cap.value:g}"
                           f"（容量来源 {cap.source}；按时刻计，非历史峰值）")
    if not cover:
        return CheckResult("capacity", "ENTAILED", (), proof,
                           f"{label}（无占用窗覆盖此刻）；容量 {cap.value:g}"
                           f"（容量来源 {cap.source}）。此结论以「该区段占用窗记录完整」为前提")
    return CheckResult("capacity", "ENTAILED", (), proof,
                       f"{label}，未超过容量 {cap.value:g}"
                       f"（容量来源 {cap.source}；按时刻计，非历史峰值）")


def _segments_from_question(windows: dict, section: str | None) -> list:
    """把**题面**的占用窗转成可算段（N45 / D-58）。

    与库窗不同，这里保留开闭（`Interval.lc/rc`）——题面写的是 `[0,5)`，库里的
    `Occupancy/4` 没有开闭字段。段标签沿用 `T1#1` 的形状，让 `_overlaps` 等下游
    不必关心段是哪来的。
    """
    counter: dict[str, int] = {}
    out = []
    for name, iv in windows.items():
        n = counter.get(name, 0) + 1
        counter[name] = n
        out.append(Segment(f"{name}#{n}", name, section or "", iv.lo, iv.hi,
                           f"<question> {name} {iv.render()}"))
    return out


def check_capacity_kb(store, *, section: str | None, capacity: float | None = None,
                      text_value: float | None = None,
                      direction_aware: bool = False,
                      threshold_policy: str = "refuse",
                      as_of: float | None = None, agent: str | None = None,
                      windows: dict | None = None, sole_train: bool = False,
                      known_trains: int | None = None) -> CheckResult:
    """容量检查（KB 路径）：同时占用互不相同的段的峰值 vs 容量。违规记 `CONFLICT`。

    N17：按段计数。同一列车在 `[10,20)` 与 `[15,25)` 各有一段，即峰值 2——旧实现按车
    只留最后一条，会算成 1 而漏报。

    N19（D-27）：容量可给 `None`，此时按"调用方 > 题面 > 库"解析；三处都没有就拒判，
    并在 proof 里写明来源（`capacity_source`），不让手填的数字冒充标准值。

    N20（D-28）：`direction_aware=True` 时按**方向分别**计峰值（复线假设：上下行各有
    一条轨道）。有段缺方向就拒判，不把两个方向混算。

    N31（D-39）：`as_of` 给了就问"**那一刻**同时占用几列"而不是"历史上峰值几列"。
    两者回答的是不同问题：峰值回答"这条线会不会堵"，时刻回答"15 时这条线挤不挤"。

    N45（D-58）：`windows` 给了就用**题面**的窗算，不读库里的 `Occupancy/4`。
    题面写的是用户最新的话，且带开闭；库窗是登记记录、没有开闭。两者打架时
    由调用方（`explain.answer._kb_check`）负责把差异说出来，本函数只管算。
    """
    if agent is not None or (as_of is not None and windows is None):
        from ..knowledge.view import knowledge_view

        store = knowledge_view(store, agent=agent, as_of=as_of).store

    if as_of is not None and windows is not None:
        # 「题面窗 + 某时刻」需要把题面窗投影到时刻上，本层还没做。宁可拒判，
        # 也不能悄悄把 as_of 丢掉（丢掉就会答成峰值，而用户问的是那一刻）。
        return CheckResult(
            "capacity", "NOT_APPLICABLE", ("unsupported_mix",), {},
            "题面写了占用窗、又指定了判定时刻：本层还不支持「题面窗 + 某时刻」的组合，"
            "请二选一——要么去掉时刻按峰值问，要么去掉题面窗按库里的记录问")
    if as_of is not None and windows is None:
        return _capacity_at(store, section=section, capacity=capacity,
                            text_value=text_value, threshold_policy=threshold_policy,
                            as_of=as_of)

    if windows:
        if section is None:
            return CheckResult(
                "capacity", "NOT_APPLICABLE", ("unbound",), {},
                "题面写了占用窗，但没说这些窗属于哪个区段；容量是每区段约束，必须指定区段",
                missing=(_slot("section", None, "这些占用窗属于哪一个区段"),))
        segs = _segments_from_question(windows, section)
        bad = None
    else:
        segs, bad = _precheck(store, section, sole_train=sole_train,
                             known_trains=known_trains)
    if bad is not None:
        return CheckResult("capacity", bad.status, bad.codes, bad.proof, bad.note,
                           missing=bad.missing)
    cap = resolve_capacity(store, section, explicit=capacity, text_value=text_value,
                           on_conflict=threshold_policy)
    if not cap.known:
        codes = ("threshold_conflict",) if cap.source == "conflict" else ("unbound",)
        return CheckResult("capacity", "NOT_APPLICABLE", codes,
                           {"section": section, "capacity": None,
                            "capacity_source": cap.source, "why": cap.note},
                           f"容量{'取值冲突' if cap.source == 'conflict' else '来源不明'}：{cap.note}"
                           f"；不得凭空假定容量",
                           missing=(_slot("capacity", section,
                                          f"{section} 区段的容量上限（同时可容纳几列车）"),))
    proof = {"capacity": cap.value, "capacity_source": cap.source,
             "capacity_note": cap.note, "section": section, "source": "kb",
             "occupancy_source": "question" if windows else "kb",
             "direction_aware": direction_aware}
    if direction_aware:
        if windows:
            # 题面的窗只写了车名与起止，没有「这一段属于上行还是下行」；按方向计
            # 就必须有这个归属。本层不猜方向（N20 的立场），宁可拒判。
            return CheckResult(
                "capacity", "NOT_APPLICABLE", ("direction_unknown",),
                {**proof, "question_train": sorted(windows)},
                "按方向计容量要给每段的方向，但题面的占用窗没写方向；不猜方向、也不混算双向",
                missing=tuple(_slot("direction", section,
                                    f"{_seg_label(k)}属于上行还是下行",
                                    label=f"{section} 区段的 {_seg_label(k)}",
                                    train=k)
                              for k in sorted(windows)))
        by_dir, unknown = _dir.classify(store, segs)
        if unknown["missing"] or unknown["malformed"]:
            codes = tuple(c for c, hit in (("direction_unknown", unknown["missing"]),
                                           ("direction_malformed", unknown["malformed"]))
                          if hit)
            # N58（D-73）：拒判要说清**哪列车**没有方向，而不是只说「有段方向未知」。
            # 只点出缺口、不猜方向；这一格目前还不能靠补一句话消掉（见 N58 §限制）。
            gaps = tuple(_slot("direction", section,
                               f"{_seg_label(s.label)}属于上行还是下行",
                               label=f"{section} 区段的 {_seg_label(s.label)}",
                               train=s.train)
                         for s in list(unknown["missing"]) + list(unknown["malformed"]))
            return CheckResult(
                "capacity", "NOT_APPLICABLE", codes,
                {**proof, "segments": [s.as_dict() for s in segs],
                 "missing_direction": [s.label for s in unknown["missing"]],
                 "malformed_direction": [s.label for s in unknown["malformed"]]},
                "按方向计容量，但有段方向未知（"
                + "、".join(_seg_label(s.label) for s in
                           list(unknown["missing"]) + list(unknown["malformed"]))
                + "）；不猜方向、也不混算双向",
                missing=gaps)
        peaks, tpeaks, pairs_all, touches_all, same_all = {}, {}, [], [], []
        by_pairs = {}
        for d, ds in by_dir.items():
            # N40（D-51）：`Occupancy/4` 没有开闭字段，半开是**约定**不是原文
            iv = {s.label: Interval(s.start, s.end, lc=True, rc=False, src="convention")
                  for s in ds}
            # N57（D-72）：每个方向一张接触图——方向内的交叠、单点相接、两个峰值同源。
            # 跨方向的两段**不进** `pairs`：按方向计时它们本来就不互相占用，
            # 混进去会让证据与结论打架（峰值按方向是 1，交叠却写着 T1∩T2）。
            con = contacts(iv)
            peaks[d] = con.peak
            tpeaks[d] = con.train_peak                 # N50（D-63）：按列车去重
            by_pairs[d] = [list(p) for p in con.pairs]
            pairs_all += by_pairs[d]
            touches_all += [list(x) for x in con.touches]
            same_all += [list(x) for x in con.same]
        peak = max(peaks.values()) if peaks else 0
        tpeak = max(tpeaks.values()) if tpeaks else 0
        proof.update({"peak": peak, "peak_trains": tpeak,
                      "peak_by_direction": peaks,
                      "train_peak_by_direction": tpeaks,
                      "pairs": pairs_all, "pairs_by_direction": by_pairs,
                      "assumption": "per-direction（复线假设）",
                      "slack": round(cap.value - tpeak, 6), "slack_basis": "trains",
                      "bounds_source": {s.label: "convention" for s in segs},
                      "segments": [s.as_dict() for s in segs]})
        if touches_all:
            proof["touches"] = touches_all
        if same_all:
            proof["same_train_overlap"] = same_all
        single = len(segs) == 1
        if single:
            proof.update({"occupancy_count": 1, "sole_train": True,
                          "sole_train_source": "user"})
        short = _fill_known(proof, known_trains, len(segs))
        if tpeak > cap.value:
            codes = ["space"]
            if same_all:
                codes.append("same_train_overlap")
            if single:
                codes.append("partial_occupancy")
            if short:
                codes.append("partial_witness")
            return CheckResult("capacity", "CONFLICT", tuple(codes), proof,
                               f"单方向同时占用峰值 {tpeak} 超过容量 {cap.value:g}"
                               f"（按方向计，容量来源 {cap.source}）")
        if same_all:
            a, b, lo, hi = same_all[0]
            where = (f"[{lo:g},{hi:g}) 上重叠" if hi > lo else f"{lo:g} 这一刻重合")
            return CheckResult(
                "capacity", "NOT_APPLICABLE", ("same_train_overlap",), proof,
                f"{_seg_label(a)} 与 {_seg_label(b)} 在 {where}：同一列车不可能同时占两处，"
                f"库里的占用数据可能写错了；按列车算单方向峰值 {tpeak} 未超过容量 "
                f"{cap.value:g}，但这份数据不该用来下结论",
                missing=(_slot("window_fix", _base(a),
                               f"{_base(a)} 的占用窗正确起止时刻（现在两段重叠）",
                               label=section),))
        if short:
            return _short_windows(section, known_trains, len(segs), "capacity")
        codes = ("partial_occupancy",) if single else ()
        return CheckResult("capacity", "ENTAILED", codes, proof,
                           f"单方向同时占用峰值 {tpeak} 未超过容量 {cap.value:g}"
                           f"（按方向计，容量来源 {cap.source}）")
    if windows:
        # 题面窗自带开闭（`src="text"`），原样拿来算，不要套半开约定
        iv = dict(windows)
    else:
        iv = {s.label: Interval(s.start, s.end, lc=True, rc=False, src="convention")
              for s in segs}
    # N57（D-72）：一张图读五个数——过去这里连着调五个封装，图被重画五遍
    con = contacts(iv)
    pairs, touches = con.pairs, con.touches
    peak, tpeak, same = con.peak, con.train_peak, con.same
    proof.update({"pairs": [list(p) for p in pairs], "peak": peak,
                  "peak_trains": tpeak, "slack_basis": "trains",
                  "slack": round(cap.value - tpeak, 6),
                  "bounds_source": {k: (v.src or "text") for k, v in iv.items()},
                  "segments": [s.as_dict() for s in segs]})
    # N49（D-62）：两条路径同一个键名；库窗按半开读，这里通常为空
    if touches:
        proof["touches"] = [list(x) for x in touches]
    if same:
        proof["same_train_overlap"] = [list(x) for x in same]
    # N46（D-59）：只有一条登记窗时，结论只对这一条成立，码必须跟着走。
    single = len(iv) == 1
    if single:
        proof.update({"occupancy_count": 1, "sole_train": True,
                      "sole_train_source": "user"})
    short = _fill_known(proof, known_trains, len(iv))
    if tpeak > cap.value:
        codes = ["space"]
        if same:
            codes.append("same_train_overlap")
        if single:
            codes.append("partial_occupancy")
        if short:
            codes.append("partial_witness")
        return CheckResult("capacity", "CONFLICT", tuple(codes), proof,
                           f"同时占用峰值 {tpeak} 超过容量 {cap.value:g}"
                           f"（按列车计，容量来源 {cap.source}）")
    if same:
        a, b, lo, hi = same[0]
        where = (f"[{lo:g},{hi:g}) 上重叠" if hi > lo else f"{lo:g} 这一刻重合")
        return CheckResult(
            "capacity", "NOT_APPLICABLE", ("same_train_overlap",), proof,
            f"{_seg_label(a)} 与 {_seg_label(b)} 在 {where}：同一列车不可能同时占两处，"
            f"库里的占用数据可能写错了；按列车算峰值 {tpeak} 未超过容量 {cap.value:g}，"
            f"但这份数据不该用来下结论",
            missing=(_slot("window_fix", _base(a),
                           f"{_base(a)} 的占用窗正确起止时刻（现在两段重叠）",
                           label=section),))
    if short:
        return _short_windows(section, known_trains, len(iv), "capacity")
    codes = ("partial_occupancy",) if single else ()
    return CheckResult("capacity", "ENTAILED", codes, proof,
                       f"同时占用峰值 {tpeak} 未超过容量 {cap.value:g}"
                       f"（按列车计，容量来源 {cap.source}）")


def check_gap_kb(store, *, section: str | None, min_gap: float | None = None,
                 text_value: float | None = None,
                 direction_aware: bool = False,
                 threshold_policy: str = "refuse",
                 as_of: float | None = None, agent: str | None = None,
                 windows: dict | None = None,
                 sole_train: bool = False,
                 known_trains: int | None = None) -> CheckResult:
    """最小间隔检查（KB 路径）：相邻占用段之间的空隙 vs 规定间隔。违规记 `REFUTED`。

    N17 的语义约定（D-25）：**同车分段之间不计间隔违规**。一列车占用 `[10,20)` 与
    `[20,30)` 是连续作业，不是"两列车挨太近"；把自车相邻段当成违规会制造假报警。

    N18（D-26）：比较范围从"按起点排序后的相邻段"改成**全部跨车段对**。排序相邻的近似
    在嵌套时漏判——`A[10,30)`、`B[12,14)`、`C[16,18)` 里 A 与 C 从不"相邻"，
    于是 A 把整个区间占着、C 却判成没挨太近。

    N31（D-39）：`as_of` / `agent` 只用于**裁剪可见事实**（那一刻我们还不知道的占用窗、
    越权的事实不看），**不改变比较范围**——间隔是序列性质，不是瞬时性质。
    这与容量不同（容量可以问"此刻几列"），所以这里不提供"某时刻的间隔"，只在 proof
    里记下 `as_of` 以免被误当成瞬时判断。
    """
    if as_of is not None and windows is not None:
        # 间隔是序列性质（N31），本来就不看某一刻；加了时刻还要按题面窗算，本层没做。
        return CheckResult(
            "gap", "NOT_APPLICABLE", ("unsupported_mix",), {},
            "题面写了占用窗、又指定了判定时刻：本间隔按序列性质算，不看某一刻；"
            "请去掉时刻再问")
    if agent is not None or (as_of is not None and windows is None):
        from ..knowledge.view import knowledge_view

        store = knowledge_view(store, agent=agent, as_of=as_of).store

    if windows:
        if section is None:
            return CheckResult(
                "gap", "NOT_APPLICABLE", ("unbound",), {},
                "题面写了占用窗，但没说这些窗属于哪个区段；间隔是每区段约束，必须指定区段",
                missing=(_slot("section", None, "这些占用窗属于哪一个区段"),))
        segs = _segments_from_question(windows, section)
        bad = None
    else:
        segs, bad = _precheck(store, section, sole_train=sole_train,
                             known_trains=known_trains)
    if bad is not None:
        return CheckResult("gap", bad.status, bad.codes, bad.proof, bad.note,
                       missing=bad.missing)
    need = resolve_min_gap(store, section, explicit=min_gap, text_value=text_value,
                           on_conflict=threshold_policy)
    if not need.known:
        codes = ("threshold_conflict",) if need.source == "conflict" else ("unbound",)
        return CheckResult("gap", "NOT_APPLICABLE", codes,
                           {"section": section, "min_gap": None,
                            "min_gap_source": need.source, "why": need.note},
                           f"最小间隔{'取值冲突' if need.source == 'conflict' else '来源不明'}"
                           f"：{need.note}；不得凭空假定间隔",
                           missing=(_slot("min_gap", section,
                                          f"{section} 区段的最小间隔（时间单位）"),))
    gap_value = need.value
    seq = sorted(segs, key=lambda s: (s.start, s.end))
    proof_extra = {"direction_aware": direction_aware}
    if direction_aware and windows:
        return CheckResult(
            "gap", "NOT_APPLICABLE", ("direction_unknown",),
            {"min_gap": gap_value, "min_gap_source": need.source, "section": section,
             "occupancy_source": "question", "question_train": sorted(windows)},
            "按方向比间隔要给每段的方向，但题面的占用窗没写方向；不猜方向、也不混算双向",
            missing=tuple(_slot("direction", section,
                                f"{_seg_label(k)}属于上行还是下行",
                                label=f"{section} 区段的 {_seg_label(k)}",
                                train=k)
                          for k in sorted(windows)))
    if direction_aware:
        by_dir, unknown = _dir.classify(store, seq)
        if unknown["missing"] or unknown["malformed"]:
            codes = tuple(c for c, hit in (("direction_unknown", unknown["missing"]),
                                           ("direction_malformed", unknown["malformed"]))
                          if hit)
            return CheckResult(
                "gap", "NOT_APPLICABLE", codes,
                {"violations": [], "min_gap": gap_value,
                 "min_gap_source": need.source, "min_gap_note": need.note,
                 "compared": 0, "segments": [s.as_dict() for s in seq],
                 "section": section, "source": "kb", "pairing": "per-direction",
                 "direction_aware": True,
                 "missing_direction": [s.label for s in unknown["missing"]],
                 "malformed_direction": [s.label for s in unknown["malformed"]]},
                "按方向比间隔，但有段方向未知（"
                + "、".join(_seg_label(s.label) for s in
                           list(unknown["missing"]) + list(unknown["malformed"]))
                + "）；不猜方向、也不混算双向",
                missing=tuple(_slot("direction", section,
                                    f"{_seg_label(s.label)}属于上行还是下行",
                                    label=f"{section} 区段的 {_seg_label(s.label)}",
                                    train=s.train)
                              for s in list(unknown["missing"]) + list(unknown["malformed"])))
        proof_extra.update({"pairing": "per-direction（复线假设）",
                            "assumption": "per-direction（复线假设）",
                            "by_direction": {d: len(v) for d, v in by_dir.items()}})
        # 逐方向比较：不同方向在复线上互不干扰
        groups = [sorted(v, key=lambda s: (s.start, s.end)) for v in by_dir.values()]
    else:
        groups = [seq]
    violations, compared = [], 0
    # N33（D-41）：余量 = 实际 − 要求，保留符号。`None` 表示"没有可比的对"，不是 0。
    min_slack, tightest = None, None
    for group in groups:
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if a.train == b.train:
                    continue          # 同车分段：连续作业，不算间隔违规（D-25）
                compared += 1
                # 谁在前谁在后不重要：取"后者起点 - 前者终点"，交叠时自然为负
                if b.start >= a.start:
                    actual = b.start - a.end
                else:
                    actual = a.start - b.end
                actual = round(actual, 6)
                slack = round(actual - gap_value, 6)
                if min_slack is None or slack < min_slack:
                    min_slack, tightest = slack, [a.label, b.label, actual]
                if actual < gap_value - EPS:
                    violations.append([a.label, b.label, actual, gap_value])
    proof = {"violations": violations, "min_gap": gap_value,
             "min_gap_source": need.source, "min_gap_note": need.note,
             "compared": compared,
             "min_slack": min_slack, "tightest": tightest,
             "segments": [s.as_dict() for s in seq], "section": section,
             "source": "kb",
             "occupancy_source": "question" if windows else "kb",
             "pairing": "all-cross-train", **proof_extra}
    if as_of is not None:
        proof["as_of"] = as_of
        proof["as_of_scope"] = "可见性裁剪，不改变比较范围（间隔是序列性质）"
    single = len(seq) == 1
    if single:
        proof.update({"occupancy_count": 1, "sole_train": True,
                      "sole_train_source": "user"})
    # N51（D-64）：同一列车两段重叠 → 「每列车是一段连续占用」的前提不成立
    _ivmap = {s.label: Interval(s.start, s.end, lc=True, rc=False, src="convention")
              for s in seq}
    # N56（D-71）：接触事实与文本路径同一张图——真实交叠长度从这里取，
    # 不再用「间隔的负值」冒充（包含关系下差得很远）
    con = contacts(_ivmap)
    same = list(con.same)
    if same:
        proof["same_train_overlap"] = [list(x) for x in same]
    if con.pairs:
        proof["pairs"] = [list(x) for x in con.pairs]
    if con.touches:
        proof["touches"] = [list(x) for x in con.touches]
    short = _fill_known(proof, known_trains, len(seq))
    if violations:
        codes = ["space"]
        if same:
            codes.append("same_train_overlap")
        if short:
            codes.append("partial_witness")
        # N52（D-66）：与文本路径同一套分类，同一题两条路说的话要一样
        ov = [v for v in violations if v[2] < -EPS]
        tg = [v for v in violations if v[2] >= -EPS]
        if ov:
            proof["overlaps"] = ov
        if tg:
            proof["tight"] = tg
        where = f"（{'按方向' if direction_aware else '全跨车对'}，间隔来源 {need.source}）"
        return CheckResult("gap", "REFUTED", tuple(codes), proof,
                           gap_note(ov, tg, gap_value, where, contact=con))
    if short:
        return _short_windows(section, known_trains, len(seq), "gap")
    # N51（D-64）：跨车都没违规，但同车两段重叠——不能说「均满足」
    if same:
        a, b, lo, hi = same[0]
        where = (f"[{lo:g},{hi:g}) 上重叠" if hi > lo else f"{lo:g} 这一刻重合")
        return CheckResult(
            "gap", "NOT_APPLICABLE", ("same_train_overlap",), proof,
            f"{_seg_label(a)} 与 {_seg_label(b)} 在 {where}：同一列车不可能同时占两处，"
            f"库里的占用数据可能写错了；已比较的 {compared} 对跨车占用未发现间隔不足，"
            f"但这份数据不该用来下结论",
            missing=(_slot("window_fix", _base(a),
                           f"{_base(a)} 的占用窗正确起止时刻（现在两段重叠）",
                           label=section),))
    if compared == 0:
        # N33：一对都没比，就别写"均满足"——那是空真，读起来像真的查过了。
        codes = ("partial_occupancy",) if single else ()
        return CheckResult("gap", "ENTAILED", codes, proof,
                           f"0 对跨车占用可比（同车分段不计间隔），未作比较"
                           f"（间隔 {gap_value:g}，来源 {need.source}）")
    return CheckResult("gap", "ENTAILED", (), proof,
                       f"{compared} 对跨车占用均满足间隔 {gap_value:g}"
                       f"（{'按方向' if direction_aware else '全跨车对'}，间隔来源 {need.source}）")
