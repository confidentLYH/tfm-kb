"""N12：编译产物 → 知识库 → 规则 → 守门器 的端到端一致性。

**这个文件存在的理由**：缺陷 D-20 曾经存在一整轮没被发现。编译器把「T1 自 10:00
起占用区段 B—C」编成三元 `Occupies(T1, Section_BC, 10)`，而规则本体里
`Occupies` 是二元 `Occupies(Train, Track)`。结果：编译出来的事实**一条规则都触发不了**，
系统对所有查询答"未知"，而 B1 的评测只比对 claims 文本、根本不跑规则，于是全绿。

教训：**单点测试全绿 ≠ 链路通**。这个文件只做三件事：
1. 编译产物真的能被本体接受、能入库；
2. 入库后规则真的**触发**（正例）与**不触发**（去掉关键事实的反例）；
3. 编译层的谓词元数与夹具本体声明**静态对账**，同类签名漂移在提交前就红。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tfm.compile import compile_text
from tfm.gate import Gate, Verdict
from tfm.knowledge.facts import Fact, FactStore
from tfm.knowledge.rules import RuleStore
from tfm.reasoning import forward_chain
from tfm.tsrl import compile_source, parse

#: 本体与 bench/gate_runner.py 的 SRC_SPEED 同构（同一套签名）。
#: N26（D-34）后两类限速分开：`SectionSpeedLimit(位置, 值)`（位置级，本地扩展——标准的
#: 轨道部分 §6 只有 `HasTrainSpeed`，无位置级限速谓词；§5.4 L442 的 `HasSpeedLimit` 属道路，
#: 不复用其名）与 `Limit(列车, 值)`（列车级临时限速，同为本地扩展）。
#: **两者不能混在同一个本体里建模**：
#: 一旦同时声明，缺任一事实就只能答 UNKNOWN（开放世界），B3/B4 的"可反证"语义会被削弱。
SRC = """
module ChainRail {
  class Train { HasTrainSpeed(Train, Float); };
  class Track { SectionSpeedLimit(Track, Float); };
  relation Occupies(Train, Track);
  relation Occupancy(Train, Track, Float, String);
  rule SpeedWarning(t) :- HasTrainSpeed(t, s), Occupies(t, tr), SectionSpeedLimit(tr, l), s > l;
}
functional HasTrainSpeed(Train, Float);
"""

#: 两类限速并存的版本，只给"编译产物能否被规则消费"这组测试用。
SRC_BOTH = """
module ChainRailBoth {
  class Train { HasTrainSpeed(Train, Float); Limit(Train, Float); };
  class Track { SectionSpeedLimit(Track, Float); };
  relation Occupies(Train, Track);
  relation Occupancy(Train, Track, Float, String);
  rule SpeedWarning(t) :- HasTrainSpeed(t, s), Occupies(t, tr), SectionSpeedLimit(tr, l), s > l;
  rule SpeedWarning(t) :- HasTrainSpeed(t, s), Limit(t, l), s > l;
}
functional HasTrainSpeed(Train, Float);
"""

SPEED_TEXT = "T1 在 K12+300 处运行速度为 132 km/h。"
OCCUPY_TEXT = "T1 自 10:00 起占用区段 B—C。"
LIMIT_TEXT = "fact SectionSpeedLimit(Section_BC, 120);"


@pytest.fixture(scope="module")
def compiled():
    res = compile_source(SRC)
    assert res.ok, [str(d) for d in res.errors()]
    return res


@pytest.fixture(scope="module")
def rules(compiled):
    rs, _ = RuleStore.from_statements(compiled.statements)
    return rs


def _load(store: FactStore, *texts: str) -> None:
    """把若干条自然语言（或 `fact ...;` 语句）编译并入库。"""
    for t in texts:
        if t.startswith("fact "):
            atom = parse(t)[0].atom
            store.add(Fact.from_ast(atom))
            continue
        c = compile_text(t)
        assert c.status == "ENTAILED", (t, c.status, c.diagnostics)
        for fs in c.facts:
            atom = parse(f"fact {fs.rstrip(';')};")[0].atom
            store.add(Fact.from_ast(atom))


def _happy_store() -> FactStore:
    store = FactStore()
    _load(store, SPEED_TEXT, OCCUPY_TEXT, LIMIT_TEXT)
    return store


# ---------------------------------------------------------------- 正例：规则真的触发

def test_compiled_facts_are_accepted_by_ontology(compiled):
    """编译产物三谓词都能被本体接受（签名不匹配这里就会炸）。"""
    store = _happy_store()
    texts = {f.text for f in store.facts()}
    assert any(t.startswith("Occupies(T1") for t in texts)
    assert any(t.startswith("Occupancy(T1") for t in texts)


def test_rule_fires_from_compiled_facts(compiled, rules):
    """D-20 的回归：132 > 120 且在区段上，规则必须推出 SpeedWarning(T1)。"""
    store = _happy_store()
    added = forward_chain(store, rules).added
    hit = [f for f in added if f.atom.name == "SpeedWarning"]
    assert hit, f"规则没触发；新增事实={[f.text for f in added]}"
    assert "T1" in str(hit[0].atom)


def test_gate_confirms_the_derived_claim(compiled, rules):
    store = _happy_store()
    gate = Gate(store, rules, compiled.ontology)
    d = gate.decide("SpeedWarning(T1)")
    assert d.verdict is Verdict.ENTAILED and d.steps


# ---------------------------------------------------------------- 反例：缺事实就不许推出

def test_without_occupancy_rule_does_not_fire(compiled, rules):
    """去掉 Occupies/2（只留 Occupancy/4 与速度）→ 规则不得触发，守门器答未知。"""
    store = FactStore()
    _load(store, SPEED_TEXT, LIMIT_TEXT)
    assert not [f for f in forward_chain(store, rules).added
                if f.atom.name == "SpeedWarning"]
    d = Gate(store, rules, compiled.ontology).decide("SpeedWarning(T1)")
    assert d.verdict is Verdict.UNKNOWN, "缺占用事实只能说不知道，不能反证"


def test_slow_train_makes_rule_silent_but_refuted(compiled, rules):
    """速度低于限速：不是"未知"，而是可反证（规则不触发 + 闭世界否定）。"""
    store = FactStore()
    _load(store, "T1 在 K12+300 处运行速度为 80 km/h。", OCCUPY_TEXT, LIMIT_TEXT)
    d = Gate(store, rules, compiled.ontology).decide("SpeedWarning(T1)")
    assert d.verdict is Verdict.REFUTED


# ---------------------------------------------------------------- 两类限速主体（D-34）

#: 最典型的一句超速问句：题面只给"限速 120"，没说是哪段线路的限速。
OVERSPEED_Q = "T1 速度 132 km/h，限速 120 km/h，是否超速？"


@pytest.fixture(scope="module")
def compiled_both():
    res = compile_source(SRC_BOTH)
    assert res.ok, [str(d) for d in res.errors()]
    return res


@pytest.fixture(scope="module")
def rules_both(compiled_both):
    rs, _ = RuleStore.from_statements(compiled_both.statements)
    return rs


def test_compiled_limit_is_train_level_and_fires(compiled_both, rules_both):
    """N26（D-34）回归：编译器把"限速 120"编成列车级 `Limit(T1,120)`。

    在拆分主体之前，这条事实与"按区段匹配"的规则对不上，导致**最典型的超速问句推不出任何
    结论**（实测：Gate 答 UNKNOWN，code=evidence）。当时 B4-05 全绿，是因为夹具自己造的
    事实是区段级的，从没走过"编译产物 → 规则"这条路。
    """
    store = FactStore()
    _load(store, OVERSPEED_Q)
    texts = {f.text for f in store.facts()}
    assert any(t.startswith("Limit(T1") for t in texts), "编译器应产出列车级 Limit(T1,…)"
    added = [f for f in forward_chain(store, rules_both).added if f.atom.name == "SpeedWarning"]
    assert added, "列车级限速没能触发规则"
    d = Gate(store, rules_both, compiled_both.ontology).decide("SpeedWarning(T1)")
    assert d.verdict is Verdict.ENTAILED


def test_two_kinds_of_limit_coexist(compiled_both, rules_both):
    """列车级 100、区段级 120、速度 110：两条规则各管各的，效果等于取较严者。

    这条同时钉住一个**语义后果**：同一本体里声明了两类限速后，"库里没有某一类限速事实"
    只能答 UNKNOWN（开放世界下不能排除存在更严的临时限速），不能像单类本体那样答 REFUTED。
    """
    store = FactStore()
    _load(store, "T1 速度 110 km/h，限速 100 km/h。", OCCUPY_TEXT)
    store.add(Fact.from_ast(parse("fact SectionSpeedLimit(Section_BC, 120);")[0].atom))
    d = Gate(store, rules_both, compiled_both.ontology).decide("SpeedWarning(T1)")
    assert d.verdict is Verdict.ENTAILED


def test_missing_train_limit_degrades_refuted_to_unknown(compiled_both, rules_both):
    """同一本体里两类限速并存时，缺列车级事实只能答 UNKNOWN——这是设计选择，不是 bug。"""
    store = FactStore()
    _load(store, "T1 在 K12+300 处运行速度为 80 km/h。", OCCUPY_TEXT, LIMIT_TEXT)
    d = Gate(store, rules_both, compiled_both.ontology).decide("SpeedWarning(T1)")
    assert d.verdict is Verdict.UNKNOWN
    assert "Limit" in d.reason or d.codes == ("evidence",)




DECL = re.compile(r"(?:relation|functional)\s+(\w+)\s*\(([^)]*)\)")
BENCH = Path(__file__).resolve().parents[1] / "bench"


def _declared_arity() -> dict[str, set[int]]:
    """扫描 bench 夹具源码里的关系/函数式声明：谓词名 → 出现过的元数集合。"""
    out: dict[str, set[int]] = {}
    for p in sorted(BENCH.glob("*.py")):
        for m in DECL.finditer(p.read_text(encoding="utf-8")):
            args = [a for a in m.group(2).split(",") if a.strip()]
            out.setdefault(m.group(1), set()).add(len(args))
    return out


PROBES = (SPEED_TEXT, OCCUPY_TEXT,
          "红灯，T1 必须停车。",
          "T1 速度 132 km/h，限速 120 km/h，是否超速？")


def test_compiler_arity_matches_fixture_ontology():
    """编译器产出的每个谓词，若夹具本体里声明过，元数必须一致。

    这是把 D-20 这类"编译层与规则层签名各说各话"的缺陷挡在提交前的一道闸：
    只要有人在夹具里把 `Occupies` 改回三元而编译器仍产二元（或反之），这里就红。
    """
    declared = _declared_arity()
    assert "Occupies" in declared and declared["Occupies"] == {2}
    assert "Occupancy" in declared and declared["Occupancy"] == {4}
    problems = []
    for text in PROBES:
        for claim in compile_text(text).claims:
            pred, args = claim[0], claim[1:]
            if pred in declared and len(args) not in declared[pred]:
                problems.append((pred, len(args), declared[pred], text))
    assert not problems, f"编译层与夹具签名不一致：{problems}"


def test_open_end_is_never_guessed_as_number():
    """占用窗的结束时刻未知时必须是字符串 open，不得填 0 或任何数字。"""
    occ = [c for c in compile_text(OCCUPY_TEXT).claims if c[0] == "Occupancy"]
    assert len(occ) == 1
    assert occ[0][4] == "open"
    assert not isinstance(occ[0][4], (int, float))
