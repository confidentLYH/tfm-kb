"""术语表：回答「X 是什么」（N74 / D-89）。

术语表只存在于 `data/terms/terms.jsonl`，一条一行。两种来源，必须分开：

- `kind="clause"`：ITS 0293.1 原文，带条款号、行号与**原句**。等级 A（可核对）。
- `kind="project"`：本系统的操作性定义。等级 P——**不是标准条文**，不许冒充。

为什么把这两种混在一张表里而不干脆只收条款：因为用户问的「交通」「容量」「口径」
在标准里根本没有定义，只查条款会得到「没收录」——而这三条恰恰是本系统的世界观，
答不上来才是真的不会。混在一张表里、用 `kind` 分开、在正文里标明，是唯一诚实的做法。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Term:
    term: str
    definition: str
    kind: str                  # clause / project
    ref: str
    line: int
    quote: str
    pred: str | None = None
    note: str | None = None
    aliases: tuple[str, ...] = field(default_factory=tuple)

    @property
    def authoritative(self) -> bool:
        return self.kind == "clause"

    @property
    def grade(self) -> str:
        """A 可核对原文；P 项目定义（非条文）。"""
        return "A" if self.authoritative else "P"

    @property
    def source_text(self) -> str:
        if self.authoritative:
            return f"{self.ref}（第 {self.line} 行）"
        return self.ref


def _candidates() -> list[Path]:
    """术语表可能的位置：仓库根（正常安装）/ 当前目录（只装了包）。"""
    here = Path(__file__).resolve()
    out = [here.parents[3] / "data" / "terms" / "terms.jsonl",
           Path("data") / "terms" / "terms.jsonl"]
    return out


def path() -> Path:
    for p in _candidates():
        if p.exists():
            return p
    raise FileNotFoundError("找不到 data/terms/terms.jsonl（术语表）")


_CACHE: tuple[Term, ...] | None = None


def load() -> tuple[Term, ...]:
    global _CACHE
    if _CACHE is None:
        rows = []
        for line in path().read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            raw = json.loads(line)
            src = raw.get("source") or {}
            rows.append(Term(
                term=raw["term"],
                definition=raw["def"],
                kind=src.get("kind", "project"),
                ref=src.get("ref", ""),
                line=int(src.get("line") or 0),
                quote=src.get("quote", ""),
                pred=raw.get("pred"),
                note=raw.get("note"),
                aliases=tuple(raw.get("aliases") or ()),
            ))
        _CACHE = tuple(rows)
    return _CACHE


def _norm(s: str) -> str:
    return "".join(str(s).split()).rstrip("的？?。，,；;")


def names() -> list[str]:
    return [t.term for t in load()]


def exact(name: str) -> Term | None:
    """全等或别名全等——**不做前后缀放宽**。

    「列车晚点」这种句子必须落在这里返回 None：它是问题不是术语，
    前缀匹配会把它答成「列车是什么」，等于答非所问。
    """
    key = _norm(name)
    if not key:
        return None
    for t in load():
        if _norm(t.term) == key or any(_norm(a) == key for a in t.aliases):
            return t
    return None


def lookup(name: str) -> Term | None:
    """按名字找术语：先全等，再别名，再「后缀最长匹配」（如「轨道区段」→「轨道区段」）。"""
    key = _norm(name)
    if not key:
        return None
    t = exact(name)
    if t is not None:
        return t
    items = load()
    for t in items:
        if _norm(t.term) == key:
            return t
    for t in items:
        if any(_norm(a) == key for a in t.aliases):
            return t
    # 用户可能多说几个字：「列车的速度」「闭塞分区的容量」
    best: Term | None = None
    for t in items:
        for cand in (t.term, *t.aliases):
            c = _norm(cand)
            if c and (key.endswith(c) or key.startswith(c)) and len(c) >= 2:
                if best is None or len(c) > len(_norm(best.term)):
                    best = t
    return best


def search(keyword: str, limit: int = 5) -> list[Term]:
    k = _norm(keyword)
    hits = [t for t in load()
            if k and (k in _norm(t.term) or any(k in _norm(a) for a in t.aliases))]
    return hits[:limit]


def related(t: Term, limit: int = 3) -> list[Term]:
    """同一章节/同一来源的相邻术语，用来给「还可以问」。"""
    others = [x for x in load() if x is not t]
    same = [x for x in others if x.kind == t.kind and x.ref == t.ref]
    rest = [x for x in others if x not in same]
    return (same + rest)[:limit]
