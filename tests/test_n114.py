"""N114：底层资料库（原著/标准/论文/科技报告）+ 分支小模型 + 四段流程展示。

验收三件事：
1. 资料库抽取产物可查、可逐字摘录、找不到不硬答；
2. 分支小模型「窄而准」：选定分支命中则更省阶段，不成品回退完整管线，结论与完整管线一致；
3. `/api/ask` 的 explain 管线只装配同一份响应，四段如实标注（判定题展示 TSRL 事实，资料题展示检索词）。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


class TestMaterialsCorpus:
    def test_extracted_corpus_present_and_complete(self):
        meta = json.loads((ROOT / "data" / "materials" / "sources.json").read_text(encoding="utf-8"))
        assert meta["n_sources"] == 9
        assert meta["n_chunks"] >= 1500
        assert meta["total_chars"] > 500000
        kinds = [s["kind"] for s in meta["sources"]]
        assert kinds.count("团体标准") == 5
        assert "专著手册" in kinds and kinds.count("硕士学位论文") == 2 and "科技报告" in kinds
        chunks = (ROOT / "data" / "materials" / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(chunks) == meta["n_chunks"]
        first = json.loads(chunks[0])
        for key in ("id", "source", "title", "short", "kind", "section", "text"):
            assert key in first

    @pytest.mark.parametrize("q,must", [
        ("专著里交通语义表示语言的定义是什么", "交通语义表示语言"),
        ("T/ITS 0293.4 推理框架包括哪些内容", "推理"),
        ("科技报告的创新点是什么", "创新"),
        ("欧帆论文研究的主要内容是什么", "研究内容"),
        ("王佳佳论文的隐性语义表示方法是什么", "隐性"),
    ])
    def test_textbook_standard_thesis_report_excerpt(self, q, must):
        from tfm.modes.material import answer_material
        ans = answer_material(q)
        assert ans is not None and ans.action == "explain"
        assert ans.mode == "material" and ans.grade == "A"
        assert "material_hit" in ans.codes
        assert must in ans.text
        assert ans.detail and ans.detail["hits"]
        assert any(h["id"].startswith(("book_", "std_", "thesis_", "report_")) for h in ans.detail["hits"])

    def test_definition_question_keeps_one_strongest_hit(self):
        from tfm.modes.material import answer_material
        ans = answer_material("专著里交通语义表示语言的定义是什么")
        assert len(ans.detail["hits"]) == 1
        assert ans.detail["hits"][0]["id"] == "book_tsrl-0018"

    def test_formal_and_off_topic_not_hijacked(self):
        from tfm.modes.material import answer_material, looks_material_question
        assert not looks_material_question("BC 区段容量 2，是否超容量？")
        assert answer_material("今天天气怎么样") is None
        assert answer_material("请帮我写一首诗") is None


class TestBranchSmallModels:
    def test_judge_branch_used_and_tsrl_facts_in_pipeline(self):
        from tfm.llm.contract import ask_json
        from tfm.serve.pipeline import build_pipeline
        q = "BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗"
        r = ask_json(q, model="judge")
        assert r["verdict"] == "ENTAILED"
        assert "branch:used=judge" in r["trace"]
        p = build_pipeline(q, r, requested_model="judge", elapsed_ms=1.0)
        assert p["model"]["used"] == "judge" and p["model"]["saved_stages"] is True
        s2 = p["stages"][1]
        assert s2["kind"] == "tsrl"
        assert "Occupancy(T1, Section_BC, 0, 8)" in s2["lines"]
        assert "Occupancy(T2, Section_BC, 6, 10)" in s2["lines"]
        assert len(p["stages"]) == 4 and [s["key"] for s in p["stages"]] == ["nl", "tsrl", "reason", "render"]

    def test_branch_falls_back_instead_of_degrading_accuracy(self):
        from tfm.llm.contract import ask_json
        from tfm.serve.pipeline import build_pipeline
        q = "BC 区段容量 2，是否超容量？"
        full = ask_json(q, model="auto")
        branch = ask_json(q, model="judge")
        assert branch["action"] == full["action"] and branch["verdict"] == full["verdict"]
        assert "branch:used=fallback" in branch["trace"]
        p = build_pipeline(q, branch, requested_model="judge", elapsed_ms=1.0)
        assert p["model"]["used"] == "fallback"
        assert p["model"]["used_label"] == "完整管线（回退）"
        assert "回退" in (p["model"]["fallback"] or "")

    def test_calc_info_meta_en_branches(self):
        from tfm.llm.contract import ask_json
        r = ask_json("120 km 跑 80 km/h 要多久", model="calc")
        assert r["mode"] == "compute" and "branch:used=calc" in r["trace"]
        r = ask_json("科技报告的创新点是什么", model="info")
        assert r["mode"] == "material" and "branch:used=info" in r["trace"]
        r = ask_json("超速怎么判", model="meta")
        assert r["mode"] == "meta" and "branch:used=meta" in r["trace"]
        r = ask_json("What is an occupancy window?", model="en")
        assert r["action"] == "explain" and "branch:used=en" in r["trace"]
        assert r["trace"].count("branch:used=en") == 1

    def test_wrong_branch_for_question_falls_back(self):
        from tfm.llm.contract import ask_json
        r = ask_json("专著里交通语义表示语言的定义是什么", model="judge")
        assert "branch:used=fallback" in r["trace"]
        assert r["mode"] == "material" and "material_hit" in r["codes"]
        r2 = ask_json("120 km 跑 80 km/h 要多久", model="meta")
        assert "branch:used=fallback" in r2["trace"] and r2["mode"] == "compute"

    def test_unknown_model_name_is_auto_not_error(self):
        from tfm.llm.contract import ask_json
        r = ask_json("120 km 跑 80 km/h 要多久", model="not-a-model")
        assert r["action"] == "explain" and "branch:used=auto" in r["trace"]

    def test_handler_accepts_model_field(self):
        from tfm.serve.handler import handle
        out = handle({"id": 7, "question": "120 km 跑 80 km/h 要多久", "model": "calc"})
        assert out["ok"] is True
        assert "branch:used=calc" in out["response"]["trace"]
        assert len(out["response"]) == 15  # 分支不改变 15 字段契约


class TestPipelineStages:
    def test_meta_and_material_stages_are_honest(self):
        from tfm.llm.contract import ask_json
        from tfm.serve.pipeline import build_pipeline
        r = ask_json("超速怎么判", model="meta")
        p = build_pipeline("超速怎么判", r, requested_model="meta", elapsed_ms=0.5)
        assert p["stages"][1]["kind"] == "nonformal"
        assert any("route = meta" in x for x in p["stages"][1]["lines"])
        assert p["stages"][3]["kind"] == "render" and p["stages"][3]["lines"] == [r["answer"]]

        q = "科技报告的创新点是什么"
        r2 = ask_json(q, model="info")
        p2 = build_pipeline(q, r2, requested_model="info", elapsed_ms=0.5)
        assert p2["stages"][1]["kind"] == "retrieval"
        assert any("主题短语" in x or "检索词" in x for x in p2["stages"][1]["lines"])
        assert any("命中" in x for x in p2["stages"][2]["items"])

    def test_compute_stage_shows_formula_and_inputs(self):
        from tfm.llm.contract import ask_json
        from tfm.serve.pipeline import build_pipeline
        q = "120 km 跑 80 km/h 要多久"
        r = ask_json(q, model="calc")
        p = build_pipeline(q, r, requested_model="calc", elapsed_ms=0.5)
        s2 = p["stages"][1]
        assert s2["kind"] == "numeric"
        assert any(x.startswith("公式：") for x in s2["lines"])
        assert any("复算" in x for x in p["stages"][2]["items"])


class TestWebAndExport:
    def test_template_has_search_hero_branch_cards_and_materials_view(self):
        t = (ROOT / "tools" / "web_template.html").read_text(encoding="utf-8")
        for marker in ("search-hero", "askModelCards", "askPipeHtml", "viewMaterials", "matSearch",
                       "data-model=", "explain: true"):
            assert marker in t, f"模板缺 {marker}"
        for m in ("auto", "judge", "calc", "info", "meta", "en"):
            assert f'id:"{m}"' in t

    def test_exported_page_and_materials_json(self):
        html_p = ROOT / "web" / "index.html"
        mat_p = ROOT / "web" / "data" / "materials.json"
        assert html_p.exists() and mat_p.exists(), "先运行 python tools/export_web.py"
        html = html_p.read_text(encoding="utf-8")
        assert '["ask","问一句"]' in html
        assert "materials_meta" in html and "viewMaterials" in html
        assert '"n_sources":9' in html
        data = json.loads(mat_p.read_text(encoding="utf-8"))
        assert len(data["sources"]) == 9 and len(data["chunks"]) >= 1500
        # 全文不内联进 index，单页保持轻量
        assert html_p.stat().st_size < 600 * 1024