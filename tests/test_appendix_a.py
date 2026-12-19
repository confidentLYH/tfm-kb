"""标准附录 A.1 a) 道路规则示例的可执行验收（T/ITS 0293.4—2025 附录 A）。

原例使用 `∧`、`GreaterThan(v,30)`、`SignalColor(t,red)` 等写法；本测试按 P1 已实现的
TSRL 语法等价改写：`∧`→`,`，`GreaterThan(a,b)`→`a > b`，原子取值 `red`→字符串 `"red"`，
时序参数 `t` 暂以信号机/路段的当前状态事实代替（时序推理见 P2.5）。
每条改写均记录在 docs/P2_DESIGN.md §7 的一致性映射表中。
"""

from __future__ import annotations

from tfm.knowledge import Fact, FactStore, RuleStore
from tfm.reasoning import forward_chain, prove
from tfm.reasoning.explain import why, why_not
from tfm.tsrl import compile_source, parse
from tfm.tsrl import ast as A

DOMAIN = """
class Road { HasRoadType(Road, String); };
class Vehicle { HasSpeed(Vehicle, Float); };
class Signal { SignalColor(Signal, String); };
relation IsCar(Vehicle);
relation On(Vehicle, Road);
relation Approaching(Vehicle, Signal);
relation OverspeedVehicle(Vehicle);
relation MustStop(Vehicle);
"""

# 附录 A.1 a) Rule1：城市道路车速 > 30 km/h 识别为超速状态
RULE1 = 'rule Rule1 <状态识别规则> OverspeedVehicle(v) :- IsCar(v), HasSpeed(v, sp), HasRoadType(r, "Urban"), On(v, r), sp > 30 priority 5 category 状态识别;\n'

# 附录 A.1 a) Rule2：接近信号路口且红灯亮必须停车
RULE2 = 'rule Rule2 <行为触发规则> MustStop(v) :- Approaching(v, sig), SignalColor(sig, "red") priority 8 category 行为触发;\n'


def build(rules: str, facts: str):
    res = compile_source(DOMAIN + rules + facts)
    assert res.ok, [str(d) for d in res.check.diagnostics]
    store = FactStore()
    for st in res.statements:
        if isinstance(st, A.Fact):
            store.add(Fact.from_ast(st.atom, source="roadside"))
    rs, diags = RuleStore.from_statements(res.statements)
    assert not [d for d in diags if d.level == "error"], [str(d) for d in diags]
    return store, rs


FACTS = """
fact IsCar(Car_A);
fact HasSpeed(Car_A, 42);
fact On(Car_A, Rd_Urban1);
fact HasRoadType(Rd_Urban1, "Urban");
fact IsCar(Car_B);
fact HasSpeed(Car_B, 25);
fact On(Car_B, Rd_Urban1);
fact Approaching(Car_A, Sig_1);
fact SignalColor(Sig_1, "red");
fact SignalColor(Sig_2, "green");
fact Approaching(Car_B, Sig_1);
"""


def test_rule1_overspeed_from_appendix_a():
    store, rules = build(RULE1, FACTS)
    res = forward_chain(store, rules)
    derived = {f.text for f in res.added}
    assert derived == {"OverspeedVehicle(Car_A)"}      # 42 > 30 成立，25 不成立


def test_rule1_not_triggered_off_urban_road():
    store, rules = build(RULE1, FACTS + 'fact On(Car_B, Rd_Rural1);\nfact HasRoadType(Rd_Rural1, "Rural");\n')
    derived = {f.text for f in forward_chain(store, rules).added}
    assert "OverspeedVehicle(Car_B)" not in derived      # 非城市道路，规则前提不齐


def test_rule2_must_stop_on_red():
    store, rules = build(RULE2, FACTS)
    derived = {f.text for f in forward_chain(store, rules).added}
    assert derived == {"MustStop(Car_A)", "MustStop(Car_B)"}


def test_rule2_not_triggered_on_green():
    store, rules = build(RULE2, FACTS)
    facts_green = FACTS.replace('fact Approaching(Car_A, Sig_1);',
                               'fact Approaching(Car_A, Sig_2);')
    assert 'SignalColor(Sig_2, "green")' in facts_green
    store2, rules2 = build(RULE2, facts_green)
    derived = {f.text for f in forward_chain(store2, rules2).added}
    assert derived == {"MustStop(Car_B)"}               # Car_A 面对绿灯，不停车


def test_appendix_rules_coexist_with_priority_order():
    store, rules = build(RULE1 + RULE2, FACTS)
    # Rule2 priority 8 > Rule1 priority 5
    assert [r.rule_id for r in rules.ordered()] == ["Rule2", "Rule1"]


def test_explanation_reaches_source_fact():
    store, rules = build(RULE1, FACTS)
    forward_chain(store, rules)
    tree = why(store, parse("fact OverspeedVehicle(Car_A);")[0].atom)
    node = tree["candidates"][0]
    assert node["rule_id"] == "Rule1"
    texts = {store.get(p["key"]).text for p in node["premises"]}
    assert "HasSpeed(Car_A, 42)" in texts
    assert all(p["kind"] == "observed" for p in node["premises"])   # 溯源到原始观测


def test_why_not_on_the_30kmh_vehicle_states_the_blocker():
    store, rules = build(RULE1, FACTS)
    goal = parse("fact OverspeedVehicle(Car_B);")[0].atom
    res = why_not(store, rules, goal)
    assert res["satisfied"] is False
    assert res["attempts"][0]["failed_at"] == "sp > 30"


def test_appendix_rule_ids_are_accepted_and_unique():
    store, rules = build(RULE1 + RULE2, FACTS)
    assert {r.rule_id for r in rules.rules()} == {"Rule1", "Rule2"}
    assert rules.get("Rule1").category == "state"        # 表2 第1类：状态识别\n    assert rules.get("Rule2").category == "behavior"     # 表2 第2类：行为触发

