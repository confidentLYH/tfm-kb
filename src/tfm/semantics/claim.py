"""统一的 `Claim` 抽象（N10）：把三条产出口收成同一种"主张"。

在此之前，系统里有三套形状不同的结果：

| 来源 | 形状 | 状态字段 | 诊断字段 | 证据字段 |
|---|---|---|---|---|
| `tfm.compile.Compiled` | 抽取出的事实 + 结构化 claims | `status: str` | `diagnostics` | `facts` |
| `tfm.gate.Decision` | 一个命题的判定 | `verdict: Verdict` | `codes` | `used` |
| `tfm.numeric.NumericResult` | 一个数值任务的解 | `status: str` | `diagnostics` | `proof` |
| `tfm.check.CheckResult` | 一个结构条件的判定 | `status: str` | `codes` | `proof` |

**它们不能直接比较**：状态字段类型不同、诊断叫法不同、证据是「事实键」还是「证明字典」不同。
于是"本系统一共拒答了多少、其中多少是能力不足、多少是输入不足"这个问题，
在统一之前**回答不了**——只能按模块分别数，然后手工相加。

`Claim` 就是那张统一表：不只是把字段对齐，而是给失败原因加**第二根轴**（`grade`）。

## 两根轴，各有各的用处

- `status`（六态）：**结论是什么**。可证成立 / 可证不成立 / 不知道 / 冲突 / 不适用 / 超时。
- `grade`（六类）：**为什么没给出确定结论**。这决定下一步该干什么：

| grade | 含义 | 下一步 |
|---|---|---|
| `capability` | 表达能力不足（句式/谓词未实现、值域外） | 扩本体或模板，**不是改模型** |
| `input` | 输入不足（指代、参数、语法） | 问用户 |
| `evidence` | 证据不足（时刻、来源、规则不够） | 补数据或补规则 |
| `compute` | 计算不可信（复算未过、超预算） | 修算法，不能放行 |
| `authority` | 越权 | 拒绝并记录，**不能靠补证据解决** |
| `determined` | 已给出确定结论 | 交付 |
| `unknown` | 无诊断码的 UNKNOWN（真不确定） | 分析表示/时态策略 |

这张表的用途很直接：如果拒答主要集中在 `capability`，说明该扩表达；
如果集中在 `evidence`，说明该补数据；如果 `unknown` 很多，说明表示本身有问题。
**没有这根轴，覆盖率数字只会告诉你"拒了多少"，不会告诉你"该做什么"。**

设计取舍见 `docs/N10_DESIGN.md`。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

#: 六态（与 `tfm.gate.Verdict` 同一口径，这里用字符串避免循环依赖）
STATUSES = ("ENTAILED", "REFUTED", "UNKNOWN", "CONFLICT", "NOT_APPLICABLE", "TIMEOUT")

#: 诊断码 → 失败类别。与 `tfm.explain.policy.CODE_POLICY` 的动作表**正交**：
#: 动作说"该怎么办"（解释/澄清/拒答），类别说"卡在哪一层"。
CODE_GRADE: dict[str, str] = {
    "permission": "authority",
    "numeric": "compute",
    "timeout": "compute",
    "space": "capability",
    "signature": "capability",
    "negation": "capability",
    "unbound": "input",
    "syntax": "input",
    "time": "evidence",
    "evidence": "evidence",
    "rule": "evidence",
}

#: 类别之间的"最贵优先"次序：一条主张带多个码时，取最靠前的那个
GRADE_PRECEDENCE: tuple[str, ...] = (
    "authority", "compute", "conflict", "capability", "input", "evidence",
    "unknown", "determined",
)

GRADES_ZH = {
    "authority": "越权",
    "conflict": "知识冲突（已检出，待人裁决）",
    "compute": "计算不可信",
    "capability": "表达能力不足",
    "input": "输入不足",
    "evidence": "证据不足",
    "unknown": "真不确定",
    "determined": "已判定",
}


@dataclass(frozen=True)
class Claim:
    """一个可交付或被拒的主张。**所有模块的产出都应能无损转成它。**"""

    statement: str
    status: str
    kind: str = "symbolic"          # symbolic / numeric / constraint / parse
    diagnostics: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()
    value: float | None = None
    proof: dict = field(default_factory=dict)
    origin: str = ""                # 哪个模块产出的（compile/gate/numeric/check）
    note: str = ""

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(f"未知状态 {self.status!r}，允许值：{STATUSES}")

    @property
    def determined(self) -> bool:
        return self.status in ("ENTAILED", "REFUTED")

    @property
    def grade(self) -> str:
        """为什么没给出确定结论。确定的结论一律 `determined`。

        `CONFLICT` 单独成一类：它不是"答不出来"，而是**答出来了——知识互相矛盾**。
        把它并进"拒答"会让拒答统计失真（实测：B2 的 3 条与 B4 的 3 条都属此类）。
        这也说明**只看诊断码不够**：同一个 `space` 在 N2 指"值域外"（能力缺口），
        在 N8 指"结构性冲突"（已检出冲突），必须结合 status 才能分类。
        """
        if self.determined:
            return "determined"
        if self.status == "CONFLICT":
            return "conflict"
        grades = {CODE_GRADE.get(c, "unknown") for c in self.diagnostics}
        for g in GRADE_PRECEDENCE:
            if g in grades:
                return g
        return "unknown"

    def to_dict(self) -> dict[str, Any]:
        return {
            "statement": self.statement,
            "status": self.status,
            "kind": self.kind,
            "grade": self.grade,
            "diagnostics": list(self.diagnostics),
            "evidence": list(self.evidence),
            "value": self.value,
            "origin": self.origin,
        }


# ---------------------------------------------------------------- 三个适配器
#
# 适配器只读源对象的公开字段，不复制其语义；状态与诊断**原样搬运**，
# 保证"统一"不会悄悄改变任何判定（`tests/test_semantics.py` 钉住这一点）。

def from_compiled(compiled) -> Claim:
    """`tfm.compile.Compiled` → Claim。statement 用 claims 的首项（无则用 pattern）。"""
    stmt = ("；".join("(" + ", ".join(str(x) for x in c) + ")" for c in compiled.claims)
            if compiled.claims else f"<{compiled.pattern}>")
    return Claim(statement=stmt, status=compiled.status, kind="parse",
                 diagnostics=tuple(compiled.diagnostics),
                 evidence=tuple(compiled.facts),
                 origin="compile", note=compiled.note)


def from_decision(decision) -> Claim:
    """`tfm.gate.Decision` → Claim。"""
    raw = getattr(decision.verdict, "value", decision.verdict)
    return Claim(statement=str(decision.goal), status=str(raw), kind="symbolic",
                 diagnostics=tuple(decision.codes), evidence=tuple(decision.used),
                 origin="gate", note=decision.reason)


def from_numeric(res) -> Claim:
    """`tfm.numeric.NumericResult` → Claim。"""
    return Claim(statement=f"{res.task}", status=res.status, kind="numeric",
                 diagnostics=tuple(res.diagnostics),
                 evidence=tuple(f"{k}={v}" for k, v in res.proof.items()),
                 value=res.value, proof=dict(res.proof), origin="numeric", note=res.note)


def from_check(res) -> Claim:
    """`tfm.check.CheckResult` → Claim。"""
    return Claim(statement=res.kind, status=res.status, kind="constraint",
                 diagnostics=tuple(res.codes),
                 evidence=tuple(f"{k}={v}" for k, v in res.proof.items()),
                 value=res.value, proof=dict(res.proof), origin="check", note=res.note)


# ---------------------------------------------------------------- 统计

def profile(claims) -> dict:
    """按 `(status, grade)` 交叉统计。**这是统一抽象真正要买的东西。**"""
    claims = list(claims)
    by_grade: dict[str, int] = {}
    by_status: dict[str, int] = {}
    by_origin: dict[str, int] = {}
    cells: dict[tuple[str, str], int] = {}
    for c in claims:
        by_grade[c.grade] = by_grade.get(c.grade, 0) + 1
        by_status[c.status] = by_status.get(c.status, 0) + 1
        by_origin[c.origin] = by_origin.get(c.origin, 0) + 1
        cells[(c.status, c.grade)] = cells.get((c.status, c.grade), 0) + 1
    n = len(claims)
    return {
        "n": n,
        "by_status": by_status,
        "by_grade": by_grade,
        "by_origin": by_origin,
        "cells": {f"{s}/{g}": v for (s, g), v in sorted(cells.items())},
        "grade_share": {g: round(v / n, 4) for g, v in by_grade.items()} if n else {},
    }
