"""资料库检索（N114）：团队底层资料的本地确定性检索。

数据来自 `tools/extract_materials.py` 的派生片段库：
    data/materials/sources.json   9 份来源的元信息（书名/标准号/论文/报告）
    data/materials/chunks.jsonl   1894 条原文片段（带来源与章节）

设计约束：
- **不生成、不改写**：回答只逐字引用命中片段；
- **不调用外部模型**：只用确定性的字词/ngram 打分；
- **可回溯**：每条命中都带 source / title / section / chunk_id，界面与 API 都能复核；
- **找不到就说找不到**：低于阈值返回空，不拿弱相关片段凑答案。
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MATERIAL_DIR = ROOT / "data" / "materials"
SOURCES_PATH = MATERIAL_DIR / "sources.json"
CHUNKS_PATH = MATERIAL_DIR / "chunks.jsonl"

#: 最低检索分。低于它宁可不答；调参时用 `python -m tfm.knowledge.materials "问句"` 可查看前几名。
MIN_SCORE = 5.0

_ASCII_TOKEN = re.compile(r"[a-z0-9][a-z0-9._/-]*", re.I)
_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
_SPACE = re.compile(r"\s+")
_DEF_PAT = re.compile(r"是一种|是指|指的是|定义为|被定义为|称为|简称|英文缩写")

#: 问句里的疑问/语气片段，先去掉再做 ngram，避免「什么」「有哪些」污染匹配。
_STOP_PHRASES = (
    "请问", "麻烦", "帮我", "帮忙", "我想知道", "想知道", "介绍一下", "介绍", "解释一下", "说明一下",
    "告诉我", "查一下", "查询", "检索", "看看", "看一下", "一下", "里面", "里", "中", "之中", "所说",
    "什么是", "什么叫", "啥叫", "何谓", "是什么", "什么意思", "的含义", "的定义", "是怎么", "怎么",
    "怎样", "如何", "有哪些", "包括哪些",
    "包含了", "包括", "包含", "讲了什么", "讲什么", "说了什么", "什么", "哪些", "哪个", "哪里", "哪儿",
    "多少", "是否", "有没有", "能不能", "可不可以", "吗", "呢", "的", "了", "和", "与", "及", "以及",
    "关于", "对于", "根据", "按照", "依据", "请", "我", "你", "它", "他", "她",
)
#: 来源称呼：从「主题词」里去掉，避免把「科技报告」「欧帆论文」当成正文主题去匹配。
_SOURCE_PHRASES = (
    "科技报告", "研究报告", "课题报告", "报告里", "报告中", "报告指出", "报告",
    "欧帆论文", "王佳佳论文", "硕士论文", "学位论文", "论文里", "论文中", "论文",
    "专著手册", "专著里", "专著中", "这本书", "书里", "书中", "专著", "手册",
    "团体标准", "标准原文", "标准里", "标准中", "标准", "资料库", "材料库", "团队资料", "底层资料",
)
_EN_STOP = {
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how", "is", "are", "was",
    "were", "the", "a", "an", "of", "in", "on", "for", "to", "and", "or", "about", "from",
    "does", "do", "did", "tell", "me", "please", "can", "could", "you", "give", "explain",
    "describe", "summary", "summarize", "say", "says", "said", "this", "that", "these", "those",
}

#: 来源提示词：问句点名了哪一类/哪一份资料。
_SOURCE_CUES = {
    "book_tsrl": ("专著", "专著手册", "手册", "这本书", "书里", "书中", "《交通语义表示语言", "知识表达、交互与推理"),
    "std": ("标准", "团体标准", "规范", "0293"),
    "thesis_oufan": ("欧帆", "多交通主体协同"),
    "thesis_wangjiajia": ("王佳佳", "隐性-显性", "隐性－显性", "隐性显性", "显性语义融合"),
    "report_tech": ("科技报告", "报告里", "报告中", "报告指出", "研究报告", "课题报告"),
}


def _norm_text(s: str) -> str:
    return _SPACE.sub(" ", str(s or "")).strip()


def _compact(s: str) -> str:
    """去空白、转小写，用于片段内子串计数（中文之间常被 MinerU 加空格，统一去空白）。"""
    return _SPACE.sub("", str(s or "")).lower()


def _strip_source(text: str) -> str:
    t = str(text or "")
    # 先去掉「T/ITS 0293.4」这类标准号称呼，但保留分册号本身给 source_filter 用
    t = re.sub(r"T\s*/\s*ITS\s*0293[.．]?\d?", " ", t, flags=re.I)
    t = re.sub(r"0?293[.．]([1-5])", r" \1 ", t)
    for w in sorted(_SOURCE_PHRASES, key=len, reverse=True):
        if w in t:
            t = t.replace(w, " ")
    return t


def _strip_question(q: str, *, strip_source: bool = True) -> str:
    t = str(q or "").strip()
    t = re.sub(r"[\s，。！？、；：,.!?;:\"'“”‘’（）()《》【】\[\]<>]+", " ", t)
    if strip_source:
        t = _strip_source(t)
    # 去掉疑问/语气短语（长词优先）
    for w in sorted(_STOP_PHRASES, key=len, reverse=True):
        if w in t:
            t = t.replace(w, " ")
    return t


@lru_cache(maxsize=1)
def load_sources() -> dict:
    if not SOURCES_PATH.is_file():
        return {"version": "v0", "n_sources": 0, "n_chunks": 0, "total_chars": 0, "sources": []}
    try:
        return json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"version": "v0", "n_sources": 0, "n_chunks": 0, "total_chars": 0, "sources": []}


@lru_cache(maxsize=1)
def _term_alias_map() -> tuple[tuple[str, str], ...]:
    """术语表里的词/别名 → 规范词，用于查询扩展（不改变原文，只补检索词）。"""
    pairs: list[tuple[str, str]] = []
    for rel in ("data/terms/terms.jsonl", "data/terms/terms_en_aliases.jsonl"):
        p = ROOT / rel
        if not p.is_file():
            continue
        try:
            for line in p.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                term = str(r.get("term") or "").strip()
                if not term:
                    continue
                if r.get("alias"):
                    pairs.append((str(r["alias"]).strip(), term))
                else:
                    pairs.append((term, term))
                    for a in r.get("aliases") or ():
                        if a:
                            pairs.append((str(a).strip(), term))
        except Exception:
            continue
    # 长别名优先，避免「语义」抢在「语义表示」前面
    pairs = sorted(set(pairs), key=lambda x: len(x[0]), reverse=True)
    return tuple(pairs)


@lru_cache(maxsize=1)
def _chunks() -> tuple[dict, ...]:
    if not CHUNKS_PATH.is_file():
        return ()
    rows: list[dict] = []
    try:
        with CHUNKS_PATH.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                c = json.loads(line)
                c["_text_low"] = _compact(c.get("text", ""))
                c["_meta_low"] = _compact(f"{c.get('title','')} {c.get('short','')} {c.get('section','')}")
                rows.append(c)
    except Exception:
        return ()
    return tuple(rows)


class _Query:
    __slots__ = ("raw", "clean", "tokens", "phrases", "source_filter", "terms",
                 "asks_definition", "strong_tokens")

    def __init__(self, raw: str):
        self.raw = str(raw or "").strip()
        clean = _strip_question(self.raw)
        self.clean = clean.lower()
        tokens: dict[str, float] = {}
        strong: set[str] = set()
        # 1) ASCII 词（注意：0293.4 等标准号仍留作检索词，但正文里常以 0293.4 出现）
        for m in _ASCII_TOKEN.finditer(self.raw.lower()):
            w = m.group(0).strip("._/-")
            if len(w) < 2 or w in _EN_STOP:
                continue
            wt = 3.4 if len(w) >= 4 else 2.2
            tokens[w] = max(tokens.get(w, 0.0), wt)
            strong.add(w)
        # 2) 中文 ngram（相邻 2/3/4 字），按长度加权
        cjk_runs = _CJK_RUN.findall(clean)
        for run in cjk_runs:
            n = len(run)
            if n == 1:
                continue
            for size, w in ((2, 1.0), (3, 1.9), (4, 2.8)):
                if n < size:
                    continue
                for i in range(0, n - size + 1):
                    g = run[i:i + size]
                    tokens[g] = max(tokens.get(g, 0.0), w)
                    if size >= 3:
                        strong.add(g)
        # 3) 术语表扩展：命中别名/规范词就把规范词也加进来。
        #    只认长度 >= 3 的别名，避免「交通」这种高频短词把检索带偏。
        expanded_terms: list[str] = []
        full = self.raw.lower()
        for alias, term in _term_alias_map():
            if len(alias) < 3 or len(term) < 2:
                continue
            if alias.lower() in full or alias in self.raw:
                if term not in expanded_terms:
                    expanded_terms.append(term)
                run2 = "".join(_CJK_RUN.findall(term))
                for size, w in ((2, 0.8), (3, 1.4), (4, 2.0)):
                    for i in range(0, max(0, len(run2) - size + 1)):
                        g = run2[i:i + size]
                        tokens[g] = max(tokens.get(g, 0.0), w)
                        if size >= 3:
                            strong.add(g)
        # 4) 常见「问法」意图词扩展（仍然是查词，不是生成）：
        #    把「创新点是什么」「主要研究内容」「范围/规定了什么」落到原文里常见的说法上。
        extra_phrases: list[str] = []
        if re.search(r"创新点|创新|贡献|突破", self.raw):
            for w, wt in (("创新点", 3.2), ("创新", 2.0), ("核心技术", 1.8)):
                tokens[w] = max(tokens.get(w, 0.0), wt)
            extra_phrases.append("创新点")
            strong.add("创新点")
        if re.search(r"研究内容|主要内容|研究什么|做什么|课题内容|研究了什么|研究目标", self.raw):
            for w, wt in (("研究内容", 3.2), ("主要内容", 2.2), ("研究目标", 2.0), ("技术路线", 2.0)):
                tokens[w] = max(tokens.get(w, 0.0), wt)
            extra_phrases.append("研究内容")
            extra_phrases.append("主要内容")
            strong.update(("研究内容", "主要内容", "研究目标", "技术路线"))
        if re.search(r"范围|规定了什么|规定了哪些|包括哪些|主要内容", self.raw):
            for w, wt in (("本文件规定", 2.6), ("范围", 2.2), ("包括", 1.2)):
                tokens[w] = max(tokens.get(w, 0.0), wt)
            extra_phrases.append("本文件规定")
            strong.add("本文件规定")
        if re.search(r"创新点", self.raw):
            # 纯问创新点时，只保留与创新有关的意图短语，避免「创新点」被别的通用词冲淡
            pass
        self.tokens = tokens
        self.terms = tuple(expanded_terms)
        self.strong_tokens = strong
        # 短语：清洗后的主题中文片段（>=3 字） + 意图短语
        phrases = [r for r in cjk_runs if len(r) >= 3]
        seen: set[str] = set()
        merged: list[str] = []
        for ph in phrases + extra_phrases:
            if ph and ph not in seen:
                seen.add(ph)
                merged.append(ph)
        self.phrases = tuple(merged[:6])
        self.source_filter = self._detect_sources()
        self.asks_definition = bool(re.search(r"定义|是什么|什么叫|含义|是指|指的是|什么是", self.raw))

    def _detect_sources(self) -> tuple[str, ...]:
        raw = self.raw
        low = raw.lower()
        found: list[str] = []
        for sid, cues in _SOURCE_CUES.items():
            if sid == "std":
                if any(c in raw for c in ("标准", "团体标准", "规范")) or "0293" in low:
                    # 精确到分册号
                    parts = re.findall(r"0293[.．]?([1-5])", raw)
                    if parts:
                        for p in parts:
                            sidp = f"std_0293_{p}"
                            if sidp not in found:
                                found.append(sidp)
                    else:
                        for p in range(1, 6):
                            sidp = f"std_0293_{p}"
                            if sidp not in found:
                                found.append(sidp)
                continue
            if any(c in raw or (c.isascii() and c.lower() in low) for c in cues):
                if sid not in found:
                    found.append(sid)
        return tuple(found)


def query_terms(question: str) -> dict:
    """给界面/单测看的检索词（不暴露内部实现细节之外的东西）。"""
    q = _Query(question)
    return {"clean": q.clean, "tokens": sorted(q.tokens, key=lambda k: -q.tokens[k])[:24],
            "phrases": list(q.phrases), "source_filter": list(q.source_filter)}


def search_materials(question: str, *, top_k: int = 3, min_score: float | None = None,
                     source_filter: tuple[str, ...] | None = None) -> list[dict]:
    """检索资料库，返回按相关性降序的命中片段（只含原文，不含生成内容）。"""
    chunks = _chunks()
    if not chunks:
        return []
    q = _Query(question)
    tokens = q.tokens
    if not tokens:
        return []
    threshold = MIN_SCORE if min_score is None else float(min_score)
    sf = tuple(source_filter) if source_filter is not None else q.source_filter
    sf_set = set(sf) if sf else None
    scored: list[tuple[float, int, dict]] = []
    for idx, c in enumerate(chunks):
        if sf_set is not None and c.get("source") not in sf_set:
            continue
        text_low = c["_text_low"]
        meta_low = c["_meta_low"]
        score = 0.0
        matched_weight = 0.0
        matched_tokens = 0
        strong_text_hit = False
        topic_hit = False
        # 长 token 已经包含短 token 的信息；分别计数并按上限衰减，避免重复堆叠
        for tok, wt in tokens.items():
            cnt = text_low.count(tok)
            if cnt:
                score += wt * (1.0 + min(cnt - 1, 2) * 0.35)
                matched_weight += wt
                matched_tokens += 1
                if tok in q.strong_tokens:
                    strong_text_hit = True
                    topic_hit = True
            mcnt = meta_low.count(tok)
            if mcnt:
                score += wt * 0.9 * (1.0 + min(mcnt - 1, 1) * 0.25)
                matched_tokens += 1
        # 清洗后整段短语在片段中出现：强证据
        for ph in q.phrases:
            if ph and ph in text_low:
                score += 11.0 + min(len(ph), 12) * 0.9
                matched_weight += 3.0
                matched_tokens += 1
                strong_text_hit = True
                topic_hit = True
            elif ph and ph in meta_low:
                score += 4.5
                matched_tokens += 1
        # 术语扩展里命中的规范词完整出现
        for term in q.terms:
            tl = _compact(term)
            if len(tl) >= 2 and tl in text_low:
                score += 6.5
                matched_weight += 2.5
                matched_tokens += 1
                strong_text_hit = True
                topic_hit = True
        # 硬闸：正文里连一个 3 字以上的主题词/意图词/规范词都没命中，只靠「控制」这类
        # 两字词蹭到分，不算命中（例如「匝道控制」不能拿「控制」去凑）。
        if not strong_text_hit:
            continue
        # 问定义时，优先带「是一种 / 是指 / 定义为」等释义句式的片段（只是排序，不改原文）；
        # 但必须正文真的谈到了主题词，否则报告里随处可见的「称为」会把别的段落顶上来。
        if q.asks_definition and topic_hit and _DEF_PAT.search(c.get("text", "")):
            score += 24.0
            # 目标短语与释义句式相邻（如「交通语义表示语言是…」「TSRL是一种…」）再加一档
            joined = c["_text_low"]
            positions = [m.start() for m in _DEF_PAT.finditer(joined)][:3]
            targets = [_compact(ph) for ph in q.phrases if ph] + [_compact(t) for t in q.terms if len(t) >= 3]
            for tgt in targets:
                ti = joined.find(tgt)
                if ti < 0:
                    continue
                if any(abs(ti - pi) <= 110 for pi in positions):
                    score += 14.0
                    break
        # 问「范围 / 规定了什么 / 包括哪些」且片段是标准正文的范围条款：强证据
        if str(c.get("source", "")).startswith("std_") and re.search(r"范围|规定了什么|规定了哪些|包括哪些|主要内容|包括什么", q.raw) \
                and ("本文件规定" in c.get("text", "") or "本文件界定了" in c.get("text", "")):
            score += 18.0
        if not matched_tokens or score < threshold:
            continue
        # 过短（只有标题/封面）的片段不优先
        length_bonus = min(len(c.get("text", "")), 420) / 2000.0
        # 唯一命中：要求更高分；只命中一个很短的 token 往往泛化太宽
        if matched_tokens == 1 and matched_weight < 2.5:
            continue
        final = score + length_bonus
        scored.append((final, idx, c))
    scored.sort(key=lambda x: (-x[0], x[1]))
    # 同一来源同一章节只保留最高分，避免三条都来自同一页
    out: list[dict] = []
    seen_sections: set[tuple[str, str]] = set()
    for score, _idx, c in scored:
        key = (c.get("source", ""), c.get("section", ""))
        if key in seen_sections:
            continue
        seen_sections.add(key)
        d = dict(c)
        d.pop("_text_low", None)
        d.pop("_meta_low", None)
        d["score"] = round(score, 3)
        out.append(d)
        if len(out) >= max(1, int(top_k)):
            break
    return out


def source_stats() -> dict:
    s = load_sources()
    return {"n_sources": len(s.get("sources", [])),
            "n_chunks": int(s.get("n_chunks", 0)),
            "total_chars": int(s.get("total_chars", 0)),
            "version": s.get("version", "v0")}


def _demo(question: str) -> int:
    from .materials import query_terms as _qt  # self-reference for -m
    hits = search_materials(question)
    print("query:", json.dumps(_qt(question), ensure_ascii=False))
    if not hits:
        print("(no hit)")
        return 0
    for h in hits:
        print(f"\n[{h['score']}] {h['id']} {h['short']} § {h['section']}")
        print(h["text"][:500])
    return 0


__all__ = ["MIN_SCORE", "load_sources", "search_materials", "query_terms", "source_stats"]