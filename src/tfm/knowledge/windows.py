"""占用窗的**唯一读取实现**（N16）。

N13 在 `check/kb.py` 里写过一遍"从事实库读 `Occupancy/4`"，N15 在
`knowledge/project.py` 里又写了一遍——两份实现读同一批事实，却各有各的
"非数值端点怎么办"。这正是 D-20 的同一种坏味道：同一件事两份真相。

本模块只做一件事：把 `Occupancy/4` 读成 `Window` 列表，并把**每条窗的处置**写清楚
（`ok` / `open` / `malformed`）。读的人（检查层、投影层）各自决定怎么用，但"这窗是什么
状态"只有一个答案。

只认 4 元 `Occupancy`：历史三元形态（`Occupies(T,S,10)`）不猜、不补全、直接跳过。
"""

from __future__ import annotations

from dataclasses import dataclass

#: 占用窗谓词名（D-21）
WINDOW_PRED = "Occupancy"

#: `Window.state` 的取值
OK = "ok"
OPEN = "open"
MALFORMED = "malformed"
#: N37（D-45）：止端早于起端。这是**数据错了**，不是"信息不足"——
#: 曾经的处置是让它混进 `segments()` 参与峰值，而 `_peak` 对 `(20, 10)`
#: 会产生"先减后加"的事件序，结果是这条占用既不计入峰值、又把计数压成负数，
#: 于是"一条窗写反了"会静默变成"容量够用"。静默接受比报错更危险，故单列一个状态。
INVERTED = "inverted"


def label(arg) -> str:
    """把 AST 参数还原成可读名字（`Const`/`Str`/`Num` 都可能出现）。"""
    name = getattr(arg, "name", None)
    if isinstance(name, str) and name:
        return name
    value = getattr(arg, "value", None)
    return str(value) if value is not None else str(arg)


def number(arg) -> float | None:
    """取出数值端点；`"open"` 之类非数值一律返回 `None`（= 未知，不是 0）。"""
    value = getattr(arg, "value", None)
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class Window:
    """一条占用窗及其处置。`state` 是唯一判据，读的人不要自己再猜一遍。"""

    train: str
    section: str
    start: float | None
    end: float | None
    fact: str
    state: str
    #: 原始 AST 参数（供投影层原样复用列车/区段项）
    args: tuple = ()

    @property
    def usable(self) -> bool:
        """两端都是数值才可用于区间算术。"""
        return self.state == OK

    def as_dict(self) -> dict:
        return {"train": self.train, "section": self.section,
                "from": self.start, "to": self.end,
                "state": self.state, "fact": self.fact}


def read_windows(store, section: str | None = None,
                 *, pred: str = WINDOW_PRED) -> list[Window]:
    """读出全部 4 元占用窗；`section` 非空时只取该区段。顺序与库内顺序一致。"""
    out: list[Window] = []
    for fact in store.facts():
        atom = fact.atom
        if atom.name != pred or len(atom.args) != 4:
            continue
        train, sec = label(atom.args[0]), label(atom.args[1])
        if section is not None and sec != section:
            continue
        start, end = number(atom.args[2]), number(atom.args[3])
        if start is None:
            state = MALFORMED
        elif end is None:
            state = OPEN
        elif end < start:
            state = INVERTED
        else:
            state = OK
        out.append(Window(train, sec, start, end, fact.text, state, atom.args))
    return out


def sections(store, *, pred: str = WINDOW_PRED) -> set[str]:
    """库里出现过占用窗的区段集合。"""
    return {w.section for w in read_windows(store, pred=pred)}


def occupancy_map(store, section: str | None = None) -> dict[str, tuple[float | None, float | None]]:
    """`{列车: (起, 止)}`；止端未知记 `None`。

    **注意**：同一列车若有多段占用，这里只保留**最后一条**。这个形态只适合回答
    "这个区段有没有占用"这类存在性问题（`explain.answer` 就是这么用的）。
    要做容量/间隔算术必须用 `windows_by_train` / `segments`，否则会把多段压成一段
    （N17 修的就是这个失真）。
    """
    out: dict[str, tuple[float | None, float | None]] = {}
    for w in read_windows(store, section):
        out[w.train] = (w.start, w.end)
    return out


def windows_by_train(store, section: str | None = None) -> dict[str, list[Window]]:
    """`{列车: [窗…]}`：**保留多段**，按库内顺序。"""
    out: dict[str, list[Window]] = {}
    for w in read_windows(store, section):
        out.setdefault(w.train, []).append(w)
    return out


@dataclass(frozen=True)
class Segment:
    """一条可参与算术的占用段：`label` 唯一（同车多段带序号），`train` 是归属。"""

    label: str
    train: str
    section: str
    start: float
    end: float
    fact: str

    def as_dict(self) -> dict:
        return {"label": self.label, "train": self.train, "section": self.section,
                "from": self.start, "to": self.end, "fact": self.fact}


def segments(store, section: str | None = None) -> list[Segment]:
    """把 `state == ok` 的窗转成可算段；同车多段按 `T1#1`、`T1#2` 编号。"""
    counter: dict[str, int] = {}
    out: list[Segment] = []
    for w in read_windows(store, section):
        if not w.usable:
            continue
        n = counter.get(w.train, 0) + 1
        counter[w.train] = n
        out.append(Segment(f"{w.train}#{n}", w.train, w.section, w.start, w.end, w.fact))
    return out


__all__ = ["WINDOW_PRED", "OK", "OPEN", "MALFORMED", "INVERTED", "Window", "Segment",
           "read_windows", "sections", "occupancy_map", "windows_by_train",
           "segments", "label", "number"]
