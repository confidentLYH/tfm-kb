"""N90：第 7 轮 80 人真机试跑暴露的六处修补。

1. 释义「未收录」先让位给元信息：schema 是什么 / 谓词对齐是什么不再说「本库没有收录」；
2. 单字母区段（C 区段）也能被 NLU 读全，下一句「再加 T4 占用…」接得上；
3. 重叠计算题两段窗一起改写（「那 T1 [0,8) 和 T2 [7,10) 呢」）不再落兜底；
4. 向系统要外部数据集（「各省交通量数据能给我吗」）给转交单；「早高峰会堵」措辞不乱截；
5. 补格等待态收到「为什么」不再没收，复述待补说明并保持等待态；
6. 纯速度单位换算题（「90 km/h 等于多少 m/s」）给出可复算的结论。
"""

from __future__ import annotations

from tfm.explain import answer
from tfm.nlu import followup as F
from tfm.numeric.tasks import solve, verify
from tfm.serve.handler import handle
from tfm.serve.session import SessionStore


def _run(questions: list[str]):
    st = SessionStore()
    outs = []
    for q in questions:
        outs.append(handle({"id": "t", "question": q, "session": "s"}, sessions=st))
    return outs


class TestDefinitionMissFallsToMeta:
    def test_schema是什么(self):
        r = answer("schema 是什么")
        assert r.action == "explain" and r.mode == "meta"
        assert "schema_version" in r.text

    def test_谓词对齐是什么(self):
        r = answer("谓词对齐是什么")
        assert r.action == "explain" and r.mode == "meta"
        assert (r.detail.get("meta") or {}).get("kind") == "alignment"

    def test_普通未收录术语仍如实说没有(self):
        r = answer("红绿灯是什么")
        assert r.action == "refuse" and r.mode == "definition"
        assert "没有收录" in r.text


class TestSingleLetterSection:
    def test_单字母区段可读(self):
        from tfm.nlu.utterance import read

        q = "C 区段容量 3，T1 占用 [0,5)，T2 占用 [4,8)，T3 占用 [7,9)，超容量吗"
        r = read(q)
        assert r.usable and r.section == "Section_C"
        assert r.canonical().startswith("C 区段容量为 3。")

    def test_再加一段接得上并复述依据(self):
        outs = _run([
            "C 区段容量 3，T1 占用 [0,5)，T2 占用 [4,8)，T3 占用 [7,9)，超容量吗",
            "再加 T4 占用 [4,6) 呢",
            "为什么",
        ])
        q2 = outs[1]["response"]
        assert q2["action"] == "explain" and q2["verdict"] == "ENTAILED"
        assert outs[1]["session"]["followed"]
        assert "T4" in q2["answer"]
        q3 = outs[2]["response"]
        assert "上一问是" in q3["answer"] and "C 区段容量为 3" in q3["answer"]

    def test_单字母区段仍然区分双字母(self):
        from tfm.nlu.utterance import read

        r = read("BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert r.section == "Section_BC"


class TestIntervalOverlapRewrite:
    def test_两段窗一起改(self):
        outs = _run([
            "T1 占用 [0,8) 和 T2 [8,10) 会不会被判成重叠",
            "那 T1 [0,8) 和 T2 [7,10) 呢",
        ])
        r1, r2 = outs[0]["response"], outs[1]["response"]
        assert r1["verdict"] == "REFUTED"
        assert r2["action"] == "explain" and r2["mode"] == "compute"
        assert r2["verdict"] == "ENTAILED"
        assert outs[1]["session"]["followed"]
        assert "重叠 1" in r2["answer"]

    def test_只改一段仍然照旧(self):
        outs = _run([
            "T1 占用 [0,8) 和 T2 [8,10) 会不会被判成重叠",
            "T2 换成 [7,10) 呢",
        ])
        r2 = outs[1]["response"]
        assert r2["verdict"] == "ENTAILED"
        assert (r2.get("compute") or {}).get("task") == "interval_overlap"

    def test_不是改写句的新问题不被吞(self):
        t = F.remember(answer("T1 占用 [0,8) 和 T2 [8,10) 会不会被判成重叠"),
                       "T1 占用 [0,8) 和 T2 [8,10) 会不会被判成重叠")
        assert t is not None
        assert F.plan("T1 占用 [0,8) 和 T2 [7,10) 会不会被判成重叠", t) is None


class TestDataRequestHandoff:
    def test_各省数据转交(self):
        r = answer("各省交通量数据能给我吗")
        assert r.action == "refuse" and r.mode == "handoff"
        assert (r.detail.get("handoff") or {}).get("kind") == "data_request"
        assert "数据集" in r.text

    def test_数据从哪来仍归元信息(self):
        r = answer("数据从哪来")
        assert r.mode == "meta"

    def test_早高峰措辞不再截成高峰会(self):
        r = answer("明天早高峰会堵吗")
        assert r.mode == "handoff"
        assert "「高峰会」" not in r.text
        assert "预测" in r.text


class TestClarifyWhy:
    def test_等待态为什么不被没收且保持等待(self):
        outs = _run([
            "AB 段最小间隔 3，T1 [0,10)，T2 [8,20)，满足最小间隔吗",
            "去掉 T2 呢",
            "为什么",
            "AB 区段上还有 T3 占用 [12,15)",
        ])
        q2 = outs[1]["response"]
        assert q2["action"] == "clarify"
        assert outs[1]["session"]["waiting"] == "other_trains"
        q3 = outs[2]["response"]
        assert "〔没收〕" not in q3["answer"]
        assert "还在等上一格" in q3["answer"]
        assert outs[2]["session"]["waiting"] == "other_trains"
        assert outs[2]["session"]["followed"] == "复述待补说明，不重判"
        q4 = outs[3]["response"]
        assert q4["action"] == "explain" and q4["verdict"] == "REFUTED"

    def test_超速等待态同理(self):
        outs = _run([
            "限速 80，T1 跑 90，超速了吗",
            "限速改成 100 呢",
            "为什么",
        ])
        assert outs[1]["session"]["waiting"] == "speed_unit"
        q3 = outs[2]["response"]
        assert "〔没收〕" not in q3["answer"]
        assert "没写单位" in q3["answer"]


class TestSpeedConvert:
    def test_kmh到ms(self):
        res = solve("90 km/h 等于多少 m/s")
        assert res.task == "speed_convert" and res.value == 25.0
        assert all(c.ok for c in verify(res))

    def test_ms到kmh(self):
        res = solve("25 m/s 换算成 km/h")
        assert res.task == "speed_convert" and res.value == 90.0
        assert all(c.ok for c in verify(res))

    def test_走答复且可复算(self):
        r = answer("90 km/h 等于多少 m/s")
        assert r.action == "explain" and r.mode == "compute" and r.verdict == "ENTAILED"
        assert "25" in r.text and "复算" in r.text
        box = (r.detail or {}).get("compute") or {}
        assert box.get("task") == "speed_convert" and box.get("all_passed") is True

    def test_同单位不硬换(self):
        res = solve("90 km/h 等于多少 km/h")
        assert res.task == "speed_convert" and res.status == "NOT_APPLICABLE"

    def test_时间换算核对不受影响(self):
        res = solve("45 秒换算成 0.75 分钟对吗")
        assert res.task == "unit_convert"