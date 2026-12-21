"""N121：语料知识库检索服务层——给本机接口 / 网页 / 命令行共用。

在 N118/N119 的 `tfm.knowledge.corpus_kb` 之上只做三件不生成文字的事：
1. `search_traced(query, mode, source, top_k)`：BM25F / 向量 / RRF 混合检索 + 可展示的追溯信息
   （切分结果、规范词、向量词、来源过滤、候选池大小、每条的 BM25 排名/分数、向量排名/分数、RRF、命中词、原文 sha256）。
2. `lookup_term(text)`：词条查表（原文定义 + 出处 + 多义项 + 频次 + 共现），只搬运 N117/N118 的原文定义。
3. `term_neighbors(term, top_k)`：词向量近邻（统计相近词，不代表同义定义）。

边界：不联网、不调用任何大模型、不改写原文；找不到就返回空 hits / found=False。
"""
from __future__ import annotations

import argparse
import hashlib
import json

from . import corpus_kb as kb

SOURCE_IDS = (
    "book_tsrl", "std_0293_1", "std_0293_2", "std_0293_3", "std_0293_4", "std_0293_5",
    "thesis_oufan", "thesis_wangjiajia", "report_tech",
)
STD_IDS = tuple(s for s in SOURCE_IDS if s.startswith("std_"))
SOURCE_LABELS = {
    "book_tsrl": "专著手册", "std_0293_1": "0293.1", "std_0293_2": "0293.2",
    "std_0293_3": "0293.3", "std_0293_4": "0293.4", "std_0293_5": "0293.5",
    "thesis_oufan": "欧帆论文", "thesis_wangjiajia": "王佳佳论文", "report_tech": "科技报告",
}
_BOOK_CUES = ("专著", "手册", "书里", "书中", "这本书", "知识表达、交互与推理")
_REPORT_CUES = ("科技报告", "课题报告", "研究报告", "报告里", "报告中", "报告指出", "报告")


def detect_sources(query: str) -> list[str]:
    """从问句里识别用户在点名哪份资料（只按字面提示词，不猜、不推断）。"""
    t = str(query or "").lower()
    out: list[str] = []

    def add(s: str) -> None:
        if s not in out:
            out.append(s)

    if any(c in t for c in _BOOK_CUES):
        add("book_tsrl")
    if "欧帆" in t:
        add("thesis_oufan")
    if "王佳佳" in t:
        add("thesis_wangjiajia")
    if any(c in t for c in _REPORT_CUES):
        add("report_tech")
    hit_std = False
    for n in range(1, 6):
        if f"0293.{n}" in t or f"0293_{n}" in t:
            add(f"std_0293_{n}")
            hit_std = True
    if not hit_std and any(c in t for c in ("标准", "t/its", "0293")):
        for s in STD_IDS:
            add(s)
    return out


def _sha(text: str) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def _fuse(bm: list[dict], vec: list[dict], top_k: int, rrf_k: int = 60) -> list[dict]:
    pool: dict[str, dict] = {}

    def entry(h: dict) -> dict:
        return pool.setdefault(h["chunk"], {
            "chunk": h["chunk"], "source": h["source"], "short": h.get("short", ""),
            "title": h.get("title", ""), "section": h.get("section", ""), "text": h["text"],
            "rrf": 0.0, "bm25_rank": None, "vector_rank": None,
            "bm25_score": None, "vector_score": None, "matched": [],
        })

    for rank, h in enumerate(bm, 1):
        en = entry(h)
        en["rrf"] += 1.0 / (rrf_k + rank)
        en["bm25_rank"], en["bm25_score"] = rank, h.get("score")
        en["matched"] = sorted(set(en["matched"]) | set(h.get("matched") or []))
    for rank, h in enumerate(vec, 1):
        en = entry(h)
        en["rrf"] += 1.0 / (rrf_k + rank)
        en["vector_rank"], en["vector_score"] = rank, h.get("score")
        en["matched"] = sorted(set(en["matched"]) | set(h.get("matched") or []))
    out = sorted(pool.values(), key=lambda x: (-x["rrf"], -(x["bm25_score"] or 0.0), x["chunk"]))
    for o in out:
        o["rrf"] = round(o["rrf"], 5)
    return out[:top_k]


def search_traced(query: str, *, mode: str = "hybrid", source_filter=None, top_k: int = 5,
                  auto_source: bool = True) -> dict:
    """检索并返回可直接展示的追溯信息。mode ∈ hybrid / bm25 / vector。"""
    q = str(query or "").strip()
    if mode not in ("hybrid", "bm25", "vector"):
        raise ValueError(f"unknown mode: {mode}")
    top_k = max(1, min(10, int(top_k)))
    explicit = [str(s) for s in (source_filter or []) if str(s)]
    bad = [s for s in explicit if s not in SOURCE_IDS]
    if bad:
        raise ValueError("unknown source: " + ",".join(bad))
    detected = detect_sources(q) if (auto_source and not explicit) else []
    sf = explicit or detected
    sf_t = tuple(sf) if sf else None

    info = kb.query_info(q)
    _, vec_used = kb.embed_query(q)
    pool_n = max(top_k * 4, 20)
    bm_all = kb.search(q, top_k=pool_n, source_filter=sf_t) if q else []
    vec_all = kb.search_vector(q, top_k=pool_n, source_filter=sf_t, min_score=0.12) if q else []
    if mode == "bm25":
        hits = [dict(h, bm25_rank=i, bm25_score=h.get("score"), vector_rank=None,
                     vector_score=None, rrf=None) for i, h in enumerate(bm_all[:top_k], 1)]
    elif mode == "vector":
        hits = [dict(h, vector_rank=i, vector_score=h.get("score"), bm25_rank=None,
                     bm25_score=None, rrf=None) for i, h in enumerate(vec_all[:top_k], 1)]
    else:
        hits = _fuse(bm_all, vec_all, top_k)

    by_id = {c["id"]: c for c in kb.load()["chunks"]}
    out_hits: list[dict] = []
    for h in hits:
        c = by_id.get(h["chunk"], {})
        item = dict(h)
        item["seq"] = c.get("seq")
        item["chars"] = len(str(h.get("text") or ""))
        item["text_sha256"] = _sha(h.get("text") or "")
        out_hits.append(item)

    steps = []
    steps.append("① 清洗+FMM 词典切分：" + (" · ".join(info["tokens"][:16]) if info["tokens"] else "（无有效词）"))
    if info["canonical"]:
        steps.append("② 规范词：" + " · ".join(dict.fromkeys(info["canonical"]))[:160])
    if sf:
        steps.append("③ 来源过滤（" + ("问句点名" if detected else "手动指定") + "）：" +
                     "、".join(f"{SOURCE_LABELS.get(s, s)}（{s}）" for s in sf))
    else:
        steps.append("③ 来源过滤：不限（9 份资料）")
    steps.append("④ 向量词：" + (" · ".join(dict.fromkeys(vec_used)) if vec_used else "无（问句未命中 422 个域内词，向量路为空）"))
    steps.append(f"⑤ 两路各取回：BM25F {len(bm_all)} 条 · 向量 {len(vec_all)} 条（每路上限 {pool_n}，向量阈值 0.12）")
    if mode == "hybrid":
        steps.append("⑥ RRF 融合：1/(60+BM25名次) + 1/(60+向量名次)，取前 " + str(len(out_hits)) + " 条")
    elif mode == "bm25":
        steps.append("⑥ 只用 BM25F 排序，取前 " + str(len(out_hits)) + " 条")
    else:
        steps.append("⑥ 只用向量余弦排序，取前 " + str(len(out_hits)) + " 条")

    return {
        "query": q, "mode": mode, "hits": out_hits,
        "trace": {
            "query": q, "mode": mode,
            "tokens": info["tokens"], "canonical": info["canonical"], "vector_terms": vec_used,
            "source_filter": sf,
            "source_filter_auto": bool(detected),
            "candidate_pool": {"bm25": len(bm_all), "vector": len(vec_all), "limit": pool_n,
                               "vector_min": 0.12},
            "fusion": ("rrf_k=60" if mode == "hybrid" else mode),
            "verbatim": True,
            "steps": steps,
        },
    }


def lookup_term(text: str) -> dict:
    """词条查表：先按整串查，再按切分后的词逐个查（返回第一个命中的规范词条）。"""
    q = str(text or "").strip()
    if not q:
        return {"query": q, "found": False, "term": None, "matched_by": None}
    t = kb.lookup(q)
    if t:
        return {"query": q, "found": True, "term": t, "matched_by": "exact"}
    for tok in kb.query_info(q)["tokens"]:
        t = kb.lookup(tok)
        if t:
            return {"query": q, "found": True, "term": t, "matched_by": f"token:{tok}"}
    return {"query": q, "found": False, "term": None, "matched_by": None}


def term_neighbors(term: str, top_k: int = 8) -> dict:
    """词向量近邻；标注每个近邻是否在 421 条规范词条索引里（有定义才可继续点查）。"""
    top_k = max(1, min(20, int(top_k)))
    out: list[dict] = []
    for n in kb.neighbors(term, top_k=top_k):
        t = kb.lookup(n["term"])
        item = dict(n)
        item["has_term"] = bool(t)
        item["def_ref"] = (t or {}).get("def_ref")
        out.append(item)
    return {"term": str(term or "").strip(), "neighbors": out}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tfm.knowledge.kb_service",
                                 description="语料知识库检索（BM25F / 向量 / RRF 混合），只返回原文片段")
    ap.add_argument("query", nargs="?", default="")
    ap.add_argument("--mode", choices=["hybrid", "bm25", "vector"], default="hybrid")
    ap.add_argument("--source", default="", help="来源 id，逗号分隔；留空则自动识别问句里的来源提示")
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    q = args.query or "语义信息交互是什么"
    sf = tuple(s.strip() for s in args.source.split(",") if s.strip()) or None
    res = search_traced(q, mode=args.mode, source_filter=sf, top_k=args.top)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    for s in res["trace"]["steps"]:
        print(s)
    for i, h in enumerate(res["hits"], 1):
        ranks = f"BM25#{h['bm25_rank']} 向量#{h['vector_rank']} RRF {h['rrf']}"
        print(f"\n[{i}] {h['short']} § {h['section']}  {h['chunk']}  {ranks}")
        print("    " + str(h["text"]).replace("\n", " ")[:220])
    if not res["hits"]:
        print("\n（没有命中；不编造）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())