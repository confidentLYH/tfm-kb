"""N117：本地 9 份资料词条抽取的「不添加意志」校验。

钉住五件事：
1. 每条 `quote` 都能在标明的 `chunk` 原文里逐字找到；`def` 是原文摘录或由原文行拼接，不改写；
2. 只有团体标准（`grade=A`）与专著/论文/报告摘录（`grade=Q`）两类来源，没有第三条「模型生成」；
3. 9 份资料全部有词条命中；作者关键词只有词没有定义时 `def` 必须为 null；
4. 生成过程是确定性的：重跑 `build()` 与落盘文件逐字节一致；
5. 抽取工具不联网、不调用任何大模型接口；人工维护的 `terms.jsonl` 保持 80 条不变。
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_tool():
    p = ROOT / "tools" / "extract_corpus_terms.py"
    spec = importlib.util.spec_from_file_location("extract_corpus_terms", p)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _entries() -> list[dict]:
    p = ROOT / "data" / "terms" / "terms_corpus.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def _chunks() -> dict[str, str]:
    p = ROOT / "data" / "materials" / "chunks.jsonl"
    return {r["id"]: r["text"] for r in
            (json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip())}


def _book_abbrev_text() -> str:
    rows = [json.loads(x) for x in
            (ROOT / "data" / "materials" / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
            if x.strip()]
    return "".join(r["text"] for r in rows
                   if r["source"] == "book_tsrl" and r["section"] == "缩略语表")


class TestVerbatim:
    def test_every_quote_is_in_source_chunk(self):
        chunks = _chunks()
        kws = json.loads((ROOT / "data" / "terms" / "thesis_keywords.json").read_text(encoding="utf-8"))
        book_table = _book_abbrev_text()
        bad = []
        for e in _entries():
            q = e["source"]["quote"]
            cid = e["source"]["chunk"]
            if cid == "book_tsrl#abbrev_table":
                ok = q in book_table
            elif "#para=" in cid:
                ok = q in kws["paragraphs"].get(cid, "")
            else:
                ok = cid in chunks and q in chunks[cid]
            if not ok:
                bad.append((e["id"], e["term"], cid))
        assert not bad, f"quote 不是原文子串：{bad[:5]}"

    def test_every_def_is_verbatim_or_null(self):
        bad = []
        for e in _entries():
            if e["def"] is None:
                assert e["status"] == "keyword_only", f"{e['term']} 无定义但状态是 {e['status']}"
                continue
            flat = e["source"]["quote"].replace("\n", "")
            if e["def"].replace("\n", "") not in flat:
                bad.append((e["id"], e["term"]))
        assert not bad, f"def 不是原文摘录：{bad[:5]}"

    def test_only_expected_kinds_and_grades(self):
        entries = _entries()
        kinds = {e["kind"] for e in entries}
        assert kinds == {"standard_term", "standard_predicate", "standard_abbrev",
                         "book_abbrev", "doc_definition", "thesis_keyword"}
        for e in entries:
            if e["grade"] == "A":
                assert e["source"]["source_id"].startswith("std_"), e
                assert e["status"] == "verbatim"
            else:
                assert e["grade"] == "Q", e
                assert e["source"]["source_id"] in (
                    "book_tsrl", "thesis_oufan", "thesis_wangjiajia", "report_tech"), e

    def test_author_keywords_have_no_invented_definition(self):
        kws = [e for e in _entries() if e["kind"] == "thesis_keyword"]
        assert kws and all(e["def"] is None for e in kws)
        names = {e["term"] for e in kws}
        assert "语义融合" in names and "深度表示学习" in names  # 王佳佳论文关键词


class TestCoverageAndDeterminism:
    def test_all_nine_sources_contribute(self):
        meta = json.loads((ROOT / "data" / "materials" / "sources.json").read_text(encoding="utf-8"))
        entries = _entries()
        seen = set()
        for e in entries:
            seen.add(e["source"]["source_id"])
            for a in e.get("also_in", []):
                seen.add(a["source_id"])
        assert seen == {s["id"] for s in meta["sources"]}

    def test_standard_terms_cover_all_five_standards(self):
        entries = [e for e in _entries() if e["kind"] == "standard_term"]
        assert len(entries) >= 20
        for t in ("互操作", "语义推理", "事实", "关系", "规则", "前向链接",
                  "交通语义表示语言", "自主式交通系统语法互操作"):
            assert any(e["term"] == t for e in entries), t
        assert sum(1 for e in entries if e["kind"] == "standard_term") == 24

    def test_predicates_and_abbrevs(self):
        entries = _entries()
        assert sum(1 for e in entries if e["kind"] == "standard_predicate") >= 160
        assert sum(1 for e in entries if e["kind"] == "standard_abbrev") >= 14
        assert sum(1 for e in entries if e["kind"] == "book_abbrev") >= 95
        # 同缩写不同义项分别保留（SUMO / ATS）
        sumo = [e for e in entries if e["term"] == "SUMO" and e["kind"] == "book_abbrev"]
        assert len(sumo) == 2 and {e["def"] for e in sumo} == {"建议上层合并本体", "城市交通仿真平台"}

    def test_curated_terms_untouched_and_overlap_reported(self):
        curated = [json.loads(x) for x in
                   (ROOT / "data" / "terms" / "terms.jsonl").read_text(encoding="utf-8").splitlines()
                   if x.strip()]
        assert len(curated) == 80
        assert sum(1 for e in curated if e["source"]["kind"] == "clause") == 42
        entries = _entries()
        overlap = [e for e in entries if e["in_curated_terms"]]
        assert any(e["term"] == "TSRL" for e in overlap)

    def test_build_is_deterministic(self):
        mod = _load_tool()
        entries, _, _ = mod.build()
        text = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries)
        on_disk = (ROOT / "data" / "terms" / "terms_corpus.jsonl").read_text(encoding="utf-8")
        assert text == on_disk

    def test_tool_never_calls_network_or_llm(self):
        src = (ROOT / "tools" / "extract_corpus_terms.py").read_text(encoding="utf-8")
        for bad in ("openai", "anthropic", "requests", "urllib", "http://", "https://",
                    "tavily", "metaso", "api_key", "zhipu"):
            assert bad not in src.lower(), f"抽取工具出现了 {bad}"

    def test_report_files_exist(self):
        assert (ROOT / "data" / "terms" / "terms_corpus.jsonl").exists()
        assert (ROOT / "outputs" / "terms_corpus_report.json").exists()
        assert (ROOT / "outputs" / "terms_corpus_report.md").exists()
        rep = json.loads((ROOT / "outputs" / "terms_corpus_report.json").read_text(encoding="utf-8"))
        assert rep["total_entries"] == len(_entries())