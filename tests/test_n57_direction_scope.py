"""N57（D-72）：口径能从题面说出来。

N20 把「按方向计」做成了 `direction_aware=True`，但只有**程序调用者**能给：
自然语言入口 `_kb_check` 从来没传过这个开关。于是「BC 区段容量 2，按方向计」
和「BC 区段容量 2」得到一模一样的结论——用户在题面里说的话不算数。

本文件钉四件事：
1. 题面说了口径词才算按方向；没说（哪怕写了「上行」「下行」）就还是老口径；
2. 按方向时跨方向的两段**不进** `pairs`——证据不许与结论打架；
3. 逐方向的 `pairs` 与「单独拿那一组段去建图」的结果同源（差分，随机 200 组）；
4. 方向读不出来照旧拒判，不猜。
"""

from __future__ import annotations

import random
import re
from pathlib import Path

from tfm.check import check_capacity_kb, check_gap_kb
from tfm.check.segments import contacts
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm import ask_json
from tfm.tsrl import parse
from tfm.check.core import Interval

BC = "Section_BC"
SRC = Path(__file__).resolve().parents[1] / "src" / "tfm"

#: 三列车：T1、T2 上行，T3 下行。容量 2。
#: 不分方向峰值 3（三点同时占用）→ 违规；按方向 up=2 / down=1 → 不违规。
MIXED = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
         'Travels(T3, Section_BC, "down")',
         "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
         "Occupancy(T3, Section_BC, 6, 12)")


def _store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def _check(question: str, *facts):
    d = ask_json(question, store=_store(*facts))
    return d


# ------------------------------------------------------------ 1. 题面口径

class TestScopeFromWording:
    def test_same_facts_two_scopes_two_answers(self):
        """同一组数据，说「按方向」与不说，结论必须不同——这是 N57 的核心。"""
        a = _check("BC 区段容量 2，按方向计，是否超容量？", *MIXED)
        b = _check("BC 区段容量 2，是否超容量？", *MIXED)
        assert a["verdict"] == "ENTAILED"
        assert a["check"]["proof"]["peak"] == 2
        assert b["verdict"] == "CONFLICT"
        assert b["check"]["proof"]["peak"] == 3

    def test_scope_flag_lands_in_proof(self):
        a = _check("BC 区段容量 2，按方向计，是否超容量？", *MIXED)
        b = _check("BC 区段容量 2，是否超容量？", *MIXED)
        assert a["check"]["proof"]["direction_aware"] is True
        assert b["check"]["proof"]["direction_aware"] is False

    def test_uppercase_direction_words_do_not_change_scope(self):
        """「上行」「下行」只是描述某列车，不是要求分开算。"""
        q = "BC 区段容量 2，其中有三列车分别上行下行，是否超容量？"
        d = _check(q, *MIXED)
        assert d["check"]["proof"]["direction_aware"] is False
        assert d["verdict"] == "CONFLICT"

    def test_wording_variants(self):
        for q in ("BC 区段容量 2，分方向算，是否超容量？",
                  "BC 区段容量 2，上下行分别计，是否超容量？",
                  "BC 区段容量 2，按单向计，是否超容量？"):
            d = _check(q, *MIXED)
            assert d["verdict"] == "ENTAILED", q

    def test_unknown_direction_still_refused(self):
        """口径能选，方向不能猜：有一列车没写方向就拒判。"""
        d = _check("BC 区段容量 2，按方向计，是否超容量？",
                   'Travels(T1, Section_BC, "up")',
                   "Occupancy(T1, Section_BC, 0, 10)",
                   "Occupancy(T2, Section_BC, 5, 15)")
        assert d["verdict"] == "NOT_APPLICABLE"
        assert "direction_unknown" in d["check"]["codes"]


# ------------------------------------------------------------ 2. 证据不许打架

class TestEvidenceConsistency:
    def test_cross_direction_pair_not_in_pairs(self):
        """T2（上行）与 T3（下行）在 [6,12) 确实同时占用，但按方向计它们互不占道。"""
        d = _check("BC 区段容量 2，按方向计，是否超容量？", *MIXED)
        p = d["check"]["proof"]
        pairs = [(x[0], x[1]) for x in p["pairs"]]
        assert ("T2#1", "T3#1") not in pairs and ("T1#1", "T3#1") not in pairs
        assert ("T1#1", "T2#1") in pairs
        assert p["pairs_by_direction"]["down"] == []

    def test_peak_matches_direction_max(self):
        d = _check("BC 区段容量 2，按方向计，是否超容量？", *MIXED)
        p = d["check"]["proof"]
        assert p["peak_by_direction"] == {"up": 2, "down": 1}
        assert p["peak"] == max(p["peak_by_direction"].values())
        assert p["train_peak_by_direction"] == {"up": 2, "down": 1}
        assert p["peak_trains"] == max(p["train_peak_by_direction"].values())

    def test_flat_pairs_never_exceed_peak(self):
        """扁平的 `pairs` 是各方向对的并集；任一时刻参与并发的车数不能超过峰值。"""
        d = _check("BC 区段容量 2，按方向计，是否超容量？", *MIXED)
        p = d["check"]["proof"]
        for a, b, lo, hi in p["pairs"]:
            assert hi > lo
        # 同一时刻落在两对里的车名数量（用断点中点采样）
        pts = sorted({(lo + hi) / 2 for _, _, lo, hi in p["pairs"]})
        for t in pts:
            live = {x for a, b, lo, hi in p["pairs"] if lo <= t < hi for x in (a, b)}
            assert len(live) <= p["peak"]


# ------------------------------------------------------------ 3. 同源（差分）

class TestSameSourceByDifferential:
    def test_per_direction_pairs_equal_standalone_graph(self):
        """把某一方向的段单独拿去建图，结果必须与该方向那一条完全相同。"""
        rng = random.Random(57)
        s = _store(*MIXED)
        from tfm.knowledge import direction as dr
        from tfm.knowledge.windows import segments

        for _ in range(200):
            facts = []
            for i in range(rng.randint(2, 5)):
                train = f"X{i}"
                a = rng.randint(0, 18)
                b = a + rng.randint(1, 8)
                d = rng.choice(["up", "down"])
                facts.append(f'Travels({train}, Section_BC, "{d}")')
                facts.append(f"Occupancy({train}, Section_BC, {a}, {b})")
            st = _store(*facts)
            segs = segments(st, BC)
            by_dir, unknown = dr.classify(st, segs)
            if unknown["missing"] or unknown["malformed"]:
                continue
            r = check_capacity_kb(st, section=BC, capacity=9, direction_aware=True)
            p = r.proof
            for d, ds in by_dir.items():
                iv = {x.label: Interval(x.start, x.end, lc=True, rc=False, src="convention")
                      for x in ds}
                con = contacts(iv)
                assert [tuple(x) for x in p["pairs_by_direction"][d]] == \
                    [tuple(x) for x in con.pairs], (facts, d)
                assert p["peak_by_direction"][d] == con.peak, (facts, d)
                assert p["train_peak_by_direction"][d] == con.train_peak, (facts, d)
            assert sorted(map(tuple, p["pairs"])) == \
                sorted(t for d in p["pairs_by_direction"] for t in map(tuple, p["pairs_by_direction"][d]))


# ------------------------------------------------------------ 4. 间隔侧同口径

class TestGapScope:
    def test_opposite_direction_not_counted_when_asked(self):
        facts = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "down")',
                 "Occupancy(T1, Section_BC, 10, 12)", "Occupancy(T2, Section_BC, 12.5, 14)")
        off = _check("BC 区段最小间隔 2，是否满足？", *facts)
        on = _check("BC 区段最小间隔 2，按方向计，是否满足？", *facts)
        assert off["verdict"] == "REFUTED"
        assert on["verdict"] == "ENTAILED"
        assert on["check"]["proof"]["compared"] == 0

    def test_question_windows_plus_scope_is_refused(self):
        """题面自带窗没写方向，按方向比就没法比——拒绝，不猜。"""
        d = _check("BC 区段按方向计，T1 占用 [10,12)、T2 占用 [12.5,14)，最小间隔 2，是否满足？",
                   'Travels(T1, Section_BC, "up")',
                   'Travels(T2, Section_BC, "down")',
                   "Occupancy(T1, Section_BC, 10, 12)",
                   "Occupancy(T2, Section_BC, 12.5, 14)")
        assert d["verdict"] == "NOT_APPLICABLE"
        assert "direction_unknown" in d["check"]["codes"]


# ------------------------------------------------------------ 5. 结构：一张图

class TestOneGraph:
    def test_kb_builds_graph_once_per_scope(self):
        """kb.py 里不许再出现按名字调 `_overlaps/_touches/_peak/_train_peak`。"""
        src = (SRC / "check" / "kb.py").read_text(encoding="utf-8")
        for name in ("_overlaps(", "_touches(", "_peak(", "_train_peak(",
                     "_same_train_overlaps("):
            assert name not in src, name
        assert src.count("contacts(") >= 3

    def test_answer_has_single_scope_regex(self):
        """口径正则只有一处定义（N63 / D-78 起在 `explain/direction_text.py`）。"""
        text = (SRC / "explain" / "direction_text.py").read_text(encoding="utf-8")
        src = (SRC / "explain" / "answer.py").read_text(encoding="utf-8")
        assert len(re.findall(r"_DIR_RE = re\.compile", text)) == 1
        assert "_DIR_RE = re.compile" not in src
        assert src.count("direction_aware=dir_aware") == 2
