"""N116：完整判定后的结构化局部改写与会话场景快照。

N115 的 50 人试用里，T02/T08 暴露了同一类缺口：系统已经给出完整结论后，
用户用一句短话改某列车的窗（“如果 T2 是 [2,8) 呢”“T3 改成 [9,12) 后呢”），
却可能因为缺少“改已有窗”的承接规则、或中间插入一条术语解释清空 last，而落兜底。

本文件钉住四条边界：
1. 定点替换已有车次窗，其余条件不变，结论仍走原检查器；
2. 中间插入术语/资料/元信息后，显式改写仍能找回最近完整判定场景；
3. 反序窗进入等待态后，下一句“改成正确窗”是修正改写，不被旧槽位吞掉；
4. 原场景不存在的车次不能把“修改”静默解释成“新增”。
"""

from __future__ import annotations

from tfm.serve.request import Request
from tfm.serve.session import SessionStore


def _ask(store: SessionStore, question: str, sid: str):
    env = store.step(Request(question=question, session=sid), None)
    return env["response"], env["session"]


class TestWindowRevision:
    def test_如果T2是区间_定点替换并重判(self):
        st = SessionStore()
        r1, _ = _ask(
            st,
            "DE 区段最小间隔 3 分钟，T1 占用 [0,6)，T2 占用 [8,14)，满足间隔吗",
            "t02",
        )
        assert r1["action"] == "explain" and r1["verdict"] == "REFUTED"

        r2, s2 = _ask(st, "如果 T2 是 [2,8) 呢", "t02")

        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert "space" in r2["codes"]
        assert "T2 占用 [2,8)" in s2["question"]
        assert "T1 占用 [0,6)" in s2["question"]
        assert "最小间隔为 3" in s2["question"]
        assert "T2 占用窗改为 [2,8)" in (s2["followed"] or "")
        assert "重叠 4" in r2["answer"]

    def test_术语解释后_仍可改写最近判定场景(self):
        st = SessionStore()
        r1, _ = _ask(
            st,
            "BC 区段容量 3，T1 [0,5)、T2 [3,8)、T3 [6,10)，峰值是多少，是否超容量",
            "t08",
        )
        assert r1["action"] == "explain" and r1["verdict"] == "ENTAILED"

        r2, s2 = _ask(st, "最小间隔规则是什么", "t08")
        assert r2["mode"] == "definition"
        assert s2["followable"] is False

        r3, s3 = _ask(st, "T3 改成 [9,12) 后呢", "t08")
        assert r3["action"] == "explain" and r3["verdict"] == "ENTAILED"
        assert "T3 占用 [9,12)" in s3["question"]
        assert "T1 占用 [0,5)" in s3["question"]
        assert "T2 占用 [3,8)" in s3["question"]
        assert "峰值 2" in r3["answer"]
        assert "T3 占用窗改为 [9,12)" in (s3["followed"] or "")

    def test_反序窗澄清后_修正句不被旧槽位吞掉(self):
        st = SessionStore()
        _ask(
            st,
            "DE 区段最小间隔 3 分钟，T1 占用 [0,6)，T2 占用 [8,14)，满足间隔吗",
            "bad-window",
        )

        r2, s2 = _ask(st, "T2 改成 [8,2) 呢", "bad-window")
        assert r2["action"] == "clarify"
        assert "inverted" in r2["codes"]
        assert s2["waiting"] == "window_fix"

        r3, s3 = _ask(st, "T2 改成 [2,8) 呢", "bad-window")
        assert r3["action"] == "explain" and r3["verdict"] == "REFUTED"
        assert s3["waiting"] is None
        assert "T2 占用 [2,8)" in s3["question"]
        assert "重叠 4" in r3["answer"]

    def test_未知车次修改_要求确认而不是静默新增(self):
        st = SessionStore()
        _ask(
            st,
            "BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，是否超容量？",
            "unknown-train",
        )

        r, s = _ask(st, "T9 改成 [1,3) 呢", "unknown-train")

        assert r["action"] == "clarify"
        assert "T9" in r["answer"]
        assert "不能把“修改”静默当成“新增”" in r["answer"]
        assert s["question"] is None or "T9 占用 [1,3)" not in (s["question"] or "")


class TestEnglishWindowRevision:
    def test_what_if_T2_is_interval(self):
        st = SessionStore()
        r1, _ = _ask(
            st,
            "DE segment minimum gap 3 minutes, T1 occupies [0,6), "
            "T2 occupies [8,14), is the gap satisfied?",
            "en-window",
        )
        assert r1["action"] == "explain" and r1["verdict"] == "REFUTED"

        r2, s2 = _ask(st, "What if T2 is [2,8)?", "en-window")

        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert "T2 occupies [2,8)" in (s2["question"] or "")
        assert "Replace the window of T2" in (s2["followed"] or "")
