"""语料知识库查询（N118）：读取 data/kb/ 的 BM25F 倒排与词条索引。

只做检索与词条查表，不生成任何原文以外的文字：
- `segment(text)`  与建库时相同的 FMM 词典切分；
- `search(query)`  BM25F（正文 + 标题/章节）返回带出处的原文片段；
- `lookup(term)`   返回规范词条（原文定义、出处、频次、共现词）。

建库：`python tools/build_corpus_kb.py`（纯标准库，无大模型、无联网）。
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
KB_DIR = ROOT / "data" / "kb"
CHUNKS = ROOT / "data" / "materials" / "chunks.jsonl"

_STOP_Q = ("请问", "麻烦", "帮我", "介绍一下", "解释一下", "说明一下", "什么是", "什么叫", "啥叫", "何谓",
           "是什么", "怎么回事", "是什么意思", "有哪些", "包括哪些", "哪些", "有什么", "怎么", "如何",
           "为什么", "一下", "关于", "对于", "的区别", "区别", "差异", "对比", "联系", "由什么组成", "由哪些组成",
           "由什么构成", "怎么理解", "如何理解", "怎么用", "如何用", "在论文里", "论文里", "论文中",
           "论文", "报告", "专著", "标准", "里面", "中", "请", "吗", "呢")
_ASCII = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/\-]*")
_CJK = re.compile(r"[\u4e00-\u9fff]+")
_STOP = set(
    "的 了 和 与 及 等 在 是 中 上 下 为 对 把 被 将 这 那 其 此 而 也 都 就 很 有 所 以 于 从 到 或 并 但 则 者 "
    "可 能 一个 一种 我们 本文 可以 进行 通过 以及 如果 由于 因此 同时 其中 作为 随着 尤其 例如 包括 主要 "
    "不同 具有 能够 需要 必须 问题 方法 过程 结果 内容 方面 部分 情况 时候 方式 这个 那个 这些 那些 上述 "
    "以下 如下 这里 那里 它们 他们 不是 但是 还是 或者 因为 所以 已经 一般 通常 往往 分别 各自 之间 "
    "每个 各个 某种 任何 所有 一些 多个 相应 有关 关于 对于 根据 按照 依据 利用 采用 使用 得到 给出 "
    "称为 定义 是指 指的是 表述 描述 表示 用于 用来 属于 包含 组成 构成 成为 形成 实现 完成 产生 发生".split()
)


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


@lru_cache(maxsize=1)
def load() -> dict:
    lex_rows = _read_jsonl(KB_DIR / "lexicon.jsonl")
    lex = {r["term"]: r for r in lex_rows}
    alias2canon: dict[str, str] = {}
    for r in lex_rows:
        alias2canon.setdefault(r["term"].lower(), r["term"])
    for r in lex_rows:
        for a in r.get("aliases", []):
            if len(a) >= 2:
                alias2canon.setdefault(a.lower(), r["term"])
    vocab = {t for t in lex if len(t) >= 2}
    index = json.loads((KB_DIR / "bm25_index.json").read_text(encoding="utf-8"))
    chunks = _read_jsonl(CHUNKS)
    terms = {r["term"]: r for r in _read_jsonl(KB_DIR / "term_index.jsonl")}
    return {"lex": lex, "alias2canon": alias2canon, "vocab": vocab, "index": index,
            "chunks": chunks, "terms": terms}


def _seg_run(run: str, vocab: set[str], max_len: int = 12) -> list[str]:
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


def segment(text: str) -> list[str]:
    kb = load()
    vocab = kb["vocab"]
    toks: list[str] = []
    for m in _ASCII.finditer(text):
        w = m.group(0).strip("._/-").lower()
        if len(w) >= 2:
            toks.append(w)
    for run in _CJK.findall(text):
        buf = ""
        for t in _seg_run(run, vocab):
            if len(t) >= 2:
                if buf:
                    toks.extend([buf[k:k + 2] for k in range(len(buf) - 1)] if len(buf) > 1 else [buf])
                    buf = ""
                toks.append(t)
            else:
                buf += t
        if buf:
            (toks.extend([buf[k:k + 2] for k in range(len(buf) - 1)]) if len(buf) > 1 else toks.append(buf))
    return [t for t in toks if len(t) >= 2 and t not in _STOP]


def _clean_query(q: str) -> str:
    t = str(q or "").strip()
    t = re.sub(r"[\s，。！？、；：,.!?;:\"'“”‘’（）()《》【】\[\]<>]+", " ", t)
    for w in sorted(_STOP_Q, key=len, reverse=True):
        t = t.replace(w, " ")
    return t.strip()


def search(query: str, *, top_k: int = 5, source_filter: tuple[str, ...] | None = None,
           min_score: float = 0.0) -> list[dict]:
    """BM25F 检索，返回 [{chunk, source, short, section, score, matched, text}]（text 为原文片段）。"""
    kb = load()
    idx = kb["index"]
    post = idx["postings"]
    cfg = idx["config"]
    k1, b, mw = cfg["k1"], cfg["b"], cfg["meta_weight"]
    N, avg_b, avg_m = idx["N"], idx["avgdl_body"], idx["avgdl_meta"]
    q_tokens = segment(_clean_query(query))
    if not q_tokens:
        return []
    weights: dict[str, float] = {}
    for t in q_tokens:
        key = kb["alias2canon"].get(t, t)
        e = kb["lex"].get(key)
        wt = 2.2 if e and "mined_candidate" not in e["kinds"] and "section_heading" not in e["kinds"] else 1.0
        if t.isascii():
            wt *= 1.2
        weights[key] = max(weights.get(key, 0.0), wt)
    sf = set(source_filter) if source_filter else None
    scores: dict[int, float] = {}
    matched: dict[int, list[str]] = {}
    chunks = kb["chunks"]
    for key, wt in weights.items():
        plist = post.get(key)
        if not plist:
            continue
        df = len(plist)
        idf = math.log(1.0 + (N - df + 0.5) / (df + 0.5))
        for i, tf_b, tf_m in plist:
            if sf is not None and chunks[i]["source"] not in sf:
                continue
            s = 0.0
            if tf_b:
                dl = _doc_len(kb, i, "b")
                s += idf * (tf_b * (k1 + 1)) / (tf_b + k1 * (1 - b + b * dl / max(avg_b, 1e-9)))
            if tf_m:
                dl = _doc_len(kb, i, "m")
                s += mw * idf * (tf_m * (k1 + 1)) / (tf_m + k1 * (1 - b + b * dl / max(avg_m, 1e-9)))
            scores[i] = scores.get(i, 0.0) + wt * s
            matched.setdefault(i, []).append(kb["lex"].get(key, {}).get("term", key))
    out: list[dict] = []
    for i, sc in sorted(scores.items(), key=lambda x: (-x[1], x[0])):
        if sc < min_score:
            continue
        c = chunks[i]
        out.append({
            "chunk": c["id"], "source": c["source"], "short": c.get("short", ""),
            "title": c.get("title", ""), "section": c.get("section", ""),
            "score": round(sc, 4), "matched": matched.get(i, []), "text": c["text"],
        })
        if len(out) >= top_k:
            break
    return out


# ---------------------------------------------------- 向量检索（N119：本地分布嵌入）
@lru_cache(maxsize=1)
def _emb() -> dict:
    path = KB_DIR / "embeddings.json"
    if not path.is_file():
        return {"terms": [], "word": {}, "docs": [], "dim": 0}
    data = json.loads(path.read_text(encoding="utf-8"))
    word = dict(zip(data["terms"], data["word_vecs"]))
    return {"terms": data["terms"], "word": word, "docs": data["doc_vecs"],
            "doc_ids": data["doc_ids"], "dim": data["config"]["dim"], "config": data["config"]}


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _norm(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n > 1e-12 else [0.0] * len(v)


def embed_query(query: str) -> tuple[list[float], list[str]]:
    """把问句映射成向量：切分 → 规范词 → 词向量加权平均 → 单位化。返回 (向量, 命中的向量词)。"""
    e = _emb()
    kb = load()
    toks = segment(_clean_query(query))
    vec = [0.0] * (e["dim"] or 1)
    used: list[str] = []
    for t in toks:
        key = kb["alias2canon"].get(t, t)
        wv = e["word"].get(key)
        if wv is None:
            continue
        used.append(key)
        for d in range(len(vec)):
            vec[d] += wv[d]
    return _norm(vec), used


def search_vector(query: str, *, top_k: int = 5, source_filter: tuple[str, ...] | None = None,
                  min_score: float = 0.0) -> list[dict]:
    """余弦相似度检索（128 维分布向量），返回原文片段。"""
    e = _emb()
    if not e["dim"]:
        return []
    qv, used = embed_query(query)
    if not any(qv):
        return []
    kb = load()
    chunks = kb["chunks"]
    sf = set(source_filter) if source_filter else None
    scored: list[tuple[float, int]] = []
    for i, dv in enumerate(e["docs"]):
        if sf is not None and chunks[i]["source"] not in sf:
            continue
        sc = _dot(qv, dv)
        if sc > min_score:
            scored.append((sc, i))
    scored.sort(key=lambda x: (-x[0], x[1]))
    out: list[dict] = []
    for sc, i in scored[:top_k]:
        c = chunks[i]
        out.append({
            "chunk": c["id"], "source": c["source"], "short": c.get("short", ""),
            "title": c.get("title", ""), "section": c.get("section", ""),
            "score": round(sc, 4), "matched": used, "text": c["text"],
        })
    return out


def neighbors(term: str, *, top_k: int = 8) -> list[dict]:
    """词向量最近邻（余弦），用于看「语义上相近的词」——只是统计相似，不代表定义为同义。"""
    e = _emb()
    kb = load()
    key = kb["alias2canon"].get(str(term or "").strip().lower(), str(term or "").strip())
    qv = e["word"].get(key)
    if qv is None:
        return []
    sims = []
    for t, v in e["word"].items():
        if t == key:
            continue
        sims.append((_dot(qv, v), t))
    sims.sort(key=lambda x: (-x[0], x[1]))
    return [{"term": t, "score": round(s, 4)} for s, t in sims[:top_k]]


def search_hybrid(query: str, *, top_k: int = 5, source_filter: tuple[str, ...] | None = None,
                  rrf_k: int = 60, vector_min: float = 0.12) -> list[dict]:
    """混合检索：BM25F + 向量余弦，按 RRF（倒数排名融合）合并，不做任何生成。"""
    bm = search(query, top_k=max(top_k * 4, 20), source_filter=source_filter)
    vec = search_vector(query, top_k=max(top_k * 4, 20), source_filter=source_filter,
                        min_score=vector_min)
    pool: dict[str, dict] = {}

    def _entry(h: dict) -> dict:
        return pool.setdefault(h["chunk"], {
            "chunk": h["chunk"], "source": h["source"], "short": h["short"],
            "title": h["title"], "section": h["section"], "text": h["text"],
            "rrf": 0.0, "bm25_rank": None, "vector_rank": None,
            "bm25_score": None, "vector_score": None, "matched": [],
        })
    for rank, h in enumerate(bm, 1):
        en = _entry(h)
        en["rrf"] += 1.0 / (rrf_k + rank)
        en["bm25_rank"], en["bm25_score"] = rank, h["score"]
        en["matched"] = sorted(set(en["matched"]) | set(h.get("matched", [])))
    for rank, h in enumerate(vec, 1):
        en = _entry(h)
        en["rrf"] += 1.0 / (rrf_k + rank)
        en["vector_rank"], en["vector_score"] = rank, h["score"]
        en["matched"] = sorted(set(en["matched"]) | set(h.get("matched", [])))
    out = sorted(pool.values(), key=lambda x: (-x["rrf"], -(x["bm25_score"] or 0.0), x["chunk"]))
    for o in out:
        o["rrf"] = round(o["rrf"], 5)
    return out[:top_k]


@lru_cache(maxsize=1)
def _doc_lens() -> tuple[list[int], list[int]]:
    kb = load()
    idx = kb["index"]
    lens_b = [0] * idx["N"]
    lens_m = [0] * idx["N"]
    for plist in idx["postings"].values():
        for i, tf_b, tf_m in plist:
            lens_b[i] += tf_b
            lens_m[i] += tf_m
    return lens_b, lens_m


def _doc_len(kb: dict, i: int, which: str) -> int:
    lens = _doc_lens()
    return (lens[0] if which == "b" else lens[1])[i]


def lookup(term: str) -> dict | None:
    kb = load()
    key = kb["alias2canon"].get(str(term or "").strip().lower())
    if not key:
        return None
    return kb["terms"].get(key)


def query_info(query: str) -> dict:
    """给界面/测试看的查询切分结果（规范词与权重）。"""
    kb = load()
    toks = segment(_clean_query(query))
    return {"tokens": toks, "canonical": [kb["alias2canon"].get(t, t) for t in toks]}


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "语义信息交互"
    print(json.dumps(query_info(q), ensure_ascii=False))
    for hit in search(q, top_k=3):
        print(hit["score"], hit["chunk"], hit["short"], hit["section"], hit["matched"])
        print("  ", hit["text"][:160].replace("\n", " "))
    print(json.dumps(lookup(q), ensure_ascii=False)[:400])