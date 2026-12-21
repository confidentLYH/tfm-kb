"""N118：把 9 份本地资料加工成「可检索的知识库」（纯标准库、无大模型、无联网）。

流程（每一步都是确定性规则或统计量，不生成任何原文以外的文字）：
1. 词典构建：合并 N117 词条库 366 条 + 人工术语表 80 条 + 章节标题 + 统计新词候选；
2. 关键词分割：词典最长匹配（FMM）+ ASCII 保护 + 未登录段双字回退；
3. 统计新词发现：n-gram 频次 + 凝固度(PMI) + 左右邻接熵；
4. 关键词组成：别名/全称归一到规范词，按 TF-IDF × 长度 × 章节命中 × 释义句式打分；
5. 倒排索引：BM25F（正文 + 标题/章节两个字段），term→chunk 精确倒排；
6. 词条组合：每个规范词的定义（只取原文）、出处、频次、来源分布、同句共现词（PMI）。

输出目录 `data/kb/`：
    manifest.json         构建清单与输入/输出 sha256
    lexicon.jsonl         词典（规范词、别名、类别、原文定义）
    mined_candidates.jsonl 统计新词候选（只作切分辅助，不当作定义）
    bm25_index.json       BM25F 倒排索引
    keyword_index.jsonl   每个原文片段的 top 关键词
    term_index.jsonl      规范词条（定义+出处+频次+共现）
    term_relations.jsonl  同句共现关系边（count, pmi）

用法：`python tools/build_corpus_kb.py`
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
CHUNKS = ROOT / "data" / "materials" / "chunks.jsonl"
SOURCES = ROOT / "data" / "materials" / "sources.json"
CORPUS_TERMS = ROOT / "data" / "terms" / "terms_corpus.jsonl"
CURATED_TERMS = ROOT / "data" / "terms" / "terms.jsonl"
KB_DIR = ROOT / "data" / "kb"

MAX_WORD = 12
BM25_K1 = 1.5
BM25_B = 0.75
META_WEIGHT = 2.0
STOP = set(
    "的 了 和 与 及 等 在 是 中 上 下 为 对 把 被 将 这 那 其 此 而 也 都 就 很 有 所 以 于 从 到 或 并 但 则 者 "
    "可 能 一个 一种 我们 本文 可以 进行 通过 以及 如果 由于 因此 同时 其中 作为 随着 尤其 例如 包括 主要 "
    "不同 具有 能够 需要 必须 问题 方法 过程 结果 内容 方面 部分 情况 时候 方式 这个 那个 这些 那些 上述 "
    "以下 如下 这里 那里 它们 他们 一种 不是 但是 还是 或者 因为 所以 已经 一般 通常 往往 分别 各自 之间 "
    "每个 各个 某种 任何 所有 一些 多个 相应 有关 关于 对于 根据 按照 依据 通过 利用 采用 使用 得到 给出 "
    "称为 定义 是指 指的是 表述 描述 表示 用于 用来 属于 包含 组成 构成 作为 成为 形成 实现 完成 产生 发生 进一步".split()
)
_ASCII = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/\-]*")
_CJK = re.compile(r"[\u4e00-\u9fff]+")
_HEAD_NUM = re.compile(r"^\s*\d+(\.\d+)*\s*")
_CUE = re.compile(r"是指|指的是|定义为|被定义为|称为|所谓|是一种|简称")
_HEADING_SKIP = {"前言", "概述", "小结", "附录", "参考文献", "致谢", "目录", "摘要", "abstract", "引言",
                 "背景与意义", "研究总结与展望", "总结", "展望", "本章小结", "本节小结"}


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _sha16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _clean_head(h: str) -> str:
    h = _HEAD_NUM.sub("", h).strip()
    h = re.sub(r"\s+", " ", h)
    return h


def _ok_heading(h: str) -> bool:
    if not h or h.lower() in _HEADING_SKIP or len(h) > 16:
        return False
    if re.search(r"[，。；：！？|,.;:!?（）()\[\]【】]", h):
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z]", h))


# ------------------------------------------------------------------ 1. 词典构建
def build_lexicon(chunks: list[dict], corpus_terms: list[dict], curated: list[dict],
                  mined: list[dict]) -> tuple[dict[str, dict], dict[str, str]]:
    lex: dict[str, dict] = {}

    def add(term: str, alias: Iterable[str] = (), *, kind: str, grade: str,
            definition: str | None = None, ref: str = "", score: float = 0.0) -> None:
        term = term.strip()
        if not term:
            return
        e = lex.setdefault(term, {"term": term, "aliases": [], "kinds": [], "grades": [],
                                  "def": None, "def_ref": "", "def_grade": "", "mined_score": None, "senses": []})
        if kind not in e["kinds"]:
            e["kinds"].append(kind)
        if grade not in e["grades"]:
            e["grades"].append(grade)
        for a in alias:
            a = (a or "").strip()
            if a and a.lower() != term.lower() and a not in e["aliases"]:
                e["aliases"].append(a)
        if definition:
            # 义项：同词不同释义分别留档（如 SUMO 在原表里有两个义项），不改写
            if not any(s["def"] == definition for s in e["senses"]):
                e["senses"].append({"def": definition, "ref": ref, "grade": grade})
            # 同一词有多条原文定义时，标准原文（A）优先于项目定义，再做先到先得
            def_rank = {"A": 0, "Q": 1, "P": 2}.get(grade, 3)
            cur_rank = {"A": 0, "Q": 1, "P": 2}.get(e.get("def_grade", ""), 9)
            if not e["def"] or def_rank < cur_rank:
                e["def"] = definition
                e["def_ref"] = ref
                e["def_grade"] = grade
        if score and (e["mined_score"] is None or score > e["mined_score"]):
            e["mined_score"] = round(score, 3)

    for r in curated:
        add(r["term"], r.get("aliases", []), kind="curated_term",
            grade=("A" if r.get("source", {}).get("kind") == "clause" else "P"),
            definition=r.get("def"), ref=r.get("source", {}).get("ref", ""))
    for r in corpus_terms:
        aliases = list(r.get("aliases", []))
        if r.get("english"):
            aliases.append(r["english"])
        add(r["term"], aliases, kind=r["kind"], grade=r["grade"],
            definition=r.get("def"), ref=r.get("source", {}).get("ref", ""))
    for h in sorted({_clean_head(p) for c in chunks for p in c["section"].split(">")}):
        if _ok_heading(h) and h not in lex:
            add(h, (), kind="section_heading", grade="H")
    for m in mined:
        add(m["term"], (), kind="mined_candidate", grade="M", score=m["score"])

    alias2canon: dict[str, str] = {}
    # 规范词优先（更可信的类别先占坑），标题/新词候选最后
    prio = {"curated_term": 0, "standard_term": 1, "standard_abbrev": 2, "standard_predicate": 3,
            "book_abbrev": 4, "doc_definition": 5, "thesis_keyword": 6,
            "section_heading": 7, "mined_candidate": 8}
    for term in sorted(lex, key=lambda t: (min(prio.get(k, 9) for k in lex[t]["kinds"]), -len(t))):
        key = term.lower()
        alias2canon.setdefault(key, term)
    for term, e in lex.items():
        for a in e["aliases"]:
            if len(a) < 2:
                continue
            alias2canon.setdefault(a.lower(), term)
    return lex, alias2canon


# ------------------------------------------------------- 2. 分词（FMM + ASCII 保护）
def _seg_run(run: str, vocab: set[str], max_len: int) -> list[str]:
    out: list[str] = []
    i, n = 0, len(run)
    while i < n:
        hit = ""
        for L in range(min(max_len, n - i), 1, -1):
            if run[i:i + L] in vocab:
                hit = run[i:i + L]
                break
        if hit:
            out.append(hit)
            i += len(hit)
        else:
            out.append(run[i])
            i += 1
    return out


def segment(text: str, vocab: set[str], max_len: int = MAX_WORD) -> list[str]:
    """英文/数字串整体保留；中文连串用词典最长匹配；未登录单字回退为双字窗口。

    返回 tokens（已过滤单字停用词）；用于索引与关键词统计。
    """
    toks: list[str] = []
    for m in _ASCII.finditer(text):
        w = m.group(0).strip("._/-").lower()
        if len(w) >= 2:
            toks.append(w)
    for run in _CJK.findall(text):
        raw = _seg_run(run, vocab, max_len)
        buf = ""
        for t in raw:
            if len(t) >= 2:
                if buf:
                    toks.extend(buf[k:k + 2] for k in range(len(buf) - 1)) if len(buf) > 1 else toks.append(buf)
                    buf = ""
                toks.append(t)
            else:
                buf += t
        if buf:
            if len(buf) > 1:
                toks.extend(buf[k:k + 2] for k in range(len(buf) - 1))
            else:
                toks.append(buf)
    return [t for t in toks if len(t) >= 2 and t not in STOP]


# --------------------------------------------------- 3. 统计新词候选（PMI + 左右熵）
_BAD_EDGE = set("的了和与等是在中上下为对把被将这那其此而也就都很有所于从到或并但则者化时个种些么呢吧啊吗嘛")


def mine_new_words(chunks: list[dict], vocab: set[str], *, min_freq: int = 8, top_n: int = 120) -> list[dict]:
    """统计新词发现：只收 3–6 字候选，排除停用词与虚词边界（不当作定义，仅辅助切分）。"""
    text = "".join(c["text"] for c in chunks)
    runs = _CJK.findall(text)
    uni: Counter[str] = Counter()
    for run in runs:
        uni.update(run)
    total = sum(uni.values()) or 1
    ngrams: Counter[str] = Counter()
    for run in runs:
        L = len(run)
        for i in range(L):
            for k in range(3, 7):
                if i + k <= L:
                    ngrams[run[i:i + k]] += 1
    # 已知词的前后缀碎片不算新词（如「语义表」是「语义表示」的前缀）
    blocked: set[str] = set()
    for v in vocab:
        if not re.fullmatch(r"[\u4e00-\u9fff]{4,12}", v):
            continue
        for k in (3, 4, 5, 6):
            if len(v) > k:
                blocked.add(v[:k])
                blocked.add(v[-k:])
    cands: dict[str, int] = {}
    for g, f in ngrams.items():
        if f < min_freq or g in vocab or g in STOP or g in blocked:
            continue
        if any(ch in _BAD_EDGE for ch in (g[0], g[-1])):
            continue
        if re.search(r"[^\u4e00-\u9fff]", g):
            continue
        # 凝固度：min over splits of p(g)/(p(left)*p(right))
        coh = min((f * total) / max(1, uni[g[:k]] * uni[g[k:]]) for k in range(1, len(g)))
        if coh < 5.0:
            continue
        cands[g] = f
    if not cands:
        return []
    keep = set(cands)
    left: dict[str, Counter] = defaultdict(Counter)
    right: dict[str, Counter] = defaultdict(Counter)
    for run in runs:
        L = len(run)
        for i in range(L):
            for k in (3, 4, 5, 6):
                if i + k > L:
                    continue
                g = run[i:i + k]
                if g in keep:
                    if i > 0:
                        left[g][run[i - 1]] += 1
                    if i + k < L:
                        right[g][run[i + k]] += 1

    def _ent(cnt: Counter[str]) -> float:
        s = sum(cnt.values())
        if s <= 0:
            return 0.0
        return -sum((v / s) * math.log2(v / s) for v in cnt.values())

    out: list[dict] = []
    for g, f in cands.items():
        le, re_ = _ent(left[g]), _ent(right[g])
        free = min(le, re_)
        if free < 0.6:
            continue
        # 长词优先：同一频次下若包含更短候选，则按长度略加权，避免只留下碎片
        score = f * free * (1.0 + 0.15 * (len(g) - 2))
        out.append({"term": g, "freq": f, "freedom": round(free, 3), "score": round(score, 3)})
    out.sort(key=lambda x: (-x["score"], -len(x["term"]), x["term"]))
    # 去掉被更长、同频候选包含的碎片（如「语义信」被「语义信息」吃掉）
    kept: list[dict] = []
    for o in out:
        if any(o["term"] in k["term"] and len(k["term"]) > len(o["term"]) and k["freq"] >= o["freq"] * 0.9
               for k in kept):
            continue
        kept.append(o)
        if len(kept) >= top_n:
            break
    return kept


# ------------------------------------------- 3.5 向量嵌入（PPMI + 随机投影，无神经网络）
EMBED_DIM = 128
EMBED_VOCAB = 2000
EMBED_WINDOW = 6
EMBED_SEED = "tsrl-n119"
EMBED_MIN_FREQ = 5


def _sign_vec(key: str, dim: int = EMBED_DIM, seed: str = EMBED_SEED) -> list[float]:
    """确定性 Rademacher 向量（±1），由 sha256(seed:key:块号) 生成，可复现。"""
    out: list[float] = []
    ctr = 0
    while len(out) < dim:
        dig = hashlib.sha256(f"{seed}:{key}:{ctr}".encode("utf-8")).digest()
        for byte in dig:
            for k in range(8):
                if len(out) >= dim:
                    break
                out.append(1.0 if (byte >> k) & 1 else -1.0)
        ctr += 1
    return out


def _normalize(vec: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in vec))
    if n <= 1e-12:
        return [0.0] * len(vec)
    return [x / n for x in vec]


def build_embeddings(chunks: list[dict], body_tf: list[Counter], idf: dict[str, float],
                     vocab: set[str], canon_fn, lex_terms: set[str], *, dim: int = EMBED_DIM,
                     max_vocab: int = 800, window: int = EMBED_WINDOW) -> dict[str, Any]:
    """分布向量：词-词同句共现 → PPMI → 随机投影到 dim 维；文档向量 = TF-IDF 加权词向量均值。

    词表只取域内词条（N117 词条 + 人工术语 + 章节标题 + 新词候选），避免未登录双字碎片
    （如「的隐」「仅能」）混进向量空间。不使用任何神经网络或外部权重：相似度来自语料自身共现统计。
    """
    total_tf: Counter[str] = Counter()
    for bt in body_tf:
        total_tf.update(bt)
    terms = [t for t in lex_terms if total_tf.get(t, 0) >= 3 and len(t) >= 2 and t not in STOP]
    terms.sort(key=lambda t: (-total_tf[t], t))
    terms = terms[:max_vocab]
    term_set = set(terms)

    # 同句窗口共现（无序对）
    pair: Counter[tuple[str, str]] = Counter()
    row_sum: Counter[str] = Counter()
    for c in chunks:
        for sent in re.split(r"[。！？；\n]", c["text"]):
            if len(sent) < 6:
                continue
            seq = [canon_fn(t) for t in segment(sent, vocab)]
            seq = [t for t in seq if t in term_set]
            L = len(seq)
            if L < 2:
                continue
            for i in range(L):
                a = seq[i]
                for j in range(i + 1, min(L, i + 1 + window)):
                    b = seq[j]
                    if a == b:
                        continue
                    key = (a, b) if a < b else (b, a)
                    pair[key] += 1
                    row_sum[a] += 1
                    row_sum[b] += 1
    total = 2 * sum(pair.values()) or 1
    ctx: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for (a, b), cnt in pair.items():
        if cnt < 2:
            continue
        denom = row_sum[a] * row_sum[b]
        if denom <= 0:
            continue
        pmi = math.log2(cnt * total / denom)
        if pmi <= 0:
            continue
        ctx[a].append((b, pmi))
        ctx[b].append((a, pmi))

    sign: dict[str, list[float]] = {t: _sign_vec(t, dim) for t in terms}
    word_vecs: dict[str, list[float]] = {}
    for w in terms:
        pairs = sorted(ctx.get(w, []), key=lambda x: (-x[1], x[0]))[:60]
        if not pairs:
            continue
        vec = [0.0] * dim
        for c, ppmi in pairs:
            sv = sign[c]
            for d in range(dim):
                vec[d] += ppmi * sv[d]
        word_vecs[w] = [round(x, 4) for x in _normalize(vec)]

    doc_ids: list[str] = []
    doc_vecs: list[list[float]] = []
    for i, c in enumerate(chunks):
        weighted = [((1.0 + math.log(tf)) * idf.get(t, 1.0), t) for t, tf in body_tf[i].items()
                    if t in word_vecs]
        weighted.sort(key=lambda x: (-x[0], x[1]))
        vec = [0.0] * dim
        for wt, t in weighted[:25]:
            wv = word_vecs[t]
            for d in range(dim):
                vec[d] += wt * wv[d]
        doc_ids.append(c["id"])
        doc_vecs.append([round(x, 4) for x in _normalize(vec)])
    emb_terms = sorted(word_vecs)
    return {
        "config": {"method": "word-word PPMI + deterministic Rademacher random projection; doc = TF-IDF weighted mean",
                   "dim": dim, "vocab": len(emb_terms), "window": window, "seed": EMBED_SEED,
                   "min_freq": EMBED_MIN_FREQ, "doc_tokens": 25},
        "terms": emb_terms,
        "word_vecs": [word_vecs[t] for t in emb_terms],
        "doc_ids": doc_ids,
        "doc_vecs": doc_vecs,
    }


# ----------------------------------------------------------- 4-6. 索引、关键词、词条
def build(with_mining: bool = True) -> dict[str, Any]:
    chunks = _read_jsonl(CHUNKS)
    sources = json.loads(SOURCES.read_text(encoding="utf-8"))["sources"]
    corpus_terms = _read_jsonl(CORPUS_TERMS)
    curated = _read_jsonl(CURATED_TERMS)

    # 第一轮：用已知词典做新词发现
    base_lex: dict[str, dict] = {}
    for r in curated:
        base_lex[r["term"]] = {"term": r["term"], "aliases": list(r.get("aliases", []))}
    for r in corpus_terms:
        e = base_lex.setdefault(r["term"], {"term": r["term"], "aliases": []})
        e["aliases"].extend(a for a in r.get("aliases", []) if a)
    base_vocab = set(base_lex)
    for e in base_lex.values():
        base_vocab.update(a for a in e["aliases"] if re.fullmatch(r"[\u4e00-\u9fff]{2,}", a))
    mined = mine_new_words(chunks, base_vocab) if with_mining else []
    lex, alias2canon = build_lexicon(chunks, corpus_terms, curated, mined)
    vocab = {t for t in lex if len(t) >= 2}

    # 分词 + BM25F 索引
    N = len(chunks)
    df_body: Counter[str] = Counter()
    df_meta: Counter[str] = Counter()
    body_tf: list[Counter[str]] = []
    meta_tf: list[Counter[str]] = []
    body_len: list[int] = []
    meta_len: list[int] = []
    chunk_keywords: list[dict] = []

    def canon(tok: str) -> str:
        return alias2canon.get(tok.lower(), tok.lower())

    for c in chunks:
        bt = Counter(canon(t) for t in segment(c["text"], vocab))
        mt = Counter(canon(t) for t in segment(f"{c.get('title','')} {c.get('short','')} {c.get('section','')}", vocab))
        body_tf.append(bt)
        meta_tf.append(mt)
        body_len.append(sum(bt.values()))
        meta_len.append(sum(mt.values()))
        df_body.update(bt.keys())
        df_meta.update(mt.keys())

    avgdl_b = sum(body_len) / max(1, N)
    avgdl_m = sum(meta_len) / max(1, N)
    postings: dict[str, list[list[int]]] = defaultdict(list)
    for i in range(N):
        for k, tf in body_tf[i].items():
            postings[k].append([i, tf, meta_tf[i].get(k, 0)])
        for k, tf in meta_tf[i].items():
            if k not in body_tf[i]:
                postings[k].append([i, 0, tf])
    for k in postings:
        postings[k].sort(key=lambda x: x[0])

    # 关键词打分：TF-IDF × 长度 × 章节命中 × 释义句式
    idf = {k: math.log((N + 1) / (df_body[k] + 1)) + 1.0 for k in df_body}
    term_chunks: dict[str, list[int]] = defaultdict(list)
    source_words: dict[str, Counter] = defaultdict(Counter)
    for i, c in enumerate(chunks):
        sec_low = f"{c.get('section','')} {c.get('title','')}".lower()
        has_cue = bool(_CUE.search(c["text"]))
        scored: list[tuple[float, str]] = []
        for k, tf in body_tf[i].items():
            e = lex.get(alias2canon.get(k, k))
            if not e or all(x in ("section_heading", "mined_candidate") for x in e["kinds"]):
                continue
            if len(k) < 2:
                continue
            w = (1.0 + math.log(tf)) * idf.get(k, 1.0)
            w *= 1.0 + 0.08 * min(len(k), 10)
            if k in sec_low:
                w *= 1.35
            if has_cue:
                w *= 1.1
            scored.append((w, k))
            term_chunks[k].append(i)
            source_words[c["source"]][k] += w
        scored.sort(key=lambda x: (-x[0], x[1]))
        # 同一规范词多别名只留最高分
        kws: list[list[Any]] = []
        seen: set[str] = set()
        for w, k in scored:
            ck = alias2canon.get(k, k)
            if ck in seen:
                continue
            seen.add(ck)
            kws.append([lex[ck]["term"] if ck in lex else k, round(w, 3)])
            if len(kws) >= 6:
                break
        chunk_keywords.append({"chunk": c["id"], "source": c["source"], "section": c["section"], "keywords": kws})

    # 同句共现（取高频规范词，句内两两计数）
    term_df = Counter({k: len(set(v)) for k, v in term_chunks.items()})
    top_terms = [k for k, _ in term_df.most_common(120)]
    top_set = set(top_terms)
    pair_cnt: Counter[tuple[str, str]] = Counter()
    n_sent = 0
    for c in chunks:
        for sent in re.split(r"[。！？；\n]", c["text"]):
            if len(sent) < 6:
                continue
            toks = {canon(t) for t in segment(sent, vocab)}
            present = sorted(toks & top_set)
            if not present:
                continue
            n_sent += 1
            for a, b in combinations(present, 2):
                pair_cnt[(a, b)] += 1
    edges: list[dict] = []
    co: dict[str, list[list[Any]]] = defaultdict(list)
    for (a, b), cnt in pair_cnt.items():
        if cnt < 3:
            continue
        pa, pb = term_df[a] / N, term_df[b] / N
        pmi = math.log2((cnt / max(1, n_sent)) / max(1e-12, pa * pb))
        if pmi < 0.5:
            continue
        lab_a = lex[a]["term"] if a in lex else a
        lab_b = lex[b]["term"] if b in lex else b
        edges.append({"a": lab_a, "b": lab_b, "count": cnt, "pmi": round(pmi, 3)})
        co[a].append([lab_b, cnt, round(pmi, 3)])
        co[b].append([lab_a, cnt, round(pmi, 3)])
    edges.sort(key=lambda x: (-x["count"], -x["pmi"], x["a"]))
    for k in co:
        co[k].sort(key=lambda x: (-x[1], -x[2], x[0]))
        del co[k][8:]

    # 规范词条：定义只取原文（来自 N117 词条库 / 人工术语表），其余为统计量
    src_short = {s["id"]: s["short"] for s in sources}
    term_index: list[dict] = []
    for term, e in lex.items():
        if all(x in ("section_heading", "mined_candidate") for x in e["kinds"]):
            continue
        key = term  # body_tf 的键是规范词原文大小写（canon 已归一）
        cids = sorted(set(term_chunks.get(key, [])))
        if not cids and key not in postings:
            continue
        by_src = Counter(chunks[i]["source"] for i in cids)
        secs = Counter(chunks[i]["section"] for i in cids)
        term_index.append({
            "term": term, "aliases": e["aliases"], "kinds": e["kinds"], "grades": e["grades"],
            "def": e["def"], "def_ref": e["def_ref"], "senses": e["senses"],
            "chunks": len(cids), "occurrences": int(sum(body_tf[i].get(key, 0) for i in cids)),
            "by_source": {src_short[s]: n for s, n in by_src.most_common()},
            "top_sections": [[s, n] for s, n in secs.most_common(3)],
            "co_terms": co.get(key, []),
        })
    term_index.sort(key=lambda x: (-x["chunks"], -x["occurrences"], x["term"]))

    # N119：本地分布向量嵌入（PPMI + 随机投影），只用语料共现统计，无神经网络
    lex_terms = {t for t, e in lex.items() if not set(e["kinds"]) <= {"section_heading"}}
    embeddings = build_embeddings(chunks, body_tf, idf, vocab, canon, lex_terms)

    KB_DIR.mkdir(parents=True, exist_ok=True)
    write_jsonl(KB_DIR / "lexicon.jsonl", [
        {"term": e["term"], "aliases": e["aliases"], "kinds": e["kinds"], "grades": e["grades"],
         "def": e["def"], "def_ref": e["def_ref"], "senses": e["senses"], "mined_score": e["mined_score"]}
        for e in sorted(lex.values(), key=lambda x: x["term"])
    ])
    write_jsonl(KB_DIR / "mined_candidates.jsonl", mined)
    write_jsonl(KB_DIR / "keyword_index.jsonl", chunk_keywords)
    write_jsonl(KB_DIR / "term_index.jsonl", term_index)
    write_jsonl(KB_DIR / "term_relations.jsonl", edges)
    bm25 = {
        "config": {"k1": BM25_K1, "b": BM25_B, "meta_weight": META_WEIGHT},
        "N": N, "avgdl_body": round(avgdl_b, 4), "avgdl_meta": round(avgdl_m, 4),
        "postings": {k: postings[k] for k in sorted(postings)},
    }
    (KB_DIR / "bm25_index.json").write_text(json.dumps(bm25, ensure_ascii=False), encoding="utf-8")
    (KB_DIR / "embeddings.json").write_text(json.dumps(embeddings, ensure_ascii=False), encoding="utf-8")

    files = ["lexicon.jsonl", "mined_candidates.jsonl", "bm25_index.json", "keyword_index.jsonl",
             "term_index.jsonl", "term_relations.jsonl", "embeddings.json"]
    manifest = {
        "kb_version": "N118-v2-emb",
        "method": ("FMM 词典分词 + PMI/左右熵新词发现 + TF-IDF 关键词 + BM25F 倒排 + 同句共现 PMI + "
                   "PPMI 共现词向量/随机投影 128 维 + 混合检索 RRF"),
        "no_llm": True, "no_network": True,
        "inputs": {
            "chunks.jsonl": _sha16(CHUNKS.read_text(encoding="utf-8")),
            "sources.json": _sha16(SOURCES.read_text(encoding="utf-8")),
            "terms_corpus.jsonl": _sha16(CORPUS_TERMS.read_text(encoding="utf-8")),
            "terms.jsonl": _sha16(CURATED_TERMS.read_text(encoding="utf-8")),
        },
        "counts": {"chunks": N, "lexicon": len(lex), "mined": len(mined),
                   "terms_indexed": len(term_index), "relations": len(edges),
                   "vocab_indexed": len(postings),
                   "embed_terms": len(embeddings["terms"]), "embed_dim": embeddings["config"]["dim"],
                   "embed_docs": len(embeddings["doc_ids"])},
        "files": {f: _sha16((KB_DIR / f).read_text(encoding="utf-8")) for f in files},
    }
    (KB_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    top_by_source = {src_short[s]: [[k, round(v, 2)] for k, v in counter.most_common(12)]
                     for s, counter in source_words.items()}
    return {"manifest": manifest, "top_by_source": top_by_source, "term_index": term_index,
            "mined": mined, "edges": edges}


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def main() -> None:
    res = build()
    m = res["manifest"]
    print("KB built:", json.dumps(m["counts"], ensure_ascii=False))
    # 报告由 tools/report_corpus_kb.py 生成，或直接在这里写简版
    out = {"counts": m["counts"], "files": m["files"],
           "top_keywords_by_source": res["top_by_source"],
           "mined_top": res["mined"][:40],
           "relations_top": res["edges"][:30],
           "term_samples": res["term_index"][:20]}
    (ROOT / "outputs" / "corpus_kb_report.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("report -> outputs/corpus_kb_report.json")


if __name__ == "__main__":
    main()