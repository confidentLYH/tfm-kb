# -*- coding: utf-8 -*-
"""N100（D-115）：第 9 轮 90 人试用里非专业角色落 `signature` 的话，补上元信息与转交出口。

覆盖第 9 轮原始记录（`outputs/trial_round9_raw.jsonl`）中 33/35 轮 signature 码问句：
统计/安全/问候/API/JSON/使用指南/标准原文/出图/算法公式/可靠性/来历/商用，
以及成本、排列进路、应急预案、线上列车、路口监控、堵多久、查路线、跨领域等转交。
所有数字现场数，不写死；不误伤判定题、释义题与能力自述。
"""

from __future__ import annotations

import pytest

from tfm.bench.verifiable import CASES
from tfm.explain import answer
from tfm.modes import handoff, meta


class TestMetaRound9Gaps:
    @pytest.mark.parametrize("q", [
        "有多少个术语", "有多少道题", "谓词有多少个", "有多少个术语",  # L05/O21/O12
    ])
    def test_scale_counts_are_live(self, q):
        a = answer(q)
        assert a.action == "explain" and a.mode == "meta"
        assert a.detail["meta"]["kind"] == "scale"
        c = meta._counts()
        assert f"术语 {c['terms']} 条" in a.text
        assert f"题库 {len(CASES)} 题" in a.text
        assert f"谓词 {c['predicates']} 个" in a.text

    @pytest.mark.parametrize("q", [
        "这个系统安全吗", "会泄露数据吗", "能不能联网更新",  # L13
    ])
    def test_security_answers_from_real_architecture(self, q):
        a = answer(q)
        assert a.mode == "meta" and a.detail["meta"]["kind"] == "security"
        assert "127.0.0.1" in a.text and "没有鉴权" in a.text
        assert "不调用外部模型" in a.text and "自动更新" in a.text
        assert "不能承诺" in a.text  # 不吹绝对安全

    @pytest.mark.parametrize("q,qkind", [
        ("你好", "greeting"), ("谢谢", "greeting"), ("再见", "greeting"),  # L14
        ("能返回 JSON 吗", "api"), ("有 API 吗", "api"), ("有 api 吗", "api"),  # O07/O22 大小写
        ("怎么用", "usage"), ("有使用指南吗", "usage"),  # O16
        ("标准是哪本", "standard_docs"), ("有原文吗", "standard_docs"),  # O10/O11
        ("能出图吗", "visual"),  # O13
        ("行程时间怎么算", "formula"),  # O05
        ("数据可靠吗", "reliability"),  # O29
        ("这个系统怎么来的", "origin"),  # O28
        ("数据能商用吗", "license"), ("有哪些合规风险", "license"),  # O23
    ])
    def test_other_signature_queries_have_honest_exits(self, q, qkind):
        a = answer(q)
        assert a.action == "explain" and a.mode == "meta"
        assert a.detail["meta"]["kind"] == qkind
        assert a.grade == "P"

    def test_api_answer_mentions_strict_json_and_no_image(self):
        a = answer("能返回 JSON 吗")
        assert "严格 JSON" in a.text and "POST /api/ask" in a.text
        assert "没有图片/图表导出接口" in a.text

    def test_usage_answer_mentions_web_cli_and_guide(self):
        a = answer("有使用指南吗")
        assert "127.0.0.1:8765" in a.text and "使用指南" in a.text and "tools\\ask.py" in a.text

    def test_standard_docs_point_to_real_local_sources(self):
        a = answer("有原文吗")
        assert "T_ITS 0293" in a.text and "docs/_sources" in a.text
        assert "its0293_1_rail.jsonl" in a.text

    def test_formula_is_the_real_deterministic_relation(self):
        a = answer("行程时间怎么算")
        assert "距离 ÷ 速度" in a.text and "90 min" in a.text
        b = answer("平均速度怎么算")
        assert "距离 ÷ 用时" in b.text

    def test_commercial_use_does_not_default_to_yes(self):
        a = answer("数据能商用吗")
        assert "没有声明开源许可证" in a.text and "法律判断" in a.text and "不提供法律意见" in a.text

    def test_reliability_states_limits_not_just_100_percent(self):
        a = answer("数据可靠吗")
        assert "不是能力上限" in a.text and "仍会错的地方" in a.text and "第三方认证" in a.text

    def test_origin_points_to_repo_docs_not_private_claims(self):
        a = answer("这个系统怎么来的")
        assert "docs/DEVELOPMENT_LOG.md" in a.text and "不是训练出来的通用大模型" in a.text


class TestHandoffRound9Gaps:
    @pytest.mark.parametrize("q,kind", [
        ("能帮我们省多少钱", "cost"),                        # L19
        ("排列进路能自动做吗", "optimization"),               # O02
        ("帮我排个应急预案", "optimization"),                 # O09
        ("现在线上有几列车", "realtime"),                     # O09
        ("能看路口监控吗", "realtime"),                       # O17
        ("堵多久", "prediction"),                             # O25
        ("孩子学交通有用吗", "chitchat"),                     # O19
        ("能查路线吗", "reachability"),                       # O27
        ("无障碍出行能算吗", "other_domain"),                 # O08
        ("这个能看病例吗", "other_domain"),                   # O24
        ("这个系统能帮卖菜吗", "other_domain"),               # O26
    ])
    def test_handoff_families_cover_round9(self, q, kind):
        a = answer(q)
        assert a.action == "refuse" and a.mode == "handoff"
        assert a.detail["handoff"]["kind"] == kind
        assert a.grade == "D"

    def test_cost_sheet_is_not_a_promise(self):
        a = answer("能帮我们省多少钱")
        assert "成本单价" in a.text and "没有价格数据" in a.text
        assert "instead" in a.detail["handoff"]

    def test_other_domain_says_knowledge_is_local_only(self):
        a = answer("这个能看病例吗")
        assert "本地四类文件" in a.text and "跨领域硬答就是编" in a.text

    def test_new_families_have_structured_payload(self):
        for kind in ("cost", "other_domain"):
            spec = handoff.FAMILIES[kind]
            assert spec["need"] and spec["from_where"] and spec["why_not"] and spec["instead"]
            p = handoff.handoff_payload(kind)
            assert p["kind"] == kind and p["instead"] == spec["instead"]

    def test_handoff_still_does_not_take_numbered_questions(self):
        q = "BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗"
        assert handoff.looks_handoff(q) is False
        assert answer(q).verdict == "ENTAILED"

    @pytest.mark.parametrize("q,mode", [
        ("什么是列车", "definition"),
        ("你能干什么", "capability"),
        ("帮我排个运行图", "handoff"),
        ("Occupancy 是哪个条款定义的", "meta"),
        ("你们有多少条术语", "meta"),  # 原本就走的元信息，N82 已钉住不产生上下文
    ])
    def test_existing_modes_not_stolen(self, q, mode):
        assert answer(q).mode == mode

    def test_greeting_only_takes_short_utterance(self):
        assert meta.looks_meta("你好") is True
        # 长句带真实问题时不被问候分支抢走（带数字直接进判定）
        assert meta.looks_meta("你好，BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗") is False