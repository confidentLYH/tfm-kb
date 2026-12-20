"""N74 / D-89：应答模式与释义（M1）的验收。

四组断言：

- **术语表自己得站得住**：每条引文的 `quote` 必须能在标准原文里逐字找到，
  条款号与行号对得上——这是"A 级"的唯一依据，写错一个标点就降级。
- **释义走对出口**：`X 是什么` 不再落到判定器兜底（"这句我没读准"）。
- **不许抢判定**：带数字/占用窗的句子、带上下文的句子（"列车晚点"）不许被释义劫走。
- **判定不倒退**：116 题指标不变；`X 是什么` 之外的行为与之前一致。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tfm.explain import answer
from tfm.llm.contract import ask_json
from tfm.modes import router, terms

ROOT = Path(__file__).resolve().parents[1]
STD = ROOT / "bench" / "standards" / "its0293_1_rail.jsonl"


def _standards() -> list[dict]:
    return [json.loads(line) for line in STD.read_text(encoding="utf-8").splitlines()
            if line.strip()]


# --------------------------------------------------------------- 术语表本身
class TestTermTable:
    def test_条款引文逐字可查(self):
        rows = {(r["clause"], r["line"], r["text"].strip()): r for r in _standards()}
        texts = {r["text"].strip() for r in _standards()}
        for t in terms.load():
            if not t.authoritative:
                continue
            assert t.quote in texts, f"{t.term} 的引文在标准原文里找不到：{t.quote!r}"
            hit = [r for r in _standards() if r["text"].strip() == t.quote]
            assert hit, t.term
            assert any(str(r["line"]) == str(t.line) for r in hit), \
                f"{t.term} 的行号 {t.line} 与原文不符"
            assert t.ref.endswith(hit[0]["clause"]) or hit[0]["clause"] in t.ref, \
                f"{t.term} 的条款号 {t.ref} 与原文 {hit[0]['clause']} 不符"

    def test_谓词名与对齐台账一致(self):
        preds = {r["pred"] for r in _standards()}
        for t in terms.load():
            if t.pred:
                assert t.pred in preds, f"{t.term} 的谓词 {t.pred} 不在标准谓词表里"

    def test_项目定义必须标明不是条文(self):
        for t in terms.load():
            if not t.authoritative:
                assert t.kind == "project"
                assert "项目定义" in t.ref

    def test_没有重名(self):
        names = [t.term for t in terms.load()]
        assert len(names) == len(set(names))

    def test_规模(self):
        items = terms.load()
        assert len(items) >= 40, "术语表太小，撑不起释义模式"
        assert sum(1 for t in items if t.authoritative) >= 30


# --------------------------------------------------------------- 释义出口
class TestDefine:
    def test_交通是什么(self):
        a = answer("交通是什么")
        assert a.action == "explain"
        assert a.mode == "definition"
        assert a.grade == "P"          # 项目定义，不是条文
        assert "操作性定义" in a.text
        assert "不是标准条文" in a.text
        assert "没读准" not in a.text  # 截图里的那句必须消失

    def test_条款术语带出处(self):
        a = answer("什么是列车")
        assert a.grade == "A"
        assert "ITS 0293.1 6.2" in a.text
        assert "第 500 行" in a.text
        assert "IsTrain(x)" in a.text

    def test_别名与全等(self):
        assert answer("旅客").grade == "A"
        a = answer("乘客和旅客有什么区别")
        assert "同一条术语" in a.text and "别名" in a.text

    def test_裸术语当定义(self):
        a = answer("占用窗")
        assert a.mode == "definition" and a.grade == "P"

    def test_两个不同术语可对照(self):
        a = answer("容量和列车容量有什么区别")
        assert a.grade == "P"
        assert "一辆车能装多少人" in a.text and "一段轨道同时能放几列车" in a.text

    def test_未收录要说清楚(self):
        a = answer("不粘锅是什么")
        assert a.action == "refuse"
        assert a.grade == "D"
        assert "没有收录" in a.text
        assert "49 条" in a.text or "条术语" in a.text
        assert "判定" in a.text            # 必须给出可替代的路

    def test_释义带模式与等级標记(self):
        assert "〔模式〕definition" in answer("列车").text


# --------------------------------------------------------------- 不抢判定
class TestNoHijack:
    def test_带数字的判定题不进释义(self):
        a = answer("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert a.mode is None
        assert a.verdict == "ENTAILED"

    def test_带上下文的短语不被放宽匹配(self):
        # 「列车晚点」含术语「列车」，但它是问题不是术语查询
        assert router.looks_definitional("列车晚点") is False
        assert answer("列车晚点").mode is None

    def test_数值问句不被释义接走(self):
        a = answer("闭塞分区的容量是多少")
        assert a.mode is None
        assert a.action == "clarify"


# --------------------------------------------------------------- 不倒退
class TestNoRegression:
    def test_题库指标不变(self):
        from tfm.bench import verifiable

        m = verifiable.run()["metrics"]
        assert m["n_total"] == 116
        for k in ("judge_accuracy", "refusal_accuracy", "evidence_completeness",
                  "clarify_actionable_rate", "resolved_after_supply_rate"):
            assert m[k] == 1.0, k
        assert m["hallucination_rate"] == 0.0

    def test_契约升到1点2并带模式(self):
        p = ask_json("列车是什么")
        assert p["schema_version"] == "1.3"
        assert (p["mode"], p["grade"]) == ("definition", "A")
        assert any("标准原句" in c for c in p["caveats"])

    def test_判定题的契约不带模式(self):
        p = ask_json("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert p["mode"] is None and p["grade"] is None
        assert p["verdict"] == "ENTAILED"
