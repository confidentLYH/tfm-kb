# -*- coding: utf-8 -*-
"""N113（D-128）：第 14 轮 90 人首跑暴露的 8 处窄缺口收口。

全部来自真实网页 270 轮记录（`outputs/trial_round14_raw_pre_fix.jsonl`）：
1. 箭头拓扑清单 `A→B、B→C` 不被 `_EDGE_RE` 识别（`—`/`-`/`–` 可识别）；
2. 等待态补简写窗 `T2 [5,8)` 有车次却因缺「占用」被错误拒收为「没写车次」；
3. 英文规则问法 `How is minimum separation judged?` 未登记 `separation`；
4. 能力问法 `你能帮我做什么` 未进 `capability.CUES`；
5. 计数问法 `谓词一共多少个` 未进 `meta` 计数分支；
6. 隐私问法 `会保存我的聊天吗` 未进 `meta` 安全分支；
7. 告别词 `回头见` 未进问候/告别词表；
8. 成本转交族未覆盖 `省钱`。
"""

from __future__ import annotations

from tfm.llm.contract import ask_json
from tfm.serve.handler import handle
from tfm.serve.session import SessionStore


def _ask(store: SessionStore, q: str, sid: str = "n113") -> tuple[dict, dict]:
    out = handle({"id": "t", "question": q, "session": sid}, sessions=store)
    assert out.get("ok") is True, out
    return out["response"], out["session"]


class TestArrowTopology:
    def test_箭头清单_可达给路径(self):
        a = ask_json("运行区段：A→B、B→C、C→D；A 能到 D 吗")
        assert a["action"] == "explain" and a["verdict"] == "ENTAILED"
        assert "A—B—C—D" in a["answer"] and "signature" not in (a.get("codes") or ())

    def test_箭头清单_不可达(self):
        a = ask_json("运行区段：A→B、B→C；C 能到 D 吗")
        assert a["action"] == "explain" and a["verdict"] == "REFUTED"
        assert "不可达" in a["answer"] and "signature" not in (a.get("codes") or ())

    def test_ASCII箭头清单也识别(self):
        a = ask_json("运行区段：A->B、B->C；A 能到 C 吗")
        assert a["action"] == "explain" and a["verdict"] == "ENTAILED"
        assert "A—B—C" in a["answer"]

    def test_箭头申报直达区段(self):
        a = ask_json("运行区段：A→B、B→C；申报在 A→C 区段")
        assert a["action"] == "explain" and a["verdict"] == "REFUTED"
        assert "不在已知区段集合内" in a["answer"] and "拓扑幻觉" in a["answer"]


class TestShorthandSupply:
    def test_等待态补无占用二字简写窗_间隔收敛(self):
        st = SessionStore()
        r1, s1 = _ask(st, "DE 区段最小间隔 3 分钟，T1 [0,2)，是否满足间隔？", "g1")
        assert r1["action"] == "clarify" and s1.get("waiting") == "other_trains"
        r2, s2 = _ask(st, "T2 [5,8)", "g1")
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        assert "T1 占用 [0,2)" in r2["answer"] and "T2 占用 [5,8)" in r2["answer"]
        assert "没写车次" not in r2["answer"] and s2.get("waiting") is None

    def test_等待态补无占用二字简写窗_容量收敛(self):
        st = SessionStore()
        r1, s1 = _ask(st, "DE 区段容量 1，T1 [0,2)，超容量吗", "g2")
        assert r1["action"] == "clarify" and s1.get("waiting") == "other_trains"
        r2, _ = _ask(st, "T2 [1,3)", "g2")
        assert r2["action"] == "explain" and r2["verdict"] == "CONFLICT"
        assert "超员 1 列" in r2["answer"]

    def test_等待态仍拒收真的没写车次的窗(self):
        st = SessionStore()
        r1, _ = _ask(st, "DE 区段最小间隔 3 分钟，T1 [0,2)，是否满足间隔？", "g3")
        assert r1["action"] == "clarify"
        r2, _ = _ask(st, "[5,8)", "g3")
        assert r2["action"] == "clarify" and "没写车次" in r2["answer"]


class TestMinorRoutes:
    def test_英文最小间隔规则问法_认separation(self):
        a = ask_json("How is minimum separation judged?")
        assert a["action"] == "explain" and "en_unsupported" not in (a.get("codes") or ())
        assert "How minimum gap is judged" in a["answer"]

    def test_能力问法_你能帮我做什么(self):
        a = ask_json("你能帮我做什么")
        assert a["action"] == "explain" and "signature" not in (a.get("codes") or ())
        assert "我能答三类问题" in a["answer"]

    def test_谓词一共多少个(self):
        a = ask_json("谓词一共多少个")
        assert a["action"] == "explain" and "signature" not in (a.get("codes") or ())
        assert "对齐台账 entries" in a["answer"] and "谓词" in a["answer"]

    def test_会保存我的聊天吗(self):
        a = ask_json("会保存我的聊天吗")
        assert a["action"] == "explain" and "signature" not in (a.get("codes") or ())
        assert "会话只在当前服务进程内存里" in a["answer"]

    def test_告别_回头见(self):
        a = ask_json("回头见")
        assert a["action"] == "explain" and "signature" not in (a.get("codes") or ())
        assert a["answer"].startswith("再见。")

    def test_成本转交覆盖省钱(self):
        a = ask_json("能帮我们省钱吗")
        assert a["action"] == "refuse" and "handoff" in (a.get("codes") or ())
        assert "成本/效益测算" in a["answer"]


class TestMisopDiscovered:
    def test_拓扑题后为什么能复述上一问(self):
        st = SessionStore()
        r1, _ = _ask(st, "运行区段：A→B、B→C；A 能到 C 吗", "t1")
        assert r1["action"] == "explain" and r1["verdict"] == "ENTAILED"
        r2, _ = _ask(st, "为什么", "t1")
        assert r2["action"] == "explain" and "你在问上一问的依据" in r2["answer"]
        assert "A—B—C" in r2["answer"]
        assert "没有上一问" not in r2["answer"]

    def test_反序简写窗直接输入说清写反(self):
        a = ask_json("BC 区段容量 2，T1 [8,2)，T2 [5,9)，超容量吗")
        assert a["action"] == "clarify" and "inverted" in (a.get("codes") or ())
        assert "止端 2 早于起端 8" in a["answer"]
        assert "还没有任何占用窗" not in a["answer"]
        assert "已按同义说法归一为" in a["answer"]