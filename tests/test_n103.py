# -*- coding: utf-8 -*-
"""N103（D-118）：跨题型追问承接 + 国标数值问法如实回答。

覆盖：
- 第 9 轮 S17 三步：容量题 →「最小间隔改成 4 分钟呢」→「容量改成 1 呢」都能沿用上一问
  区段与占用窗给出真判定（不再落 section 澄清、下一句不被当补格没收）；
- 反方向（间隔题 → 容量）同样成立；同句带完整占用窗的新问题不被跨题型改写抢走；
- 上一问不可承接（计算题 / 英文可达性 / 空会话）时只说明缺上下文，不进等待态、不吞下一句；
- L12「有没有一条国标说最小间隔 2 分钟」走 meta/standard_claim：只查本地 53 条 T/ITS 0293
  铁路条款，说清没有数值规定、不编条款号；容量问法只指出 6.2 是列车容量而非区段阈值；
  普通带数字判定/计算/其他元信息不被抢走。
"""

from __future__ import annotations

from tfm.explain.answer import answer
from tfm.modes import meta
from tfm.serve.handler import handle
from tfm.serve.session import SessionStore


def _ask(store: SessionStore, q: str, sid: str = "s") -> tuple[dict, dict]:
    out = handle({"id": "t", "question": q, "session": sid}, sessions=store)
    assert out.get("ok") is True, out
    return out["response"], out["session"]


class TestCrossTypeFollowup:
    def test_S17三步容量到间隔再回容量(self):
        st = SessionStore()
        r1, s1 = _ask(st, "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert r1["action"] == "explain" and r1["verdict"] == "ENTAILED"
        assert s1["turn"] == 1 and s1["waiting"] is None

        r2, s2 = _ask(st, "最小间隔改成 4 分钟呢")
        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert s2["turn"] == 2 and s2["waiting"] is None
        assert "跨题型承接" in (s2["followed"] or "")
        assert "最小间隔" in r2["answer"]
        # 沿用的是上一问的区段 BC 与 T1/T2 两段窗
        assert "T1" in r2["answer"] and "T2" in r2["answer"] and "要求间隔 4" in r2["answer"]

        r3, s3 = _ask(st, "容量改成 1 呢")
        assert r3["action"] == "explain" and r3["verdict"] == "CONFLICT"
        assert s3["turn"] == 3 and s3["waiting"] is None
        assert "跨题型承接" in (s3["followed"] or "")
        assert "容量 1" in r3["answer"] and "同时占用峰值 2" in r3["answer"]
        # 任何一步都没有留下等待槽位（不会把下一句当补格）
        assert s2.get("waiting") is None and s3.get("waiting") is None

    def test_间隔阈值恰好满足与不足(self):
        st = SessionStore()
        _ask(st, "BC 区段容量 2，T1 [0,3)，T2 [6,8)，超容量吗")
        ok, sok = _ask(st, "最小间隔改成 3 分钟呢")
        assert ok["verdict"] == "ENTAILED" and "跨题型承接" in (sok["followed"] or "")
        assert "最小余量 0" in ok["answer"]
        # 不带「改成」的同类短句也认
        st2 = SessionStore()
        _ask(st2, "BC 区段容量 2，T1 [0,3)，T2 [6,8)，超容量吗")
        bad, sbad = _ask(st2, "最小间隔 4 分钟呢")
        assert bad["verdict"] == "REFUTED" and "跨题型承接" in (sbad["followed"] or "")
        assert "要求间隔 4" in bad["answer"]

    def test_间隔题反方向改容量(self):
        st = SessionStore()
        r1, _ = _ask(st, "BC 区段最小间隔 3 分钟，T1 [0,8)，T2 [6,10)，是否满足最小间隔")
        assert r1["action"] == "explain" and r1["verdict"] == "REFUTED"
        r2, s2 = _ask(st, "容量改成 1 呢")
        assert r2["action"] == "explain" and r2["verdict"] == "CONFLICT"
        assert s2["turn"] == 2 and s2["waiting"] is None
        assert "跨题型承接" in (s2["followed"] or "")
        assert "容量 1" in r2["answer"] and "同时占用峰值 2" in r2["answer"]

    def test_同句带完整窗的新问题不被跨题型抢走(self):
        st = SessionStore()
        _ask(st, "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        r2, s2 = _ask(st, "BC 区段最小间隔 4 分钟，T1 [0,8)，T2 [6,10)，是否满足最小间隔")
        assert r2["action"] == "explain" and r2["verdict"] == "REFUTED"
        assert s2["waiting"] is None and not (s2.get("followed") or "")
        assert "跨题型承接" not in (s2.get("followed") or "")

    def test_计算题后跨题型只说明不吞下一句(self):
        st = SessionStore()
        r1, _ = _ask(st, "120 km 跑 80 km/h 要多久")
        assert r1["mode"] == "compute" and "90" in r1["answer"]
        r2, s2 = _ask(st, "最小间隔改成 4 分钟呢")
        assert r2["action"] == "clarify" and r2["mode"] == "followup"
        assert r2["verdict"] is None and s2["waiting"] is None
        assert "只有：距离、速度" in r2["answer"] or "没有可沿用" in r2["answer"]
        r3, s3 = _ask(st, "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert r3["action"] == "explain" and r3["verdict"] == "ENTAILED"
        assert s3["turn"] == 3 and "没收" not in r3["answer"]

    def test_英文可达性后跨题型说明缺上下文且不吞下一句(self):
        st = SessionStore()
        r1, _ = _ask(st, "Running sections: A—B, B—C; can A reach C?")
        assert r1["verdict"] == "ENTAILED"
        r2, s2 = _ask(st, "最小间隔改成 4 分钟呢")
        assert r2["action"] == "clarify" and r2["mode"] == "followup"
        assert r2["verdict"] is None and s2["waiting"] is None
        assert "没有可沿用的区段/占用窗" in r2["answer"]
        assert "不会被当成补格" in r2["answer"]
        r3, s3 = _ask(st, "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert r3["action"] == "explain" and r3["verdict"] == "ENTAILED"
        assert s3["turn"] == 3 and "没收" not in r3["answer"]

    def test_空会话首句跨题型短句只说明不等待(self):
        st = SessionStore()
        r1, s1 = _ask(st, "最小间隔改成 4 分钟呢")
        assert r1["action"] == "clarify" and r1["mode"] == "followup"
        assert r1["verdict"] is None and s1["waiting"] is None
        assert "不会被当成补格" in r1["answer"]
        r2, s2 = _ask(st, "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert s2["turn"] == 2 and "没收" not in r2["answer"]

    def test_非会话单句仍不凭空承接(self):
        a = answer("最小间隔改成 4 分钟呢")
        # 无会话时没有上一问可承接，仍走常规缺槽追问（不编造结论、不设跨题型承接）
        assert a.action == "clarify" and a.mode is None


class TestStandardNumericClaim:
    def _claim(self, q: str):
        a = answer(q)
        assert a.action == "explain" and a.mode == "meta", (q, a.action, a.mode, a.codes)
        assert ((a.detail or {}).get("meta") or {}).get("kind") == "standard_claim", q
        return a

    def test_L12国标最小间隔2分钟不误判也不编条款号(self):
        a = self._claim("有没有一条国标说最小间隔 2 分钟")
        rows = meta._standards()
        assert f"T/ITS 0293 铁路部分（{len(rows)} 条）" in a.text
        assert "没有出现与「最小间隔的分钟数值」相关的数值规定" in a.text
        assert "不能替你造一条国标条款或数值" in a.text
        assert "不是标准规定的国标值" in a.text
        assert "docs/_sources/T_ITS 0293" in a.text
        assert "bench/standards/its0293_1_rail.jsonl" in a.text
        assert "其他标准或别的部分本系统没收录" in a.text
        # 没有把「2 分钟」当成已证实事实重复成结论
        assert "2 分钟是" not in a.text and "规定为 2" not in a.text

    def test_其他国标数值问法同出口(self):
        for q in ("国标里最小间隔是多少", "有没有国标说最小间隔 2 分钟",
                  "最小间隔有没有国家标准", "国标对最小间隔是怎么规定的"):
            self._claim(q)

    def test_容量国标问法只指出6_2是列车容量(self):
        a = self._claim("标准规定区段容量是 2 吗")
        assert "HasTrainCapacity" in a.text and "6.2" in a.text
        assert "定义的是「列车容量」，不是区段容量阈值或最小间隔数值" in a.text
        assert "没有依据" in a.text or "找不到依据" in a.text

    def test_限速数值标准问法也走如实查库(self):
        a = self._claim("国标规定限速 80 吗")
        assert "没有出现与「该数值阈值」相关的数值规定" in a.text
        assert "不替它们下结论" in a.text

    def test_普通带数字判定不被标准问法抢走(self):
        assert meta.looks_meta("BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗") is False
        assert meta.looks_meta("有没有一条国标说最小间隔 2 分钟") is True
        cap = answer("BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert cap.action == "explain" and cap.verdict == "ENTAILED" and cap.mode != "meta"
        gap = answer("BC 区段最小间隔 3 分钟，T1 [0,3)，T2 [6,8)，是否满足最小间隔")
        assert gap.action == "explain" and gap.verdict == "ENTAILED" and gap.mode != "meta"
        calc = answer("120 km 跑 80 km/h 要多久")
        assert calc.mode == "compute" and "90" in calc.text

    def test_原有元信息出口不被抢走(self):
        std = answer("标准是哪本")
        assert std.mode == "meta" and std.detail["meta"]["kind"] == "standard_docs"
        scale = answer("有多少条标准条款")
        assert scale.mode == "meta" and scale.detail["meta"]["kind"] == "scale"
        assert f"条款 {meta._counts()['clauses']} 条" in scale.text
        con = answer("这算拥堵吗")
        assert con.mode == "meta" and con.detail["meta"]["kind"] == "not_judged"