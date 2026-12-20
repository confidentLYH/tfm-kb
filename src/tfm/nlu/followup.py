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
    """上一轮的「可承接部分」。只有判定题才填得满。"""

    question: str
    canonical: str
    kind: str
    section: str | None
    answer: str
    verdict: str | None
    note: str


@dataclass(frozen=True)
class Plan:
    """承接方案：`kind` 说明改了哪一处，`question` 是补全后的完整句（why 时为空）。"""

    kind: str
    question: str | None
    note: str


def remember(ans, question: str) -> Turn | None:
    """把一轮答复收成可承接的 `Turn`。非判定题（无 `canonical`）返回 `None`。"""
    detail = getattr(ans, "detail", None) or {}
    nlu = detail.get("nlu") or {}
    canonical = nlu.get("canonical")
    if not canonical:
        return None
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
    return any(t.startswith(k) and len(t) <= len(k) + 8 for k in ("为什么", "凭什么"))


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


def plan(text: str, turn: Turn | None) -> Plan | None:
    """看一眼这句话是不是在接着上一轮说；不是就返回 `None`（照常当新问题）。"""
    t = (text or "").strip()
    if not t:
        return None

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

    head, rest = _head_and_rest(turn.canonical)
    base, tail = _split_tail(rest) if rest else _split_tail(turn.canonical)

    # ① 加一段窗（带「再加」直接算；只丢一段窗和「呢」也算——补一句占用是这里最常做的事）
    if _WIN.search(t) and (
            any(k in t for k in ("再加", "加上", "还有", "同时", "另外")) or _is_bare_window(t)):
        add = [_norm_window(*m.groups()) for m in _WIN.finditer(t)]
        if add:
            new_rest = base + "，" + "，".join(add) + ("，" + tail if tail else "")
            return Plan("add_window", head + new_rest,
                        f"往后追加 {len(add)} 段占用，其余不动")

    # ①b 说要加，但没给车次或起止——问清楚，不猜
    if _is_bare_window(t) and not _WIN.search(t):
        return Plan("need_window", None, _NEED_TRAIN_NOTE)
    if any(k in t for k in ("再来", "再加", "加一段", "多一列", "再多")) or _START_ONLY.search(t):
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


def why_text(turn: Turn) -> str:
    """「为什么」的答复：把上一问的答复原样给回，并点明这是复述。"""
    lines = [f"你在问上一问的依据。上一问是：{turn.question}",
             f"当时的结论：{turn.verdict or '无结论'}"
             + (f"（{turn.note}）" if turn.note else "")]
    if turn.canonical:
        lines.append(f"判定用的规范句：{turn.canonical}")
    lines.append("原答复如下 ————")
    lines.append(turn.answer)
    return "\n".join(lines)
