"""N82（D-97）：追问承接——第二句不必把话再说全。

## 为什么做这个

N80 的 12 人试用全部是**一次性完整问句**（36 问，每问自带区段、容量、窗）。
真实课堂/评审现场没人是这样说话的。第二句通常是：

    师-1：为什么？（凭什么是「不超」）
    企-1：再加一列 T3 占用 [10,12) 呢
    师-3：如果容量改成 1 呢
    生-1：那 XY 段呢
    生-3：去掉 T2 呢

这五句在改前**全部落兜底**——不是因为难，而是因为系统把每一句都当成"从零开始的一句话"：
`T1` 是谁、哪个段、容量多少，都得重说一遍。人对人说话不长这样。

## 做法：只补题面，不动判定

上一轮的 `detail.nlu.canonical` 是**已经归一过的完整句**（如
`BC 区段容量为 2。T1 占用 [0,8)，T2 占用 [6,10)，是否超容量？`）。追问承接就是把这句话
按用户的新意思改一处，再交回**同一条**判定管线：

| 用户说法 | 改哪一处 | 例 |
|---|---|---|
| 再加 / 还有 / 同时 + 一段窗 | 在「是否…」前插一段占用 | `…T2 占用 [6,10)，T3 占用 [10,12)，是否超容量？` |
| 去掉 / 删掉 + 车次 | 删掉那一段 | `…T1 占用 [0,8)，是否超容量？` |
| 容量改成 N / 间隔改成 N | 换阈值 | `BC 区段容量为 1。…` |
| 那 X 段呢 / 换成 X 段 | 换区段名 | `XY 区段容量为 2。…` |
| 为什么 / 凭什么 / 依据 | 不重判，复述上一轮 | — |

**三条边界**（破了就是骗人）：

1. **只说补成了什么**。每次承接都在正文前写「〔承接〕按上一问补成：<完整句>」，
   用户可以自己判断补得对不对——补错了是他的原话有歧义，不是系统替他决定。
2. **不承接非判定题**。上一轮是释义 / 元信息 / 转交 / 计算时没有 `canonical`，一律不接，
   照常当新问题处理（宁可不接，也不猜）。
3. **不改判定逻辑**。承接只生成一句更完整的话，结论仍由原管线给出；承接后的句子与
   用户自己完整打出来的一句，走的是**同一条**代码路径（测试 `test_承接等于重打一遍` 钉死）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .scene_edit import apply_window_changes, is_structured_revision

#: 追问里出现的占用窗。允许中间有「占用」二字（规范句里就带着），车次名必填——
#: 否则「再加 [10,12)」不知道该记在谁名下。
_WIN = re.compile(
    r"([A-Za-z][A-Za-z0-9_]*)\s*(?:占用)?\s*[\[(]\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*[\])]")
#: 只给了区间、没给车次（`[10,12) 呢`）：窗认得，但不知道该记在谁名下。
_WIN_ANY = re.compile(
    r"[\[(]\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*[\])]")
#: 「是否超容量？」这类收尾，用来在它前面插新窗。
_TAIL = re.compile(r"[，,]?\s*是否[^？?]*[？?]\s*$")
#: 阈值改写的两种说法。
_CAP = re.compile(r"(?:容量|上限)\s*(?:改成|改为|变成|换成|是|为)\s*(\d+(?:\.\d+)?)")
_GAP = re.compile(r"(?:最小间隔|间隔)\s*(?:改成|改为|变成|换成|是|为)\s*(\d+(?:\.\d+)?)")
#: N89：超速题的阈值/速度改写。「限速改成 100 呢」「速度改成 60 km/h 呢」。
_SU = r"(?:\s*(km/h|千米/小时|公里/小时|千米每小时|公里每小时|m/s|米/秒))?"
#: N111：`加 T3 占用 [8,12) 呢` 里的「加」也是追加口令（原先只认「再加/加上/还有」）。
_ADD_CUE = re.compile(r"(?:^|[\s，,])加(?:上)?\s*[A-Za-z]")
_LIMIT_CHG = re.compile(
    r"(?:限速|限制速度|限速值)\s*(?:改成|改为|变成|换成|调成|调到|提高到|提到|放宽到|降到|是|为)"
    rf"\s*(\d+(?:\.\d+)?){_SU}")
_SPEED_CHG = re.compile(
    rf"(?:速度|车速|跑|记为)\s*(?:改成|改为|变成|换成|调成|调到|是|为|记为)\s*(\d+(?:\.\d+)?){_SU}")
_LIMIT_ORIG = re.compile(
    r"(限速(?:值)?\s*)\d+(?:\.\d+)?(?:\s*(?:km/h|千米/小时|公里/小时|千米每小时|公里每小时|m/s|米/秒))?")
_SPEED_ORIG = re.compile(
    r"((?:速度|车速|跑)\s*(?:记为|为|是)?\s*)\d+(?:\.\d+)?(?:\s*(?:km/h|千米/小时|公里/小时|千米每小时|公里每小时|m/s|米/秒))?")
#: 换区段：`那 XY 段呢` / `换成 AB 段` / `XY 区段呢`。
_SEC = re.compile(r"^(?:那|那么|换成|换到|改到)?\s*([\w\u4e00-\u9fa5—\-]{1,10}?)\s*(?:区段|段)?\s*(?:呢|怎么样|如何|会怎样)[？?]?\s*$")
#: 「为什么」的几种说法（整句匹配，避免把「为什么 BC 段超容量」当成追问依据）。
_WHY = ("为什么", "凭什么", "依据", "证据", "为什么这么判", "怎么说", "怎么算的", "再说一遍")
#: 没有上文时，这几句不能按「没读准」处理——它们读得准，缺的是上一句。
_ORPHAN = ("然后呢", "还有呢", "接着呢", "什么意思", "啥意思", "再讲一遍", "换个说法")
_ORPHAN_NOTE = (
    "「{say}」这类话要接着上一句才成立，我现在手上没有上一问。\n"
    "你可以把条件一起写出来，例如：「BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗」；\n"
    "答完再问「为什么」，我会把判定依据和用到的数据摊给你看。"
)
#: 说要加一段占用，却没给车次或起止。
_START_ONLY = re.compile(r"从\s*\d+\s*点?\s*(?:开始|起)")
_NEED_WINDOW_NOTE = (
    "要加一段占用，我得知道**哪列车**、**从几点到几点**——这两样缺一样都判不了，"
    "我不会替你编一段。\n"
    "可以这样说：「再加 T3 [10,12)」，或者说「T3 从 10 点到 12 点」。"
)
_NEED_TRAIN_NOTE = (
    "这段占用记在**哪列车**名下？给个车次号我才能加进去——没有车次就分不清"
    "是同一列车占用两处（那是数据自相矛盾）还是两列车。\n"
    "可以这样说：「T3 [10,12)」或「再加 T3 [10,12)」。"
)


@dataclass(frozen=True)
class Turn:
    """上一轮的「可承接部分」。

    判定题填 `canonical`（规范句）；计算题（N84）没有规范句，填 `task`
    （`travel_time` / `speed_from_time` / `headway_capacity` / `capacity_demand` /
    `interval_overlap`），追问时按任务换掉上一问里的某个数再算一遍。
    """

    question: str
    canonical: str
    kind: str
    section: str | None
    answer: str
    verdict: str | None
    note: str
    task: str = ""

    @property
    def is_compute(self) -> bool:
        return self.task != ""

    @property
    def labels(self) -> str:
        """计算题上一问里「能改的那几个数」的中文名，给提示用。"""
        return "、".join(_TASK_PARAMS.get(self.task, {}).values())


@dataclass(frozen=True)
class Plan:
    """承接方案：`kind` 说明改了哪一处，`question` 是补全后的完整句（why 时为空）。"""

    kind: str
    question: str | None
    note: str


#: N84（D-99）：计算题的追问——把上一问里的某个数换掉，再算一遍。
#: 判定题承接的是「规范句」；计算题没有规范句，承接的是**上一问的原话 + 任务类型**。
_N = r"\d+(?:\.\d+)?"
_RE_SPEED_Q = re.compile(rf"({_N})\s*(km/h|千米/时|公里/小时|千米每小时|公里每小时|千米每时|公里每时|m/s|米/秒)")
_RE_DIST_Q = re.compile(
    rf"({_N})\s*(km|千米|公里|m|米)(?!\s*(?:/|per\b)|\s*每|[A-Za-z])")
_RE_TIME_Q = re.compile(
    rf"({_N})\s*(小时|分钟|min|分(?![钟])|(?<![/A-Za-z])h(?![A-Za-z])|秒|(?<![/A-Za-z])s(?![A-Za-z]))")
_RE_CAP_Q = re.compile(rf"(通行能力|需求)\s*(?:为|是|改成|改为|换成)?\s*({_N})")
_RE_WIN_Q = re.compile(
    rf"([A-Za-z][A-Za-z0-9_]*)?\s*([\[(])\s*({_N})\s*,\s*({_N})\s*([\])])")
_RE_ORIG_SPEED = re.compile(rf"{_N}\s*(?:km/h|千米/时|公里/小时|千米每小时|公里每小时|千米每时|公里每时|m/s|米/秒)")
_RE_ORIG_DIST = re.compile(
    rf"{_N}\s*(?:km|千米|公里|m|米)(?!\s*(?:/|per\b)|\s*每|[A-Za-z])")
_RE_ORIG_TIME = re.compile(
    rf"{_N}\s*(?:小时|分钟|min|分(?![钟])|(?<![/A-Za-z])h(?![A-Za-z]))")
_RE_ORIG_HEADWAY = re.compile(
    rf"(?:最小间隔|间隔)\s*{_N}\s*(?:分钟|min|分(?![钟])|小时|(?<![/A-Za-z])h(?![A-Za-z]))")
_RE_ORIG_CAP = re.compile(rf"通行能力\s*(?:为|是)?\s*{_N}")
_RE_ORIG_DEM = re.compile(rf"需求\s*(?:为|是)?\s*{_N}")

#: 每个计算任务「上一问里能换的那个数」。键 → 中文名。
_TASK_PARAMS: dict[str, dict[str, str]] = {
    "travel_time": {"distance": "距离", "speed": "速度"},
    "speed_from_time": {"distance": "距离", "time": "用时"},
    "headway_capacity": {"headway": "最小间隔"},
    "capacity_demand": {"capacity": "通行能力", "demand": "需求"},
    "interval_overlap": {"window": "占用窗"},
}
_TASK_CN: dict[str, str] = {
    "travel_time": "行程时间（距离 ÷ 速度）",
    "speed_from_time": "平均速度（距离 ÷ 用时）",
    "headway_capacity": "按最小间隔算每小时通过能力",
    "capacity_demand": "通行能力与需求比较",
    "interval_overlap": "两段占用窗是否重叠",
    # N107：这四类暂时只接「为什么」，不接单参数改写（改写会如实提示重写整句）。
    "speed_convert": "速度单位换算",
    "unit_convert": "时间单位换算核对",
    "sum": "同单位求和",
    "milp_order": "单线区段顺序占用最小总延误",
}
#: N107：可被 `remember` 记住以便「为什么」复述的计算任务（`_TASK_PARAMS` 里的是还能改数的）。
_REMEMBER_COMPUTE_TASKS = frozenset(_TASK_CN)
#: 剥掉「换成 / 改成 / 呢 / 距离」这些说法后，若什么都不剩，才算「只改了一个数」的追问。
_FILLERS = ("换成", "改成", "改为", "变成", "如果是", "如果", "若是", "假设", "假如", "按", "那么", "那",
            "把", "将",  # N88：真机试跑「把 T2 改成 [8,9) 呢」只多一个“把”就整句拒答
            "的话", "会怎样", "怎么样", "多少", "多久", "多快", "多长", "几小时", "几列", "平均速度",
            "最小间隔", "通行能力", "速度", "距离", "用时", "时间", "间隔", "需求", "占用窗", "占用",
            "窗", "列车", "车次", "跑完", "走完", "经过", "完", "改", "换", "成", "是", "跑", "用", "要", "能",
            "开", "呢", "试试", "看看", "再算", "算", "的")


def _strip_change(text: str, span: tuple[int, int]) -> str:
    """把「被换掉的那个量」和套话都剥掉，剩下的应是空串（才是只改一个数的追问）。"""
    rest = text[: span[0]] + text[span[1]:]
    rest = re.sub(r"[\s，,。？?！!、：:]+", "", rest)
    for w in _FILLERS:
        rest = rest.replace(w, "")
    return rest


_REWRITE_CUES = ("换成", "改成", "改为", "变成", "如果是", "如果", "若是", "假设", "假如", "按", "那")

#: N103：跨题型短改写（上一问容量题，下一句「最小间隔改成 4 分钟呢」；或反过来）。
_CROSS_GAP = re.compile(
    r"(?:最小间隔|间隔)\s*(?:改成|改为|变成|换成|调成|调整为|是|为)?\s*(\d+(?:\.\d+)?)\s*(?:分钟|min|分(?!钟))?")
_CROSS_CAP = re.compile(
    r"(?:容量|上限)\s*(?:改成|改为|变成|换成|调成|调整为|是|为)?\s*(\d+(?:\.\d+)?)")


def _cross_target(t: str) -> tuple[str, str] | None:
    """识别「只换一个跨题型阈值」的短句：返回 (目标题型, 阈值)。"""
    if _WIN.search(t):
        return None
    if not (any(c in t for c in _REWRITE_CUES) or t.rstrip("？? ").endswith(("呢", "怎么样", "如何"))):
        return None
    if any(k in t for k in ("是否", "超容量", "满足", "判", "区段", "段")):
        return None
    mg, mc = _CROSS_GAP.search(t), _CROSS_CAP.search(t)
    if mg and not mc:
        return "gap", mg.group(1)
    if mc and not mg:
        return "capacity", mc.group(1)
    return None


def _cross_synthesize(turn: Turn, target: str, val: str) -> str | None:
    """沿用上一问的区段与占用窗，拼出目标题型的规范句；缺区段或缺窗就不拼（不猜）。"""
    c = turn.canonical or ""
    if not c:
        return None
    head, _rest = _head_and_rest(c)
    m = re.match(r"^\s*([^\s，。]+?)\s*区段", head)
    wins = _windows_segment(c)
    if not m or not wins:
        return None
    sec = m.group(1)
    if target == "gap":
        return f"{sec} 区段最小间隔为 {val}。" + "，".join(wins) + "，是否满足最小间隔？"
    return f"{sec} 区段容量为 {val}。" + "，".join(wins) + "，是否超容量？"


def _cross_plan(turn: Turn, t: str) -> Plan | None:
    got = _cross_target(t)
    if got is None:
        return None
    target, val = got
    if turn.kind == target:
        return None
    q = _cross_synthesize(turn, target, val)
    label = "最小间隔" if target == "gap" else "容量"
    if q is None:
        return Plan(
            "cross_need_context", None,
            f"这是一次跨题型改写（上一问是 {turn.kind}，这句改成 {target}），但上一问里没有可沿用的区段/占用窗，"
            "我不凭空补——请把新问题完整写出（区段、阈值与占用窗），这句不会被当成补格。")
    return Plan(f"cross_to_{target}", q,
                f"跨题型承接：沿用上一问的区段与占用窗，按{label}阈值 {val} 改判「{label}」")


def _is_rewrite_sentence(t: str, span: tuple[int, int]) -> bool:
    """剥掉「被换掉的那个数」后什么都不剩，**并且**句子带着改写口气（或就是个「…呢」）。

    反例（N84 实测踩过）：上一问是行程时间，下一句完整地问
    「120 km 跑完，平均速度是多少？」——它只是恰好也含一个「120 km」，
    剥掉后剩下的「跑完/平均速度/是多少」全是虚词，不能因此把它当成「改距离」。
    """
    if _strip_change(t, span) != "":
        return False
    if any(c in t for c in _REWRITE_CUES):
        return True
    return t.rstrip("？?。 ").endswith("呢")


def _compute_turn(ans, question: str) -> Turn | None:
    """计算题的答复 → 可承接的 `Turn`（只认真算出来 / 给了结论的那种）。"""
    if getattr(ans, "action", None) != "explain" or getattr(ans, "mode", None) != "compute":
        return None
    detail = getattr(ans, "detail", None) or {}
    box = detail.get("compute") if isinstance(detail, dict) else None
    if not isinstance(box, dict):
        return None
    task = str(box.get("task") or "")
    if task not in _REMEMBER_COMPUTE_TASKS:
        return None
    if str(box.get("status") or "") == "NOT_APPLICABLE":
        return None
    return Turn(
        question=question,
        canonical="",
        kind="compute",
        section=None,
        answer=getattr(ans, "text", "") or "",
        verdict=getattr(ans, "verdict", None),
        note=str(box.get("note") or ""),
        task=task,
    )


def _unsupported(turn: Turn) -> str:
    cn = _TASK_CN.get(turn.task, turn.task)
    labels = turn.labels or "（无）"
    if not turn.labels:
        return (f"上一问是「{cn}」，这道算式暂不支持只改一个数重算。\n"
                f"请把新条件完整写一句，我按新问题重算。\n"
                f"（「为什么」仍可直接问，我会原样复述上一问的依据。）")
    return (f"上一问是「{cn}」，能换的数只有：{labels}。「{turn.question}」里别的量是算出来的结果，"
            f"不能直接当条件改。\n要改就照上一问能换的那几个说，例如：「换成 100 km/h 呢」「距离改成 240 km 呢」。\n"
            f"或者把新问题完整说一句，我按新问题重算。")


def _plan_compute(t: str, turn: Turn) -> Plan | None:
    """计算题的第二句：`换成 100 km/h 呢` / `距离改成 240 km 呢` / `改成 4 分钟呢`。"""
    params = _TASK_PARAMS.get(turn.task) or {}
    # N111：单线延误（milp_order）不支持改单数，给出明确承接说明，别漏成新题澄清。
    if turn.task == "milp_order" and re.search(r"\d", t) \
            and any(c in t for c in _REWRITE_CUES) and len(t) <= 40:
        return Plan("compute_unsupported", None, _unsupported(turn))

    # ① 通行能力 vs 需求：`需求改成 2000`
    if turn.task == "capacity_demand":
        m = _RE_CAP_Q.search(t)
        span = None
        if m:
            tail = re.match(r"\s*(?:veh/h|辆/h|辆每小时|pcu/h)", t[m.end():])
            span = (m.start(), m.end() + (tail.end() if tail else 0))
        if m and _is_rewrite_sentence(t, span):
            key = m.group(1)
            num = m.group(2)
            if key == "通行能力" and "capacity" not in params or key == "需求" and "demand" not in params:
                return Plan("compute_unsupported", None, _unsupported(turn))
            pat = _RE_ORIG_CAP if key == "通行能力" else _RE_ORIG_DEM
            new_q = pat.sub(f"{key} {num}", turn.question, count=1)
            if new_q == turn.question:
                # N109：上一问用英文标签写过（如 capacity 1800 veh/h，demand 1950 veh/h），
                # 中文「需求改成 2100 veh/h 呢」在原话里找不到「需求」可替换。
                # 直接从原话读出两个数、用中文标签重写成规范计算句，仍走同一条数值管线。
                cm = re.search(rf"(?:通行能力|capacity)\s*(?:为|是|改成|改为|换成|=|:|：)?\s*({_N})",
                               turn.question, re.I)
                dm = re.search(rf"(?:需求|demand)\s*(?:为|是|改成|改为|换成|=|:|：)?\s*({_N})",
                               turn.question, re.I)
                if not (cm and dm):
                    return Plan("compute_unsupported", None, _unsupported(turn))
                cv, dv = cm.group(1), dm.group(1)
                if key == "通行能力":
                    cv = num
                else:
                    dv = num
                new_q = f"通行能力 {cv}，需求 {dv}，超出多少"
            return Plan("compute_rewrite", new_q, f"把「{key}」换成 {num}，其余不动，再算一遍")
        # N89：只说「换成 2000 veh/h 呢」——上一问里通行能力、需求都是 veh/h，不猜改哪一个
        bare = re.search(rf"({_N})\s*(?:veh/h|辆/h|辆每小时|pcu/h)", t)
        if bare and _is_rewrite_sentence(t, bare.span()):
            return Plan("compute_need", None,
                        "上一问里有两个 veh/h 的量：通行能力和需求。要改的是哪一个？"
                        f"请说「需求改成 {bare.group(1)} veh/h 呢」或「通行能力改成 {bare.group(1)} veh/h 呢」，"
                        "我再按新数重算。")
        return None

    # ② 重叠题：`T2 换成 [9,12) 呢`——必须带车次，不然不知道换哪一段
    if turn.task == "interval_overlap":
        # N90：两段窗一起重写（第 7 轮学生 S26：「那 T1 [0,8) 和 T2 [7,10) 呢」）。
        # 上一问也是两段窗，这里按出现顺序把两段都换掉，其余句子不动。
        wins = list(_RE_WIN_Q.finditer(t))
        if len(wins) >= 2:
            two = wins[:2]
            spans = [m.span() for m in two]
            rest = t[:spans[0][0]] + t[spans[0][1]:spans[1][0]] + t[spans[1][1]:]
            rest = re.sub(r"[\s，,。？?！!、：:]+", "", rest)
            for w in ("那么", "那", "如果", "若是", "假设", "假如", "把", "将", "和", "与", "跟",
                      "改成", "换成", "改为", "变成", "占用窗", "两段", "这两段", "两个", "都",
                      "分别", "呢", "的话", "试试", "看看", "再算", "算", "再判"):
                rest = rest.replace(w, "")
            if rest == "" and (any(c in t for c in _REWRITE_CUES)
                               or t.rstrip("？?。 ").endswith("呢")):
                if any(not m.group(1) for m in two):
                    return Plan("compute_need", None,
                                "要换哪两段窗？两段都带上车次号我才能换，例如：「那 T1 [0,8) 和 T2 [7,10) 呢」。")
                originals = list(_RE_WIN_Q.finditer(turn.question))
                if len(originals) != 2:
                    return Plan("compute_unsupported", None,
                                f"上一问里不是两段占用窗，换不了。上一问是：{turn.question}")
                out, pos = [], 0
                for om, nm in zip(originals, two):
                    out.append(turn.question[pos:om.start()])
                    out.append(f"{nm.group(1)} {nm.group(2)}{nm.group(3)},{nm.group(4)}{nm.group(5)}")
                    pos = om.end()
                out.append(turn.question[pos:])
                new_q = "".join(out)
                said = "、".join(f"{m.group(1)} {m.group(2)}{m.group(3)},{m.group(4)}{m.group(5)}"
                                for m in two)
                return Plan("compute_rewrite", new_q,
                            f"把两段占用窗换成 {said}，其余不动，再算一遍")
        mw = _RE_WIN_Q.search(t)
        if not mw:
            return None
        name = mw.group(1)
        start = mw.start()
        if not name:
            # 车次和窗之间夹着「换成 / 的窗」：从窗前面的文字里把车次捡出来
            pre = t[: mw.start()]
            mm = re.search(r"([A-Za-z][A-Za-z0-9_]*)[^A-Za-z0-9]*$", pre)
            if mm:
                name, start = mm.group(1), mm.start()
        if not _is_rewrite_sentence(t, (start, mw.end())):
            return None
        if not name:
            return Plan("compute_need", None,
                        "要换哪一段窗？带上车次号我才能换，例如：「T2 换成 [9,12) 呢」。")
        _n0, op, a, b, cl = mw.groups()
        pat = re.compile(rf"{re.escape(name)}\s*(占用)?\s*[\[(]\s*{_N}\s*,\s*{_N}\s*[\])]")
        mt = pat.search(turn.question)
        if not mt:
            return Plan("compute_unsupported", None,
                        f"上一问里没有叫「{name}」的占用窗，换不了。上一问是：{turn.question}")
        # 原句写「T2 占用 [..)」就保留「占用」，原句写「T2 [..)」就保持原写法。
        word = " 占用" if mt.group(1) else ""
        raw = f"{name}{word} {op}{a},{b}{cl}"
        new_q = pat.sub(raw, turn.question, count=1)
        return Plan("compute_rewrite", new_q, f"把 {name} 的占用窗换成 {op}{a},{b}{cl}，其余不动，再算一遍")

    # ③ 距离 / 速度 / 时间：句子里恰好出现一个量
    cands = []
    for cat, rx in (("speed", _RE_SPEED_Q), ("distance", _RE_DIST_Q), ("time", _RE_TIME_Q)):
        m = rx.search(t)
        if m:
            cands.append((cat, m))
    # 「80 公里每小时」里的「80 公里」也会被距离正则先咬一口——落在一个速度量里面的距离不算数
    if len(cands) == 2 and cands[0][0] == "speed" and cands[1][0] == "distance":
        s0, s1 = cands[0][1].span(), cands[1][1].span()
        if s0[0] <= s1[0] and s1[1] <= s0[1]:
            cands = [cands[0]]
    if len(cands) != 1:
        return None
    cat, m = cands[0]
    if not _is_rewrite_sentence(t, m.span()):
        return None

    key = "headway" if turn.task == "headway_capacity" and cat == "time" else cat
    if key not in params:
        return Plan("compute_unsupported", None, _unsupported(turn))
    raw = re.sub(r"\s+", " ", m.group(0)).strip()
    # N109：名义与单位对不上时别默默替他改口——「距离改成 90 km/h 呢」解析出的
    # 是速度量（cat=speed），但用户嘴上说的是「距离」。明说矛盾并给两种改法，
    # 既不算数也不猜。没点名参数（「换成 100 km/h 呢」）仍照旧按单位认。
    _said = {"speed": r"速度|车速", "distance": r"距离", "time": r"用时|时间|小时数"}
    _label_cn = {"speed": "速度", "distance": "距离", "time": "用时", "headway": "最小间隔"}
    said_cats = [k for k, rx in _said.items() if re.search(rx, t)]
    headway_time = turn.task == "headway_capacity" and said_cats == ["time"]
    if said_cats and key not in said_cats and not headway_time:
        wrong = said_cats[0]
        wrong_label = params.get(wrong) or _label_cn.get(wrong, wrong)
        right_label = params.get(key) or _label_cn.get(key, key)
        if wrong in params:
            return Plan("compute_need", None,
                        f"你说改「{wrong_label}」，但给的是「{raw}」——那是{right_label}的单位/取值，"
                        f"不是{wrong_label}。要改{right_label}请说「{right_label}改成 {raw} 呢」；"
                        f"要改{wrong_label}，请把{wrong_label}写成带对应单位的数值。")
        allowed = "、".join(params.values())
        return Plan("compute_need", None,
                    f"你说改「{wrong_label}」，但这道题能换的只有：{allowed}；"
                    f"「{wrong_label}」不是这里的输入（或是算出来的结果），不能直接改，"
                    f"而且「{raw}」给的是{right_label}的单位/取值。"
                    f"要改{right_label}请说「{right_label}改成 {raw} 呢」。")
    if key == "speed":
        new_q = _RE_ORIG_SPEED.sub(raw, turn.question, count=1)
    elif key == "distance":
        new_q = _RE_ORIG_DIST.sub(raw, turn.question, count=1)
    elif key == "time":
        new_q = _RE_ORIG_TIME.sub(raw, turn.question, count=1)
    else:  # headway
        new_q = _RE_ORIG_HEADWAY.sub(f"最小间隔 {raw}", turn.question, count=1)
    if new_q == turn.question:
        return Plan("compute_unsupported", None, _unsupported(turn))
    label = params[key]
    return Plan("compute_rewrite", new_q, f"把「{label}」换成 {raw}，其余不动，再算一遍")


_CHECK_KIND_TO_NLU = {"capacity": "capacity", "gap": "gap", "speed_unit": "speed"}


def _recover_direct_check(ans, question: str, detail: dict) -> Turn | None:
    """N89：同义改写直接走文本检查器时，`detail.nlu` 没挂，但这句话本身读得完整。

    70 人试跑里学生问「BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗」
    被判对了，下一句「容量改成 1 呢」却被当成从零开始的新题、还反过来说"没有上一问"。
    这里只对**题面自己就判得出**（trace 里是 `check:source=text`）且 NLU 读全了的轮次补回规范句；
    知识库路径（facts 给的）不补——题面本身信息不全，补出来的句子会换结论。
    """
    if getattr(ans, "action", None) != "explain":
        return None
    trace = tuple(getattr(ans, "trace", ()) or ())
    if "check:source=text" not in trace:
        return None
    kind = _CHECK_KIND_TO_NLU.get(str(detail.get("kind") or ""))
    if kind is None:
        return None
    from .utterance import read

    r = read(question)
    if not getattr(r, "usable", False) or str(getattr(r, "kind", "")) != kind:
        return None
    return Turn(
        question=question,
        canonical=r.canonical(),
        kind=kind,
        section=getattr(r, "section", None),
        answer=getattr(ans, "text", "") or "",
        verdict=getattr(ans, "verdict", None),
        note=str(detail.get("note") or ""),
    )


def remember(ans, question: str) -> Turn | None:
    """把一轮答复收成可承接的 `Turn`。

    判定题看 `detail.nlu.canonical`（N89 起：直接走文本检查器的同义问法从 NLU 补回规范句）；
    计算题（N84）看 `detail.compute.task`；
    释义 / 元信息 / 转交既没有规范句也不是计算题 → `None`（下一句不硬接）。
    """
    detail = getattr(ans, "detail", None) or {}
    nlu = detail.get("nlu") or {}
    canonical = nlu.get("canonical")
    if not canonical:
        # N113：拓扑题没有 NLU 规范句，但「为什么」仍应能复述上一问，不误报没有上一问。
        if str(detail.get("kind")) == "topology" and getattr(ans, "verdict", None):
            return Turn(question=question, canonical="", kind="topology", section=None,
                        answer=getattr(ans, "text", "") or "",
                        verdict=getattr(ans, "verdict", None),
                        note=str(detail.get("note") or ""))
        return _recover_direct_check(ans, question, detail) or _compute_turn(ans, question)
    return Turn(
        question=question,
        canonical=canonical,
        kind=str(nlu.get("kind") or ""),
        section=nlu.get("section"),
        answer=getattr(ans, "text", "") or "",
        verdict=getattr(ans, "verdict", None),
        note=str(detail.get("note") or ""),
    )


def recall(question: str, ans) -> Turn | None:
    """补格补完的那一轮也收成可承接的 `Turn`。

    和 `remember` 的差别：补格之后题面已经是通顺的整句，`detail.nlu` 不会再挂，
    这份状态就断了——「为什么」会回「这句要接着上一句才成立」。这里直接用 NLU 读它，
    把规范句取回来（`reading.canonical()` 与 `remember` 那条路同一个来源）。
    """
    t = remember(ans, question)
    if t is not None:
        return t
    from .utterance import read

    r = read(question)
    if not getattr(r, "usable", False):
        return None
    detail = getattr(ans, "detail", None) or {}
    return Turn(
        question=question,
        canonical=r.canonical(),
        kind=str(getattr(r, "kind", "") or ""),
        section=getattr(r, "section", None),
        answer=getattr(ans, "text", "") or "",
        verdict=getattr(ans, "verdict", None),
        note=str(detail.get("note") or ""),
    )


def _is_why(text: str) -> bool:
    t = text.strip().rstrip("？?。 ")
    if t in _WHY:
        return True
    # 「为什么」「凭什么」后面跟一小截指代也算（为什么没超 / 凭什么说不超）
    if any(t.startswith(k) and len(t) <= len(k) + 8 for k in ("为什么", "凭什么")):
        return True
    # N97：英文追问「Why? / How do you know?」等（整句匹配，避免劫持正常英文题）
    from ..modes import followup_en
    return followup_en.is_why(t)


def _is_bare_window(text: str) -> bool:
    """整句只有一段窗 + 一句语气词：`T3 [10,12) 呢` / `[10,12) 会不会超`。

    这一步是有意的：用户补窗时通常不再说「再加」。但只在**整句几乎就是那段窗**时认，
    句子里有别的内容（例如「T3 [10,12) 为什么不算重叠」）就不猜。
    """
    t = text.strip()
    m = _WIN_ANY.search(t)
    if not m:
        return False
    rest = (t[: m.start()] + t[m.end():]).strip()
    rest = re.sub(r"[\s，,。？?！!、]+", "", rest)
    return len(rest) <= 4


def _is_orphan(text: str) -> bool:
    """离开上一句就不成立的那类话（第一句就是「为什么」）。"""
    t = text.strip().rstrip("？?。 ")
    return t in _ORPHAN or _is_why(t) and len(t) <= 4


def _split_tail(canonical: str) -> tuple[str, str]:
    """`…T2 占用 [6,10)，是否超容量？` → (…T2 占用 [6,10)，, 是否超容量？)"""
    m = _TAIL.search(canonical)
    if not m:
        return canonical.rstrip("，, "), ""
    return canonical[: m.start()].rstrip("，, "), m.group(0).lstrip("，, ").strip()


def _windows_segment(canonical: str) -> list[str]:
    return [m.group(0) for m in _WIN.finditer(canonical)]


def _norm_window(name: str, a: str, b: str) -> str:
    """统一写成规范句的样式：`T3 占用 [10,12)`。"""
    return f"{name} 占用 [{float(a):g},{float(b):g})"


def _head_and_rest(canonical: str) -> tuple[str, str]:
    """把开头那句「BC 区段容量为 2。」拆出来，便于换区段/换阈值。"""
    i = canonical.find("。")
    return (canonical[: i + 1], canonical[i + 1:].strip()) if i > 0 else (canonical, "")


def _plan_speed(t: str, turn: Turn) -> Plan | None:
    """超速题的改写：只换限速或只换实测速度（也可两项同时补单位/改写），其余不动。

    在**上一问原话**上改，不在 NLU 规范句上改：规范句里单位被规整掉了
    （`T1 速度记为 90，限速 80，是否超速？` 不带 km/h），改写后重判会因为
    「90 没写单位」被拒；原话里若写了 km/h / m/s 就原样保留。
    """
    m_l = _LIMIT_CHG.search(t)
    m_s = _SPEED_CHG.search(t)
    if not (m_l or m_s):
        return None
    new_q, notes = turn.question, []
    if m_l:
        val = m_l.group(1) + (f" {m_l.group(2)}" if m_l.group(2) else "")
        new_q2, n = _LIMIT_ORIG.subn(lambda mm: mm.group(1) + val, new_q, count=1)
        if n and new_q2 != new_q:
            new_q = new_q2
            notes.append(f"把「限速」改成 {val}")
    if m_s:
        val = m_s.group(1) + (f" {m_s.group(2)}" if m_s.group(2) else "")
        new_q2, n = _SPEED_ORIG.subn(lambda mm: mm.group(1) + val, new_q, count=1)
        if n and new_q2 != new_q:
            new_q = new_q2
            who = turn.canonical.split("，")[0].split()[0]
            notes.append(f"把「{who} 的速度」改成 {val}")
    if not notes or new_q == turn.question:
        return None
    kind = "set_speed_limit" if m_l and m_s else ("set_limit" if m_l else "set_speed")
    return Plan(kind, new_q, "、".join(notes) + "，其余不动，再判一遍")


def plan(text: str, turn: Turn | None) -> Plan | None:
    """看一眼这句话是不是在接着上一轮说；不是就返回 `None`（照常当新问题）。"""
    t = (text or "").strip()
    if not t:
        return None
    # N97：纯英文追问走英文改写器；补出来的完整英文问句仍交回同一条双语管线。
    from ..modes import followup_en
    from ..modes.lang import is_english
    if is_english(t):
        got = followup_en.plan(t, turn)
        return Plan(*got) if got is not None else None

    if turn is None:
        # 没有上文，但这句话本身离开上文就不成立（「为什么」「然后呢」）。
        # 这时候说「我没读准」是答非所问——它读得很准，只是缺上一句。
        if _is_orphan(t):
            return Plan("orphan", None, _ORPHAN_NOTE.format(say=t))
        return None

    if _is_why(t):
        return Plan("why", None,
                    "这一句是在问上一问的依据，我不重判——把上一问的答复原样再给一遍"
                    "（结论与证据都在里面）。")

    if turn.is_compute:
        # N84：计算题的第二句（换成 100 km/h 呢）按上一问原话换一个数，再走同一条算术管线
        got = _plan_compute(t, turn)
        if got is not None:
            return got
        # N103：计算题后突然改问容量/最小间隔阈值——不把下一句吞成补格
        return _cross_plan(turn, t)

    if turn.kind == "speed":
        # N89：超速题的第二句（限速改成 100 呢 / 速度改成 60 呢）
        got = _plan_speed(t, turn)
        if got is not None:
            return got

    head, rest = _head_and_rest(turn.canonical)
    base, tail = _split_tail(rest) if rest else _split_tail(turn.canonical)

    # ① 加一段窗（带「再加」直接算；只丢一段窗和「呢」也算——补一句占用是这里最常做的事）
    if _WIN.search(t) and (
            any(k in t for k in ("再加", "加上", "还有", "同时", "另外"))
            or _ADD_CUE.search(t) or _is_bare_window(t)):
        add = [_norm_window(*m.groups()) for m in _WIN.finditer(t)]
        if add:
            new_rest = base + "，" + "，".join(add) + ("，" + tail if tail else "")
            return Plan("add_window", head + new_rest,
                        f"往后追加 {len(add)} 段占用，其余不动")

    # ①b 说要加，但没给车次或起止——问清楚，不猜
    if _is_bare_window(t) and not _WIN.search(t):
        return Plan("need_window", None, _NEED_TRAIN_NOTE)
    if any(k in t for k in ("再来", "再加", "加一段", "多一列", "再多")) \
            or _ADD_CUE.search(t) or _START_ONLY.search(t):
        return Plan("need_window", None, _NEED_WINDOW_NOTE)

    # ② 去掉一段窗
    if any(k in t for k in ("去掉", "删掉", "移除", "不算")) and re.search(r"[A-Za-z]\w*", t):
        drop = {m.group(0) for m in re.finditer(r"[A-Za-z][A-Za-z0-9_]*", t)}
        segs = _windows_segment(base)
        keep = [w for w in segs if w.split()[0] not in drop]
        if len(keep) < len(segs) and keep:
            new_rest = "，".join(keep) + ("，" + tail if tail else "")
            return Plan("drop_window", head + new_rest, f"去掉 {'、'.join(sorted(drop))} 这一段占用")
        if not keep:
            return Plan("drop_window", None,
                        "去掉之后一段占用都不剩，判不了——请至少留一段窗。")

    # ②b 定点改某列车的占用窗：`T2 改成 [2,8)` / `如果 T2 是 [2,8) 呢`
    changed_windows = apply_window_changes(_windows_segment(base), t)
    if changed_windows is not None:
        new_windows, notes, missing = changed_windows
        if missing:
            names = "、".join(dict.fromkeys(missing))
            return Plan(
                "need_window", None,
                f"原场景里没有 {names} 的占用窗，我不能把“修改”静默当成“新增”。"
                f"请确认车次是否写错；若确实要新增，请说“再加 {names} 占用 [起,止)”，"
                "或把完整场景重新写一遍。")
        if new_windows:
            new_rest = "，".join(new_windows) + ("，" + tail if tail else "")
            return Plan("set_window", head + new_rest, "；".join(notes) + "，其余不动，再判一遍")

    # ③ 改容量 / 改间隔
    m = _CAP.search(t)
    if m and "容量为" in head:
        new_head = re.sub(r"容量为\s*\d+(?:\.\d+)?", f"容量为 {m.group(1)}", head)
        if new_head != head:
            return Plan("set_capacity", new_head + rest, f"容量阈值改成 {m.group(1)}")
    m = _GAP.search(t)
    if m and "最小间隔为" in head:
        new_head = re.sub(r"最小间隔为\s*\d+(?:\.\d+)?", f"最小间隔为 {m.group(1)}", head)
        if new_head != head:
            return Plan("set_gap", new_head + rest, f"间隔阈值改成 {m.group(1)}")

    # ③b 跨题型换阈值（容量 ↔ 最小间隔）：沿用上一问区段与占用窗；缺上下文就说明而不吞下一句
    got = _cross_plan(turn, t)
    if got is not None:
        return got

    # ④ 换区段（整句就是「那 X 段呢」）
    m = _SEC.match(t)
    if m:
        name = m.group(1).strip()
        if name and not any(k in name for k in ("容量", "间隔", "超", "满足", "这", "它", "上面")):
            new_head = re.sub(r"^[^\s，。]+(?=\s*区段)", name, head) if "区段" in head else head
            if new_head != head:
                return Plan("set_section", new_head + rest, f"区段换成 {name}")

    return None


def adopt(prev: Turn, plan: Plan, ans, question: str) -> Turn:
    """承接之后的那一轮。

    为什么需要它：规范句再喂回去时 `nlu` 不再出现（它本来就是这个形状，没什么可归一的），
    于是 `remember()` 拿不到 `canonical`。这里用**我们刚补出来的那句话**当规范句——
    它是可核对的（正文里印给用户看过），不是猜的。
    """
    detail = getattr(ans, "detail", None) or {}
    return Turn(
        question=question,
        canonical=plan.question or prev.canonical,
        kind=prev.kind,
        section=prev.section,
        answer=getattr(ans, "text", "") or "",
        verdict=getattr(ans, "verdict", None),
        note=str(detail.get("note") or ""),
    )


def why_text(turn: Turn, english: bool = False) -> str:
    """「为什么」的答复：把上一问的答复原样给回，并点明这是复述。"""
    if english:
        from ..modes import followup_en
        return followup_en.why_text(turn)
    lines = [f"你在问上一问的依据。上一问是：{turn.question}",
             f"当时的结论：{turn.verdict or '无结论'}"
             + (f"（{turn.note}）" if turn.note else "")]
    if turn.canonical:
        lines.append(f"判定用的规范句：{turn.canonical}")
    lines.append("原答复如下 ————")
    lines.append(turn.answer)
    return "\n".join(lines)
