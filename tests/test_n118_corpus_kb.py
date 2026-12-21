"""N118：语料知识库（词典分词 + BM25F + 词条索引）校验。

钉住：
1. 词条定义全部来自 N117 词条库/人工术语表原文，词典不新增措辞；
2. 索引与清单一致、可复现（重跑 build() 文件哈希相同）；
3. 检索返回的是原文片段（逐字子串），且排序/来源过滤正确；
4. 关键词都属于词典且确实出现在原文片段里；
5. 构建与查询代码不联网、不调用大模型。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KB = ROOT / "data" / "kb"


def _j(name: str):
    return json.loads((KB / name).read_text(encoding="utf-8"))


def _jl(name: str) -> list[dict]:
    return [json.loads(x) for x in (KB / name).read_text(encoding="utf-8").splitlines() if x.strip()]


def _load_builder():
    p = ROOT / "tools" / "build_corpus_kb.py"
    spec = importlib.util.spec_from_file_location("build_corpus_kb", p)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _source_defs() -> set[str]:
    out = set()
    for name in ("terms_corpus.jsonl", "terms.jsonl"):
        for x in (ROOT / "data" / "terms" / name).read_text(encoding="utf-8").splitlines():
            if x.strip():
                d = json.loads(x).get("def")
                if d:
                    out.add(d.strip())
    return out


class TestArtifacts:
    def test_manifest_and_all_files(self):
        m = _j("manifest.json")
        assert m["no_llm"] is True and m["no_network"] is True
        assert m["kb_version"].startswith("N118")
        for fname, sha in m["files"].items():
            data = (KB / fname).read_text(encoding="utf-8")
            assert hashlib.sha256(data.encode("utf-8")).hexdigest()[:16] == sha, fname
        c = m["counts"]
        assert c["chunks"] == 1888
        assert c["lexicon"] >= 800 and c["terms_indexed"] >= 400
        assert c["vocab_indexed"] >= 30000

    def test_all_definitions_come_from_verbatim_sources(self):
        defs = _source_defs()
        lex = _jl("lexicon.jsonl")
        for e in lex:
            if e["def"]:
                assert e["def"] in defs, e["term"]
            for s in e.get("senses", []):
                assert s["def"] in defs, (e["term"], s["def"][:30])

    def test_lexicon_terms_are_grounded(self):
        lex = {e["term"]: e for e in _jl("lexicon.jsonl")}
        assert "语义信息交互" in lex and "TSRL" in lex and "IsPedestrian" in lex
        # 多义缩写保留两个义项
        assert "SUMO" in lex and len(lex["SUMO"]["senses"]) == 2

    def test_term_index_composed_entries(self):
        idx = {e["term"]: e for e in _jl("term_index.jsonl")}
        assert len(idx) >= 400
        q = idx["前向链接"]
        assert q["chunks"] >= 10 and q["def"]
        assert any(c[0] == "反向链接" for c in q["co_terms"])
        e = idx["语义信息交互"]
        assert e["kinds"][0] in ("standard_term", "doc_definition", "thesis_keyword", "curated_term")
        assert e["by_source"].get("0293.3", 0) >= 1

    def test_relations_are_valid_edges(self):
        lex = {e["term"] for e in _jl("lexicon.jsonl")}
        rels = _jl("term_relations.jsonl")
        assert len(rels) >= 50
        for r in rels:
            assert r["count"] >= 3 and r["pmi"] >= 0.5
            assert r["a"] in lex and r["b"] in lex

    def test_keyword_index_every_term_is_in_lexicon_and_chunk(self):
        lex_rows = _jl("lexicon.jsonl")
        names = {e["term"] for e in lex_rows}
        forms: dict[str, list[str]] = {}
        for e in lex_rows:
            forms[e["term"]] = [e["term"]] + [a for a in e.get("aliases", []) if len(a) >= 2]
        chunks = {r["id"]: r["text"] for r in
                  (json.loads(x) for x in (ROOT / "data" / "materials" / "chunks.jsonl")
                   .read_text(encoding="utf-8").splitlines() if x.strip())}
        rows = _jl("keyword_index.jsonl")
        assert len(rows) == 1888
        for r in rows:
            text = chunks[r["chunk"]].lower()
            assert len(r["keywords"]) <= 6
            for term, score in r["keywords"]:
                assert term in names
                # 关键词是归一后的规范词（如 区间→线路段），原文里至少出现它的某个写法
                assert any(f.lower() in text for f in forms[term]), (r["chunk"], term)
                assert score > 0

    def test_bm25_index_consistent(self):
        idx = _j("bm25_index.json")
        N = idx["N"]
        assert N == 1888
        for tok, plist in list(idx["postings"].items())[:5000]:
            assert tok
            for doc, tf_b, tf_m in plist:
                assert 0 <= doc < N and (tf_b > 0 or tf_m > 0)


class TestQuery:
    def test_segment_uses_domain_lexicon(self):
        from tfm.knowledge import corpus_kb as kb
        assert kb.segment("语义信息交互") == ["语义信息交互"]
        assert kb.query_info("语义信息交互是什么")["canonical"] == ["语义信息交互"]
        toks = kb.segment("前向链接和反向链接都属于推理策略")
        assert "前向链接" in toks and "反向链接" in toks and "推理" in toks

    def test_search_returns_verbatim_chunks(self):
        from tfm.knowledge import corpus_kb as kb
        chunks = {r["id"]: r["text"] for r in
                  (json.loads(x) for x in (ROOT / "data" / "materials" / "chunks.jsonl")
                   .read_text(encoding="utf-8").splitlines() if x.strip())}
        hits = kb.search("语义信息交互是什么", top_k=5)
        assert hits and hits[0]["score"] >= hits[-1]["score"]
        assert any(h["source"] == "std_0293_3" for h in hits)
        for h in hits:
            assert h["text"] == chunks[h["chunk"]]
            assert "语义信息交互" in h["matched"]

    def test_source_filter(self):
        from tfm.knowledge import corpus_kb as kb
        hits = kb.search("前向链接", top_k=5, source_filter=("thesis_wangjiajia",))
        assert hits and all(h["source"] == "thesis_wangjiajia" for h in hits)

    def test_lookup_by_alias(self):
        from tfm.knowledge import corpus_kb as kb
        a = kb.lookup("语义信息交互")
        b = kb.lookup("semantic information interaction")
        assert a and b and a["term"] == b["term"] == "语义信息交互"
        assert kb.lookup("不存在的术语XYZ") is None


class TestReproducibleAndSafe:
    def test_build_is_deterministic(self):
        mod = _load_builder()
        res = mod.build()
        m = _j("manifest.json")
        assert res["manifest"]["files"] == m["files"]
        assert res["manifest"]["inputs"] == m["inputs"]

    def test_no_network_or_llm_in_kb_code(self):
        for rel in ("tools/build_corpus_kb.py", "src/tfm/knowledge/corpus_kb.py"):
            src = (ROOT / rel).read_text(encoding="utf-8").lower()
            for bad in ("openai", "anthropic", "requests", "urllib", "http://", "https://",
                        "tavily", "metaso", "api_key", "zhipu", "sentence_transformers"):
                assert bad not in src, (rel, bad)

    def test_report_exists(self):
        p = ROOT / "outputs" / "corpus_kb_report.md"
        assert p.exists() and p.stat().st_size > 3000
        txt = p.read_text(encoding="utf-8")
        assert "BM25F" in txt and "不采用" in txt