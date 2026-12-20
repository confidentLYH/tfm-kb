"""N86（D-101）：术语表走出铁路——10 条非铁路通用术语，全部 P 级。

原短板：术语表 57 条全是轨道/铁路口径，「信号周期 / 服务水平 / 多式联运」问出来回「库里没有」。
本文件钉住四件事：① 总数 57→67、A 级恒为 42 一条没多；② 新 10 条全是 project 级（不冒充标准条文）；
③ 每条 note 说明本系统判不判；④ 中文正名与英文别名都能走释义且正文写「不是标准条文」。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tfm.llm.contract import ask_json

ROOT = Path(__file__).resolve().parents[1]
TERMS = ROOT / "data" / "terms" / "terms.jsonl"

NEW = ["信号周期", "绿信比", "饱和流率", "服务水平", "车头时距",
       "交通量", "交通密度", "公共交通", "多式联运", "换乘"]


def _rows() -> list[dict]:
    return [json.loads(l) for l in TERMS.read_text(encoding="utf-8").splitlines() if l.strip()]


class Test术语表规模与来源:
    def test_总数80且A级恒42(self):
        # N91 追加 5 条（67→72）；N96 再追加 8 条 P 级项目定义（72→80）；A 级仍恒 42
        rows = _rows()
        assert len(rows) == 80
        assert sum(1 for r in rows if r["source"]["kind"] == "clause") == 42

    def test_新增10条都在(self):
        names = {r["term"] for r in _rows()}
        assert set(NEW) <= names

    def test_新条目全是项目定义(self):
        by = {r["term"]: r for r in _rows()}
        for t in NEW:
            r = by[t]
            assert r["source"]["kind"] == "project", t
            assert "项目定义" in r["source"]["ref"], t
            assert r["source"]["quote"], t

    def test_新条目note写明不判或边界(self):
        by = {r["term"]: r for r in _rows()}
        for t in NEW:
            note = by[t].get("note") or ""
            assert ("不判" in note) or ("只判" in note) or ("不做" in note), f"{t} 的 note 没写清判不判：{note}"

    def test_别名仍然不撞车(self):
        seen: dict[str, str] = {}
        for r in _rows():
            for k in [r["term"], *(r.get("aliases") or [])]:
                key = k.lower()
                assert key not in seen or seen[key] == r["term"], f"「{k}」同时属于 {seen.get(key)} 与 {r['term']}"
                seen[key] = r["term"]


class Test新术语都能释义:
    @pytest.mark.parametrize("q,term", [(t, t) for t in NEW] + [("headway 是什么", "车头时距"), ("LOS 是什么", "服务水平")])
    def test_释义_不是标准条文(self, q, term):
        r = ask_json(q)
        assert r["action"] == "explain" and r["mode"] == "definition", (q, r["action"], r["mode"])
        assert r["answer"].startswith(term), (q, r["answer"][:40])
        assert "不是标准条文" in r["answer"]
        assert r["grade"] == "P"

    def test_负边界_能释义不等于能算(self):
        """「服务水平是什么」只是术语说明；带数字的服务水平问题不进释义。"""
        r = ask_json("服务水平是什么")
        assert "不做服务水平评价" in r["answer"]
        r2 = ask_json("信号周期 120 秒，绿信比 0.5")
        assert r2["mode"] != "definition"