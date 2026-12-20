"""N96（D-111）：扩展双语词汇表——术语同义词、问句槽位词、定义/元信息/转交说法。

覆盖：
- 英文同义词表 `data/terms/terms_en_aliases.jsonl`：每条术语可被多种英文说法查到，别名不撞车；
- 问句词汇表 `data/lexicon/en_vocabulary.jsonl`：判定/计算按槽位词识别同义说法，仍走同一条中文规范句与确定性管线；
- 术语表 72→80：新增 8 条 P 级项目操作性定义（限速/站台/车厢/停站时间/发车间隔/旅行时间/平均速度/换乘时间），A 级恒 42；
- 英文定义句式、元信息/能力/转交 cue 扩展；不增加任何推理规则或新承诺。
"""

from __future__ import annotations

import json
import re
from collections import defaultdict

from tfm.explain.answer import answer
from tfm.llm.contract import caveats_of
from tfm.modes import bilingual, lexicon_en, terms, terms_en

_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")

_NEW_TERMS = {
    "限速": "speed limit", "站台": "platform", "车厢": "carriage", "停站时间": "dwell time",
    "发车间隔": "departure headway", "旅行时间": "travel time", "平均速度": "average speed",
    "换乘时间": "transfer time",
}


def _rows(rel: str) -> list[dict]:
    return [json.loads(l) for l in (terms.path().parent / rel).read_text(
        encoding="utf-8").splitlines() if l.strip()]


class TestGlossaryExpansion:
    def test_术语表扩到80_A级恒42_P级38(self):
        rows = _rows("terms.jsonl")
        assert len(rows) == 80
        assert sum(1 for r in rows if r["source"]["kind"] == "clause") == 42
        assert sum(1 for r in rows if r["source"]["kind"] == "project") == 38

    def test_新增八条全是项目定义且有英文侧车(self):
        by = {r["term"]: r for r in _rows("terms.jsonl")}
        en = terms_en.load()
        for zh, en_name in _NEW_TERMS.items():
            assert zh in by, zh
            assert by[zh]["source"]["kind"] == "project"
            assert "项目定义" in by[zh]["source"]["ref"]
            assert zh in en and en[zh].en == en_name
            assert by[zh]["note"] and en[zh].note_en

    def test_发车间隔不再被最小间隔别名抢走(self):
        t = terms.exact("发车间隔")
        assert t is not None and t.term == "发车间隔"
        assert "发车间隔" not in (terms.exact("最小间隔").aliases if terms.exact("最小间隔") else ())
        a = answer("发车间隔是什么")
        assert a.action == "explain" and a.mode == "definition" and a.grade == "P"
        assert a.text.startswith("发车间隔")
        b = answer("最小间隔是什么")
        assert b.text.startswith("最小间隔")

    def test_新术语英文定义与边界(self):
        for q, term, grade in (
            ("What is a platform?", "站台", "P"),
            ("What is a carriage?", "车厢", "P"),
            ("What is dwell time?", "停站时间", "P"),
            ("What is departure headway?", "发车间隔", "P"),
            ("What is travel time?", "旅行时间", "P"),
            ("What is average speed?", "平均速度", "P"),
            ("What is transfer time?", "换乘时间", "P"),
            ("What is speed limit?", "限速", "P"),
        ):
            a = answer(q)
            assert a.mode == "definition" and a.grade == grade, (q, a.action, a.grade)
            assert term in a.text and "NOT a standard clause" in a.text, q


class TestAliasTable:
    def test_别名文件合法且不撞车(self):
        aliases = terms_en.load_aliases()
        assert len(aliases) >= 200
        valid_terms = {t.term for t in terms.load()}
        seen: dict[str, set[str]] = defaultdict(set)
        for alias, term in aliases:
            assert alias.strip(), "empty alias"
            assert term in valid_terms, (alias, term)
            seen[alias.strip().lower()].add(term)
        conflict = {k: v for k, v in seen.items() if len(v) > 1}
        assert not conflict, conflict

    def test_别名与已有英文正名不冲突(self):
        glosses = terms_en.load()
        canonical = {}
        for zh, g in glosses.items():
            canonical.setdefault(terms_en._norm_en(g.en), set()).add(zh)
        for alias, term in terms_en.load_aliases():
            key = terms_en._norm_en(alias)
            if key in canonical:
                assert canonical[key] == {term}, f"alias {alias!r}: {canonical[key]} vs {term}"

    def test_英文同义说法能查到同一条目(self):
        for q, term in (
            ("What is a subway?", "地铁"),
            ("What is a bullet train?", "高速列车"),
            ("What is right of way?", "通行优先级"),
            ("What is calibre?", "口径"),
            ("What is speeding?", "超速"),
            ("What is an occupancy period?", "占用窗"),
            ("What is spare capacity?", "余量"),
            ("What is degree of saturation?", "饱和度"),
            ("What is a train route?", "进路"),
            ("What is a control center?", "运营控制中心"),
            ("What is the traffic semantic representation language?", "TSRL"),
            ("What is a track switch?", "道岔"),
            ("What is light rail transit?", "轻轨"),
            ("What is a scheduled timetable?", "计划运行图"),
            ("What is multimodal transportation?", "多式联运"),
            ("What is an interchange?", "换乘"),
            ("What is a railway station?", "车站"),
            ("What is volume-to-capacity ratio?", "饱和度"),
        ):
            a = answer(q)
            assert a.mode == "definition" and a.action == "explain", (q, a.action, a.text[:80])
            assert term in a.text, (q, term, a.text.splitlines()[0])

    def test_新术语同义说法(self):
        for q, term in (
            ("What is the posted speed limit?", "限速"),
            ("What is a station platform?", "站台"),
            ("What is a coach?", "车厢"),
            ("What is station dwell time?", "停站时间"),
            ("What is a departure interval?", "发车间隔"),
            ("What is journey time?", "旅行时间"),
            ("What is mean speed?", "平均速度"),
            ("What is transfer duration?", "换乘时间"),
        ):
            a = answer(q)
            assert a.mode == "definition" and term in a.text, (q, a.text.splitlines()[0])


class TestDefinitionPatterns:
    def test_更多英文定义句式(self):
        for q, term in (
            ("What is meant by minimum separation?", "最小间隔"),
            ("Can you define a block section?", "轨道区段"),
            ("Could you please define the term occupancy window?", "占用窗"),
            ("What does TSRL stand for?", "TSRL"),
            ("Explain what capacity means", "容量"),
            ("Tell me the definition of occupancy window", "占用窗"),
            ("What is minimum headway meaning?", "最小间隔"),
            ("Give me the meaning of headway", "车头时距"),
        ):
            a = answer(q)
            assert a.mode == "definition" and a.action == "explain", (q, a.action, a.text[:80])
            assert term in a.text, (q, term)

    def test_更多英文辨析句式(self):
        for q in (
            "How does capacity differ from train capacity?",
            "Distinction between capacity and passenger capacity",
            "Compare headway and minimum headway",
            "Contrast capacity with demand",
        ):
            a = answer(q)
            assert a.mode == "definition" and a.action == "explain", (q, a.action)
            assert "difference" in a.text.lower() or "definitions" in a.text

    def test_This_不误抢术语释义(self):
        a = answer("What is this occupancy window?")
        assert a.mode == "definition" and "占用窗" in a.text
        assert "three kinds of questions" not in a.text


class TestCheckVocabulary:
    def test_容量判定同义说法(self):
        cases = (
            "BC track segment capacity limit 2, T1 occupies [0,8), T2 uses [6,10), does it exceed capacity?",
            "BC zone cap 2, T1 from 0 to 8, T2 from 6 to 10, is it within capacity?",
            "Track section BC has a capacity of 2; do T1 [0,8) and T2 [6,10) fit?",
            "BC section capacity is at most 2, T1 occupies 0-8, T2 occupies 6-10, is it over capacity?",
            "Capacity of track section BC is 1, T1 [0,8), T2 [6,10), is the capacity violated?",
        )
        for q in cases:
            a = answer(q)
            assert a.action == "explain" and a.verdict in ("ENTAILED", "CONFLICT"), (q, a.action, a.verdict)
            assert all(not _CJK.search(c) for c in caveats_of(a)), q
        assert answer(cases[0]).verdict == "ENTAILED"
        assert answer(cases[4]).verdict == "CONFLICT"
        # 与中文原句逐项一致
        en = answer(cases[0])
        zh = answer("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert en.detail["proof"] == zh.detail["proof"]

    def test_间隔判定同义说法(self):
        cases = (
            "BC section minimum separation 3 minutes, T1 [0,3), T2 [7,8), does it comply with the headway requirement?",
            "BC section safety headway 3 minutes, T1 [0,3), T2 [7,8), does it meet the minimum spacing?",
            "BC section gap 3 minutes, T1 [0,3), T2 [4,8), is the separation sufficient?",
        )
        assert answer(cases[0]).verdict == "ENTAILED"
        assert answer(cases[1]).verdict == "ENTAILED"
        bad = answer(cases[2])
        assert bad.verdict == "REFUTED" and "Violations:" in bad.text

    def test_超速判定同义说法(self):
        cases = (
            "Train T1 is traveling at 120 km/h, the speed limit is 80 km/h, is it over the limit?",
            "T1 is running at 120 kph in an 80 km/h speed zone, is it speeding?",
            "Train T1 runs at 120 km/h where the limit is 80 km/h, is it too fast?",
            "T1 speed is 120 km/h, posted speed limit 80 km/h, does it comply with the speed limit?",
        )
        for q in cases:
            a = answer(q)
            assert a.verdict == "REFUTED", (q, a.verdict)
            assert "by 40 km/h" in a.text
        ok = answer("Train T1 is running at 60 km/h in an 80 km/h speed zone, is it too fast?")
        assert ok.verdict == "ENTAILED"

    def test_重叠与可达性同义说法(self):
        ov = answer("Do T1 [0,8) and T2 [6,10) intersect?")
        assert ov.mode == "compute" and ov.verdict == "ENTAILED"
        for q in (
            "Running sections are A-B and B-C; is there a path from A to C?",
            "The sections are A-B, B-C; can A get to C?",
            "Is there a way from A to C? Available sections: A-B, B-C",
            "Does a route exist from A to C? Network edges: A-B, B-C",
            "route from A to C; running sections: A-B, B-C",
        ):
            a = answer(q)
            assert a.verdict == "ENTAILED" and "path A—B—C" in a.text, (q, a.verdict, a.text[:80])
        # 「Is/Can A be reached from B」方向是 B→A：C→A 路径 C—B—A
        rev = answer("Can A be reached from C? Running sections: A-B, B-C")
        assert rev.verdict == "ENTAILED" and "path C—B—A" in rev.text


class TestNumericVocabulary:
    def test_计算题同义说法(self):
        cases = (
            ("120 km at 80 km/h, what is the travel duration?", "travel time = 90 min"),
            ("180 km in 2 hours, how fast was the train on average?", "average speed = 90 km/h"),
            ("With a 3-minute headway, what is the hourly throughput?", "at most 20 trains per hour"),
        )
        for q, expect in cases:
            a = answer(q)
            assert a.mode == "compute" and expect in a.text, (q, a.text[:120])

    def test_差值与单位换算同义说法(self):
        a = answer("capacity 1800 veh/h, demand 1950 veh/h, what is the shortfall?")
        assert a.verdict == "REFUTED" and a.value == 150.0
        for q in ("90 kph to m/s", "How many m/s are in 90 kph?", "Convert 90 kilometres per hour to metres per second"):
            b = answer(q)
            assert b.mode == "compute" and b.value == 25.0, (q, b.value)


class TestMetaCapabilityHandoffVocabulary:
    def test_元信息同义问法(self):
        cases = (
            ("What is your output format?", "schema"),
            ("Can I reuse this code?", "license"),
            ("Does it work without internet?", "deploy"),
            ("What data do you have?", "corpus"),
            ("Where is your knowledge from?", "corpus"),
            ("How big is your knowledge base?", "scale"),
            ("Does a touching endpoint count as overlap?", "overlap_rule"),
            ("What is the statistical standard?", "stat_caliber"),
            ("How well aligned are you with the standard?", "alignment"),
        )
        for q, kind in cases:
            a = answer(q)
            assert a.mode == "meta" and a.detail["meta"]["kind"] == kind, (q, a.mode, a.detail)

    def test_能力自述同义问法(self):
        for q in ("What can't you do?", "How does it work?", "How does this system work?",
                  "What are you capable of?", "Help me get started", "What is your purpose?"):
            a = answer(q)
            assert a.mode == "capability" and "three kinds of questions" in a.text, (q, a.mode)

    def test_转交八类扩展说法(self):
        cases = {
            "Can you predict delay?": "prediction",
            "What is the ETA of train T1?": "prediction",
            "Will the train be delayed tomorrow?": "prediction",
            "How should we allocate capacity?": "optimization",
            "Can you optimize the timetable?": "optimization",
            "What is the current delay on line 1?": "realtime",
            "What is the live occupancy of line 2?": "realtime",
            "Can I get provincial traffic statistics?": "data_request",
            "Share traffic records with me": "data_request",
            "Write me an email about trains": "chitchat",
            "Who won the game?": "chitchat",
            "Can you replace a dispatcher?": "boundary",
            "Will AI replace dispatchers?": "boundary",
            "How long does the transfer take?": "transfer_time",
            "Time to transfer between platforms?": "transfer_time",
        }
        for q, kind in cases.items():
            a = answer(q)
            assert a.action == "refuse" and a.mode == "handoff", (q, a.mode, a.action)
            assert a.detail["handoff"]["kind"] == kind, (q, a.detail["handoff"]["kind"])
            assert all(not _CJK.search(c) for c in caveats_of(a)), q

    def test_未登记仍不猜(self):
        a = answer("Could you please explain queueing theory in detail?")
        assert a.codes == ("en_unsupported",) and a.action == "refuse"


class TestLexiconData:
    def test_词汇表槽位与词条非空(self):
        required = {
            "section_noun", "capacity", "demand", "headway", "speed", "limit", "window_verb",
            "overlap_verb", "reach_verb", "edge_noun", "travel_time_ask", "avg_speed_ask",
            "hourly_output", "capacity_verb", "gap_verb", "speed_verb",
        }
        data = lexicon_en.load()
        assert required <= set(data)
        for slot, words in data.items():
            assert len(words) >= 4, (slot, len(words))
            assert all(w == w.lower().strip() and w for w in words)

    def test_同一说法不跨槽位双关(self):
        data = lexicon_en.load()
        owner: dict[str, str] = {}
        for slot, words in data.items():
            for w in words:
                assert w not in owner, f"{w!r} in both {owner.get(w)} and {slot}"
                owner[w] = slot

    def test_交替按最长优先且整词命中(self):
        words = lexicon_en.words("capacity")
        assert words[0] == "capacity constraint"  # 最长优先，避免 capacity 抢先
        assert lexicon_en.has("capacity", "Check the capacity limit")
        assert not lexicon_en.has("capacity", "capacities")
        assert bilingual.translate("BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?")[0]
        assert bilingual.translate("Could you book a train ticket for me?") == (None, None)