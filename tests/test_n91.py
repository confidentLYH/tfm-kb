"""N91：第 7 轮遗留再收口——换乘时间 / 口语可达性转交、预测措辞、5 条术语、CLI 等待态为什么。

对应 `docs/TRIAL_80_USERS.md` §7 的下一轮建议：
1. 「能算换乘时间吗」（S36/O26）→ `handoff.transfer_time`，不再兜底；
2. 「A 能到 C 吗」（S35）→ `handoff.reachability`：本系统只核直达边存在性，不把可达性当边；
3. 「预测晚点」措辞不再只剩短词「预测」；
4. 术语 67→72：停车线 / 饱和度 / 绿波带 / 进路 / 方案比选，全为 P 级项目定义，A 级恒 42；
5. 终端 `tools/ask.py` 与 HTTP 会话壳对齐：补格等待态收到「为什么」不再〔没收〕。
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from tfm.explain import answer
from tfm.knowledge.facts import FactStore

ROOT = Path(__file__).resolve().parents[1]
TERMS = ROOT / "data" / "terms" / "terms.jsonl"


def _rows() -> list[dict]:
    return [json.loads(l) for l in TERMS.read_text(encoding="utf-8").splitlines() if l.strip()]


def _ask_module():
    spec = importlib.util.spec_from_file_location("tfm_ask_tool", ROOT / "tools" / "ask.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestTransferTimeHandoff:
    def test_能算换乘时间吗转交(self):
        r = answer("能算换乘时间吗")
        assert r.action == "refuse" and r.mode == "handoff"
        info = r.detail.get("handoff") or {}
        assert info.get("kind") == "transfer_time"
        assert "步行" in r.text and "候车" in r.text
        assert "换乘是什么" in r.text  # instead 真的可答

    def test_换乘定义不被抢(self):
        r = answer("换乘是什么")
        assert r.action == "explain" and r.mode == "definition"


class TestReachabilityHandoff:
    def test_A能到C吗转交并说清边界(self):
        r = answer("A 能到 C 吗")
        assert r.action == "refuse" and r.mode == "handoff"
        info = r.detail.get("handoff") or {}
        assert info.get("kind") == "reachability"
        assert "可达" in r.text and "清单" in r.text
        assert "运行区段：A—B、B—C；A 能到 C 吗" in r.text

    def test_结构化拓扑题不被抢(self):
        r = answer("运行区段：A—B、B—C；申报在 A—C 区段")
        assert r.action == "explain" and r.verdict == "REFUTED"

    def test_普通句子不误伤(self):
        from tfm.modes.handoff import family_of

        assert family_of("这个系统能到什么程度") is None
        assert family_of("AB 能到 CD 吗") is None


class TestPredictionCueWording:
    def test_预测晚点整词回述(self):
        r = answer("预测晚点")
        assert r.mode == "handoff"
        info = r.detail.get("handoff") or {}
        assert info.get("kind") == "prediction"
        assert info.get("cue") == "预测晚点"
        assert "「预测晚点」" in r.text

    def test_早高峰仍正常(self):
        r = answer("明天早高峰会堵吗")
        info = r.detail.get("handoff") or {}
        assert info.get("kind") == "prediction" and info.get("cue") == "早高峰会堵"


class TestTermsN91:
    NEW = ["停车线", "饱和度", "绿波带", "进路", "方案比选"]

    def test_总数80_A级恒42(self):
        # N91 收口后 72 条；N96 追加 8 条 P 级项目定义后 80 条，A 级仍恒 42
        rows = _rows()
        assert len(rows) == 80
        assert sum(1 for r in rows if r["source"]["kind"] == "clause") == 42

    def test_五条都在且全是项目定义(self):
        by = {r["term"]: r for r in _rows()}
        for t in self.NEW:
            assert t in by, t
            r = by[t]
            assert r["source"]["kind"] == "project", t
            assert "项目定义" in r["source"]["ref"], t
            note = r.get("note") or ""
            assert ("不判" in note) or ("不做" in note), f"{t}: {note}"

    def test_新条目释义为P级且明说不是标准条文(self):
        for q, term in [("停车线是什么", "停车线"), ("饱和度是什么", "饱和度"),
                        ("绿波带是什么", "绿波带"), ("进路是什么", "进路"),
                        ("什么是方案比选", "方案比选"), ("v/c 是什么", "饱和度"),
                        ("green wave 是什么", "绿波带")]:
            r = answer(q)
            assert r.action == "explain" and r.mode == "definition", (q, r.action)
            assert r.text.startswith(term), (q, r.text[:30])
            assert r.grade == "P" and "不是标准条文" in r.text

    def test_方案比选怎么做仍转交(self):
        r = answer("方案比选怎么做")
        assert r.mode == "handoff" and (r.detail.get("handoff") or {}).get("kind") == "optimization"


class TestCliClarifyWhy:
    def test_终端等待态为什么不被没收(self, capsys):
        mod = _ask_module()
        store = FactStore()
        last, sess = mod._handle("AB 段最小间隔 3，T1 [0,10)，T2 [8,20)，满足最小间隔吗",
                                 store, None, False, None)
        capsys.readouterr()
        last, sess = mod._handle("去掉 T2 呢", store, last, False, sess)
        capsys.readouterr()
        out_last, out_sess = mod._handle("为什么", store, last, False, sess)
        printed = capsys.readouterr().out
        assert "〔没收〕" not in printed
        assert "还在等上一格" in printed
        assert out_sess is sess
        # 等待态仍然保留，补一格还能收敛
        last2, sess2 = mod._handle("AB 区段上还有 T3 占用 [12,15)", store, out_last, False, out_sess)
        assert sess2 is None and last2 is not None

    def test_计算题等待态为什么(self, capsys):
        mod = _ask_module()
        store = FactStore()
        last, sess = mod._handle("距离 120 公里，要跑多久", store, None, False, None)
        capsys.readouterr()
        assert sess is not None and hasattr(sess, "missing")
        mod._handle("为什么", store, last, False, sess)
        printed = capsys.readouterr().out
        assert "还在等「速度」" in printed