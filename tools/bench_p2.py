"""性能标定脚本：分规模测量入库/闭包/证明耗时，用于确定 P2 的门槛值。

运行：$env:PYTHONPATH="src"; python tools/bench_p2.py
"""

from __future__ import annotations

import time

from tfm.knowledge import Fact, FactStore, RuleStore
from tfm.reasoning import forward_chain, prove
from tfm.tsrl import compile_source
from tfm.tsrl import ast as A

DOMAIN = """
class Train { HasTrainSpeed(Train, Float); };
class Track { };
relation OnTrack(Train, Track);
"""


def build(n_facts: int, n_rules: int):
    facts = [f"fact HasTrainSpeed(T{i % 500}, {(i % 200) + 1});" for i in range(n_facts)]
    facts += [f"fact OnTrack(T{i % 500}, Track_{i % 20});" for i in range(100)]
    rules = []
    for i in range(n_rules):
        if i % 2 == 0:
            rules.append(f"rule R{i} Over{i}(v) :- HasTrainSpeed(v, s), s > {i % 150 + 1} priority {i % 9};")
        else:
            rules.append(f"rule R{i} Chain{i}(v) :- Over{i - 1}(v) priority {i % 9};")
    t0 = time.perf_counter()
    res = compile_source(DOMAIN + "\n".join(rules + facts))
    t_compile = time.perf_counter() - t0
    assert res.ok, [str(d) for d in res.check.diagnostics]
    store = FactStore()
    t0 = time.perf_counter()
    for st in res.statements:
        if isinstance(st, A.Fact):
            store.add(Fact.from_ast(st.atom, source="bulk"))
    t_load = time.perf_counter() - t0
    ruleset, _ = RuleStore.from_statements(res.statements)
    return store, ruleset, t_compile, t_load


def bench(n_facts: int, n_rules: int) -> dict:
    store, rules, t_compile, t_load = build(n_facts, n_rules)
    t0 = time.perf_counter()
    res = forward_chain(store, rules, max_iter=10)
    t_fwd = time.perf_counter() - t0
    goal = A.Func("Over0", (A.Const("T7"),))
    t0 = time.perf_counter()
    ok = prove(store, rules, goal).success
    t_prove = (time.perf_counter() - t0) * 1000
    return {"facts": n_facts, "rules": n_rules, "compile_s": t_compile,
            "load_s": t_load, "fwd_s": t_fwd, "added": len(res.added),
            "iters": res.iterations, "prove_ms": t_prove, "prove_ok": ok}


if __name__ == "__main__":
    import sys

    scales = [(1000, 20), (2000, 40), (5000, 100), (10000, 200)]
    if len(sys.argv) >= 3:
        scales = [(int(sys.argv[1]), int(sys.argv[2]))]
    for nf, nr in scales:
        r = bench(nf, nr)
        print(f"facts={r['facts']:>6} rules={r['rules']:>4} | compile {r['compile_s']:6.2f}s "
              f"| load {r['load_s']:5.2f}s | fwd {r['fwd_s']:6.2f}s "
              f"(+{r['added']}, {r['iters']} it) | prove {r['prove_ms']:6.1f}ms", flush=True)

