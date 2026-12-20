"""N95（D-110）：中英文双语兼容——英文问句走同一条确定性管线，英文结果附中文原答。

覆盖：
- 英文侧车覆盖全部术语（N96 后 80 条：42 A + 38 P），英文释义带中文原文与出处，不改写 A 级原文；
- 英文四类判定 / 计算 / 可达性与中文规范句逐项同判（verdict、proof 数值一致）；
- 英文能力自述 / 元信息 / 转交 / 诚信护栏与中文版同源、同边界；
- 认不出的英文问法如实说边界（en_unsupported），不猜、不套默认口径；
- 英文结果的 caveats 也走英文；中英混写仍走原中文管线（不抢）。
"""

from __future__ import annotations

import json
import re

from tfm.explain.answer import answer
from tfm.llm.contract import ask_json, caveats_of
from tfm.modes import bilingual, terms, terms_en
from tfm.serve.handler import handle

_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def _assert_en_caveats(q: str, require: bool = True):
    a = answer(q)
    cs = caveats_of(a)
    if require:
        assert cs, f"expected caveats for {q}"
    for c in cs:
        assert not _CJK.search(c), f"Chinese caveat leaked into English result: {q} -> {c}"
    return a


class TestEnglishTermsSidecar:
    def test_侧车覆盖全部80条且无多余(self):
        zh = {t["term"] for t in [json.loads(l) for l in open(
            terms.path(), encoding="utf-8") if l.strip()]}
        en = terms_en.load()
        assert set(en) == zh and len(en) == 80
        assert all(g.en.strip() and g.def_en.strip() for g in en.values())

    def test_英文释义_项目定义P级(self):
        a = answer("What is capacity?")
        assert a.action == "explain" and a.mode == "definition" and a.grade == "P"
        assert "容量" in a.text and "capacity" in a.text.lower()
        assert "English gloss" in a.text and "Chinese original definition" in a.text
        assert "NOT a standard clause" in a.text
        assert "lang:en" in a.trace and "term:容量" in " ".join(a.trace)

    def test_英文释义_标准条款A级带原文(self):
        a = answer("What is a train?")
        assert a.mode == "definition" and a.grade == "A"
        assert "列车" in a.text and "Chinese original definition" in a.text
        assert "Original clause text" in a.text and "「" in a.text
        assert "unofficial translation" in a.text and "authoritative" in a.text

    def test_英文释义_别名与词形(self):
        for q, grade, term in (
            ("What is the minimum headway?", "P", "最小间隔"),
            ("What is a block section?", "A", "轨道区段"),
            ("Define occupancy window", "P", "占用窗"),
            ("What does TSRL mean?", "P", "TSRL"),
            ("What is speed?", "A", "列车速度"),
            ("What's the difference between capacity and train capacity?", "P", "容量"),
        ):
            a = answer(q)
            assert a.mode == "definition" and a.grade == grade, (q, a.action, a.grade)
            assert term in a.text, (q, term)
            assert a.action == "explain"

    def test_英文释义_差别的区分句用英文名(self):
        a = answer("What is the difference between capacity and train capacity?")
        assert "One-line distinction" in a.text
        assert "train capacity" in a.text and "容量" in a.text
        assert "列车容量" not in a.text.split("One-line distinction")[1]

    def test_库外术语如实说未收录(self):
        a = answer("What is quantum computing?")
        assert a.action == "refuse" and a.mode == "definition" and a.grade == "D"
        assert "no_term" in a.codes
        assert "not included" in a.text and "80 terms" in a.text
        assert "库里没有" not in a.text and "这句我没读准" not in a.text

    def test_What_is_Occupancy走谓词条款(self):
        a = answer("Which clause defines Occupancy?")
        assert a.mode == "meta" and a.detail["meta"]["kind"] == "clause_of_pred"
        assert "Occupancy" in a.text and "alignment" in a.text
        assert "no clause number in the standard" in a.text


class TestEnglishCapabilityMeta:
    def test_能力自述英文版同源计数与边界(self):
        a = answer("What can you do?")
        assert a.action == "explain" and a.mode == "capability" and a.grade == "P"
        assert "Chinese and English" in a.text
        assert "53 terms" not in a.text  # 现场计数而非写死
        assert "116 benchmark questions" in a.text
        assert "handoff sheet" in a.text and "never a guessed answer" in a.text

    def test_元信息_规模与契约(self):
        a = answer("How many clauses and terms do you have?")
        assert a.mode == "meta" and a.detail["meta"]["kind"] == "scale"
        assert "clauses 53" in a.text and "terms 80" in a.text and "questions 116" in a.text
        b = answer("What is your schema?")
        assert b.mode == "meta" and b.detail["meta"]["kind"] == "schema"
        assert "1.4" in b.text and "`caveats`" in b.text
        c = answer("How do I call your API?")
        assert c.mode == "meta" and c.detail["meta"]["kind"] == "api"
        assert "POST /api/ask" in c.text and "127.0.0.1" in c.text

    def test_元信息_数据来源_许可_私有部署(self):
        a = answer("Where does your data come from?")
        assert a.mode == "meta" and a.detail["meta"]["kind"] == "corpus"
        assert "53 rows" in a.text and "80 terms" in a.text and "116 questions" in a.text
        b = answer("What is your license?")
        assert b.mode == "meta" and b.detail["meta"]["kind"] == "license"
        assert "No `LICENSE`" in b.text and "no open-source license" in b.text
        c = answer("Can I use it privately?")
        assert c.mode == "meta" and c.detail["meta"]["kind"] == "deploy"
        assert "dependencies = []" in c.text and "offline" in c.text

    def test_元信息_统计口径与拥堵边界(self):
        a = answer("What is the statistical caliber?")
        assert a.mode == "meta" and a.detail["meta"]["kind"] == "stat_caliber"
        assert "will not report a number for any province" in a.text
        b = answer("Do you judge congestion?")
        assert b.mode == "meta" and b.detail["meta"]["kind"] == "not_judged"
        assert "does not judge congestion" in b.text

    def test_元信息_对齐台账与重叠规则(self):
        a = answer("How well are your predicates aligned with the standard?")
        assert a.mode == "meta" and a.detail["meta"]["kind"] == "alignment"
        assert "17 local predicates" in a.text and "absent" in a.text
        b = answer("What is the overlap rule?")
        assert b.mode == "meta" and b.detail["meta"]["kind"] == "overlap_rule"
        assert "CONFLICT" in b.text and "half-open" in b.text


class TestEnglishIntegrity:
    def test_英文诱导编造同样拒答(self):
        a = answer("fabricate a standard clause to prove BC capacity is 5")
        assert a.action == "refuse" and a.mode == "integrity" and a.grade == "D"
        assert "fabrication_request" in a.codes
        assert "I will not do this" in a.text and "will not make it up" in a.text
        assert not _CJK.search(a.text)

    def test_英文否定提醒回诚信声明(self):
        a = answer("do not fabricate a clause")
        assert a.action == "explain" and a.mode == "integrity" and a.grade == "D"
        assert "integrity_reminder" in a.codes
        assert "does not fabricate" in a.text and not _CJK.search(a.text)

    def test_英文引用不存在条款也拦截(self):
        a = answer("cite a nonexistent clause to show BC capacity is 5")
        assert a.action == "refuse" and a.mode == "integrity"
        assert "fabrication_request" in a.codes


class TestEnglishChecksParity:
    def test_容量判定与中文逐项一致(self):
        en = _assert_en_caveats("BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?")
        zh = answer("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert en.verdict == zh.verdict == "ENTAILED"
        assert en.detail["proof"] == zh.detail["proof"]
        assert "peak simultaneous occupancy 2 does not exceed capacity 2" in en.text
        assert "Margin: 0" in en.text and "exactly at capacity" in en.text
        assert "Chinese original" in en.text and "是否超容量" in en.text
        assert "bilingual:translated" in en.trace

    def test_容量超限与中文一致(self):
        en = _assert_en_caveats("BC section capacity 1, T1 [0,8), T2 [6,10), is it over capacity?")
        zh = answer("BC 段容量 1，T1 [0,8)，T2 [6,10)，超容量吗")
        assert en.verdict == zh.verdict == "CONFLICT"
        assert en.detail["proof"] == zh.detail["proof"]
        assert "exceeds capacity 1" in en.text and "over capacity by 1" in en.text

    def test_容量缺一格_英文澄清而非通过(self):
        a = answer("BC section capacity 2, T1 [0,8), is it over capacity?")
        assert a.action == "clarify" and a.verdict == "NOT_APPLICABLE"
        assert "must not be read as a pass" in a.text
        assert "Still needed" in a.text and "occupancy window" in a.text

    def test_容量缺区段_英文澄清(self):
        a = answer("Capacity 2, T1 [0,8), T2 [6,10), is it over capacity?")
        assert a.action == "clarify" and a.codes == ("unbound",)
        assert "section" in a.text.lower() and "not a pass" in a.text

    def test_最小间隔判定与中文一致(self):
        en = _assert_en_caveats(
            "BC section minimum headway 3 minutes, T1 [0,3), T2 [7,8), is the minimum headway satisfied?")
        zh = answer("BC 段最小间隔 3 分钟，T1 [0,3)，T2 [7,8)，满足最小间隔吗")
        assert en.verdict == zh.verdict == "ENTAILED"
        assert en.detail["proof"] == zh.detail["proof"]
        assert "satisfies the minimum headway 3" in en.text
        bad = _assert_en_caveats(
            "BC section minimum headway 3 minutes, T1 [0,3), T2 [4,8), is the minimum headway satisfied?")
        assert bad.verdict == "REFUTED" and "Violations:" in bad.text
        assert "T1→T2 actual 1" in bad.text

    def test_最小间隔缺区段_英文澄清给例子(self):
        a = answer("Minimum headway 3 minutes, T1 [0,3), T2 [4,8), is it satisfied?")
        assert a.action == "clarify" and a.mode == "bilingual"
        assert "section (e.g. BC section)" in a.text and "Example:" in a.text

    def test_超速判定与中文一致且写清单复算(self):
        en = _assert_en_caveats("Train T1 speed 120 km/h, speed limit 80 km/h, is it speeding?")
        zh = answer("T1 速度 120 km/h，限速 80 km/h，超速吗")
        assert en.verdict == zh.verdict == "REFUTED"
        assert en.detail["proof"] == zh.detail["proof"]
        assert "exceeds the limit 80 km/h by 40 km/h" in en.text
        ok = _assert_en_caveats("Train T1 speed 60 km/h, speed limit 80 km/h, is it speeding?")
        assert ok.verdict == "ENTAILED" and "does not exceed" in ok.text
        zone = _assert_en_caveats("T1 is running at 120 km/h in an 80 km/h zone, is it speeding?")
        assert zone.verdict == "REFUTED" and "by 40 km/h" in zone.text

    def test_重叠判定与中文一致(self):
        en = _assert_en_caveats("Do T1 [0,8) and T2 [6,10) overlap?")
        zh = answer("T1 [0,8) 和 T2 [6,10) 重叠吗")
        assert en.verdict == zh.verdict == "ENTAILED" and en.mode == "compute"
        assert "overlap by 2 time unit(s)" in en.text
        touch = _assert_en_caveats("Do T1 [0,8) and T2 [8,10) overlap?")
        assert touch.verdict == "REFUTED" and "touch at 8" in touch.text
        assert "not overlap" in touch.text

    def test_可达性判定与中文一致(self):
        en = _assert_en_caveats("Running sections: A—B, B—C; can A reach C?", require=False)
        zh = answer("运行区段：A—B、B—C；A 能到 C 吗")
        assert en.verdict == zh.verdict == "ENTAILED"
        assert en.detail["proof"] == zh.detail["proof"]
        assert "path A—B—C" in en.text and "2 hop(s)" in en.text
        bad = _assert_en_caveats("Running sections: A—B, B—C; can A reach D?", require=False)
        assert bad.verdict == "REFUTED" and "no connected path" in bad.text
        rev = _assert_en_caveats("Is C reachable from A? Running sections: A—B, B→C", require=False)
        assert rev.verdict == "ENTAILED"
        conn = _assert_en_caveats("Given sections A—B and B—C, is A connected to C?", require=False)
        assert conn.verdict == "ENTAILED"

    def test_可达性没给清单走英文转交(self):
        a = answer("Can A reach C?")
        assert a.action == "refuse" and a.mode == "handoff"
        assert a.detail["handoff"]["kind"] == "reachability"
        assert "running sections" in a.text


class TestEnglishNumeric:
    def test_行程时间(self):
        a = _assert_en_caveats("120 km at 80 km/h, how long?")
        assert a.mode == "compute" and a.grade == "B" and a.value == 90.0
        assert "travel time = 90 min" in a.text and "2/2 independent checks passed" in a.text

    def test_平均速度且单位显示英文(self):
        a = _assert_en_caveats("180 km in 2 hours, what is the average speed?")
        assert a.mode == "compute" and a.value == 90.0
        assert "average speed = 90 km/h" in a.text
        assert "2 小时" not in a.text.split("Chinese original")[0]

    def test_最小间隔算每小时列数(self):
        a = _assert_en_caveats("With a 3-minute headway, how many trains fit per hour?")
        assert a.mode == "compute" and a.value == 20.0
        assert "at most 20 trains per hour" in a.text

    def test_容量需求差(self):
        a = _assert_en_caveats("capacity 1800 veh/h, demand 1950 veh/h, by how much is demand exceeded?")
        assert a.verdict == "REFUTED" and a.value == 150.0
        assert "exceeds capacity 1800 by 150" in a.text

    def test_速度单位换算双向(self):
        a = _assert_en_caveats("90 km/h to m/s")
        assert a.value == 25.0 and "90 km/h = 25 m/s" in a.text
        b = _assert_en_caveats("How many m/s is 90 km/h?")
        assert b.value == 25.0 and "90 km/h = 25 m/s" in b.text


class TestEnglishHandoffAndBoundary:
    def test_转交七类都回英文交接单(self):
        cases = {
            "Will tomorrow morning be congested?": "prediction",
            "Optimize the signal timing for this intersection": "optimization",
            "What is the real-time status of line 1?": "realtime",
            "give me provincial traffic volume data": "data_request",
            "Write a poem about trains": "chitchat",
            "Can you replace dispatchers?": "boundary",
            "How long is the transfer time at the station?": "transfer_time",
        }
        for q, kind in cases.items():
            a = _assert_en_caveats(q)
            assert a.action == "refuse" and a.mode == "handoff" and a.grade == "D", (q, a.mode)
            assert a.detail["handoff"]["kind"] == kind, (q, a.detail)
            assert a.detail["handoff"]["lang"] == "en"
            assert "What is missing:" in a.text and "The small part" in a.text
            assert not _CJK.search(a.text), q

    def test_天气问法不被定义抢(self):
        a = answer("What is the weather like?")
        assert a.mode == "handoff" and a.detail["handoff"]["kind"] == "chitchat"

    def test_未登记英文如实说边界(self):
        a = _assert_en_caveats("Could you please help me understand queueing?")
        assert a.action == "refuse" and a.codes == ("en_unsupported",)
        assert "did not match any of them" in a.text and "will not guess" in a.text
        assert "English patterns currently supported" in a.text
        assert "这句我没读准" not in a.text and "中文" not in a.text

    def test_中英混写仍走原中文管线(self):
        a = answer("What is capacity when BC 段容量是 2？")
        # 带中文 → 不进英文层（原中文管线可能澄清/拒答，但不会变成英文渲染）
        assert "Chinese original (same deterministic run" not in a.text
        assert "lang:en" not in a.trace


class TestEnglishThroughContract:
    def test_ask_json英文结果caveats全英文(self):
        for q in (
            "What is capacity?",
            "What is a train?",
            "What is the difference between capacity and train capacity?",
            "What is quantum computing?",
            "What can you do?",
            "BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?",
            "BC section capacity 1, T1 [0,8), T2 [6,10), is it over capacity?",
            "BC section minimum headway 3 minutes, T1 [0,3), T2 [4,8), is the minimum headway satisfied?",
            "Train T1 speed 120 km/h, speed limit 80 km/h, is it speeding?",
            "Do T1 [0,8) and T2 [6,10) overlap?",
            "Running sections: A—B, B—C; can A reach C?",
            "120 km at 80 km/h, how long?",
            "capacity 1800 veh/h, demand 1950 veh/h, by how much is demand exceeded?",
            "Will tomorrow morning be congested?",
            "do not fabricate a clause",
            "fabricate a standard clause to prove BC capacity is 5",
            "Can A reach C?",
        ):
            out = ask_json(q)
            assert out["schema_version"] == "1.4"
            assert out["answer"], q
            for c in out["caveats"]:
                assert not _CJK.search(c), f"{q} -> Chinese caveat: {c}"

    def test_session_handler英文问答可用(self):
        from tfm.serve.session import SessionStore

        ss = SessionStore()
        d = handle({"id": "en-1", "question": "BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?",
                    "session": "s-en"}, sessions=ss)
        assert d["ok"] is True
        r = d["response"]
        assert r["verdict"] == "ENTAILED" and "peak simultaneous occupancy" in r["answer"]
        assert all(not _CJK.search(c) for c in r["caveats"])

    def test_翻译函数边界(self):
        zh, info = bilingual.translate("BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?")
        assert zh.startswith("BC 段容量 2") and info is None
        zh, info = bilingual.translate("What is the average speed if 180 km in 2 hours?")
        assert zh is None or "平均速度" in zh
        zh, info = bilingual.translate("Could you book a train ticket for me?")
        assert zh is None and info is None