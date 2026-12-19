"""N1 评测契约：字段定义、校验与加载（docs/N1_DESIGN.md §6）。

三条不可违反的约束：
- N-01 `input.jsonl` 里不得出现任何 `gold_*` 字段；
- `load_inputs()` 返回的对象**没有**答案属性，答案必须显式走 `load_gold()`；
- 校验失败抛 `ContractError`，不静默补默认值。

本模块不做任何推理。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

INPUT_FIELDS: tuple[str, ...] = (
    "sample_id",
    "family_id",
    "domain",
    "task",
    "input",
    "tsrl_version",
    "source_ids",
    "rule_version",
    "agent",
    "as_of",
    "valid_time",
    "severity",
    "split",
)

GOLD_FIELDS: tuple[str, ...] = (
    "sample_id",
    "gold_status",
    "gold_claims",
    "gold_value",
    "gold_proof",
    "gold_diagnostics",
    "gold_note",
    "reviewed_by",
    "labeler",
)

TASKS = frozenset(
    {"b1_compile", "b2_constraint", "b3_bitemporal", "b4_unknown", "b5_numeric", "b6_general"}
)
STATUSES = frozenset({"ENTAILED", "REFUTED", "UNKNOWN", "CONFLICT", "NOT_APPLICABLE"})
DIAGNOSTICS = frozenset(
    {"syntax", "signature", "evidence", "time", "space", "rule", "numeric",
     "permission", "unbound", "timeout"}
)
SPLITS = frozenset({"dev", "val", "test", "blind"})
SEVERITIES = frozenset({1, 2, 3, 4})


class ContractError(ValueError):
    """样本不符合契约。"""


@dataclass(frozen=True)
class Sample:
    """模型可见的样本视图：刻意不携带任何答案字段。"""

    sample_id: str
    family_id: str
    domain: str
    task: str
    input: str
    tsrl_version: str
    source_ids: tuple[str, ...]
    rule_version: str
    agent: str | None
    as_of: float | None
    valid_time: tuple[float, float] | None
    severity: int
    split: str

    @classmethod
    def from_record(cls, rec: dict[str, Any]) -> "Sample":
        _check_input(rec)
        vt = rec["valid_time"]
        return cls(
            sample_id=rec["sample_id"],
            family_id=rec["family_id"],
            domain=rec["domain"],
            task=rec["task"],
            input=rec["input"],
            tsrl_version=rec["tsrl_version"],
            source_ids=tuple(rec["source_ids"]),
            rule_version=rec["rule_version"],
            agent=rec["agent"],
            as_of=rec["as_of"],
            valid_time=tuple(vt) if vt is not None else None,
            severity=rec["severity"],
            split=rec["split"],
        )


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise ContractError(msg)


def _check_input(rec: dict[str, Any]) -> None:
    _require(isinstance(rec, dict), "记录必须是 dict")
    leaked = [k for k in rec if str(k).startswith("gold_")]
    _require(not leaked, f"输入记录泄漏金标准字段：{leaked}")
    missing = [f for f in INPUT_FIELDS if f not in rec]
    _require(not missing, f"缺少字段：{missing}")
    extra = [k for k in rec if k not in INPUT_FIELDS]
    _require(not extra, f"多余字段：{extra}")

    _require(isinstance(rec["sample_id"], str) and rec["sample_id"], "sample_id 必须非空字符串")
    _require(isinstance(rec["family_id"], str) and rec["family_id"], "family_id 必须非空字符串")
    base = rec["sample_id"].split(".")[0]
    expected_family = "F-" + base[2:] if base.startswith("S-") else base
    _require(rec["family_id"] == expected_family,
             f"family_id 应为 {expected_family!r}，得到 {rec['family_id']!r}")
    _require(rec["domain"] == "rail", f"domain 必须为 rail，得到 {rec['domain']!r}")
    _require(rec["task"] in TASKS, f"task 非法：{rec['task']!r}")
    _require(isinstance(rec["input"], str) and rec["input"].strip(), "input 不得为空")
    _require(isinstance(rec["tsrl_version"], str) and rec["tsrl_version"], "tsrl_version 缺失")
    _require(isinstance(rec["source_ids"], list) and rec["source_ids"], "source_ids 不得为空")
    _require(all(isinstance(s, str) and s for s in rec["source_ids"]), "source_ids 元素必须为非空串")
    _require(isinstance(rec["rule_version"], str) and rec["rule_version"], "rule_version 缺失")
    _require(rec["agent"] is None or isinstance(rec["agent"], str), "agent 必须为 str 或 null")
    _require(rec["as_of"] is None or isinstance(rec["as_of"], (int, float)), "as_of 必须为数值或 null")
    vt = rec["valid_time"]
    if vt is not None:
        _require(isinstance(vt, list) and len(vt) == 2, "valid_time 必须是二元区间或 null")
        _require(all(isinstance(x, (int, float)) for x in vt), "valid_time 元素必须为数值")
        _require(vt[0] <= vt[1], "valid_time 起点不得晚于终点")
    _require(rec["severity"] in SEVERITIES, f"severity 非法：{rec['severity']!r}")
    _require(rec["split"] in SPLITS, f"split 非法：{rec['split']!r}")
    if rec["task"] == "b3_bitemporal":
        _require(rec["agent"] is not None and rec["as_of"] is not None,
                 f"B3 样本必须给出 agent 与 as_of：{rec['sample_id']}")


def _check_gold(rec: dict[str, Any]) -> None:
    _require(isinstance(rec, dict), "金标准记录必须是 dict")
    missing = [f for f in GOLD_FIELDS if f not in rec]
    _require(not missing, f"金标准缺字段：{missing}")
    _require(rec["gold_status"] in STATUSES,
             f"gold_status 非法（TIMEOUT 只能运行时产生）：{rec['gold_status']!r}")
    for d in rec["gold_diagnostics"]:
        _require(d in DIAGNOSTICS, f"诊断类别非法：{d!r}")
    for claim in rec["gold_claims"]:
        _require(isinstance(claim, list) and len(claim) >= 2,
                 "gold_claims 元素形如 ['Pred','arg1',...]")
        _require(isinstance(claim[0], str) and claim[0], "gold_claims 谓词必须为非空串")


def load_inputs(path: str | Path, split: str | None = None) -> list[Sample]:
    """只加载模型可见字段；`split` 为空则全量。"""
    out: list[Sample] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if split is not None and rec.get("split") != split:
            continue
        out.append(Sample.from_record(rec))
    return out


def load_gold(path: str | Path) -> dict[str, dict[str, Any]]:
    """加载金标准；只在评分阶段调用。"""
    out: dict[str, dict[str, Any]] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        _check_gold(rec)
        out[rec["sample_id"]] = rec
    return out


def dumps(records: Iterable[dict[str, Any]]) -> str:
    """确定性序列化：键排序、紧凑分隔、按 sample_id 排序，保证哈希可复现。"""
    items = sorted(records, key=lambda r: r["sample_id"])
    return "\n".join(
        json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) for r in items
    ) + "\n"
