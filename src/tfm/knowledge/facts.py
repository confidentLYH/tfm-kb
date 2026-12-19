"""事实库（M05）：地面事实的存储、索引、时间切片与撤回。

对应 T/ITS 0293.4 §8.1「交通语义知识库」与 §7.3 b) 4)「全链路溯源」。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cached_property

from ..tsrl import ast as A
from ..tsrl.printer import term_to_text

#: 声明类语句在 AST 里同样用 `A.Fact` 承载（`kind` 区分），它们进签名库而非事实库。
#: 这正是 `FactStore.load()` 存在的原因：让调用方不必自己辨认，避免把
#: `relation RouteConflict(Train, Train, Track);` 误当成一条"所有列车都在冲突"的事实。
DECLARATION_KINDS = frozenset({"relation", "action", "fun", "functional"})


@dataclass(frozen=True)
class Fact:
    """一条交通语义事实。

    字段含义（四时间语义的前两项 + 溯源字段）：
    - `t_obs`：数据自身声称的观测时刻（None 表示与时间无关，如静态路网属性）；
    - `t_recv`：系统接收/生成该事实的时刻；
    - `kind`：observed（感知）/ told（外部告知）/ derived（规则推导）/ assumed（假设）；
    - `premises`：派生事实所依赖的前提事实键，形成证据链；
    - `key`：入库后由 `FactStore` 分配的唯一键。
    """

    atom: A.Func
    source: str = "manual"
    kind: str = "observed"
    t_obs: float | None = None
    t_recv: float = 0.0
    confidence: float = 1.0
    rule_id: str | None = None
    premises: tuple[str, ...] = ()
    evidence: str = ""
    key: str = ""
    #: 主体：事实属于谁；`None` 表示公共/客观（所有人都可用的知识）
    agent: str | None = None
    #: 有效区间 `[start, end)`：事实在什么时刻为真；`None` 表示恒真（如静态路网）
    t_valid: tuple[float, float] | None = None
    #: 获知时刻：主体何时知道该事实；`None` 回落到 `t_recv`
    t_known: float | None = None

    @property
    def known_at(self) -> float:
        """该事实对主体可见的时刻（`t_known` 优先，否则 `t_recv`）。"""
        return self.t_known if self.t_known is not None else self.t_recv

    @property
    def valid_at(self) -> tuple[float, float] | None:
        """有效区间；非区间事实返回 `None`（表示恒真）。"""
        return self.t_valid

    @staticmethod
    def from_ast(
        atom: A.Func,
        *,
        source: str = "manual",
        kind: str = "observed",
        t_obs: float | None = None,
        t_recv: float = 0.0,
        confidence: float = 1.0,
        evidence: str = "",
        agent: str | None = None,
        t_valid: tuple[float, float] | None = None,
        t_known: float | None = None,
    ) -> "Fact":
        if not isinstance(atom, A.Func):
            raise TypeError(f"事实必须是谓词表达式，实际为 {type(atom).__name__}")
        return Fact(atom=atom, source=source, kind=kind, t_obs=t_obs, t_recv=t_recv,
                    confidence=confidence, evidence=evidence, agent=agent,
                    t_valid=t_valid, t_known=t_known)

    @cached_property
    def text(self) -> str:
        """规范化文本，用于比较与展示（首次计算后缓存，避免热路径重复打印）。"""
        return term_to_text(self.atom)

    @property
    def pred(self) -> str:
        return self.atom.name

    @property
    def arity(self) -> int:
        return len(self.atom.args)

    @property
    def is_ground(self) -> bool:
        return A.is_ground(self.atom)

    def __str__(self) -> str:  # pragma: no cover - 展示用
        tail = f"  [{self.kind} @ {self.source}]"
        return self.text + tail


class FactStore:
    """按 (谓词, 元数) 索引的事实集合。

    不变量：
    - 库中只允许地面事实（含变量的输入一律拒绝，避免"模式"被当成事实）；
    - 同一 (原子文本, 来源, 观测时间) 只保留一条，重复入库幂等并返回已有键；
    - `snapshot()` 生成独立副本，供推理回溯使用，互不影响。
    """

    def __init__(self) -> None:
        self._facts: dict[str, Fact] = {}
        self._index: dict[tuple[str, int], list[str]] = {}
        # (谓词, 元数, 规范化文本) → 键列表：支撑 O(1) 存在性判断
        self._by_sig: dict[tuple[str, int, str], list[str]] = {}
        # (文本, 来源, 观测时刻, 主体, 有效区间, 获知时刻) → 键：支撑 O(1) 幂等去重。
        # 主体与双时间必须进键，否则"D 于 30 得知关闭"和"E 于 40 得知关闭"会互相去重，
        # 两条记录合并成一条——主体知识就塌了。
        self._dedup: dict[tuple, str] = {}
        self._seq = 0

    @classmethod
    def load(cls, statements, *, source: str = "manual", **kwargs) -> "FactStore":
        """从编译产出的语句列表装入断言事实，自动跳过 `relation/action/fun/functional` 声明。

        `module`/`category`/`class` 体里的语句同样会被装入（N2 修：原先只看顶层，
        写在模块里的事实会被静默丢弃，而术语库却认得它们）。
        """
        store = cls()
        for st in A.iter_statements(statements):
            if isinstance(st, A.Fact) and st.kind not in DECLARATION_KINDS:
                store.add(Fact.from_ast(st.atom, source=source, **kwargs))
        return store

    # ------------------------------------------------------------ 写入
    def add(self, fact: Fact) -> str:
        if not fact.is_ground:
            raise ValueError(f"事实必须是地面项（不含变量）：{fact.text}")
        text = fact.text
        sig = (text, fact.source, fact.t_obs, fact.agent, fact.t_valid, fact.t_known)
        dup = self._dedup.get(sig)
        if dup is not None:
            return dup
        self._seq += 1
        key = f"f{self._seq}"
        stored = replace(fact, key=key)
        self._facts[key] = stored
        self._index.setdefault((stored.pred, stored.arity), []).append(key)
        self._by_sig.setdefault((stored.pred, stored.arity, text), []).append(key)
        self._dedup[sig] = key
        return key

    def add_ast(self, atom: A.Func, **kwargs) -> str:
        return self.add(Fact.from_ast(atom, **kwargs))

    def extend(self, facts) -> int:
        n = 0
        for f in facts:
            if self.add(f):
                n += 1
        return n

    def retract(self, key: str) -> bool:
        fact = self._facts.pop(key, None)
        if fact is None:
            return False
        text = fact.text
        bucket = self._index.get((fact.pred, fact.arity))
        if bucket and key in bucket:
            bucket.remove(key)
        sig = (fact.pred, fact.arity, text)
        sig_bucket = self._by_sig.get(sig)
        if sig_bucket:
            if key in sig_bucket:
                sig_bucket.remove(key)
            if not sig_bucket:
                self._by_sig.pop(sig, None)
        self._dedup.pop((text, fact.source, fact.t_obs, fact.agent,
                         fact.t_valid, fact.t_known), None)
        return True

    def dependents(self, key: str) -> list[str]:
        """直接依赖 `key` 的派生事实键（`premises` 里引用了它）。"""
        return [k for k, f in self._facts.items() if key in f.premises]

    def retract_cascade(self, key: str) -> list[str]:
        """撤回一条事实，并**连带撤回**依赖它的全部派生事实（传递闭包）。

        为什么必须级联：派生事实的唯一成立理由是它的前提。前提被撤回后仍留在库里，
        就等于把"旧结论"当成了"当前事实"——这正是本项目明令禁止的（不能把推演结果
        当作真实交通状态）。删除按拓扑顺序进行：先删后代，再删祖先。
        """
        if key not in self._facts:
            return []
        doomed: list[str] = []
        stack = [key]
        seen: set[str] = set()
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(self.dependents(cur))
        doomed = sorted(seen, key=lambda k: -int(k[1:]) if k[1:].isdigit() else 0)
        for k in doomed:
            self.retract(k)
        return doomed

    def dependents_of_predicate(self, pred: str) -> list[str]:
        """所有（直接或间接）把 `pred` 作为前提谓词用到的派生事实键。"""
        out = []
        for k, f in self._facts.items():
            for p in f.premises:
                pre = self._facts.get(p)
                if pre is not None and pre.pred == pred:
                    out.append(k)
                    break
        return out

    def retract_source(self, source: str) -> int:
        keys = [k for k, f in self._facts.items() if f.source == source]
        for k in keys:
            self.retract(k)
        return len(keys)

    # ------------------------------------------------------------ 读取
    def get(self, key: str) -> Fact | None:
        return self._facts.get(key)

    def has(self, atom: A.Func) -> bool:
        return bool(self._by_sig.get((atom.name, len(atom.args), term_to_text(atom))))

    def match(self, pattern: A.Func, *, as_of: float | None = None,
              subject: A.Term | None = None):
        """返回 `(fact, binding)` 列表。`as_of` 按 `t_obs <= as_of` 过滤。"""
        out = []
        for key in list(self._index.get((pattern.name, len(pattern.args)), [])):
            fact = self._facts[key]
            if as_of is not None and fact.t_obs is not None and fact.t_obs > as_of:
                continue
            if subject is not None:
                if not pattern.args:
                    continue
                pat0 = fact.atom.args[0]
                if term_to_text(pat0) != term_to_text(subject):
                    continue
            binding = _match(pattern, fact.atom, {})
            if binding is not None:
                out.append((fact, binding))
        return out

    def snapshot(self) -> "FactStore":
        new = FactStore()
        new._facts = dict(self._facts)
        new._index = {k: list(v) for k, v in self._index.items()}
        new._by_sig = {k: list(v) for k, v in self._by_sig.items()}
        new._dedup = dict(self._dedup)
        new._seq = self._seq
        return new

    def facts(self) -> list[Fact]:
        return list(self._facts.values())

    def keys(self) -> list[str]:
        return list(self._facts.keys())

    def atoms(self) -> list[A.Func]:
        return [f.atom for f in self._facts.values()]

    def __len__(self) -> int:
        return len(self._facts)

    def __iter__(self):
        return iter(self._facts.values())

    def __contains__(self, item) -> bool:
        """`key in store` 判键是否存在；`atom in store` 判事实是否成立。"""
        if isinstance(item, str):
            return item in self._facts
        return self.has(item)

    # ------------------------------------------------------------ 内部


def _same(a: A.Term, b: A.Term) -> bool:
    """项相等：数值按数值比较（D-08 Int→Float 放宽），其余按结构比较。"""
    if isinstance(a, A.Num) and isinstance(b, A.Num):
        return float(a.value) == float(b.value)
    return a == b


def _match(pattern: A.Term, term: A.Term, binding: dict) -> dict | None:
    """模式与地面项匹配（事实库内不需要完整合一，只需绑定变量）。"""
    if isinstance(pattern, A.Var):
        if pattern.name == "_":
            return binding
        prev = binding.get(pattern.name)
        if prev is None:
            binding = dict(binding)
            binding[pattern.name] = term
            return binding
        return binding if _same(prev, term) else None
    if isinstance(pattern, A.Func):
        if not isinstance(term, A.Func) or pattern.name != term.name:
            return None
        if len(pattern.args) != len(term.args):
            return None
        for p, t in zip(pattern.args, term.args):
            binding = _match(p, t, binding)
            if binding is None:
                return None
        return binding
    return binding if _same(pattern, term) else None
