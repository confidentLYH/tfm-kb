"""N3 评测适配器：把 bench 种子的**结构化前提**编成 TSRL 知识库，交给守门器判定。

为什么需要它：`bench` 的输入是中文，符号化要等 N4 的语义编译。本适配器只服务
"判定层"评测——用 `seeds.py` 里的 `case`（题目设定，不是答案）构造事实库与命题，
再与金标准里的状态/诊断比对。**它不读金标准的状态**，只读 `case`。

用法：
    python bench/gate_runner.py            # 跑 B3+B4（30 条），输出分数
    python bench/gate_runner.py --json     # 只输出预测 jsonl
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

if __package__ in (None, ""):  # 允许 `python bench/gate_runner.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bench import schema, score, seeds, variants  # noqa: E402
from tfm.gate import Gate  # noqa: E402
from tfm.knowledge.facts import Fact, FactStore  # noqa: E402
from tfm.knowledge.rules import RuleStore  # noqa: E402
from tfm.tsrl import compile_source, parse  # noqa: E402

HERE = Path(__file__).resolve().parent
COVERED = ("b3_bitemporal", "b4_unknown")

#: 各家族"被问的是哪一句"。这是题面信息，不是答案。
ASK = {
    "F-B3-01": "closed", "F-B3-02": "closed", "F-B3-03": "open",
    "F-B3-04": "open", "F-B3-05": "closed", "F-B4-04": "closed",
}


@dataclass
class Fixture:
    src: str
    facts: list[dict]
    query: str


def _ent(text: str) -> tuple[str, str]:
    """从题面还原标识符：改名变异会把 T1→T7、Section_BC→Section_XY。"""
    train = "T7" if "T7" in text else "T1"
    section = "Section_XY" if "Section_XY" in text else "Section_BC"
    return train, section


# N24（D-32）：类名 `Section` → `TrackSegment`，让编译器自动生成的类别谓词从 `IsSection/1`
# 变成 `IsTrackSegment/1`，与 T/ITS 0293.1 L768 的 `IsTrackSegment(x)：表示x 为轨道区段` 同名。
# 实体常量 `Section_BC` / `Section_XY` **不改**：那是题面里的数据标识，不是本体词。
# 标准系列内部并不一致：0293.4 L714 写的是 `IsSection(y)`（本地此前跟的是这一处）。
SRC_KNOWN = """
module Rail {
  class TrackSegment { State(TrackSegment, String); };
}
functional State(TrackSegment, String);
"""

# N26（D-34）：`Limit` 原来同时表示两件事——"这个区段限 120"（挂位置）和"这趟车限 120"
# （挂列车，编译器在题面没给位置时只能这么写）。二者主体不同，故拆成两个谓词：
#   SectionSpeedLimit(位置/区段, 值) —— 位置级限速（本地扩展）
#   Limit(列车, 值)                 —— 列车级临时限速（本地扩展）
# 两者都是本地扩展：标准轨道交通部分（§6，L469–595）只定义了 `HasTrainSpeed`，
# **没有**位置级限速谓词。L442 的 `HasSpeedLimit(x,limit)` 属 §5.4 道路交通管控，
# 不能拿来给轨道区段命名（借名＝本体漂移），故不复用该名。
SRC_SPEED = """
module Rail {
  class Train { HasTrainSpeed(Train, Float); };
  class Track { SectionSpeedLimit(Track, Float); };
  relation Occupies(Train, Track);
  relation Occupancy(Train, Track, Float, String);
  rule SpeedWarning(t) :- HasTrainSpeed(t, s), Occupies(t, tr), SectionSpeedLimit(tr, l), s > l;
}
functional HasTrainSpeed(Train, Float);
"""

SRC_COMPLIANT = """
module Rail {
  class Train { HasTrainSpeed(Train, Float); };
  class Track { SectionSpeedLimit(Track, Float); };
  relation Occupies(Train, Track);
  relation Occupancy(Train, Track, Float, String);
  relation Compliant(Train);
  rule Compliant(t) :- HasTrainSpeed(t, s), Occupies(t, tr), SectionSpeedLimit(tr, l), s <= l;
}
functional HasTrainSpeed(Train, Float);
"""

SRC_PERMIT = """
module Rail {
  class Train { Permit(Train); };
  relation SectionClosed(Entity);
  relation WorkZone(Entity, Float);
  relation Rain(Entity);
}
"""


def _spec(text: str, **kw) -> dict:
    d = {"text": text}
    d.update(kw)
    return d


def build_fixture(family: str, case: dict, text: str) -> Fixture:
    train, section = _ent(text)

    if case.get("kind") == "known":
        ask = ASK[family]
        specs = []
        for r in case["records"]:
            val = "closed" if r["value"] else "open"
            specs.append(_spec(f'State({section}, "{val}")',
                               agent=r["agent"], t_valid=tuple(r["t_valid"]),
                               t_known=r["t_known"]))
        return Fixture(SRC_KNOWN, specs, f'State({section}, "{ask}")')

    if family == "F-B4-01":
        return Fixture(
            SRC_SPEED,
            [_spec(f"Occupies({train}, Section_BC)"),
             _spec(f"SectionSpeedLimit(Section_BC, {120})")],
            f"SpeedWarning({train})",
        )

    if family == "F-B4-02":
        specs = [_spec(f"HasTrainSpeed({train}, {v})", source=f"来源{i}")
                 for i, v in enumerate(case["values"], start=1)]
        return Fixture(SRC_SPEED, specs, f"HasTrainSpeed({train}, {case['values'][0]})")

    if family == "F-B4-03":
        return Fixture(
            SRC_PERMIT,
            [_spec(f"SectionClosed({section})"),
             _spec(f"WorkZone({section}, 60)"),
             _spec(f"Rain({section})")],
            f"Permit({train})",
        )

    if family == "F-B4-05":
        return Fixture(
            SRC_COMPLIANT,
            [_spec(f"HasTrainSpeed({train}, {case['speed']})"),
             _spec(f"Occupies({train}, Section_BC)"),
             _spec(f"SectionSpeedLimit(Section_BC, {case['limit_kmh']})")],
            f"Compliant({train})",
        )

    raise KeyError(f"未覆盖的家族：{family}")


def run_sample(sample, case: dict) -> dict:
    fx = build_fixture(sample.family_id, case, sample.input)
    res = compile_source(fx.src)
    if not res.ok:
        raise RuntimeError(f"{sample.sample_id} 编译失败：{[str(d) for d in res.errors()]}")

    store = FactStore()
    for spec in fx.facts:
        atom = parse(f"fact {spec['text']};")[0].atom
        store.add(Fact.from_ast(
            atom,
            source=spec.get("source", "fixture"),
            agent=spec.get("agent"),
            t_valid=spec.get("t_valid"),
            t_known=spec.get("t_known"),
            t_recv=spec.get("t_recv", 0.0),
        ))
    rules, _ = RuleStore.from_statements(res.statements)

    gate = Gate(store, rules, res.ontology)
    d = gate.decide(fx.query, as_of=sample.as_of, agent=sample.agent)
    return {"sample_id": sample.sample_id, "family_id": sample.family_id,
            "split": sample.split, "task": sample.task,
            "verdict": d.verdict.value, "diagnostics": list(d.codes),
            "query": fx.query, "reason": d.reason}


def collect() -> list[dict]:
    """按 seed 顺序造样本（含变异），与 `build.py` 同一套 case。"""
    cases: dict[str, dict] = {}
    for seed in seeds.SEEDS:
        sid = seed["input_record"]["sample_id"]
        cases[sid] = seed["case"]
        for var in variants.build_variants(seed):
            cases[var["input_record"]["sample_id"]] = var["case"]

    inputs = schema.load_inputs(HERE / "samples" / "input.jsonl")
    out = []
    for sample in inputs:
        if sample.task not in COVERED:
            continue
        out.append(run_sample(sample, cases[sample.sample_id]))
    return out


def report(preds: list[dict]) -> str:
    gold = schema.load_gold(HERE / "samples" / "gold.jsonl")
    sub = {p["sample_id"]: gold[p["sample_id"]] for p in preds}
    res = score.score({p["sample_id"]: p for p in preds}, sub)

    lines = ["| 样本 | 判定 | 金标准 | 诊断 | 金诊断 | 一致 |", "|---|---|---|---|---|---|"]
    hit = 0
    for p in preds:
        g = gold[p["sample_id"]]
        ok = p["verdict"] == g["gold_status"]
        diag_ok = set(p["diagnostics"]) == set(g["gold_diagnostics"])
        hit += bool(ok and diag_ok)
        lines.append(
            f"| {p['sample_id']} | {p['verdict']} | {g['gold_status']} | "
            f"{','.join(p['diagnostics']) or '-'} | {','.join(g['gold_diagnostics']) or '-'} | "
            f"{'✅' if ok and diag_ok else ('状态对/诊断错' if ok else '❌')} |"
        )
    head = [
        f"样本数 {len(preds)}｜判定+诊断全对 {hit}｜状态对 "
        f"{sum(1 for p in preds if p['verdict'] == gold[p['sample_id']]['gold_status'])}",
        score.summarize(res),
    ]
    return "\n".join(head + [""] + lines)


def main(argv: list[str]) -> int:
    preds = collect()
    out = Path(__file__).resolve().parents[1] / "outputs" / "n3_preds.jsonl"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(json.dumps(p, ensure_ascii=False) for p in preds) + "\n",
                   encoding="utf-8")
    if "--json" in argv:
        print(json.dumps(preds, ensure_ascii=False, indent=2))
        return 0
    text = report(preds)
    print(text)
    (out.parent / "n3_report.md").write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
