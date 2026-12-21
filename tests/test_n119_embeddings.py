"""N119：本地分布向量嵌入（PPMI + 随机投影）与混合检索（RRF）校验。"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KB = ROOT / "data" / "kb"


def _emb() -> dict:
    return json.loads((KB / "embeddings.json").read_text(encoding="utf-8"))


def _chunks() -> dict[str, str]:
    return {r["id"]: r["text"] for r in
            (json.loads(x) for x in (ROOT / "data" / "materials" / "chunks.jsonl")
             .read_text(encoding="utf-8").splitlines() if x.strip())}


def _norm(v: list[float]) -> float:
    return math.sqrt(sum(x * x for x in v))


class TestEmbeddingArtifacts:
    def test_shape_and_normalization(self):
        e = _emb()
        cfg = e["config"]
        assert cfg["dim"] == 128 and cfg["vocab"] == len(e["terms"])
        assert len(e["word_vecs"]) == len(e["terms"]) == 422
        assert len(e["doc_ids"]) == len(e["doc_vecs"]) == 1888
        for v in e["word_vecs"][:50]:
            assert abs(_norm(v) - 1.0) < 0.01
        nonzero = sum(1 for v in e["doc_vecs"] if _norm(v) > 0.5)
        assert nonzero >= 1750  # 约 95% 的片段含域内词；纯符号/公式/表格片段没有向量是预期内的
        for v in e["doc_vecs"][:200]:
            if _norm(v) > 0.1:
                assert abs(_norm(v) - 1.0) < 0.01

    def test_vocab_is_domain_lexicon_only(self):
        e = _emb()
        lex = {r["term"] for r in
               (json.loads(x) for x in (KB / "lexicon.jsonl").read_text(encoding="utf-8").splitlines()
                if x.strip())}
        assert set(e["terms"]) <= lex
        for t in ("前向链接", "反向链接", "交通语义知识库", "TSRL", "隐性语义表示"):
            assert t in e["terms"]

    def test_manifest_counts_embeddings(self):
        m = json.loads((KB / "manifest.json").read_text(encoding="utf-8"))
        c = m["counts"]
        assert c["embed_terms"] == 422 and c["embed_dim"] == 128 and c["embed_docs"] == 1888
        assert "embeddings.json" in m["files"]


class TestVectorSearch:
    def test_neighbors_semantic(self):
        from tfm.knowledge import corpus_kb as kb
        nb = [x["term"] for x in kb.neighbors("前向链接", top_k=8)]
        assert "反向链接" in nb[:5]
        nb2 = [x["term"] for x in kb.neighbors("交通语义知识库", top_k=8)]
        assert "交通语义规则库" in nb2[:8]
        nb3 = [x["term"] for x in kb.neighbors("TSRL", top_k=8)]
        assert any(t in ("解析器", "语法分析器", "词法单元") for t in nb3[:5])
        assert kb.neighbors("不存在的词ZZZ") == []

    def test_vector_search_returns_verbatim(self):
        from tfm.knowledge import corpus_kb as kb
        chunks = _chunks()
        hits = kb.search_vector("语义信息交互是什么", top_k=3)
        assert hits and hits[0]["source"] == "std_0293_3"
        assert hits[0]["score"] <= 1.0002
        for h in hits:
            assert h["text"] == chunks[h["chunk"]]
            assert 0 < h["score"] <= 1.0002
        assert hits[0]["score"] >= hits[-1]["score"]

    def test_vector_returns_empty_for_out_of_lexicon_query(self):
        from tfm.knowledge import corpus_kb as kb
        assert kb.search_vector("zzzqqq xyz", top_k=3) == []
        assert kb.search_vector("量子纠缠跨海大桥", top_k=3) == []

    def test_hybrid_rrf_merges_rankings(self):
        from tfm.knowledge import corpus_kb as kb
        hy = kb.search_hybrid("前向链接和反向链接", top_k=5)
        assert hy and hy[0]["bm25_rank"] == 1 and hy[0]["vector_rank"] == 1
        assert hy[0]["rrf"] >= hy[-1]["rrf"]
        for h in hy:
            if h["bm25_rank"] and h["vector_rank"]:
                expect = round(1 / (60 + h["bm25_rank"]) + 1 / (60 + h["vector_rank"]), 5)
                assert abs(h["rrf"] - expect) < 1e-4
            assert h["text"] == _chunks()[h["chunk"]]

    def test_hybrid_respects_source_filter(self):
        from tfm.knowledge import corpus_kb as kb
        hy = kb.search_hybrid("语义信息交互", top_k=5, source_filter=("report_tech",))
        assert hy and all(h["source"] == "report_tech" for h in hy)

    def test_query_vector_uses_domain_terms(self):
        from tfm.knowledge import corpus_kb as kb
        qv, used = kb.embed_query("语义信息交互是什么")
        assert used == ["语义信息交互"]
        assert abs(_norm(qv) - 1.0) < 1e-6