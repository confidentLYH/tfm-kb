"""问法归一：把人话读成"这道题在问什么"（N73 / D-88）。

## 它解决的是哪一类失败

同一个问题有十来种说法。系统原来只认其中一两种：

    「BC 区段容量 2，两列车占用是否超容量？」    → 能判（缺窗时问窗）
    「B到C这一段最多能放几列车？会不会挤？」       → 拒答：谓词或句式未实现
    「闭塞分区 BC 的通过能力是 2 列，够不够用」    → 拒答：谓词或句式未实现

后两种不是"用户问错了"，是**我们没读懂**。而拒答的理由写的是"谓词或句式未实现"，
对用户毫无用处：他不知道该换哪种说法，也不知道自己少给了什么。

## 做法：只做"归一"，不做"推理"

1. 认出**题的种类**（容量 / 最小间隔 / 超速）与**关键槽位**（区段、阈值、车、窗、限速）；
2. 有把握时，把它重写成系统既认的规范句，交回原管线判一次——判定逻辑一个字不动；
3. 没把握（缺槽位）时，直接说"我听出你在问容量，还缺 X"，并给一句可以照抄的问法；
4. 认不出是什么题时，明说范围（本系统只判四类），**不套用默认口径**。

第 2 步是"同义改写"，不是"理解"，所以规范句必须由槽位拼出来，不允许把原句原样丢回去。

## 三条不许

- **不许把读数当结论**：这里只输出"读到了什么"，`Reading` 里没有任何 verdict 字段。
- **不许猜**：阈值是否模糊（`3 左右`）交给下游 `cap_vague` / `gap_vague` 判，
  这里只用与下游同一条正则（`CAP_VALUE_RE` / `GAP_VALUE_RE`）抽数，不另写一套。
  抽不到就是抽不到，返回 `None`，不许"估一个"。
- **不许把发车时刻当占用窗**：`T1 8:00 发、T2 8:02 发` 是发车时刻，不是区间占用，
  归一成 `[8,8]` 就是把"发车"偷换成"占用"。这类只记录、只追问，不换算。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..check.core import _slot, _train_count, _windows as _scan_windows
from ..check.segments import CAP_VALUE_RE, GAP_VALUE_RE, cap_vague, gap_vague
from ..compile import section_id
from ..numeric.units import speed_to_kmh
from . import lexicon as LX

#: 全角 → 半角（只影响数字与常见标点，正文不动）
_HALF = str.maketrans("０１２３４５６７８９：（）", "0123456789:()")

#: 区段：`B—C` / `B-C` / `B 到 C` / `B至C`（单个大写字母，避免吃掉英文单词）
_PAIR_RE = re.compile(r"(?<![A-Za-z])([A-Z])\s*(?:—|–|－|-|~|到|至)\s*([A-Z])(?![A-Za-z])")

#: 区段：紧跟提示词的两个大写字母，如 `闭塞分区 BC`、`BC 区间`
_PAIR_HINT_RE = re.compile(r"(?<![A-Za-z])([A-Z])([A-Z])(?![A-Za-z])\s*(?=区段|区间|段|闭塞|分区|站间|断面)")

#: 区段：提示词后面跟的两个字母，如 `区段 BC`
_HINT_PAIR_RE = re.compile(r"(?:区段|区间|闭塞分区|分区|站间|断面|段)\s*([A-Z])([A-Z])(?![A-Za-z])")

#: N90：单字母区段，如 `C 区段容量 3` / `区段 C`。第 7 轮试跑里教师用「C 区段」提问
#: 被判对了，下一句「再加 T4…」却接不上——因为 NLU 只认两个字母的区段，remember 拿不到
#: 规范句。单字母跟在「区段/区间/段」前面或后面时同样是区段名，不该被当成英文单词。
_PAIR_HINT_SINGLE_RE = re.compile(r"(?<![A-Za-z])([A-Z])(?![A-Za-z])\s*(?=区段|区间|闭塞分区|分区|站间|断面|段)")
_HINT_PAIR_SINGLE_RE = re.compile(r"(?:区段|区间|闭塞分区|分区|站间|断面|段)\s*([A-Z])(?![A-Za-z])")

#: N110：教材/口语里不点名字母的泛指区段（「某段」「该区段」「这一段」）。
#: 只当占位区段名 `Section_未命名` 用——不在题面没给区段时凭空认成 BC/DE；
#: 拼规范句时显示为 `X 区段`，判定只吃题面自身给出的占用窗与阈值。
_GENERIC_SECTION_RE = re.compile(
    r"(?:某|该|本|这|那)(?:一)?(?:个)?(?:区段|区间|段|闭塞分区|站间|断面)")

# N115：「BC 容量 2」省略“区段”时，字母码后直接跟指标词也按区段名识别。
_CODE_METRIC_RE = re.compile(
    r"(?<![A-Za-z])([A-Z]{1,3})(?![A-Za-z0-9])\s*(?=容量|最小间隔|间隔|限速|速度)")

#: 阈值：容量类。"能力是 2 列" / "上限 2" / "最多能放 2 列"
_CAP_ALT_RE = re.compile(
    r"(?:通过能力|通行能力|输送能力|运输能力|能力|容量|上限|满载)"
    r"\s*(?:为|是|＝|=|只有|仅有|最多)?\s*(\d+(?:\.\d+)?)")

_CAP_MOST_RE = re.compile(r"最多(?:能)?(?:放|容|装|停|过)\s*(\d+(?:\.\d+)?)")

#: 阈值：间隔类。"起码要隔 3 分钟" / "要求是 3 分钟" / "至少 3 分钟"
_GAP_ALT_RE = re.compile(
    r"(?:起码|至少|不少于|不低于|不小于)\s*(?:要|得)?\s*(?:隔|相差|间隔)?\s*"
    r"(\d+(?:\.\d+)?)\s*(?:分钟|分|min)?")

_GAP_REQ_RE = re.compile(r"(?:要求|规定|标准)\s*(?:是|为)?\s*(\d+(?:\.\d+)?)\s*(?:分钟|分|min)")

#: 速度 / 限速。单位可省；省了就是"没写明"，交给检查层审口径。
_UNIT = r"(km/h|公里每小时|千米每小时|公里/小时|千米/小时|m/s|米/秒|mps)"
_LIMIT_RE = re.compile(
    r"(?:限速|最高速度|不得超过|不超过|限制速度)\s*(?:为|是|＝|=)?\s*"
    r"(\d+(?:\.\d+)?)\s*" + _UNIT + "?")
_SPEED_RE = re.compile(
    r"(?:速度|时速|跑|开|行驶|实测)\s*(?:为|是|记为|达到|达|到了|到)?\s*"
    r"(\d+(?:\.\d+)?)\s*" + _UNIT + "?")
_SPEED_BARE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*" + _UNIT)

#: 列车号
_TRAIN_RE = re.compile(r"(T\d+)")

#: 占用窗：`T1 [0,8)` / `T1 占用 [0,8)` / `T1 在 [0,8)`。
#: 注意与 `check.core._INTERVAL_RE` 的差别：那条要求必须写「占用」，而人话经常省略。
_WIN_RE = re.compile(
    r"(T\d+)\s*(?:占用|通过|在|于)?\s*([\[(])\s*(\d+(?:\.\d+)?)\s*,\s*"
    r"(\d+(?:\.\d+)?)\s*([\])])")

#: 「T1 从 0 到 8 占用」这类窗的自然写法 → 补成 `[0,8)`
_WIN_FROM_TO_RE = re.compile(
    r"(T\d+)\s*(?:在|于)?\s*(?:从)?\s*(\d+(?::\d{2})?)\s*(?:时)?\s*"
    r"(?:到|至|—|–|-|~)\s*(\d+(?::\d{2})?)\s*(?:时)?\s*(?:之间|期间)?\s*"
    r"(?:占用|通过|都?在|全在)?")

#: 发车时刻：只认"发/出发/开"，不当占用
_DEPART_RE = re.compile(r"(T\d+)\s*(\d{1,2}:\d{2})\s*(?:发|出发|始发|开出)")

#: 中文数词 + 量词（只用于"几列车""几趟"，不用于阈值）
_CN_QTY_RE = re.compile(r"([一二两三四五六七八九十])\s*(?=(?:列|趟|辆车|个车))")

#: 重叠时长：「重叠了 2 个小时」——时长不是窗，不能拿它当占用区间
_OVERLAP_LEN_RE = re.compile(r"(?:重叠|同时|共用)\D{0,4}(\d+(?:\.\d+)?)\s*个?\s*小时")

#: 方向口径：原样带走，交给既有 `direction_scope` / `direction_filter`
_DIRECTION_PHRASE_RE = re.compile(
    r"(?:只算|只按|只看|仅算|仅按|不算|不含|不按|不把)?\s*"
    r"(?:上行|下行|方向|双向|单向|两个方向)")


def _clock_hour(raw: str) -> float:
    """`8:05` → 8.0833；`8` → 8。"""
    if ":" in raw:
        h, m = raw.split(":", 1)
        return int(h) + int(m) / 60.0
    return float(raw)


def _section(text: str) -> str | None:
    """区段名 → `Section_BC`。先走既有 `section_id`，再补三种说法。

    补的三条都是"同一件事的另一种写法"：`B 到 C`（中文连接词）、`闭塞分区 BC`
    （提示词在前）、`区段 BC`（提示词在前且无连字符）。既有 `section_id` 只认
    连字符或 `XX 区段`，遇到这三种会返回 `None`，然后整句落进"签名未实现"。
    """
    got = section_id(text)
    if got:
        return got
    m = (_PAIR_RE.search(text) or _PAIR_HINT_RE.search(text) or _HINT_PAIR_RE.search(text)
         or _CODE_METRIC_RE.search(text))
    if m:
        code = m.group(1) if m.re is _CODE_METRIC_RE else f"{m.group(1)}{m.group(2)}"
        return f"Section_{code}"
    # N90：单字母区段（`C 区段` / `区段 C`）
    m = _PAIR_HINT_SINGLE_RE.search(text) or _HINT_PAIR_SINGLE_RE.search(text)
    if m:
        return f"Section_{m.group(1)}"
    # N110：泛指区段（`某段` / `该区段` / `这一段`）→ 占位名，只用于带着题面窗继续走管线
    return "Section_未命名" if _GENERIC_SECTION_RE.search(text) else None


def _show_section(sec: str | None) -> str:
    """内部区段名 → 规范句里的可读短名：占位区段显示 `X`，不冒充具体站名。"""
    plain = (sec or "").replace("Section_", "")
    return "X" if plain == "未命名" else plain


def _num(text: str, patterns) -> tuple[float | None, str, "re.Match | None"]:
    """按顺序试几组正则，返回 `(数值, 命中片段, 匹配对象)`。抽不到返回 `(None, "", None)`。"""
    for pat in patterns:
        m = pat.search(text)
        if m:
            try:
                return float(m.group(1)), m.group(0), m
            except (TypeError, ValueError):
                continue
    return None, "", None


#: 出现这些词就说明这句话在谈**方向口径或过滤器**（N57–N64 那一整套读法）。
#: 归一层不碰它：那套读法有否定、双重否定、自相矛盾三种分叉，靠"改写"只会把它们抹平——
#: 实测抹平后「按方向计，不按方向计」会变成能判，直接把口径冲突判成结论。
_DIRECTION_TOUCH = re.compile(
    r"上行|下行|方向|复线|双向|单向|只算|仅算|只看|不算|不含|不把|先不管|别管|剔除|忽略")


#: 题面里的"某时刻"：`15 时` / `14:30` / `下午 3 点`。有它就**不归一**——
#: 时刻问的是"那一刻几列"，和峰值是两种题，把时刻丢掉等于改了用户的问题（N45 的立场）。
_TIME_RE = re.compile(r"\d{1,2}\s*[:：]\s*\d{2}|\d{1,3}\s*[点时](?:\s*半|\s*\d{1,2}\s*分)?")


def _has_time(text: str) -> bool:
    return bool(_TIME_RE.search(text))


@dataclass(frozen=True)
class Reading:
    """一句话被读成了什么。**没有 verdict 字段**——这里不做判定。"""

    text: str
    kind: str = "none"                  # capacity / gap / speed / none
    section: str | None = None
    trains: tuple[str, ...] = ()
    windows: tuple[tuple[str, float, float], ...] = ()
    cap: float | None = None
    gap: float | None = None
    speed: float | None = None             # 已换算成 km/h
    speed_unit: str | None = None          # 题面写没写单位
    limit: float | None = None
    limit_unit: str | None = None
    departures: tuple[tuple[str, float], ...] = ()
    direction: str = ""
    overlap_hours: float | None = None
    hits: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    note: str = ""
    #: 阈值是模糊说法（`3 左右` / `3 到 5` / `3 余`）。这类**不归一**——归一就等于替用户
    #: 把"约 3"拍成"3"，而下游 `cap_vague` / `gap_vague` 本来是拒判的。
    vague: bool = False
    #: 句子里出现了方向口径/过滤器说法。这类**不归一**，交给 N57–N64 那套专门读法。
    direction_sensitive: bool = False
    #: 题面里有坏窗（空窗 / 写反）。坏窗要按原样报出来，归一成"没有窗"会把问题遮掉。
    broken_window: bool = False
    #: 题面里有"某时刻"（`15 时` / `14:30`）。时刻与题面窗混用是另一类语义（N45 明说不接），
    #: 归一里一旦丢掉时刻，就等于替用户把"那一刻"换成"峰值"。
    has_time: bool = False
    #: 题面说「共 N 列车」。这个数决定"证据够不够"，归一必须带着走。
    known_trains: int | None = None

    # ---------------------------------------------------------------- 判定面
    @property
    def usable(self) -> bool:
        """能不能拼出一句规范句（缺阈值就不行；缺窗可以让下游去问）。

        两种**明确不归一**：

        - `vague`：阈值是「3 左右 / 3 到 5 / 3 余」。归一等于把"约"拍成准数；
        - `direction_sensitive`：句子里谈到方向口径或过滤器。那套读法有否定、
          双重否定、自相矛盾三种分叉，改写会把它们抹平成"能判"。
        """
        if self.vague or self.direction_sensitive or self.broken_window or self.has_time:
            return False
        if self.kind == "capacity":
            return self.section is not None and self.cap is not None
        if self.kind == "gap":
            return self.section is not None and self.gap is not None
        if self.kind == "speed":
            return bool(self.trains) and (self.speed is not None or self.limit is not None)
        return False

    # ---------------------------------------------------------------- 构造面
    def canonical(self) -> str:
        """拼成系统既认的规范句。只由槽位拼，不回放原句。"""
        label = _show_section(self.section) + " 区段"
        tail = f"（{self.direction}）" if self.direction else ""
        if self.kind == "capacity":
            parts = [f"{label}容量为 {self.cap:g}。"]
            if self.known_trains:
                parts.append(f"共 {self.known_trains} 列车。")
            parts += [f"{t} 占用 [{lo:g},{hi:g})，" for t, lo, hi in self.windows]
            return "".join(parts) + f"是否超容量？{tail}"
        if self.kind == "gap":
            parts = [f"{label}最小间隔为 {self.gap:g}。"]
            if self.known_trains:
                parts.append(f"共 {self.known_trains} 列车。")
            parts += [f"{t} 占用 [{lo:g},{hi:g})，" for t, lo, hi in self.windows]
            return "".join(parts) + f"是否满足最小间隔？{tail}"
        if self.kind == "speed":
            t = self.trains[0]
            bits = []
            if self.section:
                bits.append(f"{label}")
            if self.speed is not None:
                unit = " km/h" if self.speed_unit else ""
                bits.append(f"{t} 速度记为 {self.speed:g}{unit}")
            if self.limit is not None:
                unit = " km/h" if self.limit_unit else ""
                bits.append(f"限速 {self.limit:g}{unit}")
            return "，".join(bits) + "，是否超速？"
        return ""

    def advice(self) -> str:
        """给用户一句可以照抄的问法（缺槽位时用）。"""
        label = _show_section(self.section) or "BC"
        if self.kind == "capacity":
            return (f"{label} 区段容量为 2，T1 占用 [0,8)，T2 占用 [6,10)，是否超容量？")
        if self.kind == "gap":
            return (f"{label} 区段最小间隔为 3。T1 占用 [0,10)，T2 占用 [12,20)，"
                    "是否满足最小间隔？")
        if self.kind == "speed":
            t = self.trains[0] if self.trains else "T1"
            # N108：缺车次时例句沿用用户已经给出的速度/限速，不再固定举例 132/120。
            sp = f"{self.speed:g}" if self.speed is not None else "132"
            if self.speed is not None and self.speed_unit:
                sp += " km/h"
            lim = f"{self.limit:g}" if self.limit is not None else "120"
            if self.limit is not None and self.limit_unit:
                lim += " km/h"
            return f"{t} 速度记为 {sp}，限速 {lim}，是否超速？"
        return "BC 区段容量为 2，T1 占用 [0,8)，T2 占用 [6,10)，是否超容量？"


#: 「起码要隔 3 分钟」「相隔 2 分钟」：`隔` 是动词不是名词，词表匹不上，单列一条
_GAP_VERB_RE = re.compile(r"(?:隔开|相隔|隔)\s*(?:至少|起码|不少于|不低于)?\s*\d")


def _kind(text: str) -> tuple[str, tuple[str, ...]]:
    """题的种类。优先级：超速 > 间隔 > 容量。

    为什么这个顺序：`限速 80，间隔 3` 这种混着说的句子，先按更具体的词定性；
    三类都命中时把命中词全带回去（`hits`），让证据能解释"为什么算这一类"。

    「够不够」同时属于容量与间隔两种问法（"容量够不够""间隔够不够"），所以它
    不能单独定类——先看有没有间隔词/间隔动词，没有才归容量。
    """
    speed = tuple(w for w in LX.SPEED if w in text)
    gap = tuple(w for w in LX.GAP if w in text)
    cap = tuple(w for w in LX.CAPACITY if w in text)
    if "超速" in text or "限速" in text:
        return "speed", speed or cap
    if gap or _GAP_VERB_RE.search(text):
        return "gap", gap or ("隔",)
    if cap:
        return "capacity", cap
    return "none", ()


def _windows(text: str) -> tuple[tuple[str, float, float], ...]:
    """题面里的占用窗。三种写法都认：`T1 [0,8)`、`T1 占用 [0,8)`、`T1 从 0 到 8 占用`。

    与既有 `_scan_windows` 的差别只有一条：**允许省略「占用」二字**（人话常省）。
    开闭号仍按原样取：`[0,8]` 与 `[0,8)` 的差别决定"边界那一刻算不算在占用"，
    这个差别在全闭写法下会把峰值从 1 抬到 2，不能在这里抹平。
    """
    out: list[tuple[str, float, float]] = []
    for m in _WIN_RE.finditer(text):
        lo, hi = float(m.group(3)), float(m.group(4))
        if hi > lo:
            out.append((m.group(1), lo, hi))
    seen = {(n, round(lo, 6)) for n, lo, _hi in out}
    for n, iv, regime in _scan_windows(text):
        if regime in ("normal", "point") and (n, round(iv.lo, 6)) not in seen:
            out.append((n, iv.lo, iv.hi))
    for m in _WIN_FROM_TO_RE.finditer(text):
        lo, hi = _clock_hour(m.group(2)), _clock_hour(m.group(3))
        if hi <= lo or (m.group(1), round(lo, 6)) in seen:
            continue
        out.append((m.group(1), lo, hi))
    return tuple(out)


def read(text: str) -> Reading:
    """读一句话。只读不判：抽不到就是抽不到。"""
    raw = text or ""
    t = raw.translate(_HALF)
    t = _CN_QTY_RE.sub(lambda m: str(LX.CN_DIGITS[m.group(1)]), t)
    t = t.replace("公里每小时", "km/h").replace("千米每小时", "km/h")

    kind, hits = _kind(t)
    sec = _section(t)
    trains = tuple(dict.fromkeys(_TRAIN_RE.findall(t)))

    cap = gap = speed = limit = None
    unit = None
    limit_unit = None
    vague = False
    if kind == "capacity":
        cap, _span, m = _num(t, (CAP_VALUE_RE, _CAP_ALT_RE, _CAP_MOST_RE))
        vague = bool(cap_vague(t, m)[1]) if m is not None else False
    elif kind == "gap":
        gap, _span, m = _num(t, (GAP_VALUE_RE, _GAP_ALT_RE, _GAP_REQ_RE))
        vague = bool(gap_vague(t, m)[1]) if m is not None else False
    elif kind == "speed":
        m = _LIMIT_RE.search(t)
        if m:
            limit_unit = m.group(2)
            limit = round(speed_to_kmh(float(m.group(1)), limit_unit or "km/h"), 6)
        m = _SPEED_RE.search(t) or _SPEED_BARE_RE.search(t)
        if m:
            unit = m.group(2)
            # 单位没写就是没写：**不补 km/h**。补了就等于替用户认定口径，
            # 而「30」到底是 km/h 还是 m/s，结论可以相反（N39 / D-50 的原意）。
            speed = float(m.group(1)) if unit is None else round(
                speed_to_kmh(float(m.group(1)), unit), 6)

    windows = _windows(t)
    broken = any(float(m.group(4)) <= float(m.group(3)) for m in _WIN_RE.finditer(t)) or \
        any(regime in ("empty", "inverted") for _n, _iv, regime in _scan_windows(t))
    known = _train_count(t)
    departs = tuple((m.group(1), _clock_hour(m.group(2))) for m in _DEPART_RE.finditer(t))
    overlap = _OVERLAP_LEN_RE.search(t)
    direction = ""
    dm = _DIRECTION_PHRASE_RE.search(t)
    if dm:
        direction = dm.group(0).strip()
        # 「方向」单独出现没有信息量，只有跟上行/下行/单向/双向才带
        if direction in ("方向", "按方向", "不算方向"):
            direction = ""

    missing: list[str] = []
    if kind == "capacity":
        if sec is None:
            missing.append("section")
        if cap is None:
            missing.append("capacity")
    elif kind == "gap":
        if sec is None:
            missing.append("section")
        if gap is None:
            missing.append("min_gap")
    elif kind == "speed":
        if not trains:
            missing.append("train")
        if speed is None and limit is None:
            missing.append("speed")

    note = ""
    if kind == "gap" and not windows and departs:
        note = ("题面给的是发车时刻，不是区段占用窗；发车不等于占用，不能直接换算")
        missing.append("window")

    return Reading(
        text=raw, kind=kind, section=sec, trains=trains, windows=windows,
        cap=cap, gap=gap, speed=speed, speed_unit=unit, limit=limit, limit_unit=limit_unit,
        departures=departs, direction=direction,
        overlap_hours=float(overlap.group(1)) if overlap else None,
        hits=hits, missing=tuple(missing), note=note,
        vague=vague, direction_sensitive=bool(_DIRECTION_TOUCH.search(t)),
        broken_window=broken, has_time=_has_time(t), known_trains=known,
    )


def slots_of(reading: Reading) -> tuple[dict, ...]:
    """缺的槽位，直接喂给澄清与补全层。

    容量/间隔题**没有占用窗**时也补一格：没有窗就没法算峰值，这一格比"再给个容量"
    更常缺，也确实能回答。
    """
    sec = reading.section
    if sec == "Section_未命名":
        label = "该区段"
    else:
        label = (sec or "").replace("Section_", "") + " 区段" if sec else None
    out: list[dict] = []
    for name in reading.missing:
        if name == "section":
            out.append(_slot("section", None, "是哪两个站之间的区段（如 B—C）"))
        elif name == "capacity":
            out.append(_slot("capacity", sec, f"{label or '该区段'}的容量上限（几列车）"))
        elif name == "min_gap":
            out.append(_slot("min_gap", sec, f"{label or '该区段'}要求的最小间隔（几分钟）"))
        elif name == "train":
            out.append(_slot("train", sec, "是哪一列车（如 T1）"))
        elif name == "speed":
            out.append(_slot("speed", sec, "这列车在多快（如 132 km/h）与那个区段的限速"))
    if reading.kind in ("capacity", "gap") and not reading.windows:
        who = reading.trains[0] if reading.trains else None
        out.append(_slot("window_fix", who,
                         (f"{who} 在{label or '该区段'}的占用起止时刻"
                          if who else f"{label or '该区段'}上各列车的占用起止时刻")
                         + "，也可以一次给多条（用逗号隔开）",
                         label=label))
    return tuple(out)


def known_kinds() -> tuple[str, ...]:
    """`hits` 里能解释"为什么这么读"的词表项，供证据展示。"""
    return tuple(LX.CAPACITY + LX.GAP + LX.SPEED)


__all__ = ["Reading", "read", "slots_of", "known_kinds", "field"]
