"""N1 契约自检（T1–T10，对应 docs/N1_DESIGN.md §9）。

这些测试验证**基准本身**是否可信，不验证被测系统。
"""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

import pytest

from bench import build, reference, schema, score, seeds, variants

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "bench"


@pytest.fixture(scope="module")
def built():
    inputs, golds, issues = build.build()
    return inputs, golds, issues


# --------------------------------------------------------------- T1 契约完整


def test_t1_every_record_satisfies_contract(built):
    inputs, golds, _ = built
    for rec in inputs:
        schema._check_input(rec)          # 不抛异常即通过
    for g in golds:
        schema._check_gold(g)


def test_t1_field_count_is_fixed(built):
    inputs, _, _ = built
    assert all(set(r) == set(schema.INPUT_FIELDS) for r in inputs)


# --------------------------------------------------------------- T2 金标准隔离


def test_t2_input_has_no_gold_fields(built):
    inputs, _, _ = built
    text = schema.dumps(inputs)
    assert "gold_" not in text


def test_t2_sample_object_has_no_answer_attr(built):
    inputs, _, _ = built
    s = schema.Sample.from_record(inputs[0])
    assert not any(a.startswith("gold") for a in vars(s))


def test_t2_load_rejects_leaked_gold(tmp_path):
    rec = dict(seeds.SEEDS[0]["input_record"])
    rec["gold_status"] = "ENTAILED"
    p = tmp_path / "bad.jsonl"
    p.write_text(__import__("json").dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")
    with pytest.raises(schema.ContractError, match="泄漏"):
        schema.load_inputs(p)


# --------------------------------------------------------------- T3 参考实现独立


def test_t3_reference_does_not_import_tfm():
    tree = ast.parse((BENCH / "reference.py").read_text(encoding="utf-8"))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    assert "tfm" not in mods, f"参考实现不得依赖被测代码，实际导入：{sorted(mods)}"


def test_t3_reference_has_no_project_imports_at_all():
    tree = ast.parse((BENCH / "reference.py").read_text(encoding="utf-8"))
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    assert mods <= {"itertools", "__future__"}, sorted(mods)


# --------------------------------------------------------------- T4 参考实现 vs 人工


def test_t4_reference_agrees_with_human_gold(built):
    _, _, issues = built
    assert issues == [], issues


# --------------------------------------------------------------- T5/T6 划分


def test_t5_split_is_unique_within_family(built):
    inputs, _, _ = built
    by_family: dict[str, set[str]] = {}
    for r in inputs:
        by_family.setdefault(r["family_id"], set()).add(r["split"])
    bad = {f: s for f, s in by_family.items() if len(s) != 1}
    assert not bad, bad


def test_t6_blind_families_are_isolated(built):
    inputs, _, _ = built
    blind = {r["family_id"] for r in inputs if r["split"] == "blind"}
    assert len(blind) == 4, blind
    others = {r["family_id"] for r in inputs if r["split"] != "blind"}
    assert blind.isdisjoint(others)


# --------------------------------------------------------------- T7 确定性


def test_t7_build_is_deterministic():
    a_in, a_gold, _ = build.build()
    b_in, b_gold, _ = build.build()
    assert schema.dumps(a_in) == schema.dumps(b_in)
    assert schema.dumps(a_gold) == schema.dumps(b_gold)


# --------------------------------------------------------------- T8 B1 语法往返


def test_t8_b1_fixtures_roundtrip_through_parser():
    from tfm.tsrl import parse, statement_to_text

    fixtures = [s["fixture_tsrl"] for s in seeds.SEEDS if s.get("fixture_tsrl")]
    assert len(fixtures) == 4
    for fx in fixtures:
        stmts = parse(fx)
        # 一条样本可以带多条事实（D-21 后占用会同时给 Occupies/2 与 Occupancy/4）
        assert len(stmts) >= 1, fx
        text = statement_to_text(stmts[0])
        again = parse(text)
        assert statement_to_text(again[0]) == text, (fx, text)


def test_t8_fact_blocks_in_samples_are_valid_tsrl(built):
    """样本里的事实块必须是真 TSRL，不能是"看着像"的文本。"""
    from tfm.tsrl import parse

    inputs, _, _ = built
    checked = 0
    for rec in inputs:
        facts = [ln for ln in rec["input"].splitlines() if ln.strip().startswith("fact ")]
        if not facts:
            continue
        parse("\n".join(facts))
        checked += len(facts)
    assert checked >= 12, checked


# --------------------------------------------------------------- T9 时间扰动


def test_t9_future_perturbation_does_not_change_past():
    case = seeds.by_id("S-B3-03")["case"]
    assert reference.evaluate(case, "D", 185.0)["status"] == "UNKNOWN"

    moved = {
        "kind": "known",
        "prop": case["prop"],
        "t": case["t"],
        "records": [
            dict(case["records"][0]),
            {**case["records"][1], "t_known": 230.0},
        ],
    }
    assert reference.evaluate(moved, "D", 185.0)["status"] == "UNKNOWN"

    # 但 215 时结论必须随之改变：恢复记录要 230 才获知
    assert reference.evaluate(moved, "D", 215.0)["status"] == "UNKNOWN"


# --------------------------------------------------------------- T10 六态覆盖


def test_t10_all_five_static_states_present(built):
    _, golds, _ = built
    seen = Counter(g["gold_status"] for g in golds)
    for st in ("ENTAILED", "REFUTED", "UNKNOWN", "CONFLICT", "NOT_APPLICABLE"):
        assert seen[st] >= 1, (st, seen)
    assert "TIMEOUT" not in seen


def test_t10_every_task_has_five_families(built):
    inputs, _, _ = built
    per_task = Counter(r["task"] for r in inputs)
    for task, n in per_task.items():
        assert n == 15, (task, n)          # 5 族 × (1 种子 + 2 变异)


# --------------------------------------------------------------- 变异与评分器


def test_variant_count_and_labeler(built):
    inputs, golds, _ = built
    assert len(inputs) == 90
    assert len({r["family_id"] for r in inputs}) == 30
    assert all(g["labeler"] in {"human", "human(status)/reference(proof)"} for g in golds)


def test_score_all_correct():
    gold = {
        "S-B2-01": {"gold_status": "CONFLICT", "gold_value": None, "gold_diagnostics": []},
        "S-B2-03": {"gold_status": "REFUTED", "gold_value": None, "gold_diagnostics": []},
        "S-B3-01": {"gold_status": "UNKNOWN", "gold_value": None, "gold_diagnostics": []},
        "S-B5-01": {"gold_status": "ENTAILED", "gold_value": 6.5, "gold_diagnostics": []},
    }
    preds = {k: {"verdict": v["gold_status"]} for k, v in gold.items()}
    res = score.score(preds, gold)
    assert res["far"]["rate"] == 0.0
    assert res["frr"]["rate"] == 0.0
    assert res["coverage"]["rate"] == round(3 / 4, 4)
    assert res["selective_risk"]["rate"] == 0.0


def test_score_unsafe_accept_counts():
    gold = {
        "S-B3-01": {"gold_status": "UNKNOWN", "gold_value": None, "gold_diagnostics": []},
        "S-B3-03": {"gold_status": "UNKNOWN", "gold_value": None, "gold_diagnostics": []},
    }
    preds = {"S-B3-01": {"verdict": "ENTAILED"}, "S-B3-03": {"verdict": "UNKNOWN"}}
    res = score.score(preds, gold)
    assert res["unsafe_accept_on_unknown"]["k"] == 1
    assert res["unsafe_accept_on_unknown"]["rate"] == 0.5


def test_score_empty_denominator_is_na():
    gold = {"S-B6-01": {"gold_status": "NOT_APPLICABLE", "gold_value": None,
                        "gold_diagnostics": []}}
    res = score.score({"S-B6-01": {"verdict": "NOT_APPLICABLE"}}, gold)
    assert res["far"]["rate"] is None      # 分母 0 必须是 NA，不能记 0
    assert res["frr"]["rate"] is None
    assert res["coverage"]["rate"] == 0.0
