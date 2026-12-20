"""N98（D-113）：英文数值题缺参数澄清与补数 + 修中文「速度被当距离」。

覆盖：
- 英文行程时间 / 平均速度 / 每小时能力 / 通行能力与需求，缺一项时回英文 clarify
  （不猜值、不落 en_unsupported），用户下一句用英文补带单位的数即可收敛；
- 英文最小间隔判定缺间隔值时也回 clarify，补数后若还缺窗口继续按 N97 方式补窗；
- 补数不写裸数（不收无单位数字）；词不达意、取消仍按 N97 规则处理；
- 一个量都没给的「What is the travel duration?」「shortfall between capacity and demand」
  不被劫持成数值题；容量判定题不被 `capacity_demand` 误抢；
- 修中文 `numeric/tasks.py` 的 `_DIST_RE`：`速度 80 km/h，要跑多久` 不再把 `80 km/h`
  当距离算出 60 分钟，改为澄清缺距离；中文会话补 `120 km` 能收敛并继续追问。
"""

from __future__ import annotations

import pytest

from tfm.explain import answer
from tfm.modes import bilingual
from tfm.nlu import followup as F
from tfm.serve.request import Request
from tfm.serve.session import SessionStore


def _session(*qs: str):
    ss = SessionStore()
    out = []
    for q in qs:
        r = ss.step(Request(question=q, session="s"), None)
        out.append((r["response"], r["session"]))
    return out


def _value(resp):
    box = resp.get("compute") or {}
    return box.get("value")


class TestTranslateMissingInfo:
    @pytest.mark.parametrize("q,kind,missing_part", [
        ("At 80 km/h, what is the travel duration?", "travel time", "distance"),
        ("120 km, how long?", "travel time", "speed"),
        ("120 km, what is the travel duration?", "travel time", "speed"),
        ("How long does 120 km take?", "travel time", "speed"),
        ("2 hours, what is the average speed?", "average speed", "distance"),
        ("120 km, what is the average speed?", "average speed", "time"),
        ("minimum headway, how many trains per hour?", "hourly throughput", "minimum headway"),
        ("How many trains per hour?", "hourly throughput", "minimum headway"),
        ("capacity 1800 veh/h, by how much is demand exceeded?", "capacity versus demand", "demand"),
        ("demand 1950 veh/h, what is the shortfall?", "capacity versus demand", "capacity"),
        ("capacity 1800 veh/h, what is the shortfall?", "capacity versus demand", "demand"),
    ])
    def test_缺一项能给英文澄清信息(self, q, kind, missing_part):
        zh, info = bilingual.translate(q)
        assert zh is None and info is not None
        assert info["kind"] == kind and info["verb"] == "compute"
        assert len(info["missing"]) == 1 and missing_part in info["missing"][0].lower()

    @pytest.mark.parametrize("q", [
        "What is the travel duration?",
        "What is the average speed?",
        "what is the shortfall between capacity and demand?",
        "How long is the transfer time at the station?",
        "How long does the transfer take?",
    ])
    def test_一个量都没给时不抢成数值题(self, q):
        zh, info = bilingual.translate(q)
        assert zh is None and info is None, q

    def test_英文容量判定不被容量需求抢(self):
        q = "BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?"
        zh, info = bilingual.translate(q)
        assert info is None and zh is not None
        a = answer(q)
        assert a.verdict == "ENTAILED" and a.detail["proof"]["peak"] == 2

    def test_英文最小间隔判定旧行为不变(self):
        a = answer("BC section minimum headway 3 minutes, T1 [0,3), T2 [7,8), "
                   "is the minimum headway satisfied?")
        assert a.verdict == "ENTAILED" and "satisfies the minimum headway 3" in a.text

    def test_英文最小间隔缺值先澄清(self):
        a = answer("BC section, is the minimum headway satisfied?")
        assert a.action == "clarify" and a.verdict == "NOT_APPLICABLE"
        assert a.mode == "bilingual"
        assert "minimum separation" in a.text and "not a pass" in a.text


class TestEnglishClarifyAnswer:
    def test_英文计算澄清不是结论(self):
        a = answer("At 80 km/h, what is the travel duration?")
        assert a.action == "clarify" and a.verdict == "NOT_APPLICABLE"
        assert a.mode == "bilingual" and a.codes == ("unbound",)
        assert a.value is None
        assert "distance (e.g. 120 km)" in a.text
        assert "Example: At 80 km/h, 120 km, what is the travel duration?" in a.text
        assert "not a pass" in a.text
        assert "a question about travel time" in a.text

    def test_缺速度时给速度例子(self):
        a = answer("120 km, how long?")
        assert a.action == "clarify" and a.verdict == "NOT_APPLICABLE"
        assert "speed (e.g. 80 km/h)" in a.text
        assert "Example: At 80 km/h, 120 km, what is the travel duration?" in a.text

    def test_能力自述元信息仍优先(self):
        a = answer("What can you do?")
        assert a.mode == "capability" and a.verdict is None

    def test_转移时间转交仍优先(self):
        a = answer("How long is the transfer time at the station?")
        assert a.mode == "handoff"


class TestEnglishNumericSupply:
    def test_缺距离补数后算出90(self):
        (r1, s1), (r2, s2), (r3, s3), (r4, s4) = _session(
            "At 80 km/h, what is the travel duration?",
            "120 km",
            "Why?",
            "What if the speed is 100 km/h?")
        assert r1["action"] == "clarify" and s1["waiting"].startswith("distance")
        assert r2["verdict"] == "ENTAILED" and _value(r2) == 90.0
        assert s2["waiting"] is None and "Supplied distance" in s2["followed"]
        assert "120 km" in s2["question"]
        assert r3["verdict"] == "ENTAILED" and "Original answer follows" in r3["answer"]
        assert _value(r4) == 72.0 and "Change speed to 100 km/h" in s4["followed"]

    def test_缺速度裸数被拒收_带单位补上算出90(self):
        (r1, s1), (r2, s2), (r3, s3) = _session(
            "120 km, how long?",
            "80",
            "80 km/h")
        assert r1["action"] == "clarify" and s1["waiting"].startswith("speed")
        assert "[Not accepted]" in r2["answer"] and "80 km/h" in r2["answer"]
        assert s2["waiting"].startswith("speed")
        assert r3["verdict"] == "ENTAILED" and _value(r3) == 90.0
        assert s3["waiting"] is None

    def test_缺速度给距离单位也被拒收(self):
        (r1, _s1), (r2, s2), (r3, _s3) = _session(
            "120 km, how long?",
            "120 km",
            "80 km/h")
        assert r1["action"] == "clarify"
        assert "[Not accepted]" in r2["answer"] and s2["waiting"].startswith("speed")
        assert r3["verdict"] == "ENTAILED" and _value(r3) == 90.0

    def test_平均速度缺用时补小时(self):
        (r1, s1), (r2, s2), (r3, s3) = _session(
            "120 km, what is the average speed?",
            "2 hours",
            "What if the distance is 240 km?")
        assert r1["action"] == "clarify" and s1["waiting"].startswith("time")
        assert r2["verdict"] == "ENTAILED" and _value(r2) == 60.0
        assert "Supplied time" in s2["followed"]
        assert _value(r3) == 120.0 and "Change distance to 240 km" in s3["followed"]

    def test_平均速度缺距离补公里(self):
        (r1, s1), (r2, s2) = _session(
            "2 hours, what is the average speed?",
            "180 km")
        assert r1["action"] == "clarify" and s1["waiting"].startswith("distance")
        assert r2["verdict"] == "ENTAILED" and _value(r2) == 90.0

    def test_平均速度补分钟(self):
        (r1, _s1), (r2, _s2) = _session(
            "120 km, what is the average speed?",
            "90 minutes")
        assert r1["action"] == "clarify" and r2["verdict"] == "ENTAILED"
        assert _value(r2) == 80.0

    def test_每小时能力缺间隔补3分钟(self):
        (r1, s1), (r2, s2), (r3, s3) = _session(
            "How many trains per hour?",
            "3 minutes",
            "What if the headway is 4 minutes?")
        assert r1["action"] == "clarify" and "minimum headway" in s1["waiting"]
        assert r2["verdict"] == "ENTAILED" and _value(r2) == 20.0
        assert "Supplied minimum separation" in s2["followed"]
        assert _value(r3) == 15.0 and "Change minimum headway to 4 minutes" in s3["followed"]

    def test_最小间隔判定缺值补数后继续补窗(self):
        (r1, s1), (r2, s2), (r3, s3) = _session(
            "BC section, is the minimum headway satisfied?",
            "3 minutes",
            "T1 [0,3), T2 [7,8)")
        assert r1["action"] == "clarify" and s1["waiting"].startswith("minimum separation")
        assert r2["action"] == "clarify" and s2["waiting"] == "window_fix"
        assert "Supplied minimum separation" in s2["followed"]
        assert r3["verdict"] == "ENTAILED" and s3["waiting"] is None

    def test_容量需求缺需求补流量(self):
        (r1, s1), (r2, s2) = _session(
            "capacity 1800 veh/h, by how much is demand exceeded?",
            "1950 veh/h")
        assert r1["action"] == "clarify" and "demand value" in s1["waiting"]
        assert r2["verdict"] == "REFUTED" and _value(r2) == 150.0
        assert "Supplied demand" in s2["followed"]

    def test_容量需求缺容量补流量(self):
        (r1, s1), (r2, s2) = _session(
            "demand 1950 veh/h, what is the shortfall?",
            "capacity 1800 veh/h")
        assert r1["action"] == "clarify" and "capacity value" in s1["waiting"]
        assert r2["verdict"] == "REFUTED" and _value(r2) == 150.0

    def test_缺需求只给裸数被拒收(self):
        (r1, _s1), (r2, s2), (r3, s3) = _session(
            "capacity 1800 veh/h, what is the shortfall?",
            "1950",
            "1950 veh/h")
        assert r1["action"] == "clarify"
        assert "[Not accepted]" in r2["answer"] and "flow unit" in r2["answer"]
        assert "demand value" in s2["waiting"]
        assert r3["verdict"] == "REFUTED" and _value(r3) == 150.0

    def test_缺需求给容量关键字也不收(self):
        (r1, _s1), (r2, s2), (r3, _s3) = _session(
            "capacity 1800 veh/h, what is the shortfall?",
            "capacity 1800 veh/h",
            "demand 1950 veh/h")
        assert r1["action"] == "clarify"
        assert "[Not accepted]" in r2["answer"] and "mentioned capacity" in r2["answer"]
        assert "demand value" in s2["waiting"]
        assert r3["verdict"] == "REFUTED" and _value(r3) == 150.0

    def test_缺需求直接给带单位流量也收(self):
        (r1, _s1), (r2, s2) = _session(
            "capacity 1800 veh/h, what is the shortfall?",
            "1950 veh/h")
        assert r1["action"] == "clarify"
        assert r2["verdict"] == "REFUTED" and _value(r2) == 150.0
        assert "Supplied demand" in s2["followed"]

    def test_英文计算澄清可取消(self):
        (r1, s1), (r2, s2) = _session(
            "120 km, how long?",
            "cancel")
        assert r1["action"] == "clarify"
        assert s2["waiting"] is None and "[Cancelled]" in r2["answer"]

    def test_英文补数仍能接为什么_且turn是计算题(self):
        (r1, _s1), (r2, s2) = _session("At 80 km/h, what is the travel duration?", "120 km")
        assert r2["verdict"] == "ENTAILED" and _value(r2) == 90.0
        t = F.remember(answer("At 80 km/h, 120 km, what is the travel duration?"),
                       "At 80 km/h, 120 km, what is the travel duration?")
        assert t is not None and t.is_compute and t.task == "travel_time"


class TestChineseDistanceFix:
    @pytest.mark.parametrize("q", [
        "速度 80 km/h，要跑多久",
        "速度 80 公里每小时，要跑多久",
        "速度 80 千米每小时，要跑多久",
        "80 km/h，要跑多久",
    ])
    def test_速度不再被当成距离(self, q):
        a = answer(q)
        assert a.action == "clarify" and a.verdict == "NOT_APPLICABLE"
        assert a.value is None and a.mode == "compute"
        inputs = a.detail["compute"]["inputs"]
        assert inputs["missing"] == ["距离"]
        assert "还差距离" in a.text

    def test_速度题问平均速度也不再误读(self):
        a = answer("速度 80 km/h，平均速度是多少")
        assert a.action == "clarify" and a.value is None
        assert a.detail["compute"]["inputs"]["reason"] == "缺距离"

    def test_只给距离仍澄清缺速度(self):
        a = answer("距离 120 公里，要跑多久")
        assert a.action == "clarify" and a.value is None
        assert a.detail["compute"]["inputs"]["missing"] == ["速度"]

    def test_正常中英文计算不回归(self):
        zh = answer("120 km 跑 80 km/h 要多久")
        assert zh.verdict == "ENTAILED" and zh.value == 90.0
        zh2 = answer("T1 从 A 到 B 距离 120 km，速度 80 km/h，需要多长时间")
        assert zh2.verdict == "ENTAILED" and zh2.value == 90.0
        en = answer("120 km at 80 km/h, how long?")
        assert en.verdict == "ENTAILED" and _value({"compute": en.detail.get("compute")}) == 90.0

    def test_中文会话补距离并继续追问(self):
        outs = _session("速度 80 km/h，要跑多久", "120 km", "换成 100 公里每小时 呢")
        r1, s1 = outs[0]
        r2, s2 = outs[1]
        r3, s3 = outs[2]
        assert r1["action"] == "clarify" and s1["waiting"] == "距离"
        assert r2["action"] == "explain" and r2["verdict"] == "ENTAILED"
        box = r2.get("compute") or {}
        assert box.get("value") == 90.0
        assert s2["waiting"] is None
        box3 = r3.get("compute") or {}
        assert box3.get("value") == 72.0
        assert "100 公里每小时" in s3["question"] and s3["question"].startswith("速度 100")

    def test_中文只给速度追问带公里每小时不被当距离(self):
        a = answer("速度 80 km/h，要跑多久")
        t = F.remember(a, "速度 80 km/h，要跑多久")
        p = F.plan("换成 100 公里每小时 呢", None)  # 无上文不接
        assert p is None
        # 有上文（补距离后的计算 Turn）由会话测；这里直接验证距离正则不吞速度
        zh = answer("速度 80 km/h，要跑多久")
        assert zh.value is None