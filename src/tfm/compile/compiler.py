"""受控中文 → TSRL 的**模板编译器**（N4 v0.1）。

先把边界说清楚，免得被当成"通用语义理解"：

- 本模块只认「轨道交通运行通报」这一小类句式：速度、占用、红灯必停、超速、变更到发线；
- 它**不是**神经网络，也不做句法分析，而是"归一化 + 有序模板匹配 + 结构化构造"；
- 匹配不上就明确报"无法表达"，**绝不猜一个谓词硬凑**——B1-05（变更到发线）要的正是这个行为。

输出契约（`Compiled`）：状态、结构化断言（claims）、可入库事实（facts）、命中的模板名、诊断码。
`claims` 用 `(谓词, 参数...)` 的结构化元组，不用 TSRL 文本——避免依赖打印器，
也让 N1 的 `gold_claims` 能直接比对。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: 中文数字量词/单位 → 归一化单位
UNIT_KMH = ("千米每小时", "公里每小时", "千米/小时", "公里/小时")

#: 英文/缩写单位（大小写不敏感，允许 `km / h`）。
#: 前后加 `(?<![a-z])…(?![a-z])` 词边界：`skmh` 这类拼进来的串不是单位。
_UNIT_RE = re.compile(r"(?<![a-z])km\s*/\s*h(?![a-z])|(?<![a-z])kmh(?![a-z])", re.I)

#: 否定标记。命中即在模板内**拒答**，绝不翻转成正向断言（见 N4_DESIGN §9）。
#: 「不必停车」抽成 `MustStop` 会把禁止说成义务，是这类系统最危险的误译。
NEG_MARKERS = ("不必", "不需", "无须", "无需", "不用", "并没", "没有", "未", "非", "不", "无")


def negated(text: str, keyword: str, window: int = 4) -> bool:
    """`keyword` 前方 `window` 个字内是否出现否定标记。"""
    idx = text.find(keyword)
    if idx <= 0:
        return False
    return any(m in text[max(0, idx - window):idx] for m in NEG_MARKERS)

_DIGIT = str.maketrans("０１２３４５６７８９：", "0123456789:")


@dataclass(frozen=True)
class Compiled:
    status: str
    claims: tuple[tuple, ...]
    facts: tuple[str, ...]
    pattern: str
    diagnostics: tuple[str, ...] = ()
    note: str = ""

    @property
    def expressible(self) -> bool:
        return self.status != "NOT_APPLICABLE"


def normalize(text: str) -> str:
    """全角转半角、单位统一（含大小写与中英写法）、空白压缩。"""
    t = text.translate(_DIGIT)
    for unit in UNIT_KMH:
        t = t.replace(unit, " km/h ")
    t = _UNIT_RE.sub("km/h", t)
    t = re.sub(r"\s*km/h\s*", " km/h ", t)
    return re.sub(r"\s+", " ", t).strip()


def train_id(text: str) -> str | None:
    m = re.search(r"T\s*(\d+)", text)
    return f"T{m.group(1)}" if m else None


def section_id(text: str) -> str | None:
    """`区段 B—C` / `B—C 区段` / `BC 区段` / `区段 A1—B2` → `Section_BC` 等。"""
    m = re.search(r"区段\s*([A-Z]\d?)\s*[—\-–]\s*([A-Z]\d?)", text)
    if m:
        return f"Section_{m.group(1)}{m.group(2)}"
    m = re.search(r"([A-Z]\d?)\s*[—\-–]\s*([A-Z]\d?)\s*区段", text)
    if m:
        return f"Section_{m.group(1)}{m.group(2)}"
    m = re.search(r"([A-Z]\d?)([A-Z]\d?)\s*区段", text)
    if m:
        return f"Section_{m.group(1)}{m.group(2)}"
    return None


#: 题面时刻的**唯一**解析入口（N31 合并了两份重复实现）。刻度是"数值小时"：
#: 本仓库的时刻是无量纲数值，夹具与 seeds 里出现 `180 时`、`210 时`，所以**不设 24 小时上限**。
#: N30 曾按"钟点"理解、拒绝 `25 时`，与本仓库自己的种子数据冲突，已在 N31 撤销。
_CLOCK_HM = re.compile(r"(?<!\d)(\d{1,2})[:：](\d{2})(?!\d)")
_CLOCK_HMS = re.compile(r"(?<!\d)(\d{1,4})\s*[点时](?:半|(\d{1,2})\s*分)?(?!\d)")
_PM = ("下午", "傍晚", "晚上", "夜里", "晚间")


def find_clock(text: str) -> tuple[float, str] | None:
    """读出题面里的时刻，返回 `(小时数, 原文片段)`；读不出返回 `None`。

    认：`14:30`、`15 时`、`15点`、`15 时半`、`10 点 30 分`、`下午 3 点`（小时≤12 时 +12）。
    不认：`4 小时后`（"小"隔开）、`一点`/`三点`（中文数字）、`半小时后`。

    这是 `clock()` 与 `explain.timeparse.parse_time()` 的**共同实现**：两处曾各写一份，
    N31 发现后合并——两份实现各自演化的风险，本仓库已经吃过一次（D-20）。
    """
    for m in _CLOCK_HM.finditer(text):
        h, mi = int(m.group(1)), int(m.group(2))
        if mi > 59:
            continue
        return h + mi / 60.0, m.group(0)

    for m in _CLOCK_HMS.finditer(text):
        h = int(m.group(1))
        if m.group(2) is not None:
            mi = int(m.group(2))
            if mi > 59:
                continue
            value = h + mi / 60.0
        else:
            value = h + (0.5 if m.group(0).rstrip().endswith("半") else 0.0)
        return _apply_meridiem(value, text, m.start()), m.group(0)
    return None


def _apply_meridiem(value: float, text: str, start: int) -> float:
    """`下午 3 点` → 15：只看数字前 4 字并去尾空白（中间可能隔着空格）。"""
    head = text[max(0, start - 4):start].rstrip()
    if any(head.endswith(p) for p in _PM) and value < 12:
        return value + 12
    return value


def clock(text: str) -> float | None:
    """`10:00` / `8:30` / `10点30分` / `9时` → 小时数。委托 `find_clock`，不另立规则。"""
    hit = find_clock(text)
    return hit[0] if hit else None


def _fmt(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


# ---------------------------------------------------------------- 模板（顺序即优先级）

def _p_change_track(t: str) -> Compiled | None:
    if "到发线" in t and ("变更" in t or "更换" in t or "改" in t):
        return Compiled(
            "NOT_APPLICABLE", (), (), "change_track", ("signature",),
            "动作/意图语义未实现：不硬编一个动作谓词",
        )
    return None


def _p_must_stop(t: str) -> Compiled | None:
    if "红灯" not in t:
        return None
    if not ("停车" in t or "停下" in t or "制动" in t):
        return None
    for kw in ("停车", "停下", "制动"):
        if negated(t, kw):
            # 「不必停车 / 无需停车」是**免除**义务，不是「必停」。TSRL 无否定断言
            # 构造（D-19 否定即失败），只能报不可表达，不得翻成正向事实。
            return Compiled("NOT_APPLICABLE", (), (), "must_stop", ("negation",),
                            "否定断言无法表达：「不必停车」不得抽成 MustStop")
    tid = train_id(t)
    if tid is None:
        return Compiled("NOT_APPLICABLE", (), (), "must_stop", ("unbound",),
                        "无法确定是哪一列车")
    fact = f"MustStop({tid})"
    return Compiled("ENTAILED", (("MustStop", tid),), (fact,), "must_stop",
                    note="红灯必停（附录 A Rule2 形态）")


def _p_over_speed(t: str) -> Compiled | None:
    if "超速" not in t:
        return None
    if negated(t, "超速"):
        return Compiled("NOT_APPLICABLE", (), (), "over_speed", ("negation",),
                        "否定断言无法表达：「未超速 / 不允许超速」不得当成立上报")
    tid = train_id(t)
    speeds = re.findall(r"(\d+(?:\.\d+)?)\s*km/h", t)
    if tid is None and len(speeds) >= 2:
        return Compiled("NOT_APPLICABLE", (), (), "over_speed", ("unbound",),
                        "缺少车次（主体）：限速和速度都给了，但没说是哪一列车；"
                        "请补车次重问（如「限速 80 km/h，T1 速度 90 km/h，是否超速？」）")
    if tid is None or len(speeds) < 2:
        return Compiled("NOT_APPLICABLE", (), (), "over_speed", ("unbound",),
                        "速度或限速缺失")
    speed, limit = float(speeds[0]), float(speeds[1])
    facts = (f"HasTrainSpeed({tid}, {_fmt(speed)})", f"Limit({tid}, {_fmt(limit)})")
    status = "ENTAILED" if speed > limit else "REFUTED"
    return Compiled(status, (("SpeedWarning", tid),), facts, "over_speed",
                    note=f"{_fmt(speed)} vs 限速 {_fmt(limit)}")


def _p_occupy(t: str) -> Compiled | None:
    if "占用" not in t:
        return None
    # N111：带容量/间隔/重叠/超速判定词的句子不是「某时点占用」断言；
    # 交给结构检查/问法归一，避免把缺容量误报成「缺占用起始时刻」。
    if any(k in t for k in ("容量", "间隔", "重叠", "超速")):
        return None
    if negated(t, "占用"):
        return Compiled("NOT_APPLICABLE", (), (), "occupy", ("negation",),
                        "否定断言无法表达：「未占用」不得当占用上报")
    tid, sec = train_id(t), section_id(t)
    when = clock(t)
    if tid is None or sec is None:
        return Compiled("NOT_APPLICABLE", (), (), "occupy", ("unbound",),
                        "列车或区段指代不明")
    if when is None:
        # 缺起始时刻就不猜 0：0 时占用与 10 时占用是两件事
        return Compiled("NOT_APPLICABLE", (), (), "occupy", ("unbound",),
                        "缺占用起始时刻，不能默认填 0")
    # 决策 D-21（替代 D-20）：占用拆成**两个签名互不重叠**的谓词，各有单一职责。
    # - `Occupies/2`：时点态——"此刻在该区段上"，二元，正是规则头使用的形状；
    # - `Occupancy/4`：占用窗——半开区间 [起, 止)，止未知写字符串 "open"（与
    #   `SectionState(..., "occupied")` 同风格），绝不猜一个数字当结束时刻。
    # 只发三元 `Occupies(T,S,10)` 是错的：二元规则头匹配不上三元事实，规则会**静默不触发**。
    facts = (f"Occupies({tid}, {sec})",
             f'Occupancy({tid}, {sec}, {_fmt(when)}, "open")',
             f"SectionState({sec}, \"occupied\")")
    return Compiled("ENTAILED",
                    (("Occupies", tid, sec), ("Occupancy", tid, sec, when, "open")),
                    facts, "occupy",
                    note="占用拆两谓词：Occupies/2 时点态（规则层）、Occupancy/4 占用窗（约束层，止未知为 open）")


def _p_speed(t: str) -> Compiled | None:
    if "速度" not in t and "时速" not in t:
        return None
    tid = train_id(t)
    m = re.search(r"(?:速度|时速)(?:为|是|：|:)?\s*(\d+(?:\.\d+)?)\s*km/h", t)
    if tid is None or m is None:
        return Compiled("NOT_APPLICABLE", (), (), "speed", ("unbound",),
                        "速度值或主体缺失")
    v = float(m.group(1))
    claims = [("HasTrainSpeed", tid, v)]
    facts = [f"HasTrainSpeed({tid}, {_fmt(v)})"]
    note = "速度属性抽取"
    # N26（D-34）：同一句里若还给了"限速 X"，不得静默丢掉。题面没给位置，只能挂列车
    # （`Limit(Train, 值)`，列车级临时限速）；位置级限速要用 `HasSpeedLimit(位置, 值)`，
    # 那需要题面给出区段/里程，当前句式抽不到。
    lm = re.search(r"限速(?:为|是|：|:)?\s*(\d+(?:\.\d+)?)\s*km/h", t)
    if lm is not None:
        lim = float(lm.group(1))
        claims.append(("Limit", tid, lim))
        facts.append(f"Limit({tid}, {_fmt(lim)})")
        note = "速度属性抽取 + 列车级限速（题面未给位置）"
    return Compiled("ENTAILED", tuple(claims), tuple(facts), "speed", note=note)


PATTERNS = (_p_change_track, _p_must_stop, _p_over_speed, _p_occupy, _p_speed)


def compile_text(text: str) -> Compiled:
    """受控中文 → `Compiled`。匹配不上必须显式失败，不得兜底猜测。"""
    t = normalize(text)
    for pattern in PATTERNS:
        got = pattern(t)
        if got is not None:
            return got
    return Compiled("NOT_APPLICABLE", (), (), "none", ("signature",),
                    "没有匹配的句式模板：本系统不猜")


def to_tsrl(compiled: Compiled) -> str:
    """把事实拼成一段可编译的 TSRL（供人工核对）。"""
    lines = []
    for f in compiled.facts:
        s = f.strip().rstrip(";")
        if not s.lower().startswith("fact "):
            s = "fact " + s
        lines.append(s + ";")
    return "\n".join(lines)
