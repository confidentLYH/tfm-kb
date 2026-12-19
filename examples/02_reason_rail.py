"""P2 端到端演示：从 TSRL 源码到可解释结论。

覆盖：规则元数据解析 → 事实入库 → 前向闭包 → 反向证明 → 证据链 → 冲突检测与消解 → 审计链。

运行：
    $env:PYTHONPATH="src"; python examples/02_reason_rail.py
"""

from __future__ import annotations

import json

from tfm.knowledge import Fact, FactStore, RuleStore
from tfm.reasoning import IncrementalEngine, forward_chain, prove
from tfm.reasoning.explain import why, why_not
from tfm.tsrl import compile_source
from tfm.tsrl import ast as A
from tfm.validation import AuditLog, detect_conflicts, resolve

SOURCE = """
class Track { TrackOccupancy(Track, String); };
class Train { HasTrainSpeed(Train, Float); };
class Signal { SignalColor(Signal, String); };

relation OnTrack(Train, Track);
relation Approaching(Train, Signal);
relation PlannedRoute(Train, Track);
relation HasPriority(Train, Int);

relation SpeedWarning(Train);
relation MustStop(Train);
relation RouteConflict(Train, Train, Track);
relation TransferTo(Train, Track);

rule R1 <状态识别规则> SpeedWarning(t) :-
    HasTrainSpeed(t, v), v > 120
    priority 5 category 状态识别;

rule R2 <行为触发规则> MustStop(t) :-
    Approaching(t, s), SignalColor(s, "red")
    priority 9 category 行为触发;

rule R3 <协同推理规则> RouteConflict(t1, t2, k) :-
    PlannedRoute(t1, k), OnTrack(t2, k), PlannedRoute(t2, k),
    HasPriority(t1, p1), HasPriority(t2, p2), p1 < p2
    priority 7 category 协同推理;

rule R4 <优先级推理规则> TransferTo(t2, k2) :-
    RouteConflict(t1, t2, k), TrackOccupancy(k2, "free")
    priority 3 category 优先级推理;

fact HasTrainSpeed(PassengerTrain1, 160);
fact HasTrainSpeed(FreightTrain1, 60);
fact OnTrack(FreightTrain1, TrackA);
fact OnTrack(FreightTrain2, TrackB);
fact PlannedRoute(PassengerTrain1, TrackA);
fact PlannedRoute(FreightTrain1, TrackA);
fact HasPriority(PassengerTrain1, 1);
fact HasPriority(FreightTrain1, 2);
fact TrackOccupancy(TrackC, "free");
fact Approaching(FreightTrain1, Sig_1);
fact SignalColor(Sig_1, "red");
fact SignalColor(Sig_1, "green");
"""


def main() -> None:
    compiled = compile_source(SOURCE)
    assert compiled.ok, [str(d) for d in compiled.check.diagnostics]
    onto = compiled.ontology
    print(f"1) 编译通过：{len(compiled.statements)} 条语句，"
          f"签名 {len(onto.signatures())} 个，诊断 {len(compiled.check.diagnostics)} 条")

    store = FactStore.load(compiled.statements, source="railway_dispatch")
    rules, _ = RuleStore.from_statements(compiled.statements)
    print(f"2) 入库：{len(store)} 条观测事实；规则 {len(rules)} 条")
    for spec in rules.ordered():
        print(f"   - {spec.rule_id} <{spec.name}> priority={spec.priority} "
              f"category={spec.category} specificity={spec.specificity}")

    print("3) 反向证明 SpeedWarning(PassengerTrain1)（此时库中尚无派生事实）：")
    proof = prove(store, rules, A.Func("SpeedWarning", (A.Const("PassengerTrain1"),)))
    steps = [f"{s['kind']}:{s.get('rule_id') or s['goal']}" for s in proof.steps]
    print(f"   成功={proof.success} 步骤={steps}")

    result = forward_chain(store, rules, t=0.0)
    print(f"4) 前向闭包：迭代 {result.iterations} 轮，收敛={result.saturated}，"
          f"新增 {len(result.added)} 条派生事实")
    for f in result.added:
        print(f"   + {f.text:<34} ← {f.rule_id}  前提 {list(f.premises)}")

    print("5) 证据链（why）：")
    tree = why(store, A.Func("SpeedWarning", (A.Const("PassengerTrain1"),)))
    print(json.dumps(tree, ensure_ascii=False, indent=2))

    print("6) 为什么 FreightTrain1 没有超速告警（why_not）：")
    res = why_not(store, rules, A.Func("SpeedWarning", (A.Const("FreightTrain1"),)))
    for att in res["attempts"]:
        print(f"   规则 {att['rule_id']} 适用={att['applicable']} 阻塞点={att['failed_at']}")

    print("7) 冲突检测与消解：")
    conflicts = detect_conflicts(store, onto)
    for c in conflicts:
        print(f"   [{c.kind}] {c.subject}: {c.detail}")
    for r in resolve(conflicts, rules):
        if r.principle == "unresolved":
            print(f"   → 三条原则均不适用：保留全部 {len(r.losers) + 1} 条事实待人工裁决")
        else:
            print(f"   → 依据 {r.principle}：保留 {r.winner.text}，压制 {[f.text for f in r.losers]}")

    print("8) 审计链：")
    log = AuditLog()
    for f in result.added:
        log.append("derive", rule=f.rule_id, conclusion=f.text, premises=list(f.premises))
    ok, msg = log.verify()
    print(f"   记录 {len(log.records)} 条，校验 {ok}：{msg}")

    print("9) 增量更新（§8.5）：撤掉 PassengerTrain1 的车速观测")
    eng = IncrementalEngine(store, rules)
    speed_key = next(f.key for f in store.facts()
                     if f.text == "HasTrainSpeed(PassengerTrain1, 160)")
    delta = eng.retract(speed_key)
    print(f"   失效 {len(delta.removed)} 条：{delta.removed}")
    remaining = [f.text for f in store.facts()]
    print(f"   撤回后库内剩余：{remaining}")
    print(f"   SpeedWarning 仍成立？{store.has(A.Func('SpeedWarning', (A.Const('PassengerTrain1'),)))}")
    print(f"   与全量重算一致？{eng.closure_equals_full()}")


if __name__ == "__main__":
    main()
