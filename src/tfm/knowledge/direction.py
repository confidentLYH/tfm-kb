"""占用窗的方向（N20 / 决策 D-28）。

`Occupancy/4` 只说"某车在某区段占了 [a,b)"，**没有说往哪个方向走**。这在复线铁路上是
实质性缺失：同区段上行 10 点和下行 10 点各有一列车，旧实现会把它们算成"同时占用 2 列"
——如果容量是按方向计的 1，这就是一条假违规；反过来，间隔检查也会把相反方向的两列车
当成追踪关系。

为什么不改 `Occupancy/4` 为 5 元：那会改冻结的题面文本与 `input_sha256`，把 N7 的 G2 数字
整体推倒。方向是**附加事实**，不是窗的一部分。

设计取舍（都要能说清，不能含糊）：

1. 方向用独立谓词 `Travels(Train, Section, Direction)`，`Direction ∈ {"up","down"}`；
2. **默认不启用**（`direction_aware=False`），维持旧行为，避免悄悄改掉既有结论；
3. 启用后按**复线假设**处理：容量按方向分别计峰值，间隔只比同方向对；
4. 启用后若某段没有方向事实 → **拒判**（`NOT_APPLICABLE` + `direction_unknown`），
   不猜"大概是上行"，也不退回"两个方向混算"；
5. 方向值不是 `up`/`down` → 视为未知，同一处理（并记 `direction_malformed`）。

单线铁路（双向共用一条轨道）**不能**开这个开关——那是另一种模型，本层不做。
"""

from __future__ import annotations

from .windows import label

#: 方向谓词名（本地扩展，非国标）
DIRECTION_PRED = "Travels"

UP = "up"
DOWN = "down"
#: 认可的方向值；其余一律当未知
DIRECTIONS = (UP, DOWN)

UNKNOWN = "unknown"
MALFORMED = "malformed"


def direction_of(store, train: str, section: str) -> str | None:
    """读某车在某区段的方向。没有 / 不合法都返回 `None`（= 未知，不猜）。"""
    for fact in store.facts():
        atom = fact.atom
        if atom.name != DIRECTION_PRED or len(atom.args) != 3:
            continue
        if label(atom.args[0]) != train or label(atom.args[1]) != section:
            continue
        raw = label(atom.args[2]).lower()
        if raw in DIRECTIONS:
            return raw
        return None
    return None


def directions(store, train: str) -> dict[str, str]:
    """某车所有区段的方向。"""
    out: dict[str, str] = {}
    for fact in store.facts():
        atom = fact.atom
        if atom.name != DIRECTION_PRED or len(atom.args) != 3:
            continue
        if label(atom.args[0]) != train:
            continue
        raw = label(atom.args[2]).lower()
        if raw in DIRECTIONS:
            out[label(atom.args[1])] = raw
    return out


def find(store, train: str, section: str):
    """找到 `(车, 区段)` 那条 `Travels` 事实（第一条），没有就 `None`。

    N59（D-74）：补全层要在**加之前**看一眼——库里已有相反方向就不覆盖；
    已有读不懂的写法就该替换而不是再叠一条（叠了也读不到：`_lookup` 读第一条）。
    """
    if store is None:
        return None
    for fact in store.facts():
        atom = fact.atom
        if atom.name != DIRECTION_PRED or len(atom.args) != 3:
            continue
        if label(atom.args[0]) == train and label(atom.args[1]) == section:
            return fact
    return None


def raw_of(store, train: str, section: str) -> str | None:
    """那条 `Travels` 的**原始方向值**（不判合法，小写）；没有这条事实就 `None`。"""
    fact = find(store, train, section)
    return None if fact is None else label(fact.atom.args[2]).lower()


def classify(store, segs) -> tuple[dict[str, list], dict[str, list]]:
    """把段按方向分组。

    返回 `(by_dir, unknown)`：`by_dir` 是 `{方向: [段]}`（只含 `up`/`down`），
    `unknown` 是 `{"missing": [...], "malformed": [...]}`。
    """
    by_dir: dict[str, list] = {UP: [], DOWN: []}
    unknown: dict[str, list] = {"missing": [], "malformed": []}
    for seg in segs:
        got = _lookup(store, seg.train, seg.section)
        if got in DIRECTIONS:
            by_dir[got].append(seg)
        elif got is None:
            unknown["missing"].append(seg)
        else:
            unknown["malformed"].append(seg)
    return by_dir, unknown


def _lookup(store, train: str, section: str) -> str | None:
    """区分"没有这条事实"与"事实值不合法"——两者都会返回 `None`，但后果不同。"""
    found = False
    for fact in store.facts():
        atom = fact.atom
        if atom.name != DIRECTION_PRED or len(atom.args) != 3:
            continue
        if label(atom.args[0]) != train or label(atom.args[1]) != section:
            continue
        found = True
        raw = label(atom.args[2]).lower()
        if raw in DIRECTIONS:
            return raw
        return MALFORMED
    return None if not found else MALFORMED


__all__ = ["DIRECTION_PRED", "UP", "DOWN", "DIRECTIONS", "UNKNOWN", "MALFORMED",
           "direction_of", "directions", "find", "raw_of", "classify"]
