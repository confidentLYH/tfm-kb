"""本体对齐台账（N23）：把"漂移率 82.35%"从一个数字变成一张可核对表。

N11 只报了比例：14/17 个本地谓词在标准里找不到同名谓词。但"找不到同名"和"没有对应概念"
是两件事——`IsSection` 与标准 `IsTrackSegment` 指的是同一类东西，只是名字不同；
而 `Occupancy` 这种连概念都不在标准里的才是真自造。

`IsSection` 那条在 N24（D-32）已经真的改名了：类名 `Section` → `TrackSegment`，
编译器自动生成的类别谓词随之变成 `IsTrackSegment/1`，台账里的判定从 `rename` 升为 `same`。
改名依据见台账 `_applied` 段；注意标准系列自身不一致（0293.4 L714 用的是 `IsSection`）。

于是本模块做三件事：

1. 读台账 `bench/standards/alignment.json`（每个本地谓词一条，四类判定）；
2. **核对**：台账里写的标准谓词必须真的出现在标准原文的第 N 行；本地词表里的每个谓词都
   必须有台账条目（两边不许有孤儿）；
3. 算两个数：严格口径（`same`+`rename`）与宽松口径（再加 `partial`）下的漂移率。

口径必须说清：这是**台账口径**，不是"夹具已改用国标谓词"。改夹具会动冻结样本，
是另一个单元的事（见 `docs/N23_DESIGN.md` §6）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parents[3]
LEDGER = HERE / "bench" / "standards" / "alignment.json"
SOURCES = HERE / "docs" / "_sources"

VERDICTS = ("same", "rename", "partial", "absent")
#: 严格口径：只有"同名"或"可无损改名"才算已对齐
STRICT = ("same", "rename")
#: 宽松口径：再加上"语义近似、改名要动语义"的
LOOSE = ("same", "rename", "partial")


@dataclass(frozen=True)
class Entry:
    local: str
    arity: int
    standard: str | None
    verdict: str
    clause: str
    line: int | None
    evidence: str
    note: str

    def as_dict(self) -> dict:
        return {"local": self.local, "arity": self.arity, "standard": self.standard,
                "verdict": self.verdict, "clause": self.clause, "line": self.line,
                "evidence": self.evidence, "note": self.note}


def load_ledger(path: Path | None = None) -> list[Entry]:
    data = json.loads((path or LEDGER).read_text(encoding="utf-8"))
    out = []
    for raw in data["entries"]:
        out.append(Entry(
            local=raw["local"], arity=int(raw["arity"]), standard=raw.get("standard"),
            verdict=raw["verdict"], clause=raw.get("clause", "-"),
            line=None if raw.get("line") is None else int(raw["line"]),
            evidence=raw.get("evidence", ""), note=raw.get("note", "")))
    return out


def by_local(entries) -> dict[str, Entry]:
    return {e.local: e for e in entries}


def summary(entries) -> dict:
    counts = {v: sum(1 for e in entries if e.verdict == v) for v in VERDICTS}
    total = len(entries)
    strict_aligned = sum(counts[v] for v in STRICT)
    loose_aligned = sum(counts[v] for v in LOOSE)
    return {
        "total": total,
        "counts": counts,
        # N11 口径：只有"同名"算已对齐，其余全算漂移（= 82.35%）
        "raw_drift": (total - counts["same"]) / total if total else 0.0,
        "strict_aligned": strict_aligned,
        "strict_drift": (total - strict_aligned) / total if total else 0.0,
        "loose_aligned": loose_aligned,
        "loose_drift": (total - loose_aligned) / total if total else 0.0,
    }


def check_evidence(entries, sources: Path | None = None) -> list[str]:
    """台账里的标准谓词必须真的在第 N 行出现——防止"编一个条款号"。"""
    root = sources or SOURCES
    cache: dict[str, list[str]] = {}
    problems = []
    for e in entries:
        if e.standard is None:
            continue
        if e.line is None:
            problems.append(f"{e.local}: 声称对应 {e.standard} 却没给行号")
            continue
        files = [p for p in sorted(root.glob("*.txt")) if "0293.1" in p.name]
        if not files:
            problems.append("找不到 0293.1 原文")
            break
        key = files[0].name
        if key not in cache:
            cache[key] = files[0].read_text(encoding="utf-8").splitlines()
        lines = cache[key]
        if not (1 <= e.line <= len(lines)):
            problems.append(f"{e.local}: 行号 {e.line} 越界")
            continue
        if e.standard not in lines[e.line - 1]:
            problems.append(
                f"{e.local}: 第 {e.line} 行里没有 {e.standard}（实际：{lines[e.line - 1].strip()[:40]}）")
    return problems


def check_coverage(entries, local: dict[str, int]) -> list[str]:
    """台账与本地词表必须一一对应：不许漏登记，也不许登记不存在的谓词。"""
    problems = []
    led = by_local(entries)
    for name in local:
        if name not in led:
            problems.append(f"{name}: 本地在用但台账没登记")
    for name in led:
        if name not in local:
            problems.append(f"{name}: 台账登记了但本地没在用")
    for name, arity in local.items():
        e = led.get(name)
        if e is not None and e.arity != arity:
            problems.append(f"{name}: 台账元数 {e.arity} ≠ 本地元数 {arity}")
    return problems


def check_arity_against_terms(entries, terms) -> list[str]:
    """`same`/`rename` 里标准谓词的元数必须与本地说法一致（否则"对齐"是假的对齐）。"""
    arity = {}
    for t in terms:
        arity.setdefault(t.pred, len(t.args))
    problems = []
    for e in entries:
        if e.verdict not in STRICT or not e.standard:
            continue
        if e.standard not in arity:
            problems.append(f"{e.local}: 标准里没有 {e.standard}")
            continue
        if arity[e.standard] != e.arity:
            problems.append(
                f"{e.local}→{e.standard}: 元数不一致（本地 {e.arity}，标准 {arity[e.standard]}）")
    return problems


__all__ = ["LEDGER", "VERDICTS", "STRICT", "LOOSE", "Entry", "load_ledger", "by_local",
           "summary", "check_evidence", "check_coverage", "check_arity_against_terms"]
