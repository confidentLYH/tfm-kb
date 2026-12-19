"""结构约束检查器（N8）：资源容量 / 最小间隔 / 拓扑存在性 / 单位一致性。

**为什么要单独一层**：N2–N7 的守门器只判"某个命题能否被证明或否证"，
它不懂"两条占用区间在同一区段交叠就违反容量 1"这类**结构性**知识。
B2 家族的 15 条样本在 G2 里一直标 `unsupported`，是当前最大的真空。

**刻意不做的事**：
- 不做通用约束求解（那是 MILP 的活，见 N5）；这里只判四类**可枚举**的结构条件；
- 不碰 TSRL 事实库（本层只吃文本 + 结构化数值），避免与 N2 的 D0–D7 顺序纠缠；
- 判不出来就 `NOT_APPLICABLE`，不猜。

**三值语义在此层的固定映射**（与 N2 的 `CONFLICT` 含义对齐）：

| 检查 | 违规时 | 合规时 | 理由 |
|---|---|---|---|
| 容量 | `CONFLICT` | `ENTAILED` | 两条占用互斥 + 容量约束，正是 N2 意义上的"冲突" |
| 最小间隔 | `REFUTED` | `ENTAILED` | 规则前提成立但条件不成立，是"否证"而非"互斥" |
| 拓扑 | `REFUTED` | `ENTAILED` | 申报边不在已知边集里，命题为假 |
| 单位 | `REFUTED` | `ENTAILED` | 换算后确实超限，命题为假 |

这个映射是**约定**，不是逻辑必然；写在这里是为了让评测口径可复现，
而不是为了迁就金标准。改它必须同时改本表与 N8 设计文档。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .segments import (EPS, CAP_VALUE_RE, GAP_VALUE_RE, _base, _seg_label,  # noqa: F401（re-export）
                       _same_train_overlaps, _train_peak, contacts, gap_note,
                       gap_vague, gap_vague_note)


#: 括号统一（题面里全角半角混用）
_BRACKETS = {"［": "[", "］": "]", "（": "(", "）": ")", "，": ",", "：": ":"}

#: N39（D-49）：区间端点开闭**四种写法都要认**。
#: 旧版只认 `[a,b)`，于是 `(10,20]` / `[10,20]` 一个都匹配不上，
#: 两条窗只剩一条 → 报「缺占用区间」并弹出「请补第二条窗」的澄清。
#: 用户明明给了两条，系统却说没给——**把写法不同当成信息缺失**，
#: 这是最坏的一种幻觉：不判错，但把人引向一个根本不需要的补救动作。
_INTERVAL_RE = re.compile(
    r"(T\d+)\s*占用\s*([\[(])\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*([\])])"
)

_TRAIN_SPEED_RE = re.compile(r"速度(?:记为|为|是)\s*(\d+(?:\.\d+)?)\s*(m/s|米/秒|km/h)?")
_LIMIT_RE = re.compile(r"限速\s*(\d+(?:\.\d+)?)\s*(?:km/h|kmh)?", re.I)


@dataclass(frozen=True)
class CheckResult:
    kind: str
    status: str
    codes: tuple[str, ...] = ()
    proof: dict = field(default_factory=dict)
    note: str = ""
    value: float | None = None
    #: N38（D-47）：判不出来时，**到底缺哪一格**。每项是
    #: `{"slot": 槽位名, "target": 对象, "ask": 一句可回答的问法}`。
    #: 没有它的澄清只能列一张通用清单（"容量、区间或区段集合"），人读完仍不知道填什么。
    missing: tuple[dict, ...] = ()

    @property
    def conclusive(self) -> bool:
        return self.status in ("ENTAILED", "REFUTED", "CONFLICT")


#: 题面里的区段名（"BC 区段" → `BC`）。只用于把澄清问句说得更具体，不参与判定。
_SECTION_RE = re.compile(r"([A-Z]{1,3})\s*区段")
_TRAIN_RE = re.compile(r"(T\d+)")

#: 区段的**人话名**：`B—C 区段`、`B-C 区段`、`BC 区段` 都要原样取出来。
#: 上面那条 `_SECTION_RE` 只取短名（`B—C` → `C`），用于判定；问句要用这条。
_SEC_LABEL_RE = re.compile(r"([A-Za-z]{1,3}(?:\s*[—–\-]\s*[A-Za-z]{1,3})?)\s*区段")

#: 「只有这一列车」的几种说法（N46 / D-59）。用户说了这句，单窗就能判。
# N47（D-60）：题面说「共 3 列车」时，那 3 就是已知的总数。只认 1–10 与「列/趟」量词。
_TRAIN_COUNT_RE = re.compile(r"共\s*(\d+|[一二两三四五六七八九十])\s*[列趟]\s*车"
                            r"|(\d+)\s*[列趟]\s*车")
_CN_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
           "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


_SOLE_RE = re.compile(r"只有\s*(?:这)?\s*一\s*(?:列|趟)|没有其[他它]+\s*(?:列车|车)"
                      r"|就\s*一\s*(?:列|趟)\s*车|仅\s*一\s*列\s*车")


def _sec_label(text: str) -> str | None:
    """题面里区段的那串字 + 「区段」，如 `B—C 区段`。取不到返回 `None`。"""
    m = _SEC_LABEL_RE.search(text)
    if m is None:
        return None
    return re.sub(r"\s+", "", m.group(1)) + " 区段"


def _first_train(text: str) -> str | None:
    m = _TRAIN_RE.search(text)
    return m.group(1) if m else None


def _sole_train(text: str) -> bool:
    """题面是否明说「这一段只有这一列车」。这是**用户的声明**，不是核实过的事实。"""
    return _SOLE_RE.search(text) is not None


def _train_count(t: str) -> int | None:
    """题面/补充里说「共 N 列车」时返回 N，否则 None。取不到就说没有，不猜。"""
    m = _TRAIN_COUNT_RE.search(t)
    if m is None:
        return None
    raw = m.group(1) or m.group(2)
    if raw.isdigit():
        return int(raw)
    return _CN_NUM.get(raw)


def _window_ask(tid: str | None, label: str | None) -> str:
    """要一条占用窗时的问法（N46 / D-59 / R1）。**不许**出现内部标识符。

    N48 / R6：既然一次给多条本来就能受理，问法里就要说明，别让人以为只能一条一条给。
    """
    where = label or "该区段"
    tail = "，也可以一次给多条（用逗号隔开）"
    if tid:
        return f"{tid} 在 {where}的占用起止时刻（写成 T1 占用 [起,止)）{tail}"
    return f"{where}上一列车的占用起止时刻（写成 T1 占用 [起,止)）{tail}"


def _section_of(text: str) -> str | None:
    m = _SECTION_RE.search(text)
    return m.group(1) if m else None


def _slot(name: str, target: str | None, ask: str,
          label: str | None = None, **extra) -> dict:
    """一个可回答的槽位（N38 / D-47；N46 / D-59 增 `label`；N59 / D-74 增 `**extra`）。

    `target` 给程序用（可能是 `Section_BC` 这种内部名），`label` 给人看
    （题面里怎么写就怎么写）。两者分开，是因为内部名不该出现在问句里——
    N46 实测过：`Section_BC` 与只有一个字的 `C` 都曾直接进过 ask。

    `extra` 是**结构化标量**（N59 起用于 `train`）：补全层要直接拿「给哪列车补」，
    从问句里正则抠车名是不可靠的——问句随时会改措辞，车名是数据。
    """
    out = {"slot": name, "target": target, "ask": ask,
           "label": label if label is not None else target}
    out.update(extra)
    return out


@dataclass(frozen=True)
class Interval:
    """一条占用区间及其端点开闭（N39 / D-49）。

    `[a,b)` 与 `(a,b]` 的区别只在一个时刻上，但那一个时刻恰好是
    「两车是否同时在场」的分水岭。旧版把开闭当成写法噪音吞掉，
    等于替用户做了「端点不算占用」的默认决定，且不说出来。
    """

    lo: float
    hi: float
    lc: bool  # 左端是否含该点（`[` 为真）
    rc: bool  # 右端是否含该点（`]` 为真）
    #: N40（D-51）：开闭是**题面原文写的**（`text`）还是**约定**（`convention`）。
    #: 库内 `Occupancy/4` 没有开闭字段，只能按半开约定读——两者在 `bounds` 里
    #: 长得一模一样，但在证据里必须分得开。
    src: str = "text"

    @property
    def empty(self) -> bool:
        """这条窗是不是「空的」。

        N44（D-56）：**反序（`hi < lo`）不算空**。旧版把它并进 empty，于是
        「写反」与「空窗」用同一个判断——正是 N40 修掉的那个 bug 的温床
        （丢掉一条写反的窗，剩下一条就报成「缺窗」）。现在反序归 `inverted`。
        """
        return regime_of(self) == "empty"

    def covers(self, t: float) -> bool:
        left = t > self.lo + EPS or (self.lc and abs(t - self.lo) <= EPS)
        right = t < self.hi - EPS or (self.rc and abs(t - self.hi) <= EPS)
        return left and right

    def render(self) -> str:
        return (("[" if self.lc else "(") + f"{self.lo:g},{self.hi:g}"
                + ("]" if self.rc else ")"))

    @property
    def half_open(self) -> bool:
        """标准写法 `[a,b)`。不是它的都必须回给用户看，别默认。"""
        return self.lc and not self.rc


def _prep(text: str) -> str:
    for a, b in _BRACKETS.items():
        text = text.replace(a, b)
    return re.sub(r"[ \t]+", " ", text).strip()


#: N44（D-56）：窗的形态。分不清「写反」与「跨零点」就如实说分不清，不要挑一个说。
REGIMES = ("normal", "point", "empty", "inverted")


def regime_of(iv: "Interval") -> str:
    """一条窗的形态。

    - `point`：起止相同且**两端都闭**——是一个时刻，占一列车；
    - `empty`：起止相同但**至少一端开**——空窗，不占任何时刻；
    - `inverted`：止端早于起端（写反 or 跨零点，本层不区分）。
    """
    if iv.hi < iv.lo - EPS:
        return "inverted"
    if abs(iv.hi - iv.lo) <= EPS:
        return "point" if (iv.lc and iv.rc) else "empty"
    return "normal"


def _windows(t: str) -> list[tuple[str, "Interval", str]]:
    """题面里出现的**全部**窗，含被丢弃的空窗与写反的窗。

    N48（D-61）：同一列车名出现多次时**各算一段**，键上加序号（`T1#1`、`T1#2`）；
    只出现一次仍是 `T1`，既有输出一个字符都不变。

    旧实现按车名收进 dict，后写覆盖先写——理由是「多轮补全注入句追加在题面之后，
    应当算改过了」。那句话对「改」成立，但它同时把**同车多段**一起吞了：
    `T1 [0,5)` 与 `T1 [10,15)` 只剩后者，导致峰值少算、结论可能反过来。
    「改」现在由交互层（`dialog.supply`）显式替换，检查层只管按段算。
    """
    order: list[tuple[str, Interval, str]] = []
    for m in _INTERVAL_RE.finditer(t):
        iv = Interval(float(m.group(3)), float(m.group(4)),
                      lc=m.group(2) == "[", rc=m.group(5) == "]")
        order.append((m.group(1), iv, regime_of(iv)))
    counts: dict[str, int] = {}
    for name, _iv, _r in order:
        counts[name] = counts.get(name, 0) + 1
    seen: dict[str, int] = {}
    out: list[tuple[str, Interval, str]] = []
    for name, iv, regime in order:
        if counts[name] > 1:
            seen[name] = seen.get(name, 0) + 1
            out.append((f"{name}#{seen[name]}", iv, regime))
        else:
            out.append((name, iv, regime))
    return out






def _inverted(t: str) -> list[tuple[str, float, float]]:
    """N40（D-52）：题面里端点写反的窗（`20,10`）。

    旧版把它当空区间默默丢掉，剩下一条窗，于是报「缺占用区间」——**数据错被说成数据缺**，
    用户会去补一条已经存在的窗，补完还是错。写反是「改」，缺是「补」，不能混。
    """
    # 只看**最终生效**的窗：同名后者覆盖前者，补全注入的改写能把它冲掉。
    return [(n, i.lo, i.hi) for n, i, r in _windows(t) if r == "inverted"]


def _bounds_tail(iv: dict[str, "Interval"], *, conflict: bool = False) -> str:
    """把「这些开闭是读来的还是约定的」写进结论句（N40 / D-51）。

    旧版一律说「按题面括号计」——对库内窗不成立：库路径的括号是我们按半开约定造的。

    `conflict=True`（峰值已超容量）时，全半开且无异样就**不加任何尾部**：
    这时没有「边界导致的宽松」要解释，多一句「首尾相接不计交叠」反而误导。
    """
    srcs = {it.src for it in iv.values()}
    if srcs == {"convention"}:
        return "（库内窗无开闭字段，按半开约定计）"
    odd = [f"{_seg_label(n)} {it.render()}"
           for n, it in sorted(iv.items()) if not it.half_open]
    if srcs == {"text"}:
        if odd:
            return f"（端点开闭按题面括号计：{'、'.join(odd)}）"
        return "" if conflict else "（首尾相接不计交叠）"
    base = "（端点开闭：题面括号原样计，库内窗按半开约定计"
    return base + (f"；非半开 {'、'.join(odd)}）" if odd else "）")


def _overlaps(iv: dict[str, "Interval"]) -> list[tuple[str, str, float, float]]:
    """有长度的交叠（首尾相接不算）。N56（D-71）：实现搬到 `segments.contacts`，只留名字。"""
    return list(contacts(iv).pairs)


def _touches(iv: dict[str, "Interval"]) -> list[tuple[str, str, float]]:
    """零长度的单点相接（N49 / D-62）。N56（D-71）：实现搬到 `segments.contacts`。"""
    return list(contacts(iv).touches)


def _peak(iv: dict[str, "Interval"]) -> int:
    """同时占用峰值，按**段**计数（N39 / D-49：端点开闭会影响峰值，故按覆盖判定）。

    N56（D-71）：实现搬到 `segments.contacts`，与交叠、接触共用一次扫描。
    """
    return contacts(iv).peak


# ---------------------------------------------------------------- 四个检查

#: N22：无值时也要认出"这是一道容量/间隔题"——否则知识库里明明有阈值也用不上。
#: 只认**明确的提问/判定句式**，避免"列车容量是 500 人"这类陈述句被误抓。
_ASK_MARK = re.compile(r"是否|够不够|够用|能不能|有没有|超没超|满足|违规|违反|合规")


def _asks_about(t: str, kw: str) -> bool:
    return kw in t and _ASK_MARK.search(t) is not None


def _check_capacity(t: str) -> CheckResult | None:
    m = CAP_VALUE_RE.search(t)  # N55（D-70）：与库路径共用同一条正则
    if m is None:
        if _asks_about(t, "容量"):
            sec = _section_of(t)
            return CheckResult("capacity", "NOT_APPLICABLE", ("unbound",),
                               {"reason": "题面未给容量值"},
                               "题面未给容量值，无法判容量",
                               missing=(_slot("capacity", sec,
                                              f"{_sec_label(t) or (f'{sec} 区段' if sec else '该区段')}"
                                              "的容量上限（同时可容纳几列车）",
                                              label=_sec_label(t)),))
        return None
    capacity = int(m.group(1))
    sec = _section_of(t)
    # N40（D-52）：端点写反是**数据错**，不是数据缺。必须在「少于两条窗」之前报，
    # 否则坏窗被丢掉后只剩一条，会退化成「请补第二条窗」——让人去补一条本来就在的窗。
    bad = _inverted(t)
    if bad:
        said = "、".join(f"{_seg_label(n)} 的占用窗止端 {hi:g} 早于起端 {lo:g}"
                        for n, lo, hi in bad)
        return CheckResult("capacity", "NOT_APPLICABLE", ("inverted",),
                           {"reason": "占用窗端点写反",
                            "inverted": [[n, lo, hi] for n, lo, hi in bad]},
                           f"{said}：可能是写反了，也可能是跨零点；本层不按跨日算，先写成两段或改正端点",
                           missing=(_slot("window_fix", bad[0][0],
                                          f"{bad[0][0]} 的占用窗正确起止时刻"
                                          f"（现在写成 {bad[0][1]:g}→{bad[0][2]:g}）"),))
    win = _windows(t)
    iv = {n: i for n, i, r in win if r in ("normal", "point")}
    empties = [(n, i) for n, i, r in win if r == "empty"]
    # N47（D-60）：题面说了几列车，就是已知的总数。证伪可以只看已见的，
    # 证成必须看全——两者在这里分开走。
    known = _train_count(t)
    if len(iv) < 2:
        # N44（D-56）：窗写了但是空的，不是窗没写。让人「补一条」解决不了——
        # 补完那条空窗还在，结论还是判不了。
        if empties:
            said = "、".join(f"{n} 的占用窗 {i.render()}" for n, i in empties)
            first_n, first_i = empties[0]
            return CheckResult("capacity", "NOT_APPLICABLE", ("empty_window",),
                               {"reason": "存在空窗",
                                "empty_windows": [n for n, _ in empties]},
                               f"{said} 是空窗（起止相同，端点开），它不占任何时刻；"
                               "要占就改端点，不要就删掉",
                               missing=(_slot("window_fix", first_n,
                                              f"{first_n} 的占用窗正确写法"
                                              f"（现在写成 {first_i.render()}，是空的）"),))
        label = _sec_label(t) or (f"{sec} 区段" if sec else "该区段")
        # N46（D-59）：一条窗都没有，就要一条——要两条是因为「判重叠」需要两条，
        # 但用户手上就只有一条，让他造第二条不是澄清，是刁难。
        if not iv:
            tid = _first_train(t)
            proof = {"reason": "没有占用区间", "occupancy_count": 0}
            note = f"{label}上还没有任何占用窗，判不了容量"
            ask = _window_ask(tid, label)
            if known:
                proof["known_trains"] = known
                note = f"{label}已知共 {known} 列车，却一条占用窗都没有，判不了容量"
                ask = (f"{label}已知共 {known} 列车，先给其中一列车的占用起止时刻"
                       "（如 T1 占用 [0,5)）")
            return CheckResult("capacity", "NOT_APPLICABLE", ("unbound",), proof, note,
                               missing=(_slot("window_fix", tid or label, ask, label=label),))
        # N46（D-59）：只有一条窗时先问「还有没有别的车」，不再说「至少两条」。
        # 用户答「没有」就能判——但那结论只对这一条窗成立，故带 `partial_occupancy`。
        (one_n, one_i), = iv.items()
        # N47（D-60）：题面说还有别的列车，就不能用这一条窗判容量——
        # 也不能说「只有这一列车」，那是把用户的声明改写了。
        if known and known > 1:
            return CheckResult(
                "capacity", "NOT_APPLICABLE", ("unbound",),
                {"reason": "已知列车未全部给出", "occupancy_count": 1,
                 "known_trains": known},
                f"{label}已知共 {known} 列车，只看到 {one_n} 一条占用窗，判不了容量",
                missing=(_slot("window_fix", one_n,
                               f"{label}还缺 {known - 1} 条占用窗，先给一条的起止时刻"
                               "（如 T2 占用 [5,10)）", label=label),))
        if _sole_train(t):
            proof = {"peak": 1, "peak_trains": 1, "capacity": capacity,
                     # N52（D-67）：把 slack 的计数口径写进证据，别让读者猜
                     "slack": round(capacity - 1, 6), "slack_basis": "trains",
                     "bounds": {one_n: one_i.render()},
                     "bounds_source": {one_n: one_i.src},
                     "occupancy_count": 1, "sole_train": True,
                     "sole_train_source": "user"}
            if 1 > capacity:
                return CheckResult("capacity", "CONFLICT", ("space", "partial_occupancy"),
                                   proof,
                                   f"{label}上只有 {one_n} 一列车占用，"
                                   f"但容量 {capacity} 连 1 列都放不下")
            return CheckResult("capacity", "ENTAILED", ("partial_occupancy",), proof,
                               f"{label}上只有 {one_n} 一列车占用，峰值 1 不超过容量 {capacity}"
                               "（按你说的「只有这一列车」算的，不是系统替你假设的）")
        return CheckResult("capacity", "NOT_APPLICABLE", ("unbound",),
                           {"reason": "只有一条占用区间", "occupancy_count": 1},
                           f"只看到 {one_n} 一条占用窗，判不了会不会超容量",
                           missing=(_slot("other_trains", label,
                                          f"除 {one_n} 之外，{label}上还有别的列车占用吗？"
                                          "有就说车次，没有就说「没有」", label=label),))
    label = _sec_label(t) or (f"{sec} 区段" if sec else "该区段")
    # N56（D-71）：交叠、接触、段峰值、列车峰值、同车自重叠——同一张接触图上的五个读数，
    # 一次算完。以前是五个函数各算一遍（其中三遍成对循环、两遍采样）。
    con = contacts(iv)
    pairs = list(con.pairs)
    touches = list(con.touches)
    peak = con.peak                # 按**段**数（N48）
    tpeak = con.train_peak         # 按**列车**数（N50 / D-63）
    same = list(con.same)
    # N47（D-60）：题面说了总数，就把「只见几条」一起写进证据
    seen = len(iv)
    bounds = {n: it.render() for n, it in iv.items()}
    odd = [f"{n} {bounds[n]}" for n in sorted(bounds) if not iv[n].half_open]
    # N52（D-67）：`peak` 按**段**、`slack` 按**列车**（N50），口径不同就得写出来。
    # `peak_trains` 从「两数不等才写」改成**恒写**——相等时读者也要能确认口径。
    proof = {"pairs": [list(p) for p in pairs], "peak": peak,
             "peak_trains": tpeak, "capacity": capacity,
             # N34（D-42）：容量 − 峰值。0 满员、负超员；不等于"可加车数"
             # N50（D-63）：余量按**列车**算，同车重叠不该把余量吃掉
             "slack": round(capacity - tpeak, 6), "slack_basis": "trains",
             # N39（D-49）：把"按什么开闭算的"写进证据，别让读者自己猜
             "bounds": bounds,
             # N40（D-51）：开闭是题面写的，还是按约定读的
             "bounds_source": {n: it.src for n, it in iv.items()}}
    # N49（D-62）：只在真有零长度接触时才加键，正常题的证据一个字都不多
    if touches:
        proof["touches"] = [list(x) for x in touches]
    if same:
        proof["same_train_overlap"] = [list(x) for x in same]
    # N44（D-56）：只在真有时刻窗/空窗时才加键，正常题的证据一个字都不多
    points = [n for n, _iv2, r in win if r == "point"]
    if points:
        proof["point_windows"] = points
    if empties:
        proof["empty_windows"] = [n for n, _ in empties]
    if known:
        proof["known_trains"] = known
        proof["windows_seen"] = seen
    # N47（D-60）：证伪可以只用部分——已见的重叠已经超过容量，
    # 再补列车只会更严重，结论不会翻。
    if tpeak > capacity:
        # N50（D-63）：证伪可只用部分证据——跨车已超，同车重复只加一条说明
        codes = ["space"]
        if same:
            codes.append("same_train_overlap")
        if known and known > seen:
            codes.append("partial_witness")
        return CheckResult("capacity", "CONFLICT", tuple(codes), proof,
                           f"同时占用峰值 {tpeak} 超过容量 {capacity}"
                           f"{_bounds_tail(iv, conflict=True)}")
    # N50（D-63）：同车两段重叠但按列车算不超——数据自相矛盾，不能下结论
    if same:
        a, b, lo, hi = same[0]
        if hi > lo:
            said = f"{_seg_label(a)} 与 {_seg_label(b)} 在 [{lo:g},{hi:g}) 上重叠"
        else:
            said = f"{_seg_label(a)} 与 {_seg_label(b)} 在 {lo:g} 这一刻重合"
        return CheckResult(
            "capacity", "NOT_APPLICABLE", ("same_train_overlap",), proof,
            f"{said}：同一列车不可能同时占两处，占用数据可能写错了；"
            f"按列车算峰值 {tpeak} 未超过容量 {capacity}，但这份数据不该用来下结论",
            missing=(_slot("window_fix", _base(a),
                           f"{_base(a)} 的占用窗正确起止时刻（现在两段重叠）",
                           label=label),))
    # N47（D-60）：证成必须看全。已知 N 列车只见 k 条（k<N）时，
    # 答「未超过」等于替没见过的那几条担保。
    if known and known > seen:
        return CheckResult(
            "capacity", "NOT_APPLICABLE", ("unbound",),
            {"reason": "已知列车未全部给出", "occupancy_count": seen,
             "known_trains": known, "peak": peak, "capacity": capacity},
            f"{label}已知共 {known} 列车，只见 {seen} 条占用窗，判不了会不会超容量",
            missing=(_slot("window_fix", _first_train(t) or label,
                           f"{label}还缺 {known - seen} 条占用窗，先给一条的起止时刻"
                           "（如 T3 占用 [12,15)）", label=label),))
    return CheckResult("capacity", "ENTAILED", (), proof,
                       f"同时占用峰值 {tpeak} 未超过容量 {capacity}{_bounds_tail(iv)}")


def _check_gap(t: str) -> CheckResult | None:
    # N39（D-49）：「间隔至少 2」与「至少间隔 2」是同一个意思，旧版只认后者
    # N52（D-65）：再加「最小间隔为 3」「间隔是 3」「间隔：3」「间隔不少于 3」
    m = GAP_VALUE_RE.search(t)
    # N53（D-68）：模糊阈值不能当硬阈值——「约 3」判违规、「约 4」判合规，结论会翻
    _span, _vague = gap_vague(t, m)
    if _vague:
        return CheckResult("gap", "NOT_APPLICABLE", ("vague_threshold",),
                           {"reason": "阈值是模糊说法", "vague": _vague, "threshold_text": _span},
                           gap_vague_note(_span, _vague),
                           missing=(_slot("min_gap", _section_of(t), f"{_span} 的确切数值"),))
    if m is None:
        # "无最小间隔规定" 也是一种提问方式：没有规定就没有可违反的约束
        if "无最小间隔" in t or "没有最小间隔" in t:
            return None
        if _asks_about(t, "间隔"):
            sec = _section_of(t)
            return CheckResult("gap", "NOT_APPLICABLE", ("unbound",),
                               {"reason": "题面未给间隔值"},
                               "题面未给间隔值，无法比较",
                               missing=(_slot("min_gap", sec,
                                              f"{_sec_label(t) or (f'{sec} 区段' if sec else '该区段')}"
                                              "的最小间隔（时间单位）",
                                              label=_sec_label(t)),))
        return None
    need = float(m.group(1))
    sec = _section_of(t)
    # N40（D-52）：同容量分支——写反的窗不能静默退化成「缺区间」
    bad = _inverted(t)
    if bad:
        said = "、".join(f"{_seg_label(n)} 的占用窗止端 {hi:g} 早于起端 {lo:g}"
                        for n, lo, hi in bad)
        return CheckResult("gap", "NOT_APPLICABLE", ("inverted",),
                           {"reason": "占用窗端点写反",
                            "inverted": [[n, lo, hi] for n, lo, hi in bad]},
                           f"{said}：可能是写反了，也可能是跨零点；本层不按跨日算，先写成两段或改正端点",
                           missing=(_slot("window_fix", bad[0][0],
                                          f"{bad[0][0]} 的占用窗正确起止时刻"
                                          f"（现在写成 {bad[0][1]:g}→{bad[0][2]:g}）"),))
    win = _windows(t)
    iv = {n: i for n, i, r in win if r in ("normal", "point")}
    empties = [(n, i) for n, i, r in win if r == "empty"]
    # N47（D-60）：同容量分支
    known = _train_count(t)
    if len(iv) < 2:
        if empties:
            said = "、".join(f"{n} 的占用窗 {i.render()}" for n, i in empties)
            first_n, first_i = empties[0]
            return CheckResult("gap", "NOT_APPLICABLE", ("empty_window",),
                               {"reason": "存在空窗",
                                "empty_windows": [n for n, _ in empties]},
                               f"{said} 是空窗（起止相同，端点开），它不占任何时刻；"
                               "要占就改端点，不要就删掉",
                               missing=(_slot("window_fix", first_n,
                                              f"{first_n} 的占用窗正确写法"
                                              f"（现在写成 {first_i.render()}，是空的）"),))
        label = _sec_label(t) or (f"{sec} 区段" if sec else "该区段")
        if not iv:
            tid = _first_train(t)
            proof = {"reason": "没有占用区间", "occupancy_count": 0}
            note = f"{label}上还没有任何占用窗，判不了间隔"
            ask = _window_ask(tid, label)
            if known:
                proof["known_trains"] = known
                note = f"{label}已知共 {known} 列车，却一条占用窗都没有，判不了间隔"
                ask = (f"{label}已知共 {known} 列车，先给其中一列车的占用起止时刻"
                       "（如 T1 占用 [0,5)）")
            return CheckResult("gap", "NOT_APPLICABLE", ("unbound",), proof, note,
                               missing=(_slot("window_fix", tid or label, ask, label=label),))
        (one_n, one_i), = iv.items()
        # N47（D-60）：已知还有别的列车，一条窗判不了间隔
        if known and known > 1:
            return CheckResult(
                "gap", "NOT_APPLICABLE", ("unbound",),
                {"reason": "已知列车未全部给出", "occupancy_count": 1,
                 "known_trains": known},
                f"{label}已知共 {known} 列车，只看到 {one_n} 一条占用窗，判不了最小间隔",
                missing=(_slot("window_fix", one_n,
                               f"{label}还缺 {known - 1} 条占用窗，先给一条的起止时刻"
                               "（如 T2 占用 [5,10)）", label=label),))
        if _sole_train(t):
            proof = {"violations": [], "min_gap": need, "compared": 0,
                     "min_slack": None, "tightest": None,
                     "bounds": {one_n: one_i.render()},
                     "bounds_source": {one_n: one_i.src},
                     "occupancy_count": 1, "sole_train": True,
                     "sole_train_source": "user"}
            return CheckResult("gap", "ENTAILED", ("partial_occupancy",), proof,
                               f"{label}上只有 {one_n} 一列车，没有第二列车，"
                               "两车之间的最小间隔无从违反"
                               "（按你说的「只有这一列车」算的）")
        return CheckResult("gap", "NOT_APPLICABLE", ("unbound",),
                           {"reason": "只有一条占用区间", "occupancy_count": 1},
                           f"只看到 {one_n} 一条占用窗，判不了最小间隔",
                           missing=(_slot("other_trains", label,
                                          f"除 {one_n} 之外，{label}上还有别的列车占用吗？"
                                          "有就说车次，没有就说「没有」", label=label),))
    label = _sec_label(t) or (f"{sec} 区段" if sec else "该区段")
    seen = len(iv)
    seq = sorted(iv.items(), key=lambda kv: kv[1].lo)
    # N56（D-71）：接触事实（真实交叠长度、单点相接）从同一张接触图取，
    # 不再拿「间隔的负值」冒充交叠长度——包含关系下二者差得远（实测 −15 vs 5）。
    con = contacts(iv)
    # N52（D-66）：同样「不够」，交叠（负数）与只是不够（非负）要分开
    violations, overlaps, tight = [], [], []
    # N33（D-41）：余量 = 实际 − 要求，保留符号；`None` 表示没有可比的对（不是 0）
    min_slack, tightest = None, None
    compared = 0
    # N51（D-64）：比**全部跨车段对**，不再是「排序相邻 + 跳过同车对」。
    # 旧写法会把 T1#1—T1#2—T2 这条链上的 T1#1 与 T2 挤掉：
    # T1 [0,20) 与 T2 [21,30) 实际间隔 1，却只比了 T1#2(15) 与 T2，判「满足」。
    for i, (a, ia) in enumerate(seq):
        for b, ib in seq[i + 1:]:
            # N48（D-61）：同一列车的两段是连续作业，不是「两列车挨太近」（与库路径 D-25 对齐）
            if _base(a) == _base(b):
                continue
            compared += 1
            actual = round(ib.lo - ia.hi, 6)
            slack = round(actual - need, 6)
            if min_slack is None or slack < min_slack:
                min_slack, tightest = slack, [a, b, actual]
            if actual < need - EPS:
                violations.append([a, b, actual, need])
                (overlaps if actual < -EPS else tight).append([a, b, actual, need])
    # 显式报出判定对象，避免"没有违规"与"根本没比较"混淆
    proof = {"violations": violations, "min_gap": need,
             "compared": compared,
             "min_slack": min_slack, "tightest": tightest,
             # N39（D-49）：间隔按「前一条的止端」量到「后一条的起端」，
             # 端点是开是闭会改变这一对是否"相接"，故一并留证
             "bounds": {n: it.render() for n, it in iv.items()},
             # N40（D-51）：这些开闭是题面写的还是按约定读的
             "bounds_source": {n: it.src for n, it in iv.items()}}
    # N52（D-66）：只在真有重叠 / 真有「只是不够」时才加键，正常题不多一个字
    if overlaps:
        proof["overlaps"] = overlaps
    if tight:
        proof["tight"] = tight
    # N56（D-71）：与容量路径同名同义——`pairs` 是有长度的同时占用（带起止），
    # `touches` 是单点相接。两者回答「同时占了多久」，`overlaps` 回答「差多少才够」。
    if con.pairs:
        proof["pairs"] = [list(x) for x in con.pairs]
    if con.touches:
        proof["touches"] = [list(x) for x in con.touches]
    # N51（D-64）：同一列车自己两段重叠 → 「每列车是一段连续占用」的前提不成立，
    # 间隔结论不可信；键名与容量路径一致
    same = list(con.same)
    if same:
        proof["same_train_overlap"] = [list(x) for x in same]
    points = [n for n, _iv2, r in win if r == "point"]
    if points:
        proof["point_windows"] = points
    if empties:
        proof["empty_windows"] = [n for n, _ in empties]
    tail = _bounds_tail(iv) if {it.src for it in iv.values()} != {"text"} else ""
    if known:
        proof["known_trains"] = known
        proof["windows_seen"] = seen
    # N47（D-60）：证伪可以只用部分；证成不行
    if violations:
        codes = ["space"]
        if same:
            codes.append("same_train_overlap")   # N51：跨车已违规，同车重复只加一条说明
        if known and known > seen:
            codes.append("partial_witness")
        return CheckResult("gap", "REFUTED", tuple(codes), proof,
                           gap_note(overlaps, tight, need, tail, contact=con))
    # N51（D-64）：跨车都没违规，但同车两段重叠——数据自相矛盾，不能说「均满足」
    if same:
        a, b, lo, hi = same[0]
        if hi > lo:
            said = f"{_seg_label(a)} 与 {_seg_label(b)} 在 [{lo:g},{hi:g}) 上重叠"
        else:
            said = f"{_seg_label(a)} 与 {_seg_label(b)} 在 {lo:g} 这一刻重合"
        return CheckResult(
            "gap", "NOT_APPLICABLE", ("same_train_overlap",), proof,
            f"{said}：同一列车不可能同时占两处，占用数据可能写错了；"
            f"已比较的 {compared} 对跨车占用未发现间隔不足，但这份数据不该用来下结论",
            missing=(_slot("window_fix", _base(a),
                           f"{_base(a)} 的占用窗正确起止时刻（现在两段重叠）",
                           label=label),))
    if known and known > seen:
        return CheckResult(
            "gap", "NOT_APPLICABLE", ("unbound",),
            {"reason": "已知列车未全部给出", "occupancy_count": seen,
             "known_trains": known, "min_gap": need, "compared": compared},
            f"{label}已知共 {known} 列车，只见 {seen} 条占用窗，判不了最小间隔"
            "（没给出的列车可能正好插在间隔里）",
            missing=(_slot("window_fix", _first_train(t) or label,
                           f"{label}还缺 {known - seen} 条占用窗，先给一条的起止时刻"
                           "（如 T3 占用 [12,15)）", label=label),))
    # N51（D-64）：note 的「N 对」改用 compared，不再用 len(seq)-1（那是窗数减一）
    if compared:
        note = f"{compared} 对跨车占用均满足间隔 {need:g}{tail}"
    else:
        note = f"没有可比的跨车占用对，谈不上违反间隔 {need:g}{tail}"
    return CheckResult("gap", "ENTAILED", (), proof, note)


def _check_topology(t: str) -> CheckResult | None:
    head = re.search(r"运行区段\s*[:：]?\s*([^。；;]*)", t)
    query = re.search(r"申报(?:在)?\s*([A-Z]\d?)\s*[—\-–]\s*([A-Z]\d?)\s*区段", t)
    if query is None:
        return None
    edges = set()
    if head:
        for m in re.finditer(r"([A-Z]\d?)\s*[—\-–]\s*([A-Z]\d?)", head.group(1)):
            edges.add(frozenset((m.group(1), m.group(2))))
    if not edges:
        return CheckResult("topology", "NOT_APPLICABLE", ("unbound",),
                           {"reason": "未给出运行区段集合"}, "缺已知区段，无法判存在性",
                           missing=(_slot("topology", None,
                                          "已开通的运行区段清单（如 A—B、B—C）"),))
    a, b = query.group(1), query.group(2)
    known = [list(sorted(e)) for e in edges]
    proof = {"edge": [a, b], "known_edges": known}
    if frozenset((a, b)) in edges:
        return CheckResult("topology", "ENTAILED", (), proof,
                           f"{a}—{b} 在已知区段集合内")
    return CheckResult("topology", "REFUTED", ("space",), proof,
                       f"{a}—{b} 不在已知区段集合内（拓扑幻觉）")


def _check_speed_unit(t: str) -> CheckResult | None:
    got = _TRAIN_SPEED_RE.search(t)
    if got is None:
        return None
    got_train = _TRAIN_RE.search(t)
    who = got_train.group(1) if got_train else "该列车"
    limit = _LIMIT_RE.search(t)
    if limit is None:
        return CheckResult("speed_unit", "NOT_APPLICABLE", ("unbound",),
                           {"reason": "未给限速"}, "缺限速，无法判超速",
                           missing=(_slot("speed_limit", who,
                                          f"{who} 在该区段的限速（km/h）"),))
    value, unit = float(got.group(1)), got.group(2)
    lim = float(limit.group(1))

    # N39（D-50）：单位没写时不再默认当 km/h。把两种读法都算一遍，
    # 结论相反就拒判并问单位；结论相同才允许按默认判，且写明这个默认。
    from ..semantics.caliber import FROM_TEXT, audit_speed

    cal = audit_speed(value, lim, declared=unit, declared_from=FROM_TEXT)
    proof = {"limit_kmh": lim, "unit_in_text": unit,
             "speed_caliber": cal.as_dict()}
    if cal.sensitive:
        proof["value_kmh"] = None
        return CheckResult(
            "speed_unit", "NOT_APPLICABLE", ("unit_ambiguous",), proof,
            f"速度「{value:g}」没写单位：按 km/h 读是 {value:g} km/h（未超 "
            f"{lim:g}），按 m/s 读是 {round(value * 3.6, 6):g} km/h（已超）"
            "——两种读法结论相反，不判",
            missing=(_slot("speed_unit", who,
                           f"{who} 速度的单位（km/h 还是 m/s）"),))
    kmh = round(cal.chosen.kmh, 6)
    proof["value_kmh"] = kmh
    proof["converted_from_m_s"] = unit not in (None, "km/h")
    proof["unit_assumed"] = unit is None
    tail = "；题面未写单位，按默认 km/h 读（m/s 读法结论相同）" if unit is None else ""
    if kmh > lim + EPS:
        return CheckResult("speed_unit", "REFUTED", ("numeric",), proof,
                           f"{value:g} {unit or '（无单位）'} = {kmh:g} km/h，"
                           f"超过限速 {lim:g} km/h{tail}",
                           value=round(kmh - lim, 6))
    return CheckResult("speed_unit", "ENTAILED", (), proof,
                       f"{kmh:g} km/h 未超过限速 {lim:g} km/h{tail}")


CHECKS = (_check_capacity, _check_gap, _check_topology, _check_speed_unit)

#: 题面明确在问"间隔"时的信号词。容量与间隔常常同句出现（"容量为 1。……至少间隔 2……"），
#: 固定顺序会把这类题一律判成容量题，于是答非所问（N14 实测：问最小间隔，答容量够用）。
_ASKS_GAP = re.compile(r"最小间隔|间隔不足|间隔是否|是否满足[^。；]*间隔|至少间隔|间隔违规")


def check_text(text: str) -> CheckResult:
    """按固定顺序尝试四类结构检查；都不命中则 `kind='none'`。

    例外：题面明说在问"间隔"时先把间隔检查提到最前——这是意图优先，
    不是把两类混为一谈（两类仍各算各的，只是谁先回答谁）。
    """
    t = _prep(text)
    order = (_check_gap, _check_capacity, _check_topology, _check_speed_unit) \
        if _ASKS_GAP.search(t) else CHECKS
    for check in order:
        got = check(t)
        if got is not None:
            return got
    return CheckResult("none", "NOT_APPLICABLE", ("signature",),
                       {"reason": "未命中四类结构检查"}, "不属结构约束题：本层不猜")
