"""N11 入库中介：把外部标准条款当作**断言**先接住，再决定能否变成本地知识。

为什么不让标准直接进 `FactStore`：外部文本一入库就被当成事实，矛盾会被静默覆盖。
这里先转成 `Claim(origin="ingest")`，与本地词表做三方对照（本地有/标准有/两边不一致），
把需要人裁决的东西挡在入库之前。

本模块不依赖 `bench`：它只处理"标准条款"与"本地词表"两份输入。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from tfm.semantics import Claim

#: 英式/美式拼写差异，比对前先归一
_SPELLING = {"centre": "center", "colour": "color", "metre": "meter"}


def normalize(name: str) -> str:
    out = re.sub(r"[^A-Za-z]", "", name).lower()
    for uk, us in _SPELLING.items():
        out = out.replace(uk, us)
    return out


@dataclass(frozen=True)
class Term:
    """标准里的一条谓词定义，逐字来自原文某一行。"""

    source: str
    line: int
    clause: str
    part: str
    pred: str
    args: tuple[str, ...]
    desc: str
    text: str

    @property
    def arity(self) -> int:
        return len(self.args)

    @property
    def key(self) -> str:
        return f"{self.pred}/{self.arity}"

    @property
    def citation(self) -> str:
        return f"{self.source}:{self.line}"


def load_terms(path: str | Path) -> list[Term]:
    terms: list[Term] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        terms.append(Term(source=r["source"], line=r["line"], clause=r.get("clause") or "",
                          part=r["part"], pred=r["pred"], args=tuple(r["args"]),
                          desc=r.get("desc", ""), text=r["text"]))
    return terms


def to_claim(term: Term) -> Claim:
    """一条标准条款＝一条**有出处**的断言。证据就是 `文件:行号`。"""
    stmt = f"{term.pred}/{term.arity}"
    return Claim(statement=stmt, status="ENTAILED", kind="signature",
                 evidence=(term.citation,), origin="ingest",
                 note=f"{term.clause or '-'} {term.desc}")


@dataclass
class Audit:
    covered: list[tuple[str, int, int]] = field(default_factory=list)
    arity_mismatch: list[tuple[str, int, int]] = field(default_factory=list)
    local_only: list[str] = field(default_factory=list)
    standard_only: list[str] = field(default_factory=list)
    appendix_only: list[str] = field(default_factory=list)
    duplicates: dict[str, list[int]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"covered": self.covered, "arity_mismatch": self.arity_mismatch,
                "local_only": self.local_only, "standard_only": self.standard_only,
                "appendix_only": self.appendix_only, "duplicates": self.duplicates}


def audit(terms: Iterable[Term], local: dict[str, int]) -> Audit:
    """`local`: 本地谓词名 → 实际出现的最大元数。"""
    terms = list(terms)
    std = {t.pred: t for t in terms}
    out = Audit()
    for name, ar in sorted(local.items()):
        if name in std:
            if std[name].arity == ar:
                out.covered.append((name, std[name].arity, ar))
            else:
                out.arity_mismatch.append((name, std[name].arity, ar))
        else:
            out.local_only.append(name)
    out.standard_only = sorted(n for n in std if n not in local)
    rail = {t.pred for t in terms if t.part == "rail"}
    out.appendix_only = sorted({t.pred for t in terms if t.part == "appendix_b"} - rail)
    seen: dict[str, list[int]] = {}
    for t in terms:
        seen.setdefault(t.pred, []).append(t.line)
    out.duplicates = {k: v for k, v in seen.items() if len(v) > 1}
    return out


def conflict_candidates(terms: Iterable[Term]) -> list[dict]:
    """机器可判的"疑似同一概念多种写法"。**只是候选**，裁决必须由人做。"""
    terms = list(terms)
    names = {t.pred: t for t in terms}
    out: list[dict] = []

    # 1) 同名多定义
    seen: dict[str, list[Term]] = {}
    for t in terms:
        seen.setdefault(t.pred, []).append(t)
    for name, group in seen.items():
        if len(group) > 1:
            out.append({"kind": "duplicate", "names": [name],
                        "lines": [t.line for t in group],
                        "note": "同名多处定义，需确认是否同一概念"})

    # 2) 只差英式/美式拼写
    by_norm: dict[str, list[str]] = {}
    for name in names:
        by_norm.setdefault(normalize(name), []).append(name)
    for norm, group in by_norm.items():
        if len(group) > 1:
            out.append({"kind": "spelling", "names": sorted(group),
                        "lines": [names[n].line for n in sorted(group)],
                        "note": "仅拼写不同（Centre/Center），可合并为一个谓词"})

    # 3) 一名为另一名的前缀，且元数不同
    for a in names:
        for b in names:
            if a == b or not b.startswith(a):
                continue
            if len(b) - len(a) >= 4 and names[a].arity != names[b].arity:
                out.append({"kind": "prefix", "names": [a, b],
                            "lines": [names[a].line, names[b].line],
                            "note": f"元数不同（{names[a].arity} vs {names[b].arity}），"
                                    "可能是同一动作的两种记法"})
    return out


def citation_ok(term: Term, root: Path) -> bool:
    """回溯校验：`文件:行号` 处是否真能看到这个谓词名。"""
    path = root / term.source
    if not path.exists():
        return False
    lines = path.read_text(encoding="utf-8").splitlines()
    window = lines[max(0, term.line - 1): term.line + 3]
    return any(term.pred in ln for ln in window)
