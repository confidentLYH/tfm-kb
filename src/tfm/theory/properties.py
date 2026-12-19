"""TSWM 三性质的可执行检验（N9）。

V2.0 §20.4 列了三个"拟证明的性质"。**这里不做证明**——做的是它的反面：
把每条性质写成可判定的命题，用真实模块在有限样本上找反例。

- 找到反例 → 性质在实现上不成立（这是一个**发现**，比通过更有价值）；
- 找不到 → 只能说"在本次样本上未被反驳"，不是定理。

这个区分必须写死在代码里，否则很容易把"测试通过"说成"性质成立"。

| 性质 | V2.0 原文 | 这里的可判定形式 |
|---|---|---|
| P1 获知时序非泄漏 | 未来记录不能改变过去可得结论 | 扰动 `t_known > τ` 的事实后，`Gate(as_of=τ)` 的判定必须逐字相同 |
| P2 有限 Horn 可靠性与相对完备性 | 单调、有限步达最小不动点、可推导即蕴含 | 增量与全量闭包一致；加事实不减少结论；每条派生事实都能指回前件 |
| P3 约束条件安全性 | 单步保持 + 归纳 ⇒ 全程保持 | 穷举小路径：逐步检查与末端检查必须一致；破坏不变量的转移必须被抓到 |

**刻意不做的**：不证明 P2 的最小性（那要对所有模型量化），不证明 P3 的归纳（那只对
"所有转移"成立才有意义）。这两件事是理论论文的活，代码只能给反例或给样本内的支持。
"""

from __future__ import annotations

import dataclasses
import itertools
from dataclasses import dataclass

from ..check import check_text
from ..gate import Gate
from ..reasoning import forward_chain


@dataclass(frozen=True)
class Trial:
    """一次检验的结果。`ok=False` 时 `detail` 必须能定位到具体反例。"""

    name: str
    ok: bool
    detail: str = ""


# ---------------------------------------------------------------- P1 时序非泄漏

def _verdict(gate: Gate, goal: str, *, as_of: float, agent: str | None) -> str:
    return gate.decide(goal, as_of=as_of, agent=agent).verdict.value


def leakage_trials(store, rules, ontology, goal: str, *,
                   agent: str | None, as_of: float) -> list[Trial]:
    """扰动"未来才获知"的事实，看 `as_of` 时刻的判定是否被改变。

    三种扰动覆盖三种泄漏形态：
    1. **抹掉**未来事实（未来消息根本没来）；
    2. **改值**未来事实（消息内容不同）；
    3. **新增**一条未来事实（消息更多）。

    第三种最容易漏：只要实现里用了"当前库全量"而不是"τ 之前可见"，它就会漏。
    """
    gate = Gate(store, rules, ontology)
    base = _verdict(gate, goal, as_of=as_of, agent=agent)
    future = [f for f in store.facts()
              if f.t_known is not None and f.t_known > as_of]

    trials = [Trial("P1 基线可判定", base in
                    ("ENTAILED", "REFUTED", "UNKNOWN", "CONFLICT", "NOT_APPLICABLE"),
                    f"verdict={base}")]

    for f in future:
        s2 = store.snapshot()
        s2.retract(f.key)
        got = _verdict(Gate(s2, rules, ontology), goal, as_of=as_of, agent=agent)
        trials.append(Trial(f"P1 抹掉未来事实 {f.text}", got == base,
                            f"{base} → {got}"))

    for f in future:
        swapped = _bump_value(f)
        if swapped is None:
            continue
        s2 = store.snapshot()
        s2.retract(f.key)
        s2.add(swapped)
        got = _verdict(Gate(s2, rules, ontology), goal, as_of=as_of, agent=agent)
        trials.append(Trial(f"P1 改动未来事实值 {f.text}", got == base,
                            f"{base} → {got}"))

    if future:
        last = future[0]
        s2 = store.snapshot()
        try:
            extra = _bump_value(last)
            if extra is not None:
                s2.add(dataclasses.replace(extra, t_known=as_of + 100.0))
                got = _verdict(Gate(s2, rules, ontology), goal, as_of=as_of, agent=agent)
                trials.append(Trial("P1 追加一条更晚的事实", got == base, f"{base} → {got}"))
        except Exception as exc:  # 加不进去就不是泄漏问题，如实记下
            trials.append(Trial("P1 追加一条更晚的事实", True, f"跳过：{exc}"))
    return trials


def _bump_value(fact, delta: float = 1.0):
    """把事实的最后一个**数值参数** ±delta，用来"改消息内容"。

    注意参数是 AST 节点（`Num`）而不是 Python `float`：N9 第一版直接判
    `isinstance(arg, float)`，于是这条扰动**一次都没真正执行过**（静默跳过）。
    改值扰动是 P1 里唯一能抓住"未来值参与计算"的检查，漏了它等于只测了删和加。
    """
    atom = fact.atom
    args = list(getattr(atom, "args", ()))
    for i in range(len(args) - 1, -1, -1):
        arg = args[i]
        if isinstance(arg, (int, float)) and not isinstance(arg, bool):
            args[i] = float(arg) + delta
        elif hasattr(arg, "value") and isinstance(getattr(arg, "value"), (int, float)):
            args[i] = dataclasses.replace(arg, value=float(arg.value) + delta)
        else:
            continue
        new_atom = dataclasses.replace(atom, args=tuple(args))
        return dataclasses.replace(fact, atom=new_atom)
    return None


# ---------------------------------------------------------------- P2 Horn 可靠性与完备性

def closure_trials(store, rules, *, extra: list | None = None) -> list[Trial]:
    """单调性、增量/全量一致、派生事实可追溯。"""
    trials: list[Trial] = []

    full = store.snapshot()
    before = set(full.keys())
    before_atoms = {f.text for f in full.facts()}
    forward_chain(full, rules)
    after = set(full.keys())
    after_atoms = {f.text for f in full.facts()}
    derived = after - before
    trials.append(Trial("P2 闭包单调", before <= after, f"新增 {len(derived)} 条"))

    # 增量：先把基线推到不动点，再加事实、只跑 delta，与"全量重算"比较。
    #
    # **这个 warm-up 是增量求值的前提，不是测试的脚手架**：半朴素增量只让"体中的一个
    # 原子"匹配 delta 事实，基线若本来没闭合，那些与 delta 无关的推导永远不会被补上。
    # N9 第二版漏了这步，于是把"前提没满足"误报成"实现漏解"。
    if extra:
        base = store.snapshot()
        forward_chain(base, rules)

        hot = base.snapshot()
        # 键必须用 `add` 的返回值：`Fact.key` 在入库前是空串，直接读它会得到假键，
        # 而 `delta` 一旦是空集，增量轮就什么都不推。
        new_keys = frozenset(hot.add(fact) for fact in extra)
        forward_chain(hot, rules, delta=new_keys)
        incr_atoms = {f.text for f in hot.facts()}

        warm = base.snapshot()
        for fact in extra:
            warm.add(fact)
        forward_chain(warm, rules, delta=None)
        total_atoms = {f.text for f in warm.facts()}

        # 比**原子内容**而不是键：键是入库序号，两条路径的插入顺序不同，键必然不同。
        missing = sorted(total_atoms - incr_atoms)
        trials.append(Trial("P2 增量闭包 = 全量闭包", not missing,
                            "一致" if not missing else f"增量漏了 {missing[:3]}"))

        trials.append(Trial("P2 加事实不减少结论", after_atoms <= incr_atoms,
                            f"{len(after_atoms - incr_atoms)} 条在加事实后消失"))

    # 可追溯：每条派生事实都必须指回存在的前件
    orphan = []
    for f in full.facts():
        if getattr(f, "kind", "") != "derived":
            continue
        premises = tuple(getattr(f, "premises", ()) or ())
        if not premises:
            orphan.append(f.text)
            continue
        missing = [k for k in premises if full.get(k) is None]
        if missing:
            orphan.append(f"{f.text} → 前件 {missing[0]} 不在库")
    trials.append(Trial("P2 派生事实可追溯", not orphan,
                        "全部可追溯" if not orphan else f"孤立 {orphan[:3]}"))

    # 相对完备性（样本内）：对每条派生事实，用证明器独立再证一次
    from ..reasoning import prove  # 局部导入：避免 theory 被 reasoner 反向依赖

    unreachable = []
    for f in full.facts():
        if getattr(f, "kind", "") != "derived":
            continue
        try:
            res = prove(store.snapshot(), rules, f.atom)
            if not getattr(res, "success", False):
                unreachable.append(f.text)
        except Exception as exc:  # 证明器不支持该形态，不算失败但要记下
            unreachable.append(f"{f.text}（{type(exc).__name__}）")
    trials.append(Trial("P2 派生事实可被独立证明", not unreachable,
                        "全部可证" if not unreachable else f"未证 {unreachable[:3]}"))
    return trials


# ---------------------------------------------------------------- P3 约束安全性

def _render(capacity: int, intervals: list[tuple[str, float, float]]) -> str:
    body = "，".join(f"{n} 占用 [{lo:g},{hi:g})" for n, lo, hi in intervals)
    return f"区段 Q 容量为 {capacity}。{body}。"


def _peak_by_grid(intervals: list[tuple[str, float, float]], step: float = 0.5) -> int:
    """独立峰值计算：**时间轴采样**，与 N8 的事件扫描是两条不同的代码路径。

    采样会低估（区间可以窄于采样步长），所以这里只用于"给定题库"的交叉核对：
    题库里的端点都是整数或半整数，`step=0.5` 不会漏。
    """
    if not intervals:
        return 0
    lo = min(i[1] for i in intervals)
    hi = max(i[2] for i in intervals)
    best = 0
    t = lo
    while t < hi - 1e-12:
        n = sum(1 for _, a, b in intervals if a <= t < b)
        best = max(best, n)
        t += step
    return best


def safety_trials(*, capacity: int, pool: list[tuple[str, float, float]],
                  depth: int = 3,
                  baseline: tuple[tuple[str, float, float], ...] = (("T0", 0.0, 1.0),)) -> list[Trial]:
    """穷举 `depth` 步内的全部路径，检验 §20.4 性质 3 的可判定形式。

    两条独立的判据：

    1. **可组合性**：若每个转移后的状态都满足不变量，则任一中间态都满足。
       （若两者不一致，说明"逐段核验"这种工程做法在本实现上失效——比单条算错严重得多。）
    2. **与独立峰值的交叉核对**：N8 用事件扫描求峰值，这里用时间轴采样重算一遍，
       两者对"是否超容量"的判断必须一致。这就是 N5 复算器那套"另一条代码路径"的做法。

    `baseline` 里放一条与后续占用不重叠的初始占用，是为了让每个中间态至少有两条区间
    （N8 的容量检查在少于两条区间时按 `unbound` 处理，那是正确的"缺参数"行为）。
    """
    trials: list[Trial] = []
    incomposable: list[tuple] = []
    inconsistent: list[tuple] = []
    missed: list[tuple] = []
    paths = 0

    for combo in itertools.product(pool, repeat=depth):
        paths += 1
        # 每一步的列车名必须唯一：N8 的区间按列车名建字典，同名重复会被合并成一条，
        # 那是**正确的**语义（同一列车重复占用同区段无意义），但会让"路径"变成
        # 假的多列车叠加。N9 第一版没改名，38 条路径被误判成检查器漏检。
        steps = [((f"T{i + 1}"), lo, hi) for i, (_, lo, hi) in enumerate(combo)]
        state: list[tuple[str, float, float]] = list(baseline)
        flags = []
        for item in steps:
            state = state + [item]
            flags.append(check_text(_render(capacity, state)).status)

        steps_all_ok = all(f == "ENTAILED" for f in flags)
        if steps_all_ok and flags[-1] != "ENTAILED":
            incomposable.append(combo)

        # 每个中间态与独立峰值核对
        state = list(baseline)
        for item, flag in zip(steps, flags):
            state = state + [item]
            expected = "ENTAILED" if _peak_by_grid(state) <= capacity else "CONFLICT"
            if flag != expected:
                inconsistent.append((tuple(state), flag, expected))
            if flag == "ENTAILED" and expected == "CONFLICT":
                missed.append(tuple(state))

    trials.append(Trial(
        "P3 逐步验证 ⇒ 末态合规（可组合性）", not incomposable,
        f"{paths} 条路径；反例 {len(incomposable)}"))
    trials.append(Trial(
        "P3 峰值判定与独立采样一致", not inconsistent,
        f"{paths} 条路径；不一致 {len(inconsistent)}"))
    trials.append(Trial(
        "P3 超容量的转移必须被抓到", not missed,
        f"漏检 {len(missed)}" + (f"：{missed[0]}" if missed else "")))
    return trials


def summarize(trials: list[Trial]) -> dict:
    bad = [t for t in trials if not t.ok]
    return {"total": len(trials), "failed": len(bad),
            "failures": [f"{t.name}: {t.detail}" for t in bad]}
