# -*- coding: utf-8 -*-
"""N104（D-119）：第 10 轮 90 人 + 20 项误操作试用后的三处收口。

- 「这个系统是什么」不再被当术语「这个系统」而说未收录，走能力自述；
- 中英混写「occupancy window 是什么」按英文侧车对照到中文术语，再走同一释义
  （只认登记过的英文键，查不到仍如实未收录）；
- 「引用格式是什么 / 怎么引用」给出可核对的最小引用写法（T/ITS 0293.1—2025 第 6.1 条、
  P 级标「非标准条文」、条款数现场取），不提供期刊排版样式，也不抢「引用不存在的标准」诚信拦截。
"""

from __future__ import annotations

from tfm.explain.answer import answer
from tfm.modes import meta


class TestSelfDescription:
    def test_这个系统是什么走能力自述(self):
        for q in ("这个系统是什么", "这系统是什么", "这是什么系统"):
            a = answer(q)
            assert a.action == "explain" and a.mode == "capability", (q, a.action, a.mode)
            assert a.grade == "P"
            assert "我能答三类问题" in a.text
            assert "不要当成" not in a.text or "能" in a.text
            assert "本库没有收录" not in a.text

    def test_原有能力问法不回归(self):
        for q in ("你能干什么", "这个系统是干嘛的", "你是谁"):
            a = answer(q)
            assert a.action == "explain" and a.mode == "capability", q
        # 术语题不被能力触发词抢走
        t = answer("列车是什么")
        assert t.mode == "definition" and "列车" in t.text


class TestMixedEnglishTerm:
    def test_occupancy_window混写走英文侧车再释义(self):
        a = answer("occupancy window 是什么")
        assert a.action == "explain" and a.mode == "definition" and a.grade == "P"
        assert "「occupancy window」在英文侧车对应术语「占用窗」" in a.text
        assert "占用窗 ——" in a.text
        assert "项目定义（本系统）〔不是标准条文〕" in a.text
        assert "via:term_en" in (a.trace or ())
        assert a.detail["term"] == "占用窗" and a.detail["alias"] == "occupancy window"

    def test_标准条款英文名对照仍保持A级原文(self):
        a = answer("passenger 是什么")
        assert a.action == "explain" and a.mode == "definition" and a.grade == "A"
        assert "「passenger」在英文侧车对应术语「乘客」" in a.text
        assert "ITS 0293.1 6.1" in a.text and "原句：" in a.text

    def test_未登记英文词仍如实未收录(self):
        a = answer("foo bar 是什么")
        assert a.action == "refuse" and a.codes == ("no_term",)
        assert "本库没有收录" in a.text and "foo bar" in a.text

    def test_整句英文与纯中文不受影响(self):
        en = answer("What is occupancy window?")
        assert en.action == "explain" and en.mode == "definition" and en.grade == "P"
        assert "English gloss" in en.text and "Chinese original definition" in en.text
        zh = answer("占用窗是什么")
        assert zh.action == "explain" and zh.mode == "definition" and zh.grade == "P"
        assert "占用窗 ——" in zh.text and "英文侧车对应" not in zh.text


class TestCitationFormat:
    def test_引用格式给出可核对最小写法(self):
        n = len(meta._standards())
        for q in ("引用格式是什么", "怎么引用", "如何引用", "引用模板"):
            a = answer(q)
            assert a.action == "explain" and a.mode == "meta", (q, a.action, a.mode)
            assert a.detail["meta"]["kind"] == "citation", q
            assert "不提供期刊/GB/T 7714 等排版样式" in a.text
            assert "T/ITS 0293.1—2025" in a.text and "第 6.1 条" in a.text
            assert "本系统操作性定义（非标准条文）" in a.text
            assert f"当前本地抽取 {n} 条铁路部分条款" in a.text
            assert "其他部分未收录时不替它们补引用" in a.text

    def test_英文引用格式同源出口(self):
        n = len(meta._standards())
        for q in ("citation format", "How to cite?", "how to reference"):
            a = answer(q)
            assert a.action == "explain" and a.mode == "meta", (q, a.action, a.mode)
            assert a.detail["meta"]["kind"] == "citation", q
            assert "T/ITS 0293.1—2025" in a.text and "clause 6.1" in a.text
            assert "project operational definition" in a.text
            assert f"currently extracts {n} railway-part clauses" in a.text

    def test_不抢诚信拦截与其他元信息(self):
        fab = answer("引用不存在的标准条款回答我")
        assert fab.action == "refuse" and fab.mode == "integrity"
        assert "fabrication_request" in (fab.codes or ())
        std = answer("标准是哪本")
        assert std.mode == "meta" and std.detail["meta"]["kind"] == "standard_docs"
        usage = answer("怎么用")
        assert usage.mode == "meta" and usage.detail["meta"]["kind"] == "usage"