# -*- coding: utf-8 -*-
"""N101（D-116）：英文入口与 N100 中文元信息/转交出口对齐。

覆盖：
- 英文转交族与中文族集合一致（10 族），新增 cost / other_domain，并补预测/优化/实时/闲聊/可达性英文触发；
- 英文元信息补齐 N100 新类别：统计（含谓词现场数）、使用指南、严 JSON/API、标准原文、安全/隐私、
  商用许可边界、无可视化、确定性公式、可靠性、来历、寒暄；
- 英文回答不含中文 caveat；原有四类判定/数值/释义/能力自述不被新 cue 抢走。
"""

from __future__ import annotations

import re

from tfm.explain.answer import answer
from tfm.llm.contract import caveats_of
from tfm.modes import handoff, meta, meta_en

_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def _meta_kind(q: str) -> str:
    a = answer(q)
    assert a.action == "explain" and a.mode == "meta", (q, a.action, a.mode, a.codes)
    return ((a.detail or {}).get("meta") or {}).get("kind", "")


def _handoff_kind(q: str) -> str:
    a = answer(q)
    assert a.action == "refuse" and a.mode == "handoff", (q, a.action, a.mode, a.codes)
    return ((a.detail or {}).get("handoff") or {}).get("kind", "")


def _assert_no_cjk_caveat(q: str):
    a = answer(q)
    for c in caveats_of(a):
        assert not _CJK.search(c), f"Chinese caveat leaked: {q} -> {c}"
    return a


class TestEnglishHandoffParity:
    def test_英文转交族与中文集合一致且共10族(self):
        assert len(handoff.FAMILIES) == 10
        assert set(meta_en._HANDOFF_EN) == set(handoff.FAMILIES)
        assert len(meta_en._HANDOFF_EN) == 10

    def test_每个英文转交族都有非空触发与四要素(self):
        for kind, spec in meta_en._HANDOFF_EN.items():
            assert spec.get("cues"), kind
            for key in ("kind_en", "need", "from_where", "why_not", "instead"):
                assert spec.get(key), (kind, key)
            assert isinstance(spec["instead"], list) and spec["instead"]

    def test_成本效益族(self):
        for q in ("How much money can we save?", "Is this cost-effective?",
                  "Is it worth it?", "What is the cost-benefit?"):
            assert _handoff_kind(q) == "cost", q

    def test_其他专业领域族(self):
        for q in ("Can you diagnose a disease?", "What is the vegetable price?",
                  "Does it cover accessible travel?", "Give me financial planning advice"):
            assert _handoff_kind(q) == "other_domain", q

    def test_补预测触发(self):
        assert _handoff_kind("How long will it be congested?") == "prediction"
        assert _handoff_kind("How long will it be stuck?") == "prediction"

    def test_补优化触发(self):
        assert _handoff_kind("Can you do automatic route setting?") == "optimization"
        assert _handoff_kind("Can you make an emergency plan?") == "optimization"

    def test_补实时触发(self):
        assert _handoff_kind("How many trains are on the line now?") == "realtime"
        assert _handoff_kind("Can I see the traffic camera?") == "realtime"

    def test_补闲聊触发(self):
        assert _handoff_kind("Should my kid study transportation?") == "chitchat"
        assert _handoff_kind("Is studying transportation useful?") == "chitchat"

    def test_补可达性触发(self):
        assert _handoff_kind("Can you plan a route for me?") == "reachability"
        assert _handoff_kind("How do I get to the station?") == "reachability"

    def test_转交答复带四要素且无中文(self):
        a = _assert_no_cjk_caveat("How much money can we save?")
        text = a.text
        assert "What is missing:" in text and "Where it usually comes from:" in text
        assert "Why this is not unwillingness:" in text and "small part" in text
        assert "cost / benefit estimation" in text

    def test_转交不抢登记判定题(self):
        q = "BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?"
        a = answer(q)
        assert a.action == "explain" and a.verdict == "ENTAILED"
        assert a.mode != "handoff"


class TestEnglishMetaParity:
    def test_统计含谓词现场数(self):
        c = meta._counts()
        a = answer("How many terms are there?")
        assert "terms 80" in a.text or f"terms {c['terms']}" in a.text
        assert f"clauses {c['clauses']}" in a.text
        assert f"questions {c['cases']}" in a.text
        assert f"predicates {c['predicates']}" in a.text
        assert _meta_kind("How many predicates are there?") == "scale"

    def test_使用指南(self):
        for q in ("How do I use this system?", "How to use it?", "Do you have a user guide?"):
            assert _meta_kind(q) == "usage", q
        a = answer("How do I use this system?")
        assert "Three ways to use it" in a.text and "api/ask" in a.text and "Command line" in a.text

    def test_API与严格JSON(self):
        assert _meta_kind("Do you have an API?") == "api"
        assert _meta_kind("Can you return JSON?") == "api"
        a = answer("Do you have an API?")
        assert "strict JSON" in a.text and "no image/chart export endpoint" in a.text
        assert "does not accept file uploads" in a.text

    def test_安全与隐私(self):
        for q in ("Is this system safe?", "Does it leak data?", "Is it safe to use?",
                  "What about my privacy?"):
            assert _meta_kind(q) == "security", q
        a = answer("Is this system safe?")
        assert "127.0.0.1:8765" in a.text and "no authentication" in a.text
        assert "No telemetry" in a.text and "cannot promise 'absolutely secure'" in a.text
        assert "not a security-certified product" in a.text

    def test_商用许可边界(self):
        assert _meta_kind("Can I use it commercially?") == "license"
        a = answer("Can I use it commercially?")
        assert "LICENSE" in a.text
        assert "not granted by default" in a.text and "does not provide legal advice" in a.text

    def test_标准原文(self):
        for q in ("Which standard is this based on?", "Where can I find the original standard text?"):
            assert _meta_kind(q) == "standard_docs", q
        a = answer("Which standard is this based on?")
        assert "T/ITS 0293" in a.text and "docs/_sources/" in a.text
        assert f"{meta._counts()['clauses']} clauses" in a.text
        assert "does not replace the original standard" in a.text

    def test_无可视化(self):
        for q in ("Can you draw a chart?", "Can you generate a chart?", "Generate an image?"):
            assert _meta_kind(q) == "visual", q
        a = answer("Can you draw a chart?")
        assert "no image or chart generation" in a.text and "does not pretend" in a.text

    def test_确定性公式(self):
        assert _meta_kind("What is the formula for travel time?") == "formula"
        a = answer("What is the formula for travel time?")
        assert "distance ÷ speed" in a.text and "recomputation card" in a.text
        b = answer("What is the formula for average speed?")
        assert "average speed = distance ÷ time" in b.text
        c = answer("What is the calculation formula for trains per hour?")
        assert "floor(60 ÷ minimum headway" in c.text

    def test_可靠性与幻觉边界(self):
        for q in ("Is your data reliable?", "How accurate is this?", "Do you hallucinate?"):
            assert _meta_kind(q) == "reliability", q
        a = answer("Is your data reliable?")
        assert "capability ceiling" in a.text and "no third-party certification" in a.text
        assert "Still can be wrong" in a.text

    def test_项目来历(self):
        for q in ("Who made this?", "Where did this system come from?"):
            assert _meta_kind(q) == "origin", q
        a = answer("Who made this?")
        assert "research/engineering prototype" in a.text
        assert "N0–N100" in a.text and "not a trained general-purpose LLM" in a.text

    def test_寒暄(self):
        assert _meta_kind("Hello") == "greeting"
        assert answer("Thanks!").text.startswith("You're welcome.")
        assert answer("Goodbye").text.startswith("Goodbye.")
        a = answer("Hello")
        assert "TSRL-based verifiable reasoning prototype" in a.text
        assert "What can you do?" in a.text

    def test_新元信息均无中文caveat(self):
        for q in ("How many terms are there?", "How do I use this system?", "Do you have an API?",
                  "Is this system safe?", "Can I use it commercially?", "Which standard is this based on?",
                  "Can you draw a chart?", "What is the formula for travel time?",
                  "Is your data reliable?", "Who made this?", "Hello"):
            _assert_no_cjk_caveat(q)


class TestEnglishNoRegression:
    def test_四类判定仍正常(self):
        cap = answer("BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?")
        assert cap.verdict == "ENTAILED"
        gap = answer("BC section minimum headway 3 minutes, T1 [0,3), T2 [6,8), "
                     "is the minimum headway satisfied?")
        assert gap.verdict == "ENTAILED"
        spd = answer("Train T1 speed 120 km/h, speed limit 80 km/h, is it speeding?")
        assert spd.verdict == "REFUTED" and "exceeds the limit 80 km/h by 40 km/h" in spd.text
        reach = answer("Running sections: A—B, B—C; can A reach C?")
        assert reach.verdict == "ENTAILED"

    def test_数值题仍正常(self):
        a = answer("At 80 km/h, 120 km, what is the travel duration?")
        assert a.mode == "compute" and "90" in a.text
        b = answer("BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?")
        assert b.verdict == "ENTAILED" and "peak simultaneous occupancy 2" in b.text

    def test_释义仍正常(self):
        a = answer("What is capacity?")
        assert a.mode == "definition" and a.grade == "P"

    def test_能力自述仍正常(self):
        a = answer("What can you do?")
        assert a.mode == "capability"
        assert "Judgement" in a.text and "Definitions" in a.text

    def test_带数字不进元信息守栏(self):
        assert answer("How many terms are there 2026?").mode != "meta"
        assert answer("Hello 123").mode != "meta"