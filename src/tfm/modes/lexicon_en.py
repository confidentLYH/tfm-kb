"""N96（D-111）：英文问句词汇表（数据驱动，可单独扩词而不改推理）。

`data/lexicon/en_vocabulary.jsonl` 每行一个槽位：
    {"slot": "capacity", "words": ["capacity", "capacity limit", ...]}

同一槽位里的词在正则中是可互换的**同义说法**；只影响「认不认得出这句话」，
不影响判定：识别后的句子仍交给同一条中文规范句与确定性管线。

约束（`tests/test_n96.py` 钉死）：
- 槽位名与句子模板里的占位一致；
- 同一槽位内词条去重、非空、无跨槽位重复（防止一个词有两种读法）；
- 词条按长度倒序拼成正则交替，避免 `capacity` 抢先吃掉 `capacity limit`。
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path


def _path() -> Path:
    here = Path(__file__).resolve()
    for p in (here.parents[3] / "data" / "lexicon" / "en_vocabulary.jsonl",
              Path("data") / "lexicon" / "en_vocabulary.jsonl"):
        if p.exists():
            return p
    raise FileNotFoundError("找不到 data/lexicon/en_vocabulary.jsonl（英文问句词汇表）")


@lru_cache(maxsize=1)
def load() -> dict[str, tuple[str, ...]]:
    out: dict[str, list[str]] = {}
    for line in _path().read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        raw = json.loads(line)
        slot = str(raw["slot"]).strip()
        words = [str(w).strip().lower() for w in raw.get("words", []) if str(w).strip()]
        out.setdefault(slot, []).extend(words)
    frozen: dict[str, tuple[str, ...]] = {}
    for slot, words in out.items():
        seen: list[str] = []
        for w in words:
            if w not in seen:
                seen.append(w)
        frozen[slot] = tuple(sorted(seen, key=lambda w: (-len(w), w)))
    return frozen


def words(slot: str) -> tuple[str, ...]:
    return load().get(slot, ())


def alt(slot: str) -> str:
    """槽位的正则交替（不带外层括号）；槽位不存在时抛 KeyError，早失败好过静默不认。"""
    vals = load()[slot]
    return "|".join(re.escape(w) for w in vals)


def has(slot: str, text: str) -> bool:
    """整词/整短语命中（忽略大小写）。"""
    if slot not in load():
        return False
    return re.search(rf"(?<![A-Za-z0-9])(?:{alt(slot)})(?![A-Za-z0-9])",
                     str(text or ""), re.I) is not None


def slots() -> tuple[str, ...]:
    return tuple(load())