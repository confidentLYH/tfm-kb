"""N35：大模型侧输出契约（D-43）的验收测试。

要钉住的是三件事：
1. **结构化**——结论、证据、限制条件能被程序直接取用，不用解析中文；
2. **同源**——`answer` 文本与 `check.proof` 出自同一次推理，不许各写一份；
3. **限制跟着结论走**——"余量不等于可加车"只在真有余量时出现，"未判定≠通过"则永远出现。
"""

from __future__ import annotations

import json

from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm import SCHEMA_VERSION, TOOL_NAME, ask_json, caveats_of, dumps, tool_schema
from tfm.tsrl import parse

TWO = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")


def _store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


Q_SPARE = "BC 区段容量为 3，是否超容量？"
Q_OVER = "BC 区段容量为 1，是否超容量？"
Q_FULL = "BC 区段容量为 2，是否超容量？"
Q_AT = "BC 区段在 15 时容量为 1，是否超容量？"
Q_GAP = "BC 区段最小间隔 3，还剩多少余量？"


# ---------------------------------------------------------------- 结构

def test_payload_shape_is_stable():
    d = ask_json(Q_SPARE, store=_store(*TWO))
    # N38（D-47）：1.0 → 1.1，新增 `clarify`（缺哪些槽位）。字段集合是契约，改动必须升版本号。
    # N74（D-89）：1.1 → 1.2，新增 `mode`（应答模式）与 `grade`（答案等级）。
    # N75（D-90）：1.2 → 1.3，新增 `compute`（数值答案的可复算卡）。
    # N77（D-92）：1.3 → 1.4，新增 `handoff`（做不了的四类事给交接单）。
    assert set(d) == {"schema_version", "question", "action", "verdict", "answer",
                      "check", "codes", "clarify", "caveats", "route", "trace",
                      "mode", "grade", "compute", "handoff"}
    assert d["schema_version"] == SCHEMA_VERSION == "1.4"


def test_clarify_is_none_when_not_asking():
    """不是澄清就是 `None`——不能拿空列表冒充，两者上游处理完全不同。"""
    d = ask_json(Q_SPARE, store=_store(*TWO))
    assert d["action"] == "explain"
    assert d["clarify"] is None


def test_payload_is_strict_json():
    """NaN/Infinity 不是合法 JSON 字面量，别的语言会直接解析失败。"""
    text = dumps(ask_json(Q_AT, store=_store(*TWO)))
    assert "NaN" not in text and "Infinity" not in text
    assert json.loads(text)["action"] == "explain"


def test_text_and_detail_come_from_the_same_check():
    """同一句问两遍：散文里的峰值必须等于 proof 里的峰值。"""
    s = _store(*TWO)
    d = ask_json(Q_SPARE, store=s)
    assert d["answer"] == answer(Q_SPARE, store=s).text
    assert d["check"]["proof"]["peak"] == 2
    assert f"峰值 {d['check']['proof']['peak']}" in d["answer"]


def test_check_is_null_when_the_question_is_not_a_structural_check():
    d = ask_json("若 T1 占用 [10,20)，则 T1 占用 [10,20) 是否成立？")
    assert d["check"] is None


# ---------------------------------------------------------------- caveats 跟着证据走

def test_spare_capacity_carries_the_anti_overclaim_caveat():
    d = ask_json(Q_SPARE, store=_store(*TWO))
    assert any("不等于可加开一列车" in c for c in d["caveats"])


def test_full_capacity_has_no_such_caveat():
    """满员时没有"还剩"，就不该出现"不等于可加车"这句——caveat 必须跟着字段走。"""
    d = ask_json(Q_FULL, store=_store(*TWO))
    assert not any("不等于可加开一列车" in c for c in d["caveats"])


def test_time_mode_caveat():
    d = ask_json(Q_AT, store=_store(*TWO))
    assert any("按判定时刻计" in c for c in d["caveats"])


def test_text_supplied_capacity_is_flagged():
    assert any("容量取自题面" in c for c in ask_json(Q_SPARE, store=_store(*TWO))["caveats"])


def test_capacity_conflict_is_not_called_a_contradiction():
    d = ask_json(Q_OVER, store=_store(*TWO))
    assert d["verdict"] == "CONFLICT"
    assert any("不是知识自相矛盾" in c for c in d["caveats"])


def test_zero_compared_pairs_is_flagged():
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 25, 30)")
    d = ask_json("BC 区段最小间隔 3，是否满足？", store=s)
    assert any("未作比较" in c for c in d["caveats"])


def test_not_applicable_always_says_it_is_not_a_pass():
    """整套系统里最危险的一次语义漂移：把"未判定"读成"通过"。"""
    d = ask_json("ZZ 区段容量为 1，是否超容量？", store=_store(*TWO))
    assert d["verdict"] == "NOT_APPLICABLE"
    assert any("不能当成通过" in c for c in d["caveats"])


def test_quantity_is_carried_not_parsed_from_prose():
    """上限不是文字：`check.proof` 里必须直接有 `min_slack`，上游不必从"最小余量 2"里抠数。"""
    d = ask_json(Q_GAP, store=_store(*TWO))
    assert d["action"] == "explain"
    assert d["check"]["proof"]["min_slack"] == -11.0   # 12−20=−8，要求 3 → −11
    assert d["check"]["proof"]["min_gap"] == 3.0


def test_missing_threshold_is_reported_as_unbound():
    """问容量却没给数：必须报 unbound 并说"结论未成立"，不能默认容量 1 去判。"""
    d = ask_json("BC 区段容量上限，是否超容量？", store=_store(*TWO))
    assert d["verdict"] == "NOT_APPLICABLE"
    assert "unbound" in d["codes"]
    assert any("结论未成立" in c for c in d["caveats"])


# ---------------------------------------------------------------- 不编造

def test_unknown_section_is_not_fabricated():
    """库里没有 ZZ 区段，就不许给出"满足"——这是幻觉防护的最低线。"""
    d = ask_json("ZZ 区段容量为 1，是否超容量？", store=_store(*TWO))
    assert d["action"] in ("clarify", "refuse")
    assert d["check"]["proof"].get("peak") is None


# ---------------------------------------------------------------- 工具定义

def test_tool_schema_is_registerable():
    s = tool_schema()
    assert s["function"]["name"] == TOOL_NAME
    props = s["function"]["parameters"]["properties"]
    assert {"question", "as_of", "agent"} <= set(props)
    assert s["function"]["parameters"]["required"] == ["question"]


def test_tool_schema_warns_that_not_applicable_is_not_a_pass():
    assert "不等于通过" in tool_schema()["function"]["description"]


def test_caveats_are_deduplicated_and_ordered():
    d = ask_json(Q_AT, store=_store(*TWO))
    cav = caveats_of(answer(Q_AT, store=_store(*TWO)))
    assert cav == d["caveats"]
    assert len(cav) == len(set(cav))
