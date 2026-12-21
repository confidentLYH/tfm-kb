"""端到端入口：一句中文 → 编译 → 守门 / 数值 → 解释或拒答。
文本 → [numeric?] → solve+verify → 解释 → [compile] → claims → Gate.decide → 解释/澄清/拒答。
有界修复只做一次：把本轮已编译事实并入工作知识库后重判；不放宽规则、不换说法兜底。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace as _dc_replace
from typing import Any

from ..check import (CheckResult, check_capacity_kb, check_gap_kb, check_speed_kb,
                     check_text, occupancy_windows)
from ..check.core import _windows as _scan_windows
from ..check.core import (_first_train, _sec_label, _slot, _sole_train,
                          _train_count, _window_ask)
from ..check.segments import (CAP_VALUE_RE, GAP_VALUE_RE, cap_vague, gap_vague,
                              gap_vague_note)
from ..compile import compile_text, section_id, to_tsrl
from ..gate import Gate
from ..knowledge import direction as _dir
from ..numeric import solve, verify
from ..tsrl import parse as tsrl_parse
from .direction_text import (  # N63（D-78）：口径词与过滤器读法搬出去了，answer.py 已到 800 行
    _DIR_RE, _DOUBLE_NEG_RE, _NEG_SCOPE_RE, _SCOPE_CLAUSE_RE, _SCOPE_WORDS,
    direction_filter, direction_filter_detail, filter_unclear)
from .filter_notes import (annotate_filter as _annotate_filter,
                           annotate_filter_singleton as _annotate_filter_singleton,
                           empty_filter as _empty_filter)
from .policy import action_for, reasons_for
from .render import (render_check, render_decision, render_numeric, render_questions, render_refusal, render_slots)
from .timeparse import is_question, parse_time

#: 结构题里抽取外部参数的正则。N55（D-70）：直接用 `check/segments.py` 的那两条。
#: 以前这里各写一条更窄的（`间隔\s*(\d+)`），结果「间隔是 3」「间隔不少于 3」在题面写窗时
#: 能判、靠库里的窗时判不了，还怪用户「没给」。
_CAP_RE = CAP_VALUE_RE
_GAP_RE = GAP_VALUE_RE


def _filter_windows(store, section, want):
    """把不属于 `want` 方向的占用窗从快照里剔掉（N62 / D-77）。

    返回 `(过滤后的库, 留下的列车, 剔掉的列车, 缺方向的列车)`。缺方向的**不猜**：
    返回给调用方去问，因为「这条窗该不该留」取决于它属于哪个方向。
    """
    from ..knowledge import FactStore
    from ..knowledge import direction as _d
    from ..knowledge.windows import label as _lbl, read_windows

    kept: list[str] = []
    dropped: list[str] = []
    missing: list[str] = []
    for w in read_windows(store, section):
        got = _d.direction_of(store, w.train, section)
        if got is None:
            if w.train not in missing:
                missing.append(w.train)
        elif got == want:
            if w.train not in kept:
                kept.append(w.train)
        elif w.train not in dropped:
            dropped.append(w.train)

    fresh = FactStore()
    for fact in store.facts():
        atom = fact.atom
        if atom.name == "Occupancy" and len(atom.args) == 4 and _lbl(atom.args[1]) == section:
            train = _lbl(atom.args[0])
            if train in missing:
                continue          # 缺方向的先不放进过滤后的库：等问到再算
            if _d.direction_of(store, train, section) != want:
                continue
        fresh.add(fact)
    return fresh, kept, dropped, missing








def strip_scope(text: str) -> str:
    """把题面里的口径说法整段删掉，收干净标点（N60 / D-75）。

    只给补全层用：口径自相矛盾时，用户答「按方向 / 不按方向」，我们得先把两个口径都摘掉，
    再把他选的那一个写回去——直接把新口径追加在后面，题面里仍然两个都在，会二次冲突。
    """
    out = _SCOPE_CLAUSE_RE.sub("", text)
    out = re.sub(r"[，,]\s*(?=[，,。；])", "", out)
    return out.strip(" ，,、")


def direction_scope(text: str) -> str:
    """题面要按哪种口径算容量/间隔（N60 / D-75）。

    返回值是五值闭集：

    - `per_direction`：说了「按方向」且**没被否定** → 按上下行分开计；
    - `merged_explicit`：说了「不按方向」这类 → 按合并计，但要在证据里留痕；
    - `conflict`：同一句里既有肯定又有否定（「按方向计，不按方向计」）→ 拒判，不替用户选；
    - `ambiguous`：口径词前有**两层否定**（「不能不按方向」）→ 不敢断，去问（N61 / D-76）；
    - `default`：没提口径 → 按合并计（与一直以来的默认一致）。

    只认词表：词表外的说法（「方向就不看了」）落到 `default`，结论碰巧对，但不是「读懂了」。
    """
    heads = [m.span() for m in _DIR_RE.finditer(text)]
    if not heads:
        return "default"
    if _DOUBLE_NEG_RE.search(text):
        # 两层否定先于一切：既不能当肯定（可能是强调），也不能当否定（字面是「必须」）
        return "ambiguous"
    negs = [m.span() for m in _NEG_SCOPE_RE.finditer(text)]
    if not heads:
        return "default"
    positive = [s for s in heads if not any(a <= s[0] < b for a, b in negs)]
    if positive and negs:
        return "conflict"
    return "per_direction" if positive else "merged_explicit"
#: 题面里的列车号与速度/限速（仅用于判断"题面是否已给全"，取值交给 check/speed.py）
_TRAIN_RE = re.compile(r"(T\d+)")
_TEXT_SPEED_RE = re.compile(r"速度(?:记为|为|是)?\s*(\d+(?:\.\d+)?)\s*(m/s|米/秒|km/h)?")
_TEXT_LIMIT_RE = re.compile(r"限速\s*(\d+(?:\.\d+)?)")


@dataclass(frozen=True)
class Answer:
    action: str                      # explain / clarify / refuse / parse
    text: str
    verdict: str | None = None
    value: float | None = None
    codes: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()
    route: str = "compile"           # numeric / gate / compile
    attempts: int = 0
    trace: tuple[str, ...] = field(default_factory=tuple)
    #: N35（D-43）：机器可读的检查细节。散文给不出去的"比了哪几条、余量多少、来源何处"
    #: 全在这里，供上游大模型直接取用；文本与 detail 由同一次检查产出，不允许各写一份。
    detail: dict = field(default_factory=dict)
    #: N46（D-59）：澄清时"要问哪几格"。`detail` 只覆盖 `route=check`（D-43），
    #: 而编译路径的澄清同样需要给出槽位——两者走不同字段，谁也不冒充谁。
    slots: tuple[dict, ...] = ()
    #: N74（D-89）：应答模式与答案等级。以前只有一种模式（判定），所以这两个字段
    #: 隐含在 `route` 里；现在释义题也走 `answer()`，必须显式标出「这是哪一类回答、
    #: 可信到什么程度」，否则前端无法把"引文"和"判定"分开显示。
    #: mode ∈ definition / judgement；grade ∈ A 可核对｜B 可复算｜C 可校准｜D 只说缺口｜P 项目定义。
    mode: str | None = None
    grade: str | None = None

    @property
    def ok(self) -> bool:
        return self.action == "explain"


def _v(verdict) -> str:
    """`Verdict` 是 `str` 子类，`str()` 会给出 "Verdict.X"，取 `.value`。"""
    return str(getattr(verdict, "value", verdict))


def _claim_goal(claim: tuple) -> str:
    pred, *args = claim
    return f"{pred}({', '.join(str(a) for a in args)})"


#: 这些诊断不许靠"并入本轮陈述"来消除——那是让说话人给自己发许可证
_NO_REPAIR_CODES = frozenset({"permission", "time", "numeric", "space"})


def _norm(s: str) -> str:
    return "".join(str(s).split())


def _self_justifying(compiled, goal_text: str) -> bool:
    """本轮陈述里是否已经断言了待判命题本身（自证）。"""
    goal = _norm(goal_text)
    return any(_norm(f) == goal for f in compiled.facts)


def _is_derived(rules, pred: str) -> bool:
    """`pred` 是否是某条规则的头部（"推出来的"，而不是"记下来的"）。

    这条判断决定"自证"要不要拦：`Occupies(T1,…)` 是输入事实，说话人报告它
    就是提供证据；`MustStop(T1)` 是规则头，说话人断言它只是重复结论，
    拿它自己给自己作证就是循环论证。
    """
    try:
        rules_list = list(rules.ordered())
    except Exception:  # 无规则库时无法判定，保守当作"不可推"
        return False
    for r in rules_list:
        head = getattr(r, "head", None)
        name = getattr(head, "name", None) or getattr(getattr(head, "atom", None), "name", None)
        if name == pred:
            return True
    return False


def _facts_of(compiled) -> tuple[str, ...]:
    if not compiled.facts:
        return ()
    return tuple(f.text for f in _load_facts(compiled).facts())


def _load_facts(compiled):
    from ..knowledge import FactStore

    return FactStore.load(tsrl_parse(to_tsrl(compiled)), source="utterance")


from .numeric_route import answer_numeric as _answer_numeric

def _question_windows(text: str) -> dict:
    """题面里写了、且能参与算术的占用窗（N45 / D-58）。

    只要 `normal` 与 `point` 两种形态：空窗、写反的窗不能算峰值。
    """
    return {name: iv for name, iv, regime in _scan_windows(text)
            if regime in ("normal", "point")}


def _has_broken_window(text: str) -> bool:
    """题面里有没有空窗 / 写反的窗。

    有的话**不能接管**：接管就等于只拿好窗去算，把坏窗悄悄丢掉——正是 N40 修掉的
    那个 bug。坏窗的报法在 `check_text` 那条路（`empty_window` / `inverted`）。
    """
    return any(regime in ("empty", "inverted") for _, _, regime in _scan_windows(text))


def _annotate_scope_negated(res):
    """题面明说「不按方向」：结论照旧按合并算，但这句话必须留在证据里（N60 / D-75）。

    `default`（压根没提口径）不写这条——只有用户**特意说了**不分开，才需要说明
    「我们确实按合并算的」，否则就成了替默认口径邀功。
    """
    proof = dict(res.proof or {})
    proof["direction_scope"] = "merged_explicit"
    note = ((res.note or "").rstrip("。；") + "；" if res.note else "") + \
        "题面说了不按方向，本次按上下行合并计（不套用复线假设）"
    return _dc_replace(res, proof=proof, note=note)


def _annotate_kb_disagreement(res, store, section, qwin):
    """题面窗与库窗写法不同时，把库里的写法补进证据与说明（N45 / D-58）。

    只加提示，不改结论——结论按题面算，这是 `windows=` 已经决定的事。
    """
    from ..knowledge.windows import segments as _segs

    kb = {(s.train, round(s.start, 6), round(s.end, 6)) for s in _segs(store, section)}
    q = {(n, round(iv.lo, 6), round(iv.hi, 6)) for n, iv in qwin.items()}
    if kb == q:
        return res
    said = "、".join(f"{n} {lo:g}–{hi:g}" for n, lo, hi in sorted(kb))
    proof = dict(res.proof or {})
    proof["kb_windows"] = [{"train": n, "from": lo, "to": hi} for n, lo, hi in sorted(kb)]
    if not res.conclusive:
        # 拒判时别说「本次按题面判定」——本次根本没判。只把库里的写法留在证据里。
        return _dc_replace(res, proof=proof)
    note = ((res.note or "").rstrip("。；") + "；"
            if res.note else "") + f"库里记的是 {said}，与题面不同，本次按题面判定"
    return _dc_replace(res, codes=tuple(res.codes) + ("kb_disagrees",),
                       proof=proof, note=note)


def _kb_check(text: str, store, kind: str, *, as_of: float | None = None,
              agent: str | None = None):
    """容量/间隔题优先走知识库（N13 的 `check_*_kb`）。

    返回 `None` 表示"这条题不归 KB 管"（没写区段、库里没有该区段的占用窗、或题面没给
    容量/间隔值），此时调用方回落文本路径。**一旦库里有该区段的窗，就以库为准**——
    库里说"止未知（open）"就答未知，不允许再用题面里的区间把它绕过去。
    """
    if kind == "speed_unit":
        # N28（D-36）：超速题先走 KB 分支。它不要求题面写区段、也不要求有占用窗
        # （限速可能挂在列车上），所以必须放在下面两道前置闸之外。
        return _kb_speed(text, store, as_of=as_of, agent=agent)

    sec = section_id(text)
    if sec is None:
        return None
    if not occupancy_windows(store, sec):
        return None
    # N57（D-72）：题面说了「按方向」才按方向计。这选的是**口径**，不是**方向**——
    # 具体哪一列车走哪个方向仍只从库里读，读不到就拒判（N20 的立场不变）。
    # 以前这个开关只有程序调用者能给，自然语言入口根本按不到它：
    # 「BC 区段容量 2，按方向计」与「不按方向」得到一模一样的结论。
    # N60（D-75）：口径从「有没有词」升级为「要哪一种」。否定式与自相矛盾都在这里分叉，
    # 以前「不按方向」会命中「按方向」，把合并峰值 3 说成按方向峰值 2。
    scope = direction_scope(text)
    if scope in ("conflict", "ambiguous"):
        # N60（D-75）：口径矛盾是「不清楚」，不是「不该答」——按 N38 的规矩必须给出可答的槽位。
        # 回答「按方向 / 不按方向」之后由补全层改写题面口径再重判（`dialog._supply_scope`）。
        # N61（D-76）：两层否定（「不能不按方向」）同样只是「读不准」，不是矛盾，同一个槽位问一句。
        if scope == "conflict":
            code = "direction_scope_conflict"
            note = ("题面里既要求「按方向」又要求「不按方向」，两种算法可能给出相反结论；"
                    "请先说明按哪一种（要分开计就说「按方向」，要合并计就别提方向）")
            ask = "这句按「按方向」分开计，还是按「不按方向」合并计？"
        else:
            code = "direction_scope_ambiguous"
            note = ("题面里口径词前面有两层否定（如「不能不按方向」），按字面是「必须按方向」，"
                    "当强调读又成了「不按方向」；两种读法结论相反，不猜——请直接说按哪一种")
            ask = "这句到底按「按方向」分开计，还是按「不按方向」合并计？"
        return CheckResult(kind, "NOT_APPLICABLE", (code,),
                           {"reason": "题面口径读不准", "section": sec,
                            "question": text, "scope": scope},
                           note,
                           missing=(_slot("direction_scope", sec, ask),))
    dir_aware = scope == "per_direction"
    # N62（D-77）：题面要求「只算上行 / 只看下行」时，只把那个方向的车拿来比。
    # 与「按方向」互斥：按方向是两边各算一遍，过滤器是只留一边——同时出现时过滤器优先。
    filt, via = direction_filter_detail(text)
    kept: list[str] = []
    dropped: list[str] = []
    if via == "conflict":
        # N63（D-78）：一句说只算上行、另一句说不把上行算进来，两句相反。
        # 不替用户选，也不假装没看见——两个选项摆出来问一句。
        return CheckResult(
            kind, "NOT_APPLICABLE", ("direction_filter_conflict",),
            {"reason": "题面同时说只算一侧、又不算这一侧", "section": sec,
             "question": text},
            "题面里「只算某一边」和「不算某一边」指向相反：按前者算和按后者算，结论会相反；"
            "不替你选，请直接说保留哪一边",
            missing=(_slot("direction_filter", sec,
                           "这句到底只算上行，还是只算下行？"),))
    # N64（D-79）：题面像要剔除某一侧（「先不管」「放一边」「忽略」），可方向读不出来。
    # 以前这种说法一个字都不命中，悄悄退回合并——三车重叠的峰值 3 被判成超容量（假违规）。
    # 现在不猜也不沉默：明确说「我没读准」，问一句。槽位仍 `direction_filter`（能问不能补）。
    unclear = filter_unclear(text)
    if unclear:
        return CheckResult(
            kind, "NOT_APPLICABLE", ("direction_filter_unclear",),
            {"reason": "题面提到要剔除某方向，但读不出是哪一个", "section": sec,
             "question": text, "direction_filter_unclear": True,
             "direction_filter_hint": unclear},
            f"题面里有「{unclear}」，也提到了方向，可我看不出你要剔除的是上行还是下行；"
            "不替你挑，也不假装没看见",
            missing=(_slot("direction_filter", sec,
                           "要剔除的是上行还是下行（还是两侧都算）？"),))
    if filt:
        dir_aware = False
        _, kept, dropped, missing_dir = _filter_windows(store, sec, filt)
        if missing_dir:
            name = "上行" if filt == "up" else "下行"
            return CheckResult(
                kind, "NOT_APPLICABLE", ("direction_unknown",),
                {"reason": "只算一个方向，但有列车没写方向", "section": sec,
                 "question": text, "direction_filter": filt,
                 "missing_direction": list(missing_dir)},
                f"题面要求只算{name}，可库里这几列车没写方向："
                + "、".join(missing_dir) + "；不知道它属于哪一边，就没法决定该不该剔掉",
                missing=tuple(_slot("direction", sec,
                                    f"{t} 在 {sec} 属于上行还是下行",
                                    label=f"{sec} 区段的 {t}", train=t)
                              for t in missing_dir))
    # N45（D-58）：题面自己写了窗，就以题面为准。库窗不带开闭、且可能是旧的，
    # 用户问的是他写的那组数据。库里写法不同时由 `_annotate_kb_disagreement` 说出来。
    if _has_broken_window(text):
        return None          # 坏窗由 N44 的文本路径报，不拿库把问题遮过去
    qwin = _question_windows(text) or None
    if filt and qwin:
        # 题面窗也没写方向：同样要问，问到之后才按方向剔
        unknown = [t for t in qwin if _dir.direction_of(store, t, sec) is None]
        if unknown:
            name = "上行" if filt == "up" else "下行"
            return CheckResult(
                kind, "NOT_APPLICABLE", ("direction_unknown",),
                {"reason": "只算一个方向，但题面窗没写方向", "section": sec,
                 "question": text, "direction_filter": filt,
                 "question_train": sorted(unknown)},
                f"题面要求只算{name}，但题面的占用窗只写了车名与起止，"
                "没说这几列车走哪个方向；不猜",
                missing=tuple(_slot("direction", sec, f"{t} 属于上行还是下行",
                                    label=f"{sec} 区段的 {t}", train=t)
                              for t in sorted(unknown)))
        asked = tuple(sorted(qwin))
        qwin = {t: v for t, v in qwin.items()
                if _dir.direction_of(store, t, sec) == filt} or None
        if qwin is None:
            # N68（D-83）：题面窗被剔空，也要说清是哪几条被剔的
            return _empty_filter(kind, sec, text, filt, dropped=asked,
                                 via=via or "only", from_question=True)
    if filt and not qwin:
        store, kept, dropped, _ = _filter_windows(store, sec, filt)
        if not kept:
            return _empty_filter(kind, sec, text, filt, dropped=dropped,
                                 via=via or "only")
    if kind == "capacity":
        m = _CAP_RE.search(text)
        # N54（D-69）：`容量 1 左右` 能匹配上「容量 1」，库照 1 算完判 `CONFLICT`——
        # 一句话里没说准的数被当成了准数，而且错在「多说了话」（判了超容量）。
        span, vague = cap_vague(text, m)
        if vague:
            return CheckResult("capacity", "NOT_APPLICABLE", ("vague_threshold",),
                               {"reason": "阈值是模糊说法", "vague": vague,
                                "threshold_text": span, "section": sec,
                                "source": "question"},
                               gap_vague_note(span, vague),
                               missing=(_slot("capacity", sec, f"{span} 的确切数值"),))
        res = check_capacity_kb(store, section=sec,
                               text_value=int(m.group(1)) if m else None,
                               as_of=as_of, agent=agent, windows=qwin,
                               sole_train=_sole_train(text),
                               known_trains=_train_count(text),
                               direction_aware=dir_aware)
        # 题面没给值、库里也没值 → 仍按"不归 KB 管"退回文本路径（N19 保持原行为）
        if not m and res.status == "NOT_APPLICABLE" and "unbound" in res.codes:
            return None
        if scope == "merged_explicit":
            res = _annotate_scope_negated(res)
        if filt:
            res = _annotate_filter(res, filt, kept, dropped,
                                       also_scope=(scope == "per_direction"), via=via or "only")
            res = _annotate_filter_singleton(res, filt, kept, dropped, via=via or "only")
        if qwin:
            res = _annotate_kb_disagreement(res, store, sec, qwin)
        return res
    if kind == "gap":
        m = _GAP_RE.search(text)
        # N54（D-69）：库路径的坑——`check_text` 已经拒判的模糊阈值，`_kb_check` 又用
        # `_GAP_RE` 把「约 3」「3 分钟左右」里的 3 抠出来喂给库，于是把 `NOT_APPLICABLE`
        # 覆盖成 `ENTAILED`。题面说不清阈值，库里有多少窗都不能把它变成可判。
        span, vague = gap_vague(text, m)
        if vague:
            return CheckResult("gap", "NOT_APPLICABLE", ("vague_threshold",),
                               {"reason": "阈值是模糊说法", "vague": vague,
                                "threshold_text": span, "section": sec,
                                "source": "question"},
                               gap_vague_note(span, vague),
                               missing=(_slot("min_gap", sec, f"{span} 的确切数值"),))
        res = check_gap_kb(store, section=sec,
                           text_value=float(m.group(1)) if m else None,
                           as_of=as_of, agent=agent, windows=qwin,
                           sole_train=_sole_train(text),
                           known_trains=_train_count(text),
                           direction_aware=dir_aware)
        if not m and res.status == "NOT_APPLICABLE" and "unbound" in res.codes:
            return None
        if scope == "merged_explicit":
            res = _annotate_scope_negated(res)
        if filt:
            res = _annotate_filter(res, filt, kept, dropped,
                                       also_scope=(scope == "per_direction"), via=via or "only")
            res = _annotate_filter_singleton(res, filt, kept, dropped, via=via or "only")
        if qwin:
            res = _annotate_kb_disagreement(res, store, sec, qwin)
        return res
    return None


def _kb_speed(text: str, store, *, as_of: float | None = None,
              agent: str | None = None):
    """超速题的 KB 分支（N28 / D-36）。

    三道闸，缺一即退回文本路径：

    1. 题面得点名是哪台车（否则不知道查谁）；
    2. 题面**不能同时**给出速度和限速（给了就够用，切库只会引入无谓冲突）；
    3. 库给不出任何有用信息、且没有封闭声明（否则"缺限速"和"确无限速"会被混为一谈）。
    """
    train = _TRAIN_RE.search(text)
    if train is None:
        return None
    if _TEXT_SPEED_RE.search(text) and _TEXT_LIMIT_RE.search(text):
        return None
    res = check_speed_kb(
        store, train=train.group(1), section=section_id(text),
        text_speed=_text_speed_of(text), text_limit=_text_limit_of(text),
        speed_unit=_text_speed_unit_of(text),
        as_of=as_of, agent=agent,
    )
    if (res.status == "NOT_APPLICABLE" and "unbound" in res.codes
            and not res.proof.get("closed")):
        return None
    return res


def _text_speed_of(text: str) -> float | None:
    """题面速度（统一换算成 km/h）。没写或写法不认识就返回 None，不做猜测。"""
    m = _TEXT_SPEED_RE.search(text)
    if not m:
        return None
    value = float(m.group(1))
    unit = m.group(2) or "km/h"
    from ..numeric.units import speed_to_kmh

    return round(speed_to_kmh(value, unit), 6)


def _text_speed_unit_of(text: str) -> str | None:
    """题面那个速度值的单位**是否写明了**（N39 / D-50）。

    题面写了 `m/s` 或 `km/h` → 返回 `"km/h"`，因为 `_text_speed_of` 已经换算过，
    交给检查层的值确实是 km/h；题面只写了个数 → `None`，让检查层去审口径，
    不要在这里补一个默认值——那正是"把默认冒充事实"。
    """
    m = _TEXT_SPEED_RE.search(text)
    if not m or m.group(2) is None:
        return None
    return "km/h"


def _text_limit_of(text: str) -> float | None:
    m = _TEXT_LIMIT_RE.search(text)
    return float(m.group(1)) if m else None


def _fallback_slot(text: str, res) -> dict | None:
    """澄清却列不出槽位时的兜底（N46 / D-59 / R6）。

    `clarify=[]` 对上游等于"没得问"，而正文却在说"还需要占用起始时刻"——两者不一致。
    这里从题面抽出车名与区段，问**一条**占用窗（不是两条）：用户手上有什么就问什么。
    """
    if getattr(res, "kind", None) not in ("capacity", "gap", "occupy"):
        return None
    tid = _first_train(text)
    label = _sec_label(text)
    if tid is None and label is None:
        return None
    who = label or "该区段"
    return {"slot": "window_fix", "target": tid,
            "ask": _window_ask(tid, label), "label": label}


def _detail_of(res) -> dict:
    """把 `CheckResult` 摊成机器可读的 dict（N35 / D-43）。

    文本给人和大模型看，`detail` 给程序看。两者出自同一个 `res`，所以不会互相矛盾——
    这正是"不能各写一份"的意思。
    """
    out = {"kind": res.kind, "status": _v(res.status),
           "codes": [_v(c) for c in res.codes], "note": res.note,
           "proof": dict(res.proof or {})}
    if res.missing:
        out["missing"] = [dict(m) for m in res.missing]
    return out


def _answer_check(text: str, *, store=None, as_of: float | None = None,
                  agent: str | None = None, as_of_note: str | None = None) -> Answer | None:
    """结构约束题（容量/间隔/拓扑/单位）走 N8 检查器，不绕到编译器里去猜。

    N14：容量/间隔两条优先读知识库（`Occupancy/4`），KB 不适用时才回落题面正则。
    """
    r = check_text(text)
    if r.kind == "none":
        return None
    trace = [f"check:kind={r.kind}"]
    if as_of is not None:
        # 把"时刻从哪来"写进 trace：题面读出的要让复核者看得见，不能只信数字
        trace.append(as_of_note or f"time:as_of={as_of:g}")
    kb = _kb_check(text, store, r.kind, as_of=as_of, agent=agent) \
        if store is not None else None
    if kb is not None:
        r = kb
        trace.append("check:source=kb")
    else:
        trace.append("check:source=text")
    if not r.conclusive:
        act = action_for(r.codes)
        if act == "clarify":
            # N38（D-47）：优先按槽位问——"BC 区段的容量上限"比"容量取值、区间或区段集合"
            # 可回答得多。没有槽位时才退回通用清单。
            if r.missing:
                return Answer("clarify", render_slots(r.missing, context=r.note),
                              r.status, None, r.codes, (), "check", 0, tuple(trace),
                              _detail_of(r))
            # 能说清"缺什么"就说清：KB 路径的 note 明确写了哪条窗端点未知
            # N46（D-59）：能问出一格就一定要问出来。空列表等于让上游自己猜。
            slot = _fallback_slot(text, r)
            if slot is not None:
                r = _dc_replace(r, missing=(slot,))
                return Answer("clarify", render_slots(r.missing, context=r.note),
                              r.status, None, r.codes, (), "check", 0, tuple(trace),
                              _detail_of(r))
            ask = [r.note] if (r.note and "check:source=kb" in trace) else [
                "容量取值、占用区间（含开闭）或已知区段集合"]
            return Answer("clarify", render_questions(ask, context=r.note),
                          r.status, None, r.codes, (), "check", 0, tuple(trace),
                          _detail_of(r))
        return Answer("refuse", render_refusal(r.codes, what=r.kind), r.status, None,
                      r.codes, (), "check", 0, tuple(trace), _detail_of(r))
    return Answer("explain", render_check(r), r.status, r.value, r.codes,
                  tuple(f"{k}={v}" for k, v in r.proof.items()), "check", 0, tuple(trace),
                  _detail_of(r))


def _answer_once(text: str, *, store=None, rules=None, ontology=None, as_of: float | None = None,
                 agent: str | None = None, allow_repair: bool = True) -> Answer:
    """一条路走到底：数值 → 结构检查 → 编译 → 守门；不做问法归一（那是外层的事）。"""
    as_of_note: str | None = None
    if as_of is None and is_question(text):
        tp = parse_time(text)
        if tp is not None:
            as_of = tp.hour
            as_of_note = f"time:as_of={tp.hour:g}（题面「{tp.source}」）"

    num = _answer_numeric(text)
    if num is not None:
        # 数值层"看不懂"不等于题不成立：一句"相邻占用至少间隔 2 个时间单位……是否满足
        # 最小间隔"会被它当成缺参的换算题（N14 实测），其实归结构检查管。所以数值层若
        # 只是要求澄清，先让结构层表态；结构层能给出结论或来自知识库的追问，就用它。
        if not (num.verdict == "NOT_APPLICABLE" and num.action == "clarify"):
            return num
        chk = _answer_check(text, store=store, as_of=as_of, agent=agent,
                            as_of_note=as_of_note)
        if chk is not None and (chk.action != "clarify"
                                or "check:source=kb" in chk.trace):
            return chk
        return num

    chk = _answer_check(text, store=store, as_of=as_of, agent=agent, as_of_note=as_of_note)
    if chk is not None:
        return chk

    compiled = compile_text(text)
    trace = [f"compile:pattern={compiled.pattern}"]
    if not compiled.expressible:
        act = action_for(compiled.diagnostics)
        if act == "clarify":
            # N46（D-59 / R6）：说"要澄清"就必须给出一格能答的。
            # `occupy` 缺的是窗，能从题面抽出车名/区段就问窗，抽不出才退回通用清单。
            slot = None
            if compiled.pattern == "occupy":
                tid = _first_train(text)
                label = _sec_label(text)
                if tid is not None or label is not None:
                    who = label or "该区段"
                    slot = {"slot": "window_fix", "target": tid,
                            "ask": _window_ask(tid, label), "label": label}
            if slot is not None:
                return Answer("clarify", render_slots([slot], context=compiled.note),
                              compiled.status, None, compiled.diagnostics, (),
                              "compile", 0, tuple(trace), {}, (dict(slot),))
            missing = (["占用起始时刻"] if compiled.pattern == "occupy" else
                       ["列车编号"] if compiled.pattern == "must_stop" else
                       ["可表达的谓词或数值"])
            return Answer("clarify", render_questions(missing, context=compiled.note),
                          compiled.status, None, compiled.diagnostics, (), "compile", 0,
                          tuple(trace))
        return Answer("refuse", render_refusal(compiled.diagnostics, what=compiled.pattern),
                      compiled.status, None, compiled.diagnostics, (), "compile", 0,
                      tuple(trace))

    if store is None or rules is None:
        # 没有知识库就无法核验：只报"解析成什么"，绝不冒充结论
        return Answer("parse", "已解析为：" + "；".join(
            _claim_goal(c) for c in compiled.claims) + "。未接知识库，未做核验。",
            None, None, (), compiled.facts, "compile", 0, tuple(trace))

    # `RuleStore.from_statements` 返回 (store, diagnostics)；直接透传也接受
    if isinstance(rules, tuple):
        rules = rules[0]

    decision = Gate(store, rules, ontology).decide(_claim_goal(compiled.claims[0]),
                                                  as_of=as_of, agent=agent)
    trace.append(f"gate:{_v(decision.verdict)}")

    if decision.verdict in ("ENTAILED", "REFUTED"):
        return Answer("explain", render_decision(decision, store), _v(decision.verdict), None,
                      decision.codes, tuple(decision.used), "gate", 0, tuple(trace))

    # 一次有界修复：把本轮陈述里的事实并入快照，重判
    #
    # 三道闸门，少一道就会自欺：
    #  a. 本轮陈述不能"自证"——`MustStop(T1)` 这类编译产物本身就是待判命题，
    #     并进去再判必然成立，那是循环论证；
    #  b. 权限/时序/数值/值域类失败不许用"并事实"绕过——否则等于让说话人给自己授权；
    #  c. 只做一次。
    goal_text = _claim_goal(compiled.claims[0])
    if allow_repair and compiled.facts:
        if _self_justifying(compiled, goal_text) and _is_derived(rules, compiled.claims[0][0]):
            trace.append("guard:self-justify")
            return Answer("clarify", render_questions(
                ["独立证据（如信号显示、调度命令、设备状态）"],
                context="本轮陈述断言的就是待判命题本身，不能拿它给自己作证。"),
                _v(decision.verdict), None, ("evidence",), (), "gate", 0, tuple(trace))
        if set(decision.codes) & _NO_REPAIR_CODES:
            trace.append("guard:no-repair")

    self_justified = _self_justifying(compiled, goal_text) and _is_derived(
        rules, compiled.claims[0][0])
    if allow_repair and compiled.facts and not self_justified \
            and not (set(decision.codes) & _NO_REPAIR_CODES):
        trace.append("repair:merge-utterance")
        snap = store.snapshot()
        snap.extend(_load_facts(compiled).facts())
        decision2 = Gate(snap, rules, ontology).decide(goal_text, as_of=as_of, agent=agent)
        trace.append(f"gate:{_v(decision2.verdict)}")
        if decision2.verdict in ("ENTAILED", "REFUTED"):
            text_out = render_decision(decision2, snap) + "\n（已把本轮陈述中的事实并入后再判，仅此一次。）"
            return Answer("explain", text_out, _v(decision2.verdict), None,
                          decision2.codes, tuple(decision2.used), "gate", 1, tuple(trace))
        decision = decision2

    act = action_for(decision.codes) if decision.codes else (
        "clarify" if decision.verdict in ("UNKNOWN", "CONFLICT") else "refuse")
    if act == "clarify":
        why = "；".join(reasons_for(decision.codes)) or decision.reason
        return Answer("clarify", render_questions([why] if why else [], context=decision.reason),
                      _v(decision.verdict), None, decision.codes, (), "gate", 1, tuple(trace))
    return Answer("refuse", render_refusal(decision.codes, what=_v(decision.verdict)),
                  _v(decision.verdict), None, decision.codes, (), "gate", 1, tuple(trace))


def _answer_full(text: str, *, store=None, rules=None, ontology=None, as_of: float | None = None,
                 agent: str | None = None, allow_repair: bool = True,
                 paraphrase: bool = True, shorthand_windows: bool = True) -> Answer:
    """对一句中文给出可交付答复或明确拒答。`as_of` 未给时从问句读时刻，读不出不猜。
    N73 问法归一用于未得出结论的问句；N74 释义题不进判定管线；N114 起由 `answer` 外层包分支路由。"""
    from ..modes import answer_capability as _capability
    from ..modes import answer_definition as _define
    from ..modes import answer_fabrication_request as _fabrication

    # N93：明确要求编造/引用不存在的条款或依据——先于释义、转交、元信息直拒，
    # 避免掉进澄清后让人误以为「补个窗就能得到引用依据」。
    forged = _fabrication(text)
    if forged is not None:
        return forged

    # N95：纯英文问句走双语兼容层（先归一成中文规范句，再交同一条确定性管线；不猜不编）。
    from ..modes import bilingual as _bi
    if _bi.lang.is_english(text):
        return _bi.answer_english(text, store=store, rules=rules, ontology=ontology, as_of=as_of, agent=agent, allow_repair=allow_repair)

    # N89：能力自述先于术语释义（整句式命中，不抢「什么是列车」这类释义题）。
    capable = _capability(text)
    if capable is not None:
        return capable

    from ..modes.product_faq import answer_product_faq as _faq
    if (faq := _faq(text)) is not None:
        return faq
    from ..modes import answer_meta as _meta

    # N114：显式点名资料的非判定题走资料库原文摘录（looks_material_question 挡掉判定题）。
    from ..modes import material as _material
    if _material.looks_material_question(text):
        from_material = _material.answer_material(text)
        if from_material is not None:
            return from_material

    # N94/N105：「统计口径」/「XX 判定规则是什么」先让元信息答（带数值的判定题不会被抢）。
    if "统计口径" in text or (any(k in text for k in ("判定规则", "判断规则")) and any(k in text for k in ("超速", "容量", "间隔", "可达", "拓扑"))):
        about_meta = _meta(text)
        if about_meta is not None:
            return about_meta

    defined = _define(text)
    if defined is not None:
        # N90：术语表未收录时，元概念问题（schema/谓词对齐）先让元信息答，再回落资料库原文。
        if getattr(defined, "action", None) == "refuse" and "no_term" in (getattr(defined, "codes", ()) or ()):
            about_meta = _meta(text)
            if about_meta is not None:
                return about_meta
            if not _material.looks_formal(text):  # N114 资料库严格原文回落
                from_material = _material.answer_material(text, strict=True)
                if from_material is not None:
                    return from_material
        return defined
    # N77（D-92）：四类做不了的事（预测 / 优化 / 实时 / 闲聊）给交接单，而不是一句"不支持"。
    from ..modes import answer_handoff as _handoff

    gave = _handoff(text)
    if gave is not None:
        return gave

    # N80（D-95）：问"这个系统自己"（条款出处 / 契约字段 / 怎么调用 / 数据来源 / 规模 / 部署）。
    # 12 人试用里 36 问有 11 问栽在这——它们不是交通判断题，是元问题；以前全落进兜底拒答，
    # 而兜底那句"我没读准"把责任推给了用户的表达。放在转交之后：带数字或 `[` 的句子
    # 本来就进不了这里（两边同一条护栏），不会抢判定题。
    about_self = _meta(text)
    if about_self is not None:
        return about_self

    res = _answer_once(text, store=store, rules=rules, ontology=ontology,
                       as_of=as_of, agent=agent, allow_repair=allow_repair)
    if not paraphrase:
        return res
    from ..nlu import retry as _nlu_retry

    def _again(q: str) -> Answer:
        return _answer_once(q, store=store, rules=rules, ontology=ontology,
                            as_of=as_of, agent=agent, allow_repair=allow_repair)

    return _nlu_retry(text, res, _again, enabled=paraphrase, shorthand_windows=shorthand_windows)


def answer(text: str, *, store=None, rules=None, ontology=None, as_of: float | None = None,
           agent: str | None = None, allow_repair: bool = True,
           paraphrase: bool = True, shorthand_windows: bool = True,
           model: str | None = None) -> Answer:
    """对外入口（N114）：可选 `model` 分支小模型；不传/auto/失败都走完整规则管线，见 `branches.answer_with_model`。"""
    from ..modes.branches import answer_with_model
    return answer_with_model(_answer_full, text, store=store, rules=rules, ontology=ontology,
                             as_of=as_of, agent=agent, allow_repair=allow_repair, paraphrase=paraphrase,
                             shorthand_windows=shorthand_windows, model=model)
