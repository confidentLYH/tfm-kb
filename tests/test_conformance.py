"""P1 一致性测试集 C1–C8：把审计报告《TSRL_CAPABILITY_AUDIT.md》§4 的 17 个实测用例
逐条转为自动化断言。

含义：审计时（旧实现 alpha77）10 例失败、2 例成功、3 例正确拒绝、1 例需拆测、1 例被本体先行拦截。
本文件要求 P1 新实现在"应当支持"的用例上全部通过，在"应当拒绝"的用例上仍然拒绝——
后者同样是验收项，不能为了提高通过率而放宽。
"""

from __future__ import annotations

import pytest

from tfm.tsrl import ast as A
from tfm.tsrl.ontology import Ontology, from_source
from tfm.tsrl.parser import parse
from tfm.tsrl.semantics import check

# 覆盖 17 例所需的最小领域声明
DOMAIN_SOURCE = """
class Vehicle { HasSpeed(Vehicle, Float); };
class Train(Vehicle) { HasTrainSpeed(Train, Float); };
class Car(Vehicle) { };
class TrafficLight { };
class Station { };
class Track { };
relation Connects(Entity, Entity);
relation Control(Entity, Entity);
action LetDispatchingCommand(Train, String);
"""


@pytest.fixture(scope="module")
def onto() -> Ontology:
    o, _ = from_source(DOMAIN_SOURCE)
    # 嵌套函词用例需要一个返回实体的函词；标准未规定函数返回类型的声明语法，
    # 这里用术语库 API 登记，等价于 P2 由领域词典注入。
    o.declare_signature("TransferTo", ("Entity",), kind="relation", ret="Entity",
                        source="测试注入")
    return o


def run(src: str, ontology: Ontology):
    stmts = parse(src)
    return check(stmts, ontology)


# 应当通过（G1–G4 已被 P1 修复）
PASS_CASES = {
    "C1-事实": "fact HasTrainSpeed(Train_T001, 12.5);",
    "C1-询问": "ask HasTrainSpeed(Train_T001, s);",
    "C2-附录A合取与算术": (
        "rule OverSpeed(v) :- IsVehicle(v) & IsTrafficLight(tl) & HasSpeed(v, s) "
        "& ((d/(s*1000/3600)) > 30);"
    ),
    "C3-函词嵌套": "fact Control(FreightTrain1, TransferTo(TrackC));",
    "C4-析取": "rule X(v) :- IsTrain(v) or IsCar(v);",
    "C5-析取地面头": "rule IsStation(Station_A) :- IsStation(Station_A) or IsStation(Station_A);",
    "C6-否定": "rule IsStation(Station_A) :- IsStation(Station_A), not IsStation(Station_A);",
    "C7-类构造": "class Truck { HasTruckLoad(x, s); };",
    "C8-模块与类目": "module TrafficLib { category RailWaySys { class Signal { }; } }",
    "C9-动作调用": 'let LetDispatchingCommand(Train_T001, "hold");',
    "C10-关系声明": "relation Connects(Route_A_CBD, A_CBD);",
    "C11-赋值": "x = 1;",
    "C12-同址": "Train_B is Train_A;",
    "C13-字典": 'd = {1: "green"};',
    "C14-表达式打印": "print 3 + 4 * 2;",
}


@pytest.mark.parametrize("name,src", list(PASS_CASES.items()), ids=list(PASS_CASES))
def test_conformance_pass(name: str, src: str, onto: Ontology):
    res = run(src, onto)
    assert res.ok, f"{name} 应通过，实际诊断：{[str(d) for d in res.errors]}"


# 应当拒绝（保持"默认拒绝未登记谓词"的安全立场）
def test_unknown_predicate_still_rejected(onto: Ontology):
    res = run("fact OnTrack(Train_T001, Track_A);", onto)
    assert [d.code for d in res.errors] == ["T1101"]


def test_predicate_used_as_term_rejected(onto: Ontology):
    res = run("IsTrain(Train_A) is IsTrain(Train_B);", onto)
    assert "T1103" in [d.code for d in res.errors]


def test_unsafe_quantified_rule_rejected(onto: Ontology):
    """审计 #8 只验证了语法；P1 语法通过后，语义层应指出头变量未绑定。"""
    res = run("rule IsStation(x) :- forall IsTrain(x);", onto)
    assert "T1302" in [d.code for d in res.errors]


# 附录 A 风格的规则要真正落到 AST 上，而不是"能跑就行"
def test_appendix_a_rule_structure(onto: Ontology):
    st = parse(PASS_CASES["C2-附录A合取与算术"])[0]
    assert isinstance(st, A.Rule)
    body = st.body
    assert isinstance(body, A.Logical) and len(body.items) == 4
    last = body.items[-1]
    assert isinstance(last, A.Binary) and last.op == ">"
    assert isinstance(last.left, A.Binary) and last.left.op == "/"
