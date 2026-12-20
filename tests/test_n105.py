# -*- coding: utf-8 -*-
"""N105：四类判定规则说明出口（中英双语）。

第 10 轮试用暴露：「超速怎么判 / 容量怎么判 / 最小间隔怎么判 / 可达性怎么判」这类
“讲规则”的问法没有被专门出口接住——超速掉进判定器回 clarify/unbound，容量/间隔回
clarify/signature，可达性回 refuse/signature。本组测试钉住：

- 四类规则说明走 explain/meta/judge_rule，只讲规则与所需输入，不替具体题下结论；
- 「判定规则是什么」不被术语释义抢走；带具体数值的判定题不被规则说明抢走；
- 英文同源出口；与第 10 轮已修三处互不回归。
"""

from __future__ import annotations

import pytest

from tfm.explain.answer import answer
from tfm.modes import judge_rules, meta


def _rules(q):
    a = answer(q)
    assert a.action == "explain" and a.mode == "meta", (q, a.action, a.mode, a.codes)
    assert a.detail["meta"]["kind"] == "judge_rule", (q, a.detail)
    assert "只是规则说明，不是对某道题的结论" in a.text, q
    return a


class TestJudgeRuleChinese:
    @pytest.mark.parametrize("q", ["超速怎么判", "怎么判断超速", "如何判断超速", "超速判定规则是什么"])
    def test_超速规则说明(self, q):
        a = _rules(q)
        assert "速度 > 限速" in a.text
        assert "unit_ambiguous" in a.text and "不硬判" in a.text
        assert "超过限速" in a.text and "未超过限速" in a.text
        assert "T1 速度 132 km/h，限速 120 km/h" in a.text

    @pytest.mark.parametrize("q", ["容量怎么判", "怎么判断容量", "如何判容量", "容量判断规则是什么"])
    def test_容量规则说明(self, q):
        a = _rules(q)
        assert "任一时刻同时占用的列车数" in a.text
        assert "峰值 > 容量" in a.text
        assert "首尾相接" in a.text and "不计重叠" in a.text
        assert "逆序窗" in a.text and "不静默接受" in a.text

    @pytest.mark.parametrize("q", ["最小间隔怎么判", "怎么判断最小间隔", "最小间隔判定规则是什么"])
    def test_最小间隔规则说明(self, q):
        a = _rules(q)
        assert "最小间隔" in a.text and "阈值" in a.text
        assert "重叠属于同时占用" in a.text and "不是「间隔不足」" in a.text
        assert "只在已给区段上比较" in a.text

    @pytest.mark.parametrize("q", ["可达性怎么判", "怎么判断可达性", "拓扑怎么判", "可达性判定规则是什么"])
    def test_可达性规则说明(self, q):
        a = _rules(q)
        assert "无向" in a.text
        assert "A—B—C" in a.text
        assert "拓扑幻觉" in a.text and "区段不存在" in a.text

    def test_总览说明覆盖四类(self):
        a = _rules("判定规则是什么")
        for kw in ("超速", "容量", "最小间隔", "拓扑连通", "①", "②", "③", "④"):
            assert kw in a.text, kw
        assert "超速怎么判 / 容量怎么判 / 最小间隔怎么判 / 可达性怎么判" in a.text


class TestNoHijack:
    def test_带数值的判定题不被规则说明抢走(self):
        for q, want_kind in (
            ("限速 80 km/h，T1 速度 100 km/h，超速了吗", "speed_unit"),
            ("BC 区段容量为 2，T1 占用 [0,8)，T2 占用 [6,10)，是否超容量？", "capacity"),
            ("BC 区段最小间隔为 3。T1 占用 [0,10)，T2 占用 [12,20)，是否满足最小间隔？", "gap"),
            ("运行区段：A—B、B—C；A 能到 C 吗", "topology"),
        ):
            a = answer(q)
            assert a.action == "explain" and a.mode is None, (q, a.action, a.mode)
            assert a.detail["kind"] == want_kind, (q, a.detail.get("kind"))
            assert "只是规则说明" not in a.text

    def test_带数字的规则问法不进元信息(self):
        # N105：带判定问法/占用窗的数字题仍走判定，不被规则说明抢；
        # N110：纯「数字例子 + 怎么判」的规则问法改由规则说明接住（见 test_n110）。
        assert meta.looks_meta("超速怎么判，限速 80 行吗") is False
        assert meta.looks_meta("拥堵怎么判") is False
        assert judge_rules.topic_zh("拥堵怎么判") is None

    def test_术语释义不回归(self):
        a = answer("超速是什么")
        assert a.action == "explain" and a.mode == "definition" and a.grade == "P"
        assert "操作性定义" in a.text
        assert "只是规则说明" not in a.text

    def test_第10轮三处修复不回归(self):
        assert answer("这个系统是什么").mode == "capability"
        assert answer("引用格式是什么").detail["meta"]["kind"] == "citation"
        a = answer("红绿灯是什么")
        assert a.action == "refuse" and a.codes == ("no_term",)


class TestJudgeRuleEnglish:
    @pytest.mark.parametrize("q, topic_kw", [
        ("how do you judge speeding", "How speeding is judged"),
        ("How is speeding judged?", "How speeding is judged"),
        ("How is capacity judged?", "How capacity is judged"),
        ("how do you judge minimum gap", "How minimum gap is judged"),
        ("how do you judge reachability", "How reachability is judged"),
        ("What are the judging rules?", "checks four things only"),
    ])
    def test_英文规则说明(self, q, topic_kw):
        a = answer(q)
        assert a.action == "explain" and a.mode == "meta", (q, a.action, a.mode, a.codes)
        assert a.detail["meta"]["kind"] == "judge_rule", (q, a.detail)
        assert "lang:en" in a.trace
        assert topic_kw in a.text
        assert "rule explanation only" in a.text

    def test_英文具体判定题不被抢(self):
        a = answer("BC section capacity 2, T1 [0,8), T2 [6,10), over capacity?")
        assert a.action == "explain" and a.mode is None, (a.action, a.mode)
        assert "rule explanation only" not in a.text

    def test_英文判定规则词表窄口(self):
        assert meta_en_topics("how is congestion judged") is None
        assert meta_en_topics("How is speeding judged?") == "speeding"


def meta_en_topics(q):
    return judge_rules.topic_en(q)