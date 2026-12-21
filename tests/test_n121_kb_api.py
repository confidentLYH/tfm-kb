"""N121：语料知识库接入本机接口与网页（BM25F / 向量 / RRF 混合 + 完整检索追溯）。

验收四件事：
1. `tfm.knowledge.kb_service` 只搬运原文：命中片段带 chunk/seq/章节/sha256/两路排名，不生成文字；
2. 来源过滤：手动指定优先，否则只按问句字面提示词识别（专著 / 标准 0293.x / 欧帆 / 王佳佳 / 科技报告）；
3. HTTP `/api/kb/search|term|neighbors` 需要 Bearer 登录，参数非法返回 400，契约与线上 api.json 为 N121；
4. 网页模板与导出的 index.html 带「语料知识库」页签与追溯展示标记。
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tfm.knowledge import kb_service  # noqa: E402
from tfm.serve.auth import AccountStore  # noqa: E402
from tfm.serve.http import make_server  # noqa: E402

PW = "Traffic#2026"


class _Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def _req(base: str, method: str, path: str, obj=None, token: str | None = None):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8") if obj is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


class _Server:
    def __init__(self, tmp_path):
        self.store = AccountStore(tmp_path / "accounts.json", iterations=1200, ttl_seconds=3600, now=_Clock())
        self.server = make_server("127.0.0.1", 0, page=False, auth=self.store)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


# ============================================================ 1. 服务层
class TestKBService:
    def test_detect_sources_by_literal_cues(self):
        assert kb_service.detect_sources("王佳佳论文的隐性语义表示方法是什么") == ["thesis_wangjiajia"]
        assert kb_service.detect_sources("欧帆论文研究的主要内容") == ["thesis_oufan"]
        assert kb_service.detect_sources("T/ITS 0293.4 推理框架包括哪些内容") == ["std_0293_4"]
        assert kb_service.detect_sources("专著里交通语义表示语言的定义是什么") == ["book_tsrl"]
        assert kb_service.detect_sources("科技报告的创新点是什么") == ["report_tech"]
        assert kb_service.detect_sources("标准里怎么定义语义信息交互") == list(kb_service.STD_IDS)
        assert kb_service.detect_sources("前向链接和反向链接") == []

    def test_hybrid_trace_is_complete_and_verbatim(self):
        res = kb_service.search_traced("前向链接和反向链接", top_k=3)
        assert res["mode"] == "hybrid" and len(res["hits"]) == 3
        top = res["hits"][0]
        assert top["chunk"] == "thesis_wangjiajia-0078"
        assert top["bm25_rank"] == 1 and top["vector_rank"] == 1 and top["rrf"] > 0
        assert top["seq"] is not None and top["chars"] == len(top["text"])
        assert top["text_sha256"] == hashlib.sha256(top["text"].encode("utf-8")).hexdigest()
        tr = res["trace"]
        assert tr["verbatim"] is True and tr["fusion"] == "rrf_k=60"
        assert "前向链接" in tr["tokens"] and tr["source_filter"] == []
        assert tr["candidate_pool"]["bm25"] > 0 and tr["candidate_pool"]["vector"] > 0
        assert len(tr["steps"]) >= 6 and any("RRF" in s for s in tr["steps"])

    @pytest.mark.parametrize("q,src", [
        ("王佳佳论文的隐性语义表示方法是什么", "thesis_wangjiajia"),
        ("欧帆论文研究的主要内容是什么", "thesis_oufan"),
        ("科技报告的创新点是什么", "report_tech"),
        ("T/ITS 0293.4 推理框架包括哪些内容", "std_0293_4"),
    ])
    def test_auto_source_filter_keeps_hits_in_named_source(self, q, src):
        res = kb_service.search_traced(q, top_k=3)
        assert res["trace"]["source_filter"] == [src] and res["trace"]["source_filter_auto"] is True
        assert res["hits"] and all(h["source"] == src for h in res["hits"])
        assert any(src in s for s in res["trace"]["steps"])

    def test_modes_bm25_vector_and_empty_boundary(self):
        bm = kb_service.search_traced("语义信息交互", mode="bm25", top_k=2)
        assert bm["mode"] == "bm25" and bm["hits"] and bm["hits"][0]["bm25_rank"] == 1
        assert bm["hits"][0]["vector_rank"] is None
        vec = kb_service.search_traced("语义信息交互", mode="vector", top_k=2)
        assert vec["mode"] == "vector" and vec["hits"] and vec["hits"][0]["vector_rank"] == 1
        # 问句里没有任何域内词时，向量路为空：不编造命中
        empty = kb_service.search_traced("今天天气怎么样", mode="vector", top_k=2)
        assert empty["hits"] == [] and any("向量路为空" in s for s in empty["trace"]["steps"])

    def test_unknown_mode_or_source_is_rejected(self):
        with pytest.raises(ValueError):
            kb_service.search_traced("前向链接", mode="magic")
        with pytest.raises(ValueError):
            kb_service.search_traced("前向链接", source_filter=["no_such_source"])

    def test_lookup_term_and_neighbors(self):
        hit = kb_service.lookup_term("TSRL")
        assert hit["found"] and hit["matched_by"] == "exact"
        assert hit["term"]["term"] == "TSRL" and hit["term"]["def"] == "交通语义表示语言"
        assert hit["term"]["def_ref"] and hit["term"]["senses"]
        via = kb_service.lookup_term("前向链接是什么")
        assert via["found"] and via["term"]["term"] in ("前向链接", "反向链接")
        miss = kb_service.lookup_term("量子纠缠不存在的词xyz")
        assert miss == {"query": "量子纠缠不存在的词xyz", "found": False, "term": None, "matched_by": None}
        nb = kb_service.term_neighbors("前向链接", top_k=3)
        assert len(nb["neighbors"]) == 3 and nb["neighbors"][0]["score"] > 0
        assert {n["term"] for n in nb["neighbors"]} & {"推理过程", "反向链接"}
        assert all("has_term" in n and isinstance(n["has_term"], bool) for n in nb["neighbors"])
        assert any(n["has_term"] for n in nb["neighbors"])

    def test_cli_json_output(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src") + os.pathsep + str(ROOT), PYTHONUTF8="1")
        out = subprocess.run([sys.executable, "-m", "tfm.knowledge.kb_service",
                              "前向链接和反向链接", "--top", "2", "--json"],
                             cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
        assert out.returncode == 0, out.stderr
        res = json.loads(out.stdout)
        assert len(res["hits"]) == 2 and res["trace"]["verbatim"] is True


# ============================================================ 2. 本机接口
class TestKBHttp:
    @pytest.fixture()
    def srv(self, tmp_path):
        s = _Server(tmp_path)
        s.store.ensure_account("kbuser01", password=PW)
        reg = s.store.login("kbuser01", PW)
        s.token = reg["token"]
        yield s
        s.close()

    def test_kb_routes_require_login(self, srv):
        for path in ("/api/kb/search?q=" + urllib.parse.quote("前向链接"),
                     "/api/kb/term?term=TSRL", "/api/kb/neighbors?term=" + urllib.parse.quote("前向链接")):
            st, j = _req(srv.base, "GET", path)
            assert st == 401 and j["error"]["code"] == "unauthorized"

    def test_search_endpoint_returns_hits_trace_and_stats(self, srv):
        path = "/api/kb/search?q=" + urllib.parse.quote("前向链接和反向链接") + "&top=2"
        st, j = _req(srv.base, "GET", path, token=srv.token)
        assert st == 200 and j["ok"] is True and j["mode"] == "hybrid"
        assert j["stats"]["chunks"] == 1888 and j["stats"]["terms"] == 421
        assert j["stats"]["embed_terms"] == 422 and j["stats"]["embed_dim"] == 128
        assert len(j["sources"]) == 9 and len(j["hits"]) == 2
        h = j["hits"][0]
        assert h["chunk"] == "thesis_wangjiajia-0078" and h["bm25_rank"] == 1 and h["vector_rank"] == 1
        assert h["text_sha256"] == hashlib.sha256(h["text"].encode("utf-8")).hexdigest()
        assert len(j["trace"]["steps"]) >= 6 and j["trace"]["verbatim"] is True

    def test_search_source_auto_and_manual(self, srv):
        path = "/api/kb/search?q=" + urllib.parse.quote("王佳佳论文的隐性语义表示方法是什么")
        st, j = _req(srv.base, "GET", path, token=srv.token)
        assert st == 200 and j["trace"]["source_filter"] == ["thesis_wangjiajia"]
        assert all(h["source"] == "thesis_wangjiajia" for h in j["hits"])
        path2 = ("/api/kb/search?q=" + urllib.parse.quote("语义信息交互") +
                 "&source=book_tsrl&mode=bm25&top=3")
        st2, j2 = _req(srv.base, "GET", path2, token=srv.token)
        assert st2 == 200 and j2["trace"]["source_filter"] == ["book_tsrl"]
        assert j2["trace"]["source_filter_auto"] is False
        assert j2["mode"] == "bm25" and all(h["source"] == "book_tsrl" for h in j2["hits"])

    def test_search_bad_params_return_400(self, srv):
        st, j = _req(srv.base, "GET", "/api/kb/search?q=abc&mode=magic", token=srv.token)
        assert st == 400 and j["error"]["code"] == "bad_mode"
        st2, j2 = _req(srv.base, "GET", "/api/kb/search?q=abc&source=nowhere", token=srv.token)
        assert st2 == 400 and j2["error"]["code"] == "bad_source" and "book_tsrl" in j2["error"]["message"]

    def test_term_and_neighbors_endpoints(self, srv):
        st, j = _req(srv.base, "GET", "/api/kb/term?term=TSRL", token=srv.token)
        assert st == 200 and j["ok"] is True and j["found"] is True
        assert j["term"]["def"] == "交通语义表示语言" and j["matched_by"] == "exact"
        st2, j2 = _req(srv.base, "GET", "/api/kb/term?term=" + urllib.parse.quote("不存在的术语xyz"), token=srv.token)
        assert st2 == 200 and j2["ok"] is True and j2["found"] is False and j2["term"] is None
        st3, j3 = _req(srv.base, "GET", "/api/kb/neighbors?term=" + urllib.parse.quote("前向链接") + "&top=3", token=srv.token)
        assert st3 == 200 and len(j3["neighbors"]) == 3 and j3["neighbors"][0]["score"] > 0


# ============================================================ 3. 契约 / 网页 / 导出
class TestContractAndWeb:
    def test_contract_lists_kb_routes_and_exported_api(self):
        from tfm.serve.cloud import contract
        c = contract()
        paths = {e["path"] for e in c["endpoints"]}
        assert {"/api/kb/search?q=&mode=&source=&top=", "/api/kb/term?term=",
                "/api/kb/neighbors?term=&top="} <= paths
        api = json.loads((ROOT / "web" / "api.json").read_text(encoding="utf-8"))
        assert api["schema"] == "tfm-api/1" and api["version"] == "N123" and api == contract()
        manifest = json.loads((ROOT / "web" / "data" / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["api"]["sha256"] == hashlib.sha256(
            (ROOT / "web" / "api.json").read_bytes()).hexdigest()

    def test_template_and_exported_page_have_kb_tab_and_trace_markers(self):
        t = (ROOT / "tools" / "web_template.html").read_text(encoding="utf-8")
        for marker in ('["kb","语料知识库"]', "function viewKb", "function kbSearch", "kbTraceHtml",
                       "/api/kb/search", "/api/kb/term", "/api/kb/neighbors", "data-kbterm",
                       "检索追溯", "text_sha256", "kbSource"):
            assert marker in t, f"模板缺 {marker}"
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        for marker in ("语料知识库", "viewKb", "kbSearch", "检索追溯", "/api/kb/search"):
            assert marker in html, f"导出页缺 {marker}"