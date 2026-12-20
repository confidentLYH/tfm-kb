# -*- coding: utf-8 -*-
"""N106：计算题公式/规则说明出口（中英双语）。

补的是“会算但说不清算式”的缺口：问「通行能力怎么算 / 单位换算怎么算 / 单线延误怎么算」
等，以前会被误当容量缺值题、计算题缺参数或兜底拒答。现在全部走 `explain/meta/formula`，
只复述 `numeric/tasks.py` 真正执行的算式；带数字的具体计算题仍走原数值管线并附复算卡。
"""

from __future__ import annotations

import pytest

from tfm.explain.answer import answer
from tfm.modes import calc_rules, meta, meta_en


def _formula(q):
    a = answer(q)
    assert a.action == "explain" and a.mode == "meta", (q, a.action, a.mode, a.codes)
    assert a.detail["meta"]["kind"] == "formula", (q, a.detail)
    assert "这是本系统已登记的确定性算式" in a.text
    return a


class TestCalcFormulaChinese:
    @pytest.mark.parametrize("q", ["通行能力怎么算", "怎么算通行能力", "通行能力超出怎么算", "需求超出怎么算"])
    def test_通行能力与需求比(self, q):
        a = _formula(q)
        assert "超出量 = max(需求 − 通行能力, 0)" in a.text
        assert "150 veh/h" in a.text
        assert "还差 3 项" not in a.text

    @pytest.mark.parametrize("q", ["速度单位换算怎么算", "速度换算怎么算", "km/h 换算 m/s 怎么算"])
    def test_速度单位换算(self, q):
        a = _formula(q)
        assert "1 m/s = 3.6 km/h" in a.text
        assert "÷ 3.6" in a.text and "× 3.6" in a.text
        assert "25 m/s" in a.text

    def test_单位换算总览覆盖两类(self):
        a = _formula("单位换算怎么算")
        assert "① 速度换算" in a.text and "② 时间/量换算核对" in a.text
        assert "3600 秒" in a.text

    @pytest.mark.parametrize("q", ["时间单位换算怎么算", "换算核对怎么算"])
    def test_时间换算核对(self, q):
        a = _formula(q)
        assert "都换算成秒" in a.text
        assert "换算正确" in a.text and "换算错误" in a.text
        assert "45 s = 45 s" in a.text

    @pytest.mark.parametrize("q", ["同单位求和怎么算", "总和怎么算", "总延误怎么算"])
    def test_同单位求和(self, q):
        a = _formula(q)
        assert "同单位的量直接数值相加" in a.text
        assert "单位混杂时不硬加" in a.text
        assert "5 分钟" in a.text

    @pytest.mark.parametrize("q", ["单线延误怎么算", "最小延误怎么算", "怎么算最小延误"])
    def test_单线最小延误(self, q):
        a = _formula(q)
        assert "枚举先后次序" in a.text
        assert "max(前车结束 + 最小间隔, 本车计划进入)" in a.text
        assert "全排列超上限" in a.text

    @pytest.mark.parametrize("q", ["每小时能力怎么算", "每小时能发几列怎么算"])
    def test_每小时能力(self, q):
        a = _formula(q)
        assert "60 ÷ 最小间隔" in a.text and "向下取整" in a.text

    def test_原有三个公式保持原文(self):
        a = _formula("行程时间怎么算")
        assert "距离 ÷ 速度" in a.text and "90 min" in a.text
        b = _formula("平均速度怎么算")
        assert "距离 ÷ 用时" in b.text
        c = _formula("每小时能力怎么算")
        assert "60 ÷ 最小间隔" in c.text

    def test_总览列出全部算式(self):
        a = _formula("计算公式是什么")
        for kw in ("行程时间", "平均速度", "每小时能力", "通行能力与需求比", "速度单位换算",
                   "时间单位换算核对", "同单位求和", "区间重叠", "单线顺序占用最小延误"):
            assert kw in a.text, kw
        assert "通行能力怎么算" in a.text


class TestNoHijack:
    @pytest.mark.parametrize("q, kw", [
        ("某区段通行能力 1800 veh/h，需求 1950 veh/h，超出多少", "150"),
        ("90 km/h 等于多少 m/s", "25"),
        ("间隔 3 分钟，一小时最多开几列", "20"),
        ("T1 [0,8) 和 T2 [8,10) 会重叠吗", "不算重叠"),
        ("任务要求列车在站停留 45 s。系统输出停留时间为 0.75 min。问：换算是否正确？", "换算正确"),
        ("T1 延误 2 分钟，T2 延误 3 分钟，总延误是多少", "5"),
        ("T1（计划 0 时进入，占用 2）、T2（计划 1 时进入，占用 2），最小间隔 1，最小总延误是多少", "2"),
    ])
    def test_带数字的计算题仍走数值管线(self, q, kw):
        a = answer(q)
        assert a.action == "explain" and a.mode == "compute", (q, a.action, a.mode)
        assert kw in a.text
        assert "这是本系统已登记的确定性算式" not in a.text

    def test_数字护栏仍生效(self):
        for q in ("某区段通行能力 1800 veh/h，需求 1950 veh/h，超出多少",
                  "90 km/h 等于多少 m/s",
                  "T1 延误 2 分钟，T2 延误 3 分钟，总延误是多少"):
            assert meta.looks_meta(q) is False, q
            assert meta_en.looks_meta_en("section capacity 1800 veh/h, demand 1950 veh/h") is False

    def test_不是计算规则问法不误接(self):
        assert calc_rules.looks_formula_zh("拥堵怎么算") is False
        assert calc_rules.looks_formula_zh("成本怎么算") is False
        a = answer("成本怎么算")
        assert a.mode != "meta", (a.action, a.mode, a.codes)
        assert "这是本系统已登记的确定性算式" not in a.text

    def test_第10轮与N105出口不回归(self):
        assert answer("这个系统是什么").mode == "capability"
        a = answer("超速怎么判")
        assert a.mode == "meta" and a.detail["meta"]["kind"] == "judge_rule"
        b = answer("红绿灯是什么")
        assert b.action == "refuse" and b.codes == ("no_term",)


class TestCalcFormulaEnglish:
    @pytest.mark.parametrize("q, kw", [
        ("how do you calculate capacity vs demand", "excess demand = max(demand − capacity, 0)"),
        ("how to convert km/h to m/s", "1 m/s = 3.6 km/h"),
        ("how do you check unit conversion", "45 s = 45 s"),
        ("how is total delay calculated", "5 min"),
        ("how is minimum delay calculated", "minimum total delay"),
        ("What is the formula for travel time?", "distance ÷ speed"),
        ("What is the formula for average speed?", "average speed = distance ÷ time"),
        ("What is the calculation formula for trains per hour?", "floor(60 ÷ minimum headway"),
    ])
    def test_英文计算公式(self, q, kw):
        a = answer(q)
        assert a.action == "explain" and a.mode == "meta", (q, a.action, a.mode, a.codes)
        assert a.detail["meta"]["kind"] == "formula", (q, a.detail)
        assert "lang:en" in a.trace
        assert kw in a.text

    def test_英文总览不再只说一句(self):
        a = answer("What is the calculation formula?")
        assert a.detail["meta"]["kind"] == "formula"
        assert "registered deterministic formulas" in a.text
        assert "capacity vs demand" in a.text and "single-track" in a.text

    def test_英文窄口(self):
        assert calc_rules.looks_formula_en("how is congestion calculated") is False
        assert meta_en.looks_meta_en("how is congestion calculated") is False