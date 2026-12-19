"""段名与「按列车 vs 按段」的计数（N48 / D-61、N50 / D-63、N51 / D-64）。

单独成模块的两个理由：

1. `core.py` 已到 800 行架构护栏边缘（`test_no_god_module` 守着），这三件事
   （段名、按列车峰值、同车重复占用）与「怎么从文字读出窗」无关，可以搬出来；
2. 它们被 `core`、`kb`、`render` 三处共用，放在中间层比塞进检查器更清楚。

`EPS` 也在这里定义，`core` 从本模块 re-export——其他模块仍写 `from .core import EPS`。

N52（D-65/D-66）又放进两件事：间隔阈值正则 `GAP_VALUE_RE` 与违规措辞 `gap_note`。
放这里的理由同样是「core 有行数护栏」，而它们都被 core 与 kb 两条路共用。

注意：本模块**不导入** `core`，避免循环。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:                     # 只为类型标注，不产生运行时依赖
    from .core import Interval

#: 浮点容差。窗端点比较、零长度接触判定共用同一个值。
EPS = 1e-9


def _base(name: str) -> str:
    """段名 → 车主名。`T1#2` 的车主是 `T1`。"""
    return name.split("#", 1)[0]


def _seg_label(name: str) -> str:
    """段名转人话：`T1#2` → `T1 第 2 段`；没有序号就原样返回。"""
    if "#" not in name:
        return name
    train, _, no = name.partition("#")
    return f"{train} 第 {no} 段"


@dataclass(frozen=True)
class Contacts:
    """一张接触图上的五个读数（N56 / D-71）。

    「同时在段里」只该算一次：`peak`（按段）、`train_peak`（按列车）、`pairs`
    （有长度的同时占用，带起止）、`touches`（零长度的单点相接）、`same`（同车自重叠，
    交叠与接触都收）。
    """

    peak: int = 0
    train_peak: int = 0
    pairs: tuple[tuple[str, str, float, float], ...] = ()
    touches: tuple[tuple[str, str, float], ...] = ()
    same: tuple[tuple[str, str, float, float], ...] = ()


def contacts(iv: dict[str, "Interval"]) -> Contacts:
    """把占用窗之间的「接触」一次算完。

    N56（D-71）：以前 `_overlaps`（长度）、`_touches`（零点）、`_peak`（覆盖采样）、
    `_train_peak`（又一次采样）、`_same_train_overlaps`（第三遍成对循环）各算一遍，
    间隔路径还另起一次排序比较。同一件事算五遍，口径迟早分家——事实上已经分家了：
    间隔侧拿「间隔的负值」当交叠长度，包含关系下 8 被说成 4 倍。

    这里只枚举两类候选：区间端点（瞬时，只可能产生接触）与相邻端点之间的中点
    （有长度，只可能产生交叠）。因区间图有 Helly 性质（两两相交必有公共点），
    这两类候选合起来就覆盖了全部可能的接触，不必再对每一对区间求交。
    """
    names = sorted(iv)
    if not names:
        return Contacts()
    order = {n: i for i, n in enumerate(names)}
    pts = sorted({iv[n].lo for n in names} | {iv[n].hi for n in names})
    cands = [((lo + hi) / 2.0, True) for lo, hi in zip(pts, pts[1:]) if hi - lo > EPS]
    cands += [(p, False) for p in pts]
    dur: dict[tuple[str, str], tuple[str, str, float, float]] = {}
    inst: dict[tuple[str, str], tuple[str, str, float]] = {}
    peak = train_peak = 0
    for t, durative in cands:
        act = [n for n in names if iv[n].covers(t)]
        peak = max(peak, len(act))
        train_peak = max(train_peak, len({_base(n) for n in act}))
        for i, a in enumerate(act):
            for b in act[i + 1:]:
                if durative:
                    lo = max(iv[a].lo, iv[b].lo)
                    hi = min(iv[a].hi, iv[b].hi)
                    dur[(a, b)] = (a, b, round(lo, 6), round(hi, 6))
                elif (a, b) not in dur:
                    inst.setdefault((a, b), (a, b, round(min(iv[a].hi, iv[b].hi), 6)))
    seq = lambda x: (order[x[0]], order[x[1]])  # noqa: E731
    touches = tuple(sorted((v for k, v in inst.items() if k not in dur), key=seq))
    same = sorted([v for v in dur.values() if _base(v[0]) == _base(v[1])]
                  + [(a, b, t, t) for a, b, t in touches if _base(a) == _base(b)], key=seq)
    return Contacts(peak=peak, train_peak=train_peak, pairs=tuple(sorted(dur.values(), key=seq)),
                    touches=touches, same=tuple(same))


def _train_peak(iv: dict[str, "Interval"]) -> int:
    """按**列车**去重的同时占用峰值：同一列车多段只占一个位置。

    N50（D-63）：容量问的是「同时有几列车」，而按段峰值数的是「几条段」（N48）。
    N56（D-71）：实现并入 `contacts`，这里只留名字。
    """
    return contacts(iv).train_peak


def _same_train_overlaps(iv: dict[str, "Interval"]) -> list[tuple[str, str, float, float]]:
    """同一列车自己的两段重叠（或只在一点相接）：输入数据自相矛盾。

    一列车不可能同时占区段内的两处。这里不管容量够不够，先把矛盾摆出来。
    N56（D-71）：实现并入 `contacts`，这里只留名字。
    """
    return list(contacts(iv).same)


# ---------------------------------------------------------------- N52（D-65）：间隔阈值写法

import re  # noqa: E402

#: 「间隔」与数字之间允许一个系词（为/是/：/=/＝），系词之后允许一个下界词。
#:
#: N52（D-65）：旧写法只认 `间隔 3` / `至少间隔 3` / `间隔至少 3` / `间隔不小于 3` /
#: `间隔不低于 3` / `间隔≥3`。实测「最小间隔**为** 3」被判成「题面未给间隔值」——
#: 用户给了，系统说他没给，这是最不该有的错。这里补上系词与「不少于」。
#: 去掉旧的 `(?:至少)?` 前缀：「至少间隔 3」里的「间隔 3」自己就能匹配。
GAP_VALUE_RE = re.compile(
    r"间隔\s*(?:为|是|＝|=|:|：)?\s*(?:不少于|不低于|不小于|至少|≥)?\s*(\d+(?:\.\d+)?)")

#: 容量阈值。N55（D-70）：与 `GAP_VALUE_RE` 一样做成常量，让库路径与文本路径共用——
#: 两处各写一条正则，就会出现「题面写窗能判、靠库判不了」这种分裂。
CAP_VALUE_RE = re.compile(r"容量\s*(?:为|上限为|是|＝|=)?\s*(\d+)")


def gap_note(overlaps: list, tight: list, need: float, tail: str,
             *, contact: Contacts | None = None) -> str:
    """N52（D-66）：重叠是「同时占用」，不够才是「间隔不足」——两件事分开说。

    间隔按「前一条止端 → 后一条起端」量，两段窗重叠时这个差是负数。
    负数不是「挨得太近」，而是「两列车同时占着同一段」，措辞不能混。

    N56（D-71）：负数的绝对值是「差多少才够」，**不是**「同时在段里多久」。
    两段窗互相包含时差得远（实测 `[10,30)` 与 `[15,20)`：负数 −15，真实重叠 5）。
    所以长度改从接触图 `contact` 取；没有图（老调用点）才退回旧措辞。
    """
    if overlaps:
        n = len(overlaps)
        if contact is None:
            worst = max(-row[2] for row in overlaps)
            head = f"{n} 对跨车占用在时间上重叠（最严重一处交叠 {worst:g}）"
        else:
            named = {(row[0], row[1]) for row in overlaps}
            lens = [p[3] - p[2] for p in contact.pairs if (p[0], p[1]) in named]
            if lens:
                head = f"{n} 对跨车占用在时间上重叠（最长一处同时占用 {max(lens):g}）"
                if len(lens) < n:
                    head += f"，其中 {n - len(lens)} 对只在某一刻相接"
            else:
                head = f"{n} 对跨车占用只在某一刻相接（同时占用时长为 0）"
        if tight:
            return f"{head}，另有 {len(tight)} 对间隔不足 {need:g}{tail}"
        return f"{head}，这不是间隔不足而是同时占用{tail}"
    return f"{len(tight)} 对跨车占用间隔不足 {need:g}{tail}"


# ---------------------------------------------------------------- N53（D-68）：模糊阈值

#: 前置模糊词。`约束` 里也有「约」，所以只在**紧邻阈值**的位置判断（见 `vague_of`）。
VAGUE_HEAD = ("大约", "大概", "将近", "差不多", "近似", "接近", "约")

#: 后置模糊词。`左右` 也可能指方向，所以要求紧跟数字（允许中间夹一个单位）。
VAGUE_TAIL = ("左右", "上下", "前后")

# 明确下界（`3 以上` / `不少于 3`）语义就是 ≥3，可以当硬阈值。
# 不需要单独白名单：它们本来就不在上面的模糊词表里，没命中就是不模糊。


def vague_of(text: str, m) -> str | None:
    """阈值是不是模糊说法。命中返回那个词（区间返回「区间」），否则 None。

    N53（D-68）：`最小间隔约 3` / `间隔 3 分钟左右` 这类不能当硬阈值——
    按低一档判违规、按高一档判合规，结论会翻。以前前一种被判成「题面未给」，
    后一种被**静默当成 3** 去证伪，后者会加强结论，更危险。

    只看紧邻阈值的三处：匹配文本内部、前 6 字、后 12 字。这样 `约束`、`左右两侧`
    这类无关位置不会误伤（实测过）。
    """
    span = text[m.start():m.end()]
    for w in VAGUE_HEAD:
        if w in span:
            return w
    pre = text[max(0, m.start() - 6):m.start()]
    for w in VAGUE_HEAD:
        if pre.rstrip().endswith(w):
            return w
    post = text[m.end():m.end() + 12]
    for w in VAGUE_TAIL:
        if re.match(rf"^\s*(?:分钟|秒|小时|min|s)?\s*{w}", post):
            return w
    # 「3 多分钟 / 3 余分钟」：略大于，仍是模糊；要求后面跟单位或句读，避免「3 多个」
    if re.match(r"^\s*(?:多|余)(?=\s*(?:分钟|秒|小时|min|s|，|,|。|；|;|$))", post):
        return "多"
    # 「3 到 5 分钟 / 3~5」：区间，不知道该按下界还是上界
    if re.match(r"^\s*(?:分钟|秒|小时)?\s*(?:到|至|~|-|—)\s*\d", post):
        return "区间"
    return None


def gap_vague(text: str, m) -> tuple[str, str | None]:
    """返回 ``(阈值原文, 模糊词)``；不模糊就 ``("", None)``。

    N53（D-68）：正则本身不认「间隔约 3」（「约」挡在中间，整句匹配不上），
    所以 `m is None` 时还要单独找一次「间隔 + 模糊词 + 数字」。
    """
    if m is None:
        # N54：`间隔约为 3` 是「间隔 + 约 + 为 + 3」，系词可能在模糊词**后面**，
        # 所以不用「间隔 + 系词 + 模糊词」的固定顺序，改成数字前 4 个非数字字符内找模糊词。
        m2 = re.search(r"间隔[^0-9\n]{0,4}?(大约|大概|将近|差不多|近似|接近|约)\s*(?:为|是)?\s*\d", text)
        return (m2.group(0), m2.group(1)) if m2 else ("", None)
    word = vague_of(text, m)
    return (m.group(0), word) if word else ("", None)


def cap_vague(text: str, m) -> tuple[str, str | None]:
    """容量的模糊阈值，与 `gap_vague` 同一套判断。

    N54（D-69）：容量侧有同样的坑，而且更严重——`容量 1 左右` 能匹配上「容量 1」，
    库照 1 算完直接判 `CONFLICT`（说了「超容量」）。间隔侧只是把「约」当 3，
    容量侧是把「左右」当 1，都是一句话里没说准的数被当成了准数。
    """
    if m is None:
        m2 = re.search(r"容量[^0-9\n]{0,4}?(大约|大概|将近|差不多|近似|接近|约)\s*(?:为|是)?\s*\d", text)
        return (m2.group(0), m2.group(1)) if m2 else ("", None)
    word = vague_of(text, m)
    return (m.group(0), word) if word else ("", None)


def gap_vague_note(span: str, vague: str) -> str:
    """N53（D-68）：拒判也要说清「为什么不能答」，并指出结论会往哪边翻。"""
    if vague == "区间":
        return (f"题面说的是「{span}」：这是一个区间，不是一个阈值——"
                "按下界判会误报、按上界判会漏报，先给确切值")
    return (f"题面说的是「{span}」：「{vague}」是模糊说法，不能当硬阈值——"
            "按低一档判违规、按高一档判合规，结论会跟着翻")
