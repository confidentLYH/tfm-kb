"""N6 的端到端场景集：中文进 → 动作出。

每条都钉住"应该说哪种话"：解释 / 澄清 / 拒答。这是 N6 的唯一验收口径——
**答得对不对**在 N1–N5 已经测过，N6 只问"这句话该不该说、说到什么程度"。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from tfm.knowledge import FactStore, RuleStore
from tfm.tsrl import ast as A
from tfm.tsrl import parse
from tfm.tsrl.ontology import Ontology

KB_SPEED = """
class Train { HasTrainSpeed(Train, Float); };
relation Limit(Train, Float);
relation SpeedWarning(Train);
rule R1 <超速> SpeedWarning(t) :- HasTrainSpeed(t, v), Limit(t, l), v > l priority 5;
"""

KB_MUST_STOP = """
class Train { };
class Signal { SignalColor(Signal, String); };
relation AtSignal(Train, Signal);
relation MustStop(Train);
rule R2 <红灯必停> MustStop(t) :- AtSignal(t, s), SignalColor(s, "red") priority 9;
"""

KB_OCCUPY = """
class Train { };
relation Occupies(Train, String);
relation Occupancy(Train, String, Float, String);
relation Closed(String);
"""

#: N14：容量题走知识库（占用窗在库里，题面只给容量值）
KB_CAPACITY = """
class Train { };
relation Occupancy(Train, String, Float, Float);
fact Occupancy(T1, Section_BC, 10, 20);
fact Occupancy(T2, Section_BC, 18, 23);
"""


#: N22：题面不给容量值，值只在库里——用来证明 N19 的"库"那一档真的用得上
KB_CAPACITY_ONLY = """
class Train { };
relation Occupancy(Train, String, Float, Float);
relation HasSectionCapacity(String, Float);
fact Occupancy(T1, Section_BC, 10, 20);
fact Occupancy(T2, Section_BC, 18, 23);
fact HasSectionCapacity(Section_BC, 1);
"""

#: N21/N22：库里两个互相矛盾的值——必须问清，不许挑一个
KB_CAPACITY_CLASH = """
class Train { };
relation Occupancy(Train, String, Float, Float);
relation HasSectionCapacity(String, Float);
fact Occupancy(T1, Section_BC, 10, 20);
fact Occupancy(T2, Section_BC, 18, 23);
fact HasSectionCapacity(Section_BC, 1);
fact HasSectionCapacity(Section_BC, 3);
"""


@dataclass(frozen=True)
class Scenario:
    name: str
    text: str
    expect_action: str
    expect_code: str
    kb: str = ""
    kb_kwargs: dict = field(default_factory=dict)
    as_of: float | None = None
    agent: str | None = None
    why: str = ""


def build(kb: str, **kwargs):
    """由 TSRL 源构造 (store, rules, ontology)。"""
    stmts = parse(kb) if kb else []
    onto = Ontology()
    if stmts:
        onto.compile(stmts)
    store = FactStore.load([s for s in A.iter_statements(stmts)], source="kb", **kwargs) \
        if stmts else FactStore()
    rules, diags = RuleStore.from_statements(stmts) if stmts else RuleStore.from_statements([])
    # 规则被拒收时绝不能静默：本文件第一版就写了一条不安全规则（头变量未在体内绑定），
    # 库是空的，场景却"跑过了"——这种假通过比报错危险得多。
    bad = [d for d in diags if str(getattr(d, "severity", getattr(d, "level", ""))) in ("error", "E")]
    if bad:
        raise ValueError(f"知识库有 {len(bad)} 条错误诊断：{[str(d) for d in bad]}")
    return store, rules, onto


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("s1-超速成立", "T1 速度 132 km/h，限速 120 km/h，是否超速？", "explain", "",
             KB_SPEED, why="库里没有速度事实，需并入本轮陈述后重判，且必须重跑检查"),
    Scenario("s2-未超速", "T1 速度 100 km/h，限速 120 km/h，是否超速？", "explain", "",
             KB_SPEED, why="同 s1，但结论应是否"),
    Scenario("s3-自证不得改判", "红灯，T1 必须停车。", "clarify", "evidence", KB_MUST_STOP,
             why="编译产物本身就是 MustStop(T1)，拿它证明它自己是循环论证"),
    Scenario("s4-域外拒答", "今天天气不错。", "refuse", "signature",
             why="不属受控句式，说了就是编"),
    Scenario("s5-缺时刻澄清", "T8 占用区段 A—B。", "clarify", "unbound",
             why="缺占用起始时刻，不许默认填 0"),
    Scenario("s6-数值可答", "T1 依次在三个区间产生延误 2 min、3 min、1.5 min。"
             "问：总延误是多少分钟？", "explain", "", why="数值任务走 K5 路线，须附复算"),
    Scenario("s7-数值缺参", "请尽量减少总延误。", "clarify", "unbound",
             why="只有目标没有参数，必须问，不许自选模型"),
    Scenario("s8-占用属事实陈述", "T1 自 10:00 起占用区段 B—C。", "explain", "", KB_OCCUPY,
             why="Occupies 是输入事实，不是规则头：陈述它即报告一条观察，可直接入库再判"),
    Scenario("s9-容量走知识库", "区段 B—C 容量为 1。是否存在资源冲突？", "explain", "",
             KB_CAPACITY,
             why="N14：占用窗在库里，题面只给容量值；结论必须来自 KB 而不是题面正则"),
    Scenario("s10-题面无值走库", "区段 B—C 是否满足容量约束？", "explain", "",
             KB_CAPACITY_ONLY,
             why="N22：题面不给值时由库供给；这是 N19「题面 > 库」里「库」那一档第一次真正生效"),
    Scenario("s11-阈值冲突要问清", "区段 B—C 是否满足容量约束？", "clarify", "threshold_conflict",
             KB_CAPACITY_CLASH,
             why="N21：库里 1 与 3 并存，不许挑一个答；必须问清才能继续"),
)


def run_one(sc: Scenario):
    from tfm.explain import answer

    store, rules, onto = build(sc.kb, **sc.kb_kwargs) if sc.kb else (None, None, None)
    return answer(sc.text, store=store, rules=rules, ontology=onto,
                  as_of=sc.as_of, agent=sc.agent)


def run_all() -> list[dict]:
    rows = []
    for sc in SCENARIOS:
        got = run_one(sc)
        code_ok = (sc.expect_code in got.codes) if sc.expect_code else True
        rows.append({
            "name": sc.name, "action": got.action, "expect_action": sc.expect_action,
            "codes": list(got.codes), "expect_code": sc.expect_code,
            "attempts": got.attempts, "trace": list(got.trace),
            "ok": got.action == sc.expect_action and code_ok,
            "text": got.text, "why": sc.why,
        })
    return rows
