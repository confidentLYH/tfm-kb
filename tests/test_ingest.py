"""N11 测试：抽取必须可回溯，对照必须真的在对比。

最需要防的两件事：
1. 抽取器"看起来抽到了"但实际上把页码、正文残片混进描述（会污染后续裁决）；
2. 对照表里本地词表是手写的——那样这份对照就只是我列的两份清单互相印证。
"""

from __future__ import annotations

import pytest

from bench import ingest_runner
from tfm.ingest import audit, citation_ok, conflict_candidates, load_terms, normalize, to_claim

TERMS = ingest_runner.TERMS
ROOT = ingest_runner.ROOT


@pytest.fixture(scope="module")
def terms():
    return load_terms(TERMS)


class TestExtraction:
    def test_scale(self, terms):
        assert len(terms) >= 50
        assert len({t.pred for t in terms}) >= 48

    def test_every_term_is_citable(self, terms):
        """每条都能回到原文那一行——这是"不是编的"的唯一硬证据。"""
        bad = [t.key for t in terms if not citation_ok(t, ROOT / "docs" / "_sources")]
        assert not bad, bad

    def test_no_page_noise(self, terms):
        for t in terms:
            assert "PAGE" not in t.desc and "=====" not in t.text
            assert not t.desc.startswith(("T/", "T /"))

    def test_multiline_definitions_are_joined(self, terms):
        names = {t.pred for t in terms}
        for need in ("HasControlZone", "HasTrainSchedule", "HasActualTimetable",
                     "LetDispatchingCommand", "HasTravelPriority",
                     "LetDispatchingCommandIssued", "HasPathConflict"):
            assert need in names, need
        hp = next(t for t in terms if t.pred == "HasPathConflict")
        assert hp.arity == 4

    def test_appendix_terms_captured(self, terms):
        app = {t.pred for t in terms if t.part == "appendix_b"}
        assert {"HasPathConflict", "HasTravelPriority",
                "LetDispatchingCommandIssued", "IsTrackSegment"} <= app

    def test_arity_is_parsed(self, terms):
        d = {t.pred: t.arity for t in terms}
        assert d["IsTrain"] == 1 and d["HasTrainSpeed"] == 2
        assert d["HasPathConflict"] == 4


class TestAudit:
    def test_duplicates_found(self, terms):
        a = audit(terms, {})
        assert set(a.duplicates) == {"IsTrain", "IsSwitch"}

    def test_appendix_only(self, terms):
        a = audit(terms, {})
        assert set(a.appendix_only) == {"HasPathConflict", "HasTravelPriority",
                                        "IsControlCenter", "IsTrackSegment",
                                        "LetDispatchingCommandIssued"}

    def test_synthetic_local(self, terms):
        a = audit(terms, {"IsTrain": 1, "HasTrainSpeed": 3, "MyOwn": 2})
        assert ("IsTrain", 1, 1) in a.covered
        assert ("HasTrainSpeed", 2, 3) in a.arity_mismatch
        assert a.local_only == ["MyOwn"]

    def test_live_local_vocabulary_is_real(self):
        """本地词表来自代码：改不掉、也不是手写的。"""
        v = ingest_runner.local_vocabulary()
        assert v["State"] == 2 and v["HasTrainSpeed"] == 2
        assert v["IsTrain"] >= 1
        # N25（D-33）：`Speed` 与 `HasTrainSpeed` 曾是同一概念的两个名字，已合并
        assert "Speed" not in v, "旧的 Speed 别名又回来了？"

    def test_occupies_arity_is_unified(self):
        """D-20 修复后的回归闸（原为"钉住缺陷"测试）。

        历史：夹具本体是二元 `Occupies(Train, Track)`，编译层却产出三元
        `Occupies(T1, Section_BC, 10)`，规则头匹配不上 → 规则**静默不触发**。
        D-21 把占用拆成 `Occupies/2`（时点态）+ `Occupancy/4`（占用窗，止未知为 "open"）。
        任何一侧改回三元，这条就红——与 `tests/test_chain.py` 的静态对账互为双保险。
        """
        v = ingest_runner.local_vocabulary()
        assert v["Occupies"] == 2, "编译层若再产三元事实，二元规则头将静默失效"
        assert v["Occupancy"] == 4, "占用窗必须是四元：主体、区段、起、止"


class TestCandidates:
    def test_prefix_pair(self, terms):
        c = conflict_candidates(terms)
        pairs = [set(x["names"]) for x in c if x["kind"] == "prefix"]
        assert {"LetDispatchingCommand", "LetDispatchingCommandIssued"} in pairs

    def test_duplicate_candidates(self, terms):
        kinds = [x["kind"] for x in conflict_candidates(terms)]
        assert kinds.count("duplicate") == 2

    def test_normalize(self):
        assert normalize("IsOperationControlCentre") == normalize("IsOperationControlCenter")


class TestClaimBridge:
    def test_evidence_is_citation(self, terms):
        t = next(x for x in terms if x.pred == "IsSwitch")
        c = to_claim(t)
        assert c.origin == "ingest" and c.kind == "signature"
        assert c.evidence == (f"{t.source}:{t.line}",)
        assert c.determined and c.grade == "determined"

    def test_all_terms_become_claims(self, terms):
        claims = [to_claim(t) for t in terms]
        assert all(c.determined for c in claims)
        assert {c.origin for c in claims} == {"ingest"}
