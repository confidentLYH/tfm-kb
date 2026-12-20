"""N95（D-110）：术语表的英文侧车（`data/terms/terms_en.jsonl`）与英文释义渲染。

## 为什么单放一个侧车文件

- `data/terms/terms.jsonl` 是中文权威表（72 条：42 条标准原文 + 30 条项目定义），
  它的条数、A/P 级由 `tests/test_n86.py` / `test_n91.py` 钉死；英文只是**同一批术语**的
  对照层，不该改变权威表的规模。
- 标准原文条款（A 级）的英文只是**非官方意译**，正文必须同时给中文原句，并标明
  「中文原文为准」；项目定义（P 级）同样给中文原定义，不伪造标准出处。
- 侧车缺某条术语时，英文释义如实说「本接口暂无该条英文对照」，不临时编一条。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import terms

_NUM = re.compile(r"\d|\[")


@dataclass(frozen=True)
class EnGloss:
    term: str
    en: str
    def_en: str
    note_en: str | None = None


_CACHE: dict[str, EnGloss] | None = None

#: 常见英文同义说法（只登记稳定、不会改变口径的词）。
EXTRA_ALIASES: dict[str, str] = {
    "block section": "轨道区段",
    "section": "线路段",
    "segment": "线路段",
    "minimum gap": "最小间隔",
    "min headway": "最小间隔",
    "min gap": "最小间隔",
    "passenger capacity": "列车容量",
    "speed": "列车速度",
    "running speed": "列车速度",
    "speeding": "超速",
    "rail transit control center": "轨道交通控制中心",
    "operations control center": "运营控制中心",
    "turnouts": "道岔",
    "trains": "列车",
    "stations": "车站",
}


def _path() -> Path:
    here = Path(__file__).resolve()
    for p in (here.parents[3] / "data" / "terms" / "terms_en.jsonl",
              Path("data") / "terms" / "terms_en.jsonl"):
        if p.exists():
            return p
    raise FileNotFoundError("找不到 data/terms/terms_en.jsonl（术语英文侧车）")


def _alias_path() -> Path:
    here = Path(__file__).resolve()
    for p in (here.parents[3] / "data" / "terms" / "terms_en_aliases.jsonl",
              Path("data") / "terms" / "terms_en_aliases.jsonl"):
        if p.exists():
            return p
    return here.parents[3] / "data" / "terms" / "terms_en_aliases.jsonl"


@lru_cache(maxsize=1)
def load_aliases() -> tuple[tuple[str, str], ...]:
    """N96：英文同义词表（`data/terms/terms_en_aliases.jsonl`）；文件缺失不拦核心（老版本兼容）。"""
    p = _alias_path()
    if not p.exists():
        return ()
    out: list[tuple[str, str]] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        raw = json.loads(line)
        alias, term = str(raw.get("alias", "")).strip(), str(raw.get("term", "")).strip()
        if alias and term:
            out.append((alias, term))
    return tuple(out)


def load() -> dict[str, EnGloss]:
    global _CACHE
    if _CACHE is None:
        out: dict[str, EnGloss] = {}
        for line in _path().read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            raw = json.loads(line)
            out[raw["term"]] = EnGloss(
                term=raw["term"], en=raw["en"], def_en=raw["def_en"],
                note_en=raw.get("note_en"),
            )
        _CACHE = out
    return _CACHE


def _norm_en(s: str) -> str:
    t = re.sub(r"\s+", " ", str(s or "").strip().lower())
    t = re.sub(r"^(?:the|a|an)\s+", "", t)
    return t.strip(" ?？。.,;；:：!！\"'`")


def _key_index() -> dict[str, str]:
    """英文/拼音式键 → 中文正名。"""
    idx: dict[str, str] = {}
    glosses = load()
    for t in terms.load():
        g = glosses.get(t.term)
        keys: set[str] = {_norm_en(t.term)}
        if g is not None:
            keys.add(_norm_en(g.en))
        for a in t.aliases:
            if a and all(ord(c) < 128 for c in a):
                keys.add(_norm_en(a))
        for k in keys:
            if k:
                idx.setdefault(k, t.term)
    for k, term in EXTRA_ALIASES.items():
        idx.setdefault(_norm_en(k), term)
    for alias, term in load_aliases():
        idx.setdefault(_norm_en(alias), term)
    return idx


def lookup(query: str) -> tuple[terms.Term, EnGloss] | None:
    """按英文名/别名/中文名找术语；只做全等与最长后缀匹配，不做编辑距离猜测。"""
    raw = _norm_en(query)
    if not raw:
        return None
    idx = _key_index()
    name = idx.get(raw)
    if name is None and raw.endswith("s"):
        name = idx.get(raw[:-1])
    if name is None:
        # 「train station」可落到 station；不按开头前缀猜（避免「transfer time」被当成 transfer）
        cands = [(k, v) for k, v in idx.items()
                 if len(k) >= 3 and raw.endswith(" " + k)]
        if cands:
            cands.sort(key=lambda kv: (-len(kv[0]), kv[1]))
            name = cands[0][1]
    if name is None:
        t = terms.lookup(raw)
        if t is not None and _norm_en(t.term) == raw:
            name = t.term
    if name is None:
        return None
    g = load().get(name)
    if g is None:
        return None
    t = terms.exact(name)
    return (t, g) if t is not None else None


def _related_en(t: terms.Term, limit: int = 3) -> list[str]:
    glosses = load()
    out = []
    for x in terms.related(t, limit):
        g = glosses.get(x.term)
        out.append(f"{g.en} ({x.term})" if g else x.term)
    return out


def render(t: terms.Term, g: EnGloss) -> str:
    head = t.term if g.en.strip().lower() == t.term.strip().lower() else f"{g.en} ({t.term})"
    if t.authoritative:
        lines = [
            f"{head} — standard clause term (Grade A: checkable against the Chinese original).",
            f"  English gloss (unofficial translation for this interface; the Chinese original is authoritative): {g.def_en}",
            f"  Chinese original definition: {t.definition}",
            f"  Source: {t.source_text}",
            f"  Original clause text: 「{t.quote}」",
        ]
    else:
        lines = [
            f"{head} — project operational definition of this system (Grade P: NOT a standard clause).",
            f"  English gloss: {g.def_en}",
            f"  Chinese original definition: {t.definition}",
            f"  Source: project definition (this system) — not a standard clause",
        ]
        if g.note_en:
            lines.append(f"  Note: {g.note_en}")
        elif t.note:
            lines.append(f"  Note (Chinese original): {t.note}")
    lines.append(f"[Mode] definition   [Grade] {t.grade}")
    near = _related_en(t, 3)
    if near:
        lines.append("You can also ask: " + " / ".join(f"What is {x.split(' (')[0]}?" for x in near))
    return "\n".join(lines)


def missing_answer(target: str, Answer):
    """英文问了一个词表外的术语：如实说未收录，并给库的构成与相近词。"""
    everything = terms.load()
    n_clause = sum(1 for x in everything if x.authoritative)
    n_proj = len(everything) - n_clause
    glosses = load()
    near = terms.search(target, 3) or [x for x in everything if not x.authoritative][:3]
    near_s = ", ".join(
        f"{glosses[x.term].en} ({x.term})" if x.term in glosses else x.term for x in near)
    lines = [
        f"'{target or '(empty)'}' is not included in this system's term glossary.",
        f"The glossary currently has {len(everything)} terms: {n_clause} from standard ITS 0293.1 "
        f"(6.1–6.4 and Annex B), {n_proj} project operational definitions "
        "(capacity, minimum headway, occupancy window, caliber, etc.).",
        f"Close terms you can ask about: {near_s}",
        "If you want a judgement (over capacity / speeding / reachable), write the section, trains and "
        "occupancy windows, e.g.: \"BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?\"",
        "[Mode] definition   [Grade] D",
    ]
    return Answer("refuse", "\n".join(lines), None, None, ("no_term",), (), "define", 0,
                  ("mode:definition", f"terms:miss={target}", "lang:en"),
                  {"mode": "definition", "term": target, "missing": ["term"]},
                  (), "definition", "D")


def _pair_answer(a: str, b: str, Answer):
    found = [lookup(a), lookup(b)]
    for raw, item in zip((a, b), found):
        if item is None:
            return missing_answer(raw, Answer)
    (ta, ga), (tb, gb) = found
    if ta.term == tb.term:
        alias = b.strip() if a.strip() == ta.term else a.strip()
        lines = [
            f"'{alias}' and '{ga.en}' ({ta.term}) are the same term — '{alias}' is an alias.",
            f"Definition: {ga.def_en}",
            f"Source: {ta.source_text}",
            f"Chinese original definition: {ta.definition}",
            f"[Mode] definition   [Grade] {ta.grade}",
        ]
        return Answer("explain", "\n".join(lines), None, None, (), (), "define", 0,
                      ("mode:definition", "terms:pair", "lang:en"), {"mode": "definition"},
                      (), "definition", ta.grade)
    lines = ["Both terms are in the glossary; the difference is their own definitions:"]
    for t, g in ((ta, ga), (tb, gb)):
        lines.append(f"  · {g.en} ({t.term}) — {g.def_en}  [{t.source_text}]")
    if {ta.term, tb.term} == {"容量", "列车容量"}:
        cap = ta if ta.term == "容量" else tb
        other = tb if cap is ta else ta
        cap_en = ga.en if cap is ta else gb.en
        other_en = gb.en if cap is ta else ga.en
        lines.append(f"One-line distinction: {other_en} is about how many people one vehicle can carry; "
                     f"{cap_en} is about how many trains a section can hold at the same time.")
    else:
        lines.append("This system does not fabricate a one-line difference beyond the two sourced definitions "
                     "— verify against each definition above.")
    grade = "A" if (ta.authoritative and tb.authoritative) else "P"
    lines.append(f"[Mode] definition   [Grade] {grade}")
    return Answer("explain", "\n".join(lines), None, None, (), (), "define", 0,
                  ("mode:definition", "terms:pair", "lang:en"), {"mode": "definition"},
                  (), "definition", grade)


_PAIR_PATTERNS = (
    re.compile(r"(?:difference|distinction)\s+between\s+(.+?)\s+(?:and|with|vs\.?|versus)\s+(.+?)\s*\??$", re.I),
    re.compile(r"(?:compare|contrast)\s+(.+?)\s+(?:and|with|vs\.?|versus|to)\s+(.+?)\s*\??$", re.I),
    re.compile(r"how\s+(?:do|does)\s+(.+?)\s+differ\s+from\s+(.+?)\s*\??$", re.I),
    re.compile(r"^\s*(.+?)\s+(?:vs\.?|versus)\s+(.+?)\s*\??$", re.I),
)
_DEF_PATTERNS = (
    re.compile(r"^\s*(?:what\s+is|what's)\s+(?:meant|intended)\s+by\s+(.+?)\s*\??$", re.I),
    re.compile(r"^\s*(?:what\s+do\s+you\s+mean\s+by|what\s+does\s+.+?\s+mean\s+by)\s+(.+?)\s*\??$", re.I),
    re.compile(r"^\s*what\s+does\s+(.+?)\s+stand\s+for\s*\??$", re.I),
    re.compile(r"^\s*(?:can|could|would)\s+you\s+(?:please\s+)?define\s+(?:the\s+term\s+)?(.+?)\s*\??$", re.I),
    re.compile(r"^\s*(?:please\s+)?define\s+(?:the\s+term\s+)?(.+?)\s*\??$", re.I),
    re.compile(r"^\s*explain\s+(?:what\s+)?(.+?)\s+(?:is|means)\s*\??$", re.I),
    re.compile(r"^\s*(?:what\s+is|what's|what\s+are)\s+(?:the\s+)?(?:definition\s+of\s+)?(.+?)\s*\??$", re.I),
    re.compile(r"^\s*(?:define|explain)\s+(?:the\s+term\s+)?(.+?)\s*\??$", re.I),
    re.compile(r"^\s*what\s+does\s+(.+?)\s+mean\s*\??$", re.I),
    re.compile(r"^\s*(?:give|tell)\s+me\s+(?:the\s+)?(?:meaning|definition)\s+of\s+(.+?)\s*\??$", re.I),
    re.compile(r"^\s*(?:the\s+)?(?:meaning|definition)\s+of\s+(.+?)\s*\??$", re.I),
    re.compile(r"^\s*(.+?)\s+(?:meaning|definition)\s*\??$", re.I),
)


def _strip_pair_prefix(s: str) -> str:
    return re.sub(r"^(?:the\s+)?(?:difference\s+between|compare)\s+", "", s.strip(), flags=re.I)


def split_pair(text: str) -> tuple[str, str] | None:
    t = (text or "").strip()
    if _NUM.search(t):
        return None
    for pat in _PAIR_PATTERNS:
        m = pat.search(t)
        if m:
            a = _strip_pair_prefix(m.group(1))
            b = _strip_pair_prefix(m.group(2))
            a, b = a.strip(" ?？.,"), b.strip(" ?？.,")
            if a and b:
                return a, b
    return None


def target_of(text: str) -> str | None:
    """若是英文释义问句，切出被问的术语；否则返回 None。"""
    t = (text or "").strip()
    if not t or _NUM.search(t):
        return None
    if split_pair(t):
        return None
    for pat in _DEF_PATTERNS:
        m = pat.match(t)
        if m:
            got = m.group(1).strip(" ?？.,\"'`")
            got = re.sub(r"^(?:the|a|an)\s+", "", got, flags=re.I)
            got = re.sub(r"\s+(?:meaning|definition)$", "", got, flags=re.I)
            if got and len(got) <= 60 and not re.search(r"[.!?]$", got):
                return got
    return None


def answer(text: str, Answer):
    """英文释义题答复；不是释义题返回 None。"""
    pair = split_pair(text)
    if pair:
        return _pair_answer(pair[0], pair[1], Answer)
    target = target_of(text)
    if target is None:
        return None
    got = lookup(target)
    if got is not None:
        t, g = got
        return Answer("explain", render(t, g), None, None, (), (), "define", 0,
                      ("mode:definition", f"term:{t.term}", f"source:{t.kind}", "lang:en"),
                      {"mode": "definition", "term": t.term, "lang": "en",
                       "source": {"kind": t.kind, "ref": t.ref, "line": t.line,
                                  "quote": t.quote}},
                      (), "definition", t.grade)
    return missing_answer(target, Answer)