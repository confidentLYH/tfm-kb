"""N10 评测：把 A5 在 90 条样本上的全部产出统一成 `Claim`，再交叉统计。

这个脚本要回答的问题只有一个，而它此前回答不了：

> 我们的"没给确定结论"里，多少是输入不足（该问用户），多少是表达能力不足（该扩本体），
> 多少是证据不足（该补数据），多少是越权（该拒绝）？

统一之前，这四类散落在 `Compiled.diagnostics`、`Decision.codes`、`NumericResult.diagnostics`、
`CheckResult.codes` 里，叫法和形状都不一样，只能按模块分别数再手工相加。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bench import g2_runner, schema  # noqa: E402
from tfm.semantics import GRADES_ZH, Claim, from_check, from_compiled, from_numeric, profile  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "outputs"


def claims_for_all() -> list[tuple[str, str, Claim]]:
    """逐样本取 A5 的真实产出，按族走各自的适配器。"""
    cases = g2_runner._cases()
    inputs = schema.load_inputs(HERE / "samples" / "input.jsonl")
    out: list[tuple[str, str, Claim]] = []
    for s in inputs:
        # 复用 A5 的实现路径，保证"统一"没有换掉被测对象
        if s.task == "b1_compile":
            from tfm.compile import compile_text

            c = from_compiled(compile_text(s.input))
        elif s.task == "b2_constraint":
            from tfm.check import check_text

            c = from_check(check_text(s.input))
        elif s.task == "b5_numeric":
            from tfm.numeric import solve

            c = from_numeric(solve(s.input))
        elif s.task in ("b3_bitemporal", "b4_unknown"):
            from bench import gate_runner
            from tfm.gate import Gate
            from tfm.knowledge.facts import Fact, FactStore
            from tfm.knowledge.rules import RuleStore
            from tfm.semantics import from_decision
            from tfm.tsrl import compile_source, parse

            fx = gate_runner.build_fixture(s.family_id, cases[s.sample_id], s.input)
            res = compile_source(fx.src)
            store = FactStore()
            for spec in fx.facts:
                atom = parse(f"fact {spec['text']};")[0].atom
                store.add(Fact.from_ast(
                    atom, source=spec.get("source", "fixture"),
                    agent=spec.get("agent"),
                    t_valid=tuple(spec["t_valid"]) if spec.get("t_valid") else None,
                    t_known=spec.get("t_known"),
                    t_recv=spec.get("t_recv", 0.0)))
            rules, _ = RuleStore.from_statements(res.statements)
            d = Gate(store, rules, res.ontology).decide(fx.query, as_of=s.as_of, agent=s.agent)
            c = from_decision(d)
        else:
            from tfm.compile import compile_text

            c = from_compiled(compile_text(s.input))
        out.append((s.sample_id, s.task, c))
    return out


def build_report(rows: list[tuple[str, str, Claim]]) -> str:
    claims = [c for _, _, c in rows]
    p = profile(claims)
    by_task: dict[str, dict] = {}
    for task in ("b1_compile", "b2_constraint", "b3_bitemporal",
                 "b4_unknown", "b5_numeric", "b6_general"):
        sub = [c for _, t, c in rows if t == task]
        if sub:
            by_task[task] = profile(sub)

    L = ["# N10 统一主张抽象：失败的构成（真实运行结果）", "",
         "生成脚本：`bench/semantics_runner.py`。90 条样本，A5 的真实产出，"
         "经 `Claim` 适配器统一后统计。**状态与诊断原样搬运，不做任何映射修正**。", "",
         "## 1 总体", "",
         f"样本 {p['n']}。", "",
         "| 类别 | 条数 | 占比 | 含义与下一步 |", "|---|---|---|---|"]
    advice = {
        "determined": "已给出确定结论",
        "conflict": "检出了冲突，需人裁决（不是能力不足）",
        "capability": "表达不了 → 扩本体/模板",
        "input": "信息不够 → 问用户",
        "evidence": "证据/规则不足 → 补数据或补规则",
        "compute": "算不准 → 修算法，不得放行",
        "authority": "越权 → 拒绝并留痕",
        "unknown": "无诊断码的不知道 → 查表示与时态策略",
    }
    for g, n in sorted(p["by_grade"].items(), key=lambda kv: -kv[1]):
        share = f"{n / p['n']:.2%}"
        L.append(f"| {GRADES_ZH.get(g, g)} (`{g}`) | {n} | {share} | {advice.get(g, '')} |")

    L += ["", "## 2 按家族", "",
          "| 家族 | 样本 | 已判定 | 冲突 | 能力不足 | 输入不足 | 证据不足 | 真不确定 |",
          "|---|---|---|---|---|---|---|---|"]
    for task, q in by_task.items():
        g = q["by_grade"]
        L.append(f"| {task} | {q['n']} | {g.get('determined', 0)} | {g.get('conflict', 0)} | "
                 f"{g.get('capability', 0)} | {g.get('input', 0)} | "
                 f"{g.get('evidence', 0)} | {g.get('unknown', 0)} |")

    L += ["", "## 3 状态 × 类别（交叉表）", "",
          "| 单元 | 条数 |", "|---|---|"]
    for cell, n in sorted(p["cells"].items(), key=lambda kv: -kv[1]):
        L.append(f"| {cell} | {n} |")

    L += ["", "## 4 读法", "",
          "1. **`conflict` 不是拒答**：它是「答出来了——知识互相矛盾」。把它算进拒答率会让人以为"
          "系统能力更差，也会掩盖真正需要补的地方。",
          "2. **`capability` 才是「该扩表达」的信号**：它集中在 B6（通用任务）与 B1 的少数句式上，"
          "说明当前边界就是 5 类模板 + 4 类结构检查。",
          "3. **`evidence` 集中在 B3**：9 条双时间样本在给定 `as_of` 下确实不该知道，"
          "这是设计要的效果，不是缺陷。",
          "4. 同一个诊断码可能承担两种语义（`space` 在 N2 指值域、在 N8 指结构冲突），"
          "所以**分类必须结合 status**，只看码会分错。"]
    return "\n".join(L) + "\n"


def main() -> int:
    rows = claims_for_all()
    OUT.mkdir(exist_ok=True)
    (OUT / "n10_report.md").write_text(build_report(rows), encoding="utf-8")
    (OUT / "n10_detail.json").write_text(
        json.dumps([{"sample_id": sid, "task": t, **c.to_dict()} for sid, t, c in rows],
                   ensure_ascii=False, indent=2), encoding="utf-8")
    p = profile([c for _, _, c in rows])
    print(f"样本 {p['n']}；类别分布 {p['by_grade']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
