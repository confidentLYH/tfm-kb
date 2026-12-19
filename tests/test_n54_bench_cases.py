"""N54（D-69）：题库扩到 84 题，覆盖 N52 的措辞分支与 N53 的模糊阈值。

为什么必须加题：N52/N53 改的是「措辞」和「拒判」，可这两件事在 78 题里一道题都没考。
没有题，六指标就看不见它们——改了等于没改，也算不出「改对了没有」。

加题之后立刻抓到一个真 bug：**库路径绕过了模糊检查**。
`check_text` 判 `vague_threshold`，`_kb_check` 却用 `_GAP_RE` 把「约 3」「3 分钟左右」里
的 3 抠出来喂给 `check_gap_kb`，把 `NOT_APPLICABLE` 覆盖成 `ENTAILED`——
「阈值说不清」被答成「满足」，这是只会在库路径出现的错。
"""

from __future__ import annotations

import json
from pathlib import Path

from tfm.bench.verifiable import CASES, SNAPSHOT_PATH, run
from tfm.check.core import check_text
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json
from tfm.tsrl import parse

#: 间隔恰好 3：按 3 满足、按 4 违规——模糊值在这里会翻结论
EDGE = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 23, 30)")
#: 包住：T2 整段在 T1 内
NESTED = ("Occupancy(T1, Section_BC, 10, 30)", "Occupancy(T2, Section_BC, 15, 20)")
#: 只是不够：间隔 1
TIGHT = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 21, 30)")


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def _by_id(cid: str) -> dict:
    return next(c for c in CASES if c["id"] == cid)


# ---------------------------------------------------------------- 1 题库规模
class TestCasesExtended:
    def test_total_at_least_84(self):
        # N55 之后是 90：这里守「不少于 N54 的规模」，具体数字由台账测试守。
        assert len(CASES) >= 84

    def test_gap_family_at_least_22(self):
        assert sum(1 for c in CASES if c["family"] == "gap") >= 22

    def test_six_new_ids_present(self):
        ids = {c["id"] for c in CASES}
        assert {"gap-14", "gap-15", "gap-16", "gap-17", "gap-18", "gap-19"} <= ids

    def test_new_unanswerable_are_declared_as_such(self):
        for cid in ("gap-14", "gap-15", "gap-16"):
            assert _by_id(cid)["expect"] is None, cid


# ---------------------------------------------------------------- 2 库路径回归
class TestKbPathHonoursVague:
    """这就是加题抓出来的那个 bug。"""

    VAGUE = {
        "gap-14": "BC 区段最小间隔约 3，是否满足？",
        "gap-15": "BC 区段间隔 3 分钟左右，是否满足？",
        "gap-16": "BC 区段最小间隔 3 到 5 分钟，是否满足？",
    }

    def test_kb_path_does_not_answer_entailed(self):
        for cid, q in self.VAGUE.items():
            payload = ask_json(q, store=_store(*EDGE))
            # 契约层的 verdict 是字符串（NOT_APPLICABLE），题库那边才折成 None
            assert payload["verdict"] not in ("ENTAILED", "REFUTED", "CONFLICT"), cid
            assert payload["action"] == "clarify", cid
            assert "vague_threshold" in payload["codes"], cid

    def test_kb_path_never_says_satisfied(self):
        """最坏的结果是「满足」：阈值说不清时给出肯定结论，等于自己造约束。"""
        for cid, q in self.VAGUE.items():
            assert "满足。" not in ask_json(q, store=_store(*EDGE))["answer"], cid

    def test_guard_sits_before_the_kb_call(self):
        """守卫必须在 `check_gap_kb` 之前：一旦喂了 `text_value`，库就会照 3 算下去。"""
        from tfm.check.kb import check_gap_kb
        # 库里没有窗时 `check_gap_kb` 自己会拒判；有窗时它会算——说明「有窗」不是保护
        r = check_gap_kb(_store(*EDGE), section="Section_BC", text_value=3.0)
        assert r.status == "ENTAILED"      # 库本身不看题面措辞，守卫只能在入口

    def test_text_path_and_kb_path_agree(self):
        for q in self.VAGUE.values():
            assert check_text(q).status == "NOT_APPLICABLE", q
            assert ask_json(q, store=_store(*EDGE))["verdict"] == "NOT_APPLICABLE", q


# ---------------------------------------------------------------- 3 下界仍可判
class TestLowerBoundStillJudged:
    def test_above_three_is_hard(self):
        payload = ask_json("BC 区段最小间隔 3 以上，是否满足？", store=_store(*TIGHT))
        assert payload["verdict"] == "REFUTED"
        assert payload["action"] == "explain"


# ---------------------------------------------------------------- 4 措辞两分支
class TestWordingBranches:
    def test_nested_reports_overlap_not_short(self):
        payload = ask_json("BC 区段最小间隔 3，是否满足？", store=_store(*NESTED))
        assert payload["verdict"] == "REFUTED"
        assert "overlaps" in payload["check"]["proof"]
        assert "不是间隔不足" in payload["answer"]

    def test_tight_reports_short_not_overlap(self):
        payload = ask_json("BC 区段最小间隔 3，是否满足？", store=_store(*TIGHT))
        assert payload["verdict"] == "REFUTED"
        assert "tight" in payload["check"]["proof"]
        assert "overlaps" not in payload["check"]["proof"]


# ---------------------------------------------------------------- 5 指标与快照
class TestMetricsAfterExpansion:
    def test_denominators_add_up(self):
        m = run()["metrics"]
        assert m["n_total"] == len(CASES)
        assert m["n_answerable"] + m["n_unanswerable"] == m["n_total"]

    def test_all_six_are_perfect(self):
        m = run()["metrics"]
        for k in ("judge_accuracy", "refusal_accuracy", "evidence_completeness",
                  "clarify_actionable_rate", "resolved_after_supply_rate"):
            assert m[k] == 1.0, k
        assert m["hallucination_rate"] == 0.0

    def test_no_case_fails(self):
        bad = [r["id"] for r in run()["rows"] if not r["ok"]]
        assert bad == []

    def test_snapshot_matches_case_count(self):
        data = json.loads(Path(SNAPSHOT_PATH).read_text(encoding="utf-8"))
        assert data["schema"] == 5
        assert data["n_cases"] == len(CASES)
        assert len(data["rows"]) == len(CASES)

    def test_naive_baseline_is_bad_by_construction(self):
        """字面基线只会说「满足」：判定正确率必然低、幻觉率必然 1.0。"""
        from tfm.bench.verifiable import naive_baseline
        b = naive_baseline()["metrics"]
        assert b["judge_accuracy"] < 0.6
        assert b["hallucination_rate"] == 1.0
        assert b["refusal_accuracy"] == 0.0

# ---------------------------------------------------------------- 6 容量侧的同一个坑
class TestCapacityVagueIsGuarded:
    """容量侧更严重：`容量 1 左右` 以前直接判 `CONFLICT`（说了「超容量」）。

    间隔侧只是把「约」当 3 去证伪；容量侧是把「左右」当 1 去下结论，
    而且方向是最坏的那种——凭空多出一句「超了」。
    """

    TWO = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")

    def _ask(self, q):
        return ask_json(q, store=_store(*self.TWO))

    def test_around_never_says_conflict(self):
        for q in ("BC 区段容量 1 左右，是否超容量？", "BC 区段容量 2 左右，是否超容量？"):
            p = self._ask(q)
            assert p["verdict"] not in ("CONFLICT", "ENTAILED", "REFUTED"), q
            assert p["action"] == "clarify", q
            assert "vague_threshold" in p["codes"], q

    def test_head_vague_forms(self):
        for q in ("BC 区段容量约为 1，是否超容量？", "BC 区段容量约 1，是否超容量？",
                  "BC 区段容量大约为 2，是否超容量？"):
            assert "vague_threshold" in self._ask(q)["codes"], q

    def test_exact_capacity_still_judged(self):
        assert self._ask("BC 区段容量为 1，是否超容量？")["verdict"] == "CONFLICT"
        assert self._ask("BC 区段容量为 2，是否超容量？")["verdict"] == "ENTAILED"

    def test_cap_vague_handles_both_word_orders(self):
        """「容量约为 1」是「约」在前、「为」在后；固定顺序的正则会漏掉一半写法。"""
        from tfm.check.segments import cap_vague
        assert cap_vague("容量约为 1", None)[1] == "约"
        assert cap_vague("容量约 1", None)[1] == "约"
        assert cap_vague("容量大约为 2", None)[1] == "大约"
        assert cap_vague("容量为 2", None) == ("", None)
