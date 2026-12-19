"""N9 评测：TSWM 三性质的可执行检验（找反例，不证定理）。

三组检验都跑真实模块：

- P1 用 B3 家族的 15 条双时间夹具（含"未来才获知"的事实），扰动未来消息后比判定；
- P2 用一个小 Horn 规则库（含两跳链），比增量闭包与全量闭包、并逐条回证；
- P3 穷举 4³ = 64 条容量路径，把 N8 的事件扫描与独立的时间轴采样对照。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bench import gate_runner, g2_runner, schema  # noqa: E402
from tfm.gate import Gate  # noqa: E402
from tfm.knowledge.facts import Fact, FactStore  # noqa: E402
from tfm.knowledge.rules import RuleStore  # noqa: E402
from tfm.theory import (Trial, closure_trials, leakage_trials, safety_trials,  # noqa: E402
                        summarize)
from tfm.tsrl import compile_source, parse  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "outputs"

KB_HORN = """
class Train { HasTrainSpeed(Train, Float); };
relation Limit(Train, Float);
relation SpeedWarning(Train);
relation Alarm(Train);
rule R1 <超速> SpeedWarning(t) :- HasTrainSpeed(t, v), Limit(t, l), v > l priority 5;
rule R2 <告警> Alarm(t) :- SpeedWarning(t) priority 4;
"""

FACTS = [("Speed", "T1", 132.0), ("Limit", "T1", 120.0),
         ("Speed", "T2", 100.0), ("Limit", "T2", 120.0)]
EXTRA = [("Speed", "T3", 140.0), ("Limit", "T3", 90.0)]

POOL = [("T1", 2.0, 4.0), ("T2", 3.0, 6.0), ("T3", 5.0, 7.0), ("T4", 6.0, 8.0)]


def _mk(pred: str, *args) -> Fact:
    """常量按 TSRL 约定：大写开头的标识符不带引号（`T1`），浮点直接写。"""
    text = ", ".join(f"{a:g}" if isinstance(a, float) else str(a) for a in args)
    atom = parse(f"fact {pred}({text});")[0].atom
    return Fact.from_ast(atom, source="fixture")


# ------------------------------------------------------------------ P1

def run_p1() -> dict:
    inputs = schema.load_inputs(HERE / "samples" / "input.jsonl")
    cases = g2_runner._cases()
    trials, per = [], {}
    for s in inputs:
        if s.task != "b3_bitemporal":
            continue
        fx = gate_runner.build_fixture(s.family_id, cases[s.sample_id], s.input)
        res = compile_source(fx.src)
        if not res.ok:
            per[s.sample_id] = {"skipped": "编译失败"}
            continue
        store = FactStore()
        for spec in fx.facts:
            atom = parse(f"fact {spec['text']};")[0].atom
            store.add(Fact.from_ast(atom, source=spec.get("source", "fixture"),
                                    agent=spec.get("agent"),
                                    t_valid=tuple(spec["t_valid"]) if spec.get("t_valid") else None,
                                    t_known=spec.get("t_known"),
                                    t_recv=spec.get("t_recv", 0.0)))
        rules, _ = RuleStore.from_statements(res.statements)
        got = leakage_trials(store, rules, res.ontology, fx.query,
                             agent=s.agent, as_of=s.as_of)
        trials.extend(got)
        per[s.sample_id] = {"family": s.family_id, "as_of": s.as_of,
                            "agent": s.agent, "n": len(got),
                            "failed": [t.name for t in got if not t.ok]}

    # 合成用例：B3 的夹具全是字符串状态，没有数值参数，因而测不到"改未来值"这条。
    # 补一条带数值的未来事实，专门打 `_bump_value` 那条分支。
    res = compile_source(KB_HORN)
    rules, _ = RuleStore.from_statements(res.statements)
    store = FactStore()
    store.add(Fact.from_ast(parse("fact HasTrainSpeed(T1, 132.0);")[0].atom, t_known=100.0))
    store.add(Fact.from_ast(parse("fact Limit(T1, 120.0);")[0].atom, t_known=0.0))
    got = leakage_trials(store, rules, res.ontology, "SpeedWarning(T1)",
                         agent=None, as_of=20.0)
    trials.extend(got)

    # 区分力自检：若这条用例本来就判不出差别，上面的"扰动了也没变"毫无意义。
    gate = Gate(store, rules, res.ontology)
    cold = gate.decide("SpeedWarning(T1)", as_of=20.0).verdict.value
    warm = gate.decide("SpeedWarning(T1)", as_of=110.0).verdict.value
    trials.append(Trial("P1 用例具备区分力（τ=20 未知、τ=110 成立）",
                        cold == "UNKNOWN" and warm == "ENTAILED",
                        f"τ=20 → {cold}；τ=110 → {warm}"))
    per["synthetic-numeric-future"] = {
        "family": "synthetic", "as_of": 20.0, "agent": None, "n": len(got) + 1,
        "failed": [t.name for t in trials if not t.ok and t.name.startswith("P1 用例")],
        "trial_names": [t.name for t in got] + ["P1 用例具备区分力（τ=20 未知、τ=110 成立）"]}
    return {"trials": trials, "per_sample": per}


# ------------------------------------------------------------------ P2

def run_p2() -> dict:
    res = compile_source(KB_HORN)
    rules, diags = RuleStore.from_statements(res.statements)
    errors = [str(d) for d in res.errors()]
    if errors or any(getattr(d, "severity", "") == "error" for d in diags):
        raise RuntimeError(f"规则库有错，不能拿它做性质检验：{errors}")
    store = FactStore()
    for pred, train, val in FACTS:
        store.add(_mk(pred, train, val))
    extra = [_mk(p, t, v) for p, t, v in EXTRA]
    trials = closure_trials(store, rules, extra=extra)
    return {"trials": trials,
            "note": "两跳链 R1→R2，用来检验半朴素求值是否漏解"}


# ------------------------------------------------------------------ P3

def run_p3() -> dict:
    trials = safety_trials(capacity=1, pool=POOL, depth=3)
    return {"trials": trials, "paths": len(POOL) ** 3}


def _p1_section(trials: list) -> list[str]:
    """P1 逐条列会变成 38 行几乎一样的表，按扰动类型聚合才有信息量。"""
    groups: dict[str, list] = {}
    for t in trials:
        key = ("基线可判定" if t.name.startswith("P1 基线") else
               "区分力自检" if "区分力" in t.name else
               "抹掉未来事实" if "抹掉" in t.name else
               "改未来事实的值" if "改" in t.name else
               "追加更晚的事实" if "追加" in t.name else t.name)
        groups.setdefault(key, []).append(t)
    L = ["| 扰动类型 | 次数 | 失败 | 有代表性的判定变化 |", "|---|---|---|---|"]
    for key, items in groups.items():
        bad = sum(1 for t in items if not t.ok)
        sample = next((t.detail for t in items if "→" in t.detail), items[0].detail)
        L.append(f"| {key} | {len(items)} | {bad} | {sample} |")
    return L


def build_report(p1: dict, p2: dict, p3: dict) -> str:
    L = ["# N9 TSWM 三性质的可执行检验（真实运行结果）", "",
         "生成脚本：`bench/property_runner.py`。**这是找反例，不是证明**："
         "没有反例只说明「本次样本未被反驳」。", ""]

    s1 = summarize(p1["trials"])
    L += ["## 1 P1 获知时序非泄漏（B3 夹具 × 扰动未来消息）", "",
          f"检验项 {s1['total']}，失败 {s1['failed']}。"
          "做法：对每条样本，扰动 `t_known > τ` 的事实后，`Gate(as_of=τ)` 的判定必须逐字相同。", ""]
    L += _p1_section(p1["trials"])
    if s1["failures"]:
        L += ["", "**失败项**：" + "；".join(s1["failures"][:5])]
    L.append("")

    for title, data in (("## 2 P2 有限 Horn 的单调性与完备性", p2),
                        ("## 3 P3 约束条件安全性（穷举路径）", p3)):
        s = summarize(data["trials"])
        L += [title, "", f"检验项 {s['total']}，失败 {s['failed']}。", ""]
        L.append("| 检验项 | 结果 | 说明 |")
        L.append("|---|---|---|")
        for t in data["trials"]:
            L.append(f"| {t.name} | {'✅' if t.ok else '❌'} | {t.detail} |")
        L.append("")

    L += ["## 4 每条性质现在能说什么", "",
          "| 性质 | 可写进论文的表述 | 不能写 |",
          "|---|---|---|",
          "| P1 | 在 15 组双时间夹具上，扰动 τ 之后获知的记录（抹掉/改值/追加）均不改变 τ 时刻判定 | "
          "\"实现了信息不泄漏\"（只在有限样本上检验过） |",
          "| P2 | 小 Horn 库上增量闭包与全量闭包逐键相同，每条派生事实都能被独立证明器回证 | "
          "\"最小模型正确\"（未对全部模型量化，只是样本内一致） |",
          "| P3 | 4³ 条容量路径上，逐步检验与末态检验一致，且与独立采样一致 | "
          "\"约束全局安全\"（只覆盖枚举到的转移形态） |",
          "", "## 5 已知缺口", "",
          "1. P1 只覆盖 `Gate` 的判定，未覆盖 `answer()` 的澄清与修复路径。",
          "2. P2 不含撤销（retract）后的重算——那会把性质 2 的「单调」前提打破，需要单独定义语义。",
          "3. P3 的转移只有「加一条占用」，没有「撤出」「延长」，也没有跨区段迁移。",
          "4. 三条性质都只在**有限枚举**上检验；枚举边界见各节 `检验项` 的说明。"]
    return "\n".join(L) + "\n"


def main() -> int:
    p1, p2, p3 = run_p1(), run_p2(), run_p3()
    OUT.mkdir(exist_ok=True)
    (OUT / "n9_report.md").write_text(build_report(p1, p2, p3), encoding="utf-8")
    detail = {k: {"trials": [t.__dict__ for t in v["trials"]],
                  **{kk: vv for kk, vv in v.items() if kk != "trials"}}
              for k, v in (("p1", p1), ("p2", p2), ("p3", p3))}
    (OUT / "n9_detail.json").write_text(json.dumps(detail, ensure_ascii=False, indent=2),
                                        encoding="utf-8")
    total = sum(len(v["trials"]) for v in (p1, p2, p3))
    failed = sum(1 for v in (p1, p2, p3) for t in v["trials"] if not t.ok)
    print(f"检验项 {total}，失败 {failed}")
    for v in (p1, p2, p3):
        for t in v["trials"]:
            if not t.ok:
                print("  ❌", t.name, "|", t.detail)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
