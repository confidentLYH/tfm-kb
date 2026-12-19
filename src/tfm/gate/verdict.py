"""六态判定结果与原子诊断（N2）。

为什么不是布尔：`prove()` 的 `ok: bool` 把"不合规"和"不知道"压成同一个 `False`，
于是 FAR（错放率）与 FRR（误拒率）的分母定义不出来。六态是对这一缺陷的正面对治。

诊断码与 `bench/schema.py::DIAGNOSTICS` 一一对应，`Decision.codes` 可直接写进预测文件。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Verdict(str, Enum):
    """六态。`TIMEOUT` 只能由运行时产生，不得出现在金标准里。"""

    ENTAILED = "ENTAILED"              # 可证成立
    REFUTED = "REFUTED"                # 可证不成立
    UNKNOWN = "UNKNOWN"                # 证据/规则不足，不成立也立不住
    CONFLICT = "CONFLICT"              # 知识自相矛盾，不得择一
    NOT_APPLICABLE = "NOT_APPLICABLE"  # 命题不在本系统语义范围内
    TIMEOUT = "TIMEOUT"                # 超出预算


#: 十类原子诊断（与评测契约一致，不可增删）
CODES: tuple[str, ...] = (
    "syntax", "signature", "evidence", "time", "space",
    "rule", "numeric", "permission", "unbound", "timeout",
)


@dataclass(frozen=True)
class Finding:
    """一条诊断：码 + 人读说明 + 机器可用细节。"""

    code: str
    message: str
    detail: dict = field(default_factory=dict, compare=False, hash=False)

    def __post_init__(self) -> None:
        if self.code not in CODES:
            raise ValueError(f"未知诊断码 {self.code!r}，允许值：{CODES}")


@dataclass
class Decision:
    """一次判定的完整结果。"""

    verdict: Verdict
    goal: str
    findings: tuple[Finding, ...] = ()
    reason: str = ""
    steps: list[dict] = field(default_factory=list)
    elapsed_ms: float = 0.0
    #: 参与判定的知识（事实键），供审计与 N6 解释
    used: tuple[str, ...] = ()

    @property
    def codes(self) -> tuple[str, ...]:
        return tuple(f.code for f in self.findings)

    @property
    def conclusive(self) -> bool:
        """是否给出确定结论（覆盖率分子）。"""
        return self.verdict in (Verdict.ENTAILED, Verdict.REFUTED, Verdict.CONFLICT)

    def to_pred(self, sample_id: str = "") -> dict:
        """转成 `bench/score.py` 吃的预测记录。"""
        out = {"verdict": self.verdict.value, "diagnostics": list(self.codes)}
        if sample_id:
            out["sample_id"] = sample_id
        return out
