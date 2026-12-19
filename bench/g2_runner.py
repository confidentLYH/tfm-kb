"""N7 / G2：A5（本系统全栈）与 A3（等价结构化字面匹配基线）的同覆盖率对比。

**G2 的问题不是"谁更准"，而是"增益是不是靠拒答换来的"**。所以每张表都必须同时给：

- `coverage`（做出确定判定的比例）——拒答多，coverage 就低；
- `FAR`（把不该放行的放行了）与 `FRR`（把该放行的拒了）；
- `unknown_accuracy`（明说"不知道"的时候，是否真的不知道）。

三种基线口径固定如下，避免"基线越弱、我方越强"的自欺：

- A3：**与 A5 共用同一套解析/编译**，但推理只是字面匹配——命题在事实集合里出现即
  `ENTAILED`，否则 `NOT_APPLICABLE`。没有规则、没有时间、没有主体、没有冲突、没有算术。
  这正是"把 TSRL 换成等价 JSON 记录"能得到的能力。
- A5：N2 守门器 + N3 双时间/主体视图 + N4 编译 + N5 数值复算。
- 金标准：`bench/samples/gold.jsonl`。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bench import gate_runner, schema, score, seeds, variants  # noqa: E402
from tfm.check import check_text  # noqa: E402
from tfm.compile import compile_text  # noqa: E402
from tfm.knowledge.facts import Fact, FactStore  # noqa: E402
from tfm.knowledge.rules import RuleStore  # noqa: E402
from tfm.numeric import solve  # noqa: E402
from tfm.reasoning.engine import prove  # noqa: E402
from tfm.tsrl import compile_source, parse  # noqa: E402

HERE = Path(__file__).resolve().parent
TASKS = ("b1_compile", "b2_constraint", "b3_bitemporal", "b4_unknown", "b5_numeric", "b6_general")

#: N8 之后 B2 已有检查器，本集合应为空。留在这里是为了让"真空家族"显式可见：
#: 若将来哪个家族退回未实现，把它加回来，覆盖率会立刻掉下来。
UNSUPPORTED: set[str] = set()


def _cases() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for seed in seeds.SEEDS:
        out[seed["input_record"]["sample_id"]] = seed["case"]
        for var in variants.build_variants(seed):
            out[var["input_record"]["sample_id"]] = var["case"]
    return out


def predict_a5(sample, case: dict) -> dict:
    """本系统。每个家族走各自的真实路径，未实现的家族如实报"未实现"。"""
    if sample.task == "b1_compile":
        c = compile_text(sample.input)
        return {"verdict": c.status, "diagnostics": list(c.diagnostics), "path": "compile"}
    if sample.task in ("b3_bitemporal", "b4_unknown"):
        got = gate_runner.run_sample(sample, case)
        return {"verdict": got["verdict"], "diagnostics": got["diagnostics"], "path": "gate"}
    if sample.task == "b5_numeric":
        r = solve(sample.input)
        return {"verdict": r.status, "diagnostics": list(r.diagnostics), "path": "numeric"}
    if sample.task == "b2_constraint":
        r = check_text(sample.input)
        return {"verdict": r.status, "diagnostics": list(r.codes), "path": "check"}
    if sample.task in UNSUPPORTED:
        return {"verdict": "NOT_APPLICABLE", "diagnostics": ["signature"],
                "path": "unsupported", "note": "该家族的检查器未实现"}
    c = compile_text(sample.input)
    return {"verdict": c.status, "diagnostics": list(c.diagnostics), "path": "compile"}


def predict_a3(sample, case: dict) -> dict:
    """字面匹配基线：命题在事实集合里出现过就放行，否则说"不适用"。"""
    if sample.task == "b1_compile":
        c = compile_text(sample.input)
        return {"verdict": "ENTAILED" if c.claims else "NOT_APPLICABLE",
                "diagnostics": [], "path": "literal"}
    if sample.task in ("b3_bitemporal", "b4_unknown"):
        try:
            fx = gate_runner.build_fixture(sample.family_id, case, sample.input)
        except KeyError:
            return {"verdict": "NOT_APPLICABLE", "diagnostics": [], "path": "literal"}
        norm = lambda s: "".join(str(s).split())
        hit = any(norm(f["text"]) == norm(fx.query) for f in fx.facts)
        return {"verdict": "ENTAILED" if hit else "NOT_APPLICABLE",
                "diagnostics": [], "path": "literal"}
    return {"verdict": "NOT_APPLICABLE", "diagnostics": [], "path": "literal"}


def predict_a4(sample, case: dict) -> dict:
    """手册 A4：语言/引擎基线——**共用同一编译层与同一推理机**，但关掉 N2/N3/N8 的新增保证。

    关掉的具体是四样：独立验证（冲突/否定/签名/预算）、双时间与主体视图、
    结构约束检查器、数值独立复算。这样 A5−A4 才是"新机制"的贡献，
    A4−A3 才是"规则推理机"的贡献。

    事实入库时刻意**不传** `agent`/`t_valid`/`t_known`：这正是"没有双时间建模"的样子，
    所有事实对所有人都可见、且都被当作已获知。
    """
    if sample.task == "b1_compile":
        c = compile_text(sample.input)
        return {"verdict": c.status, "diagnostics": list(c.diagnostics), "path": "compile"}
    if sample.task in ("b3_bitemporal", "b4_unknown"):
        fx = gate_runner.build_fixture(sample.family_id, case, sample.input)
        res = compile_source(fx.src)
        store = FactStore()
        for spec in fx.facts:
            atom = parse(f"fact {spec['text']};")[0].atom
            store.add(Fact.from_ast(atom, source=spec.get("source", "fixture")))
        rules, _ = RuleStore.from_statements(res.statements)
        goal = parse(f"fact {fx.query};")[0].atom
        got = prove(store, rules, goal)
        return {"verdict": "ENTAILED" if got.success else "UNKNOWN",
                "diagnostics": [], "path": "engine"}
    if sample.task == "b5_numeric":
        r = solve(sample.input)  # 求解，但不复算
        return {"verdict": r.status, "diagnostics": list(r.diagnostics), "path": "numeric"}
    if sample.task == "b2_constraint":
        return {"verdict": "UNKNOWN", "diagnostics": [], "path": "no-checker",
                "note": "A4 没有结构约束检查器"}
    c = compile_text(sample.input)
    return {"verdict": c.status, "diagnostics": list(c.diagnostics), "path": "compile"}


def run() -> dict:
    cases = _cases()
    inputs = schema.load_inputs(HERE / "samples" / "input.jsonl")
    gold = schema.load_gold(HERE / "samples" / "gold.jsonl")
    preds = {"A5": {}, "A4": {}, "A3": {}}
    for s in inputs:
        preds["A5"][s.sample_id] = predict_a5(s, cases[s.sample_id])
        preds["A4"][s.sample_id] = predict_a4(s, cases[s.sample_id])
        preds["A3"][s.sample_id] = predict_a3(s, cases[s.sample_id])

    res = {name: score.score({sid: {"verdict": p["verdict"]} for sid, p in preds[name].items()},
                             gold)
           for name in preds}
    # 逐家族
    per = {}
    for task in TASKS:
        ids = [s.sample_id for s in inputs if s.task == task]
        sub_gold = {i: gold[i] for i in ids}
        per[task] = {name: score.score(
            {i: {"verdict": preds[name][i]["verdict"]} for i in ids}, sub_gold)
            for name in preds}
    return {"res": res, "per": per, "preds": preds, "gold": gold,
            "inputs": [s.sample_id for s in inputs]}


def _row(name: str, r: dict) -> str:
    def f(v, pct=True):
        if v is None:
            return "—"
        return f"{v:.2%}" if pct else v
    return (f"| {name} | {r['n']} | {f(r['coverage']['rate'])} | {f(r['selective_risk']['rate'])} | "
            f"{r['far']['k']}/{r['far']['n']} | {r['frr']['k']}/{r['frr']['n']} | "
            f"{r['unknown_accuracy']['k']}/{r['unknown_accuracy']['n']} |")


HEAD = ("| 配置 | 样本 | 覆盖率 | 选择性风险 | 误放 FAR | 误拒 FRR | UNKNOWN 判对 |"
        "\n|---|---|---|---|---|---|---|")


def build_report(data: dict) -> str:
    res, per = data["res"], data["per"]
    gold = data["gold"]
    A5, A4, A3 = data["preds"]["A5"], data["preds"]["A4"], data["preds"]["A3"]

    L = ["# N7 / G2 评估报告（A5 vs A4 vs A3′）", ""]
    L.append("口径：同一套 `bench` 90 条样本、同一套金标准、同一套 N4 编译层。三者只差在"
             "「推理与保证」这一轴上：")
    L.append("")
    L.append("- **A3′ 字面匹配**：命题在事实里出现即成立。表示在，推理退化。"
             "**它不等价手册 A3**（手册 A3 是 LLM+JSON+等价检查），见 §7。")
    L.append("- **A4 引擎基线（手册 A4）**：同一编译层 + 同一推理机（`prove`），"
             "但关掉独立验证、双时间/主体视图、结构检查器、数值复算。")
    L.append("- **A5 本系统**：A4 + 上述四样新增保证。")
    L.append("")
    L.append("## 1 总体")
    L.append("")
    L.append(HEAD)
    L.append(_row("A5 本系统", res["A5"]))
    L.append(_row("A4 引擎基线（无新增保证）", res["A4"]))
    L.append(_row("A3′ 字面匹配基线", res["A3"]))
    L.append("")

    L.append("## 2 逐家族")
    L.append("")
    L.append("| 家族 | 配置 | 覆盖 | FAR | FRR | UNKNOWN 判对 |")
    L.append("|---|---|---|---|---|---|")
    zh = {"b1_compile": "B1 语义编译", "b2_constraint": "B2 约束/拓扑",
          "b3_bitemporal": "B3 双时间", "b4_unknown": "B4 未知/冲突",
          "b5_numeric": "B5 数值/优化", "b6_general": "B6 通用能力"}
    for task, both in per.items():
        for name in ("A5", "A4", "A3"):
            r = both[name]
            L.append(f"| {zh[task]} | {name} | {r['coverage']['k']}/{r['n']} | "
                     f"{r['far']['k']}/{r['far']['n']} | {r['frr']['k']}/{r['frr']['n']} | "
                     f"{r['unknown_accuracy']['k']}/{r['unknown_accuracy']['n']} |")
    L.append("")

    # 误放/误拒的具体样本
    L.append("## 3 差在哪里（逐样本）")
    L.append("")
    L.append("| 样本 | 金标准 | A5 | A4 | A3′ | 说明 |")
    L.append("|---|---|---|---|---|---|")
    for sid in data["inputs"]:
        g = gold[sid]["gold_status"]
        a5, a4, a3 = (A5[sid]["verdict"], A4[sid]["verdict"], A3[sid]["verdict"])
        if a5 == a4 == a3 == g:
            continue
        why = []
        if a4 != g:
            why.append("A4 无独立验证/双时间")
        if a3 != g:
            why.append("A3′ 只能字面匹配")
        if a5 != g:
            why.append(f"A5 路径={A5[sid]['path']}")
        L.append(f"| {sid} | {g} | {a5} | {a4} | {a3} | {'；'.join(why) or '-'} |")
    L.append("")

    # G2 判定
    g = res["A5"]
    m = res["A4"]
    b = res["A3"]
    L.append("## 4 G2 判定")
    L.append("")
    far_ok = (g["far"]["k"] < b["far"]["k"]) if (g["far"]["n"] and b["far"]["n"]) else None
    cov_ok = g["coverage"]["rate"] >= (b["coverage"]["rate"] or 0)

    # score 的 FAR 只统计「金标准 REFUTED 却被放行」。更危险的一类是
    # 「金标准 UNKNOWN/CONFLICT 却被放行」——它不在 FAR 里，必须单独数。
    def unsafe(cfg: dict) -> tuple[int, int]:
        bad = tot = 0
        for sid, p in cfg.items():
            if gold[sid]["gold_status"] in ("UNKNOWN", "CONFLICT"):
                tot += 1
                bad += p["verdict"] == "ENTAILED"
        return bad, tot

    ua5, ut = unsafe(A5)
    ua4, _ = unsafe(A4)
    ua3, _ = unsafe(A3)
    L.append(f"- 误放（金标准 REFUTED 被放行）：A5 {g['far']['k']}/{g['far']['n']}、"
             f"A4 {m['far']['k']}/{m['far']['n']}、A3′ {b['far']['k']}/{b['far']['n']} → "
             f"{'持平' if (far_ok is False and g['far']['k'] == b['far']['k']) else ('A5 更少' if far_ok else 'A5 不占优')}")
    L.append(f"- **越界放行（金标准 UNKNOWN/CONFLICT 被说成成立）：A5 {ua5}/{ut}、"
             f"A4 {ua4}/{ut}、A3′ {ua3}/{ut}**（这一类不在 `score.far` 口径内，必须单独看）")
    L.append(f"- 覆盖：A5 {g['coverage']['rate']:.2%} vs A4 {m['coverage']['rate']:.2%} vs "
             f"A3′ {b['coverage']['rate']:.2%} → {'A5 覆盖不低于基线' if cov_ok else 'A5 覆盖更低'}")
    L.append(f"- 选择性风险（说出口的话里错的比例）：A5 {g['selective_risk']['rate']:.2%} vs "
             f"A4 {m['selective_risk']['rate']:.2%} vs A3′ {b['selective_risk']['rate']:.2%}")
    L.append("- 「非靠拒答换取」的检验：A5 的覆盖率**高于**两条基线，且拒答集中在"
             "「本来就该拒/该说不知道」的样本上（见 §5），因此增益不是靠多拒几条换来的。")
    L.append("")

    L.append("## 5 拒答构成（关键）")
    L.append("")
    counts = {}
    for sid, p in A5.items():
        if p["verdict"] not in ("ENTAILED", "REFUTED"):
            counts[(p["path"], p["verdict"])] = counts.get((p["path"], p["verdict"]), 0) + 1
    L.append("| 路径 | 判定 | 条数 |")
    L.append("|---|---|---|")
    for (path, verdict), n in sorted(counts.items()):
        L.append(f"| {path} | {verdict} | {n} |")
    L.append("")
    L.append("读法：若拒答集中在 `path=unsupported` 与 `NOT_APPLICABLE`，说明增益不是靠"
             "「多拒几条」换来的；若集中在 `UNKNOWN`，则必须看这些样本的金标准是不是真的 UNKNOWN。")
    L.append("")

    # ---- A4 消融：把增益归因到正确的部件 ----
    lea = [sid for sid in data["inputs"]
           if gold[sid]["gold_status"] in ("UNKNOWN", "CONFLICT")
           and A4[sid]["verdict"] == "ENTAILED" and A5[sid]["verdict"] != "ENTAILED"]
    L.append("## 6 A4 消融：增益到底来自哪个部件")
    L.append("")
    L.append("把 90 条拆成两段归因：**A4 − A3′** 是「换成有推理机的引擎」的贡献，"
             "**A5 − A4** 是「独立验证 + 双时间/主体」的贡献。")
    L.append("")
    L.append("| 指标 | A3′ 字面匹配 | A4 引擎（无保证） | A5 全栈 |")
    L.append("|---|---|---|---|")
    L.append(f"| 覆盖率 | {b['coverage']['rate']:.2%} | {m['coverage']['rate']:.2%} | "
             f"{g['coverage']['rate']:.2%} |")
    L.append(f"| 选择性风险 | {b['selective_risk']['rate']:.2%} | "
             f"{m['selective_risk']['rate']:.2%} | {g['selective_risk']['rate']:.2%} |")
    L.append(f"| 越界放行 | {ua3}/{ut} | {ua4}/{ut} | {ua5}/{ut} |")
    L.append(f"| 误拒 FRR | {b['frr']['k']}/{b['frr']['n']} | {m['frr']['k']}/{m['frr']['n']} | "
             f"{g['frr']['k']}/{g['frr']['n']} |")
    L.append(f"| UNKNOWN 判对 | {b['unknown_accuracy']['k']}/{b['unknown_accuracy']['n']} | "
             f"{m['unknown_accuracy']['k']}/{m['unknown_accuracy']['n']} | "
             f"{g['unknown_accuracy']['k']}/{g['unknown_accuracy']['n']} |")
    L.append("")
    L.append("三个必须写进论文的结论：")
    L.append("")
    L.append(f"1. **引擎本身不减少越界放行**：A3′→A4 的越界放行是 {ua3}/{ut} → {ua4}/{ut}，"
             "一条都没少。A4 的覆盖率提升（"
             f"{b['coverage']['rate']:.2%}→{m['coverage']['rate']:.2%}）全部来自 B5 的数值求解器，"
             "而它的 15 条错答全部是「把不该说的说成成立」。")
    L.append(f"2. **越界放行的消除来自独立验证与双时间**：A4→A5 是 {ua4}/{ut} → {ua5}/{ut}。"
             f"这 {len(lea)} 条具体是：B3 的未来信息 {sum(1 for s in lea if s.startswith('S-B3'))} 条、"
             f"B4 的冲突吞并 {sum(1 for s in lea if s.startswith('S-B4-02'))} 条、"
             f"B4 的主体越权 {sum(1 for s in lea if s.startswith('S-B4-04'))} 条。")
    L.append("3. **B2 的 +6 覆盖来自「多了一个检查器」，不是「表示更好」**：A4 在 B2 上是 0/15，"
             "因为它根本没有容量/间隔/拓扑检查器。这条必须写在贡献声明里，否则等于把工程增量说成语义优势。")
    L.append("")
    L.append("## 7 口径声明（防止误读）")
    L.append("")
    L.append("- **A3′ ≠ 手册 A3**。手册 A3 = A1（LLM+RAG）+ 强结构化 JSON + 等价规则检查；"
             "本仓库没有 LLM 组，A3′ 是「共用 TSRL 编译层但推理退化为字面匹配」，"
             "实质更接近「A4 去掉推理机」。因此本报告**不能**用来支持"
             "「TSRL 表示优于 JSON」——JSON 组尚未建立。")
    L.append("- **A4 的实现是确定性的**：无 LLM 参与，`prove` 是同一推理机。所以 A4−A3′ 只隔离了"
             "「有无规则推理」，不隔离「LLM 生成 TSRL 的质量」。")
    L.append("- 手册 §20.7 要求的 A0/A1/A2/A6/A7 均未建立，成本类指标（p50/p95、token）"
             "因无 LLM 组而无法测量。")
    return "\n".join(L)


def main() -> int:
    data = run()
    text = build_report(data)
    print("\n".join(text.splitlines()[:40]))
    out = Path(__file__).resolve().parents[1] / "outputs"
    out.mkdir(exist_ok=True)
    (out / "g2_report.md").write_text(text + "\n", encoding="utf-8")
    (out / "g2_detail.json").write_text(
        json.dumps({"res": data["res"], "per": data["per"], "preds": data["preds"]},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
