"""N1 构建：种子 → 校验 → 参考实现交叉校验 → 变异 → 分文件写出 → 冻结哈希。

失败即退出（退出码 1），不产出冻结文件：
- 任一样本不符合契约；
- 参考实现与人工金标准状态不一致；
- 数值不一致（容差 1e-6）；
- 诊断类别集合不一致。

用法：python bench/build.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

if __package__ in (None, ""):  # 允许 `python bench/build.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench import reference, schema, seeds, variants  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE / "samples"
TOL = 1e-6
VERSION = "v0.1"


def _cmp(rec: dict, gold: dict, ref: dict) -> list[str]:
    """返回问题清单（空表示一致）。"""
    issues: list[str] = []
    sid = rec["sample_id"]
    if ref["status"] != gold["gold_status"]:
        issues.append(f"{sid}: 状态不一致 ref={ref['status']} human={gold['gold_status']}")
    if gold["gold_value"] is not None:
        if ref["value"] is None or abs(float(ref["value"]) - float(gold["gold_value"])) > TOL:
            issues.append(f"{sid}: 数值不一致 ref={ref['value']} human={gold['gold_value']}")
    if set(ref["diagnostics"]) != set(gold["gold_diagnostics"]):
        issues.append(
            f"{sid}: 诊断不一致 ref={ref['diagnostics']} human={gold['gold_diagnostics']}"
        )
    return issues


def build() -> tuple[list[dict], list[dict], list[str]]:
    inputs: list[dict] = []
    golds: list[dict] = []
    issues: list[str] = []

    for seed in seeds.SEEDS:
        rec, gold, case = seed["input_record"], seed["gold"], seed["case"]
        schema._check_input(rec)                      # 契约校验
        ref = reference.evaluate(case, rec["agent"], rec["as_of"])
        issues.extend(_cmp(rec, gold, ref))
        inputs.append(rec)
        golds.append(gold)

    for seed in seeds.SEEDS:
        for var in variants.build_variants(seed):
            rec, gold, case = var["input_record"], var["gold"], var["case"]
            schema._check_input(rec)
            ref = reference.evaluate(case, rec["agent"], rec["as_of"])
            issues.extend(_cmp(rec, gold, ref))
            # 变异样本的证明/数值以参考实现为准（见 variants 模块说明）
            gold["gold_proof"] = ref["proof"]
            gold["gold_value"] = ref["value"] if gold["gold_value"] is not None else ref["value"]
            inputs.append(rec)
            golds.append(gold)

    return inputs, golds, issues


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _report(inputs: list[dict], golds: list[dict]) -> str:
    by_task = Counter(r["task"] for r in inputs)
    by_split = Counter(r["split"] for r in inputs)
    by_status = Counter(g["gold_status"] for g in golds)
    by_sev = Counter(r["severity"] for r in inputs)
    lines = [
        "# N1 构建报告",
        "",
        f"- 样本总数：**{len(inputs)}**（种子 {len(seeds.SEEDS)} + 变异 {len(inputs) - len(seeds.SEEDS)}）",
        f"- 家族数：**{len(set(r['family_id'] for r in inputs))}**",
        f"- 参考实现与人工金标准：**全部一致**（不一致会中止构建，不产出本文件）",
        "",
        "## 按任务分布",
        "",
        "| task | 样本数 |",
        "|---|---:|",
    ]
    lines += [f"| {k} | {v} |" for k, v in sorted(by_task.items())]
    lines += ["", "## 按划分分布", "", "| split | 样本数 |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(by_split.items())]
    lines += ["", "## 金标准状态分布", "", "| status | 样本数 |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(by_status.items())]
    lines += ["", "## 严重度分布", "", "| severity | 样本数 |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(by_sev.items())]
    lines += ["", "## 种子清单", "", "| sample_id | task | split | status | sev |", "|---|---|---|---|---:|"]
    for rec, gold in zip(inputs[: len(seeds.SEEDS)], golds[: len(seeds.SEEDS)]):
        lines.append(
            f"| {rec['sample_id']} | {rec['task']} | {rec['split']} | "
            f"{gold['gold_status']} | {rec['severity']} |"
        )
    lines += [
        "",
        "> 本文件由 `bench/build.py` 生成，可重跑复现。样本为**测试夹具**，不代表真实运输规程。",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    inputs, golds, issues = build()
    if issues:
        print("构建失败：参考实现与人工金标准不一致", file=sys.stderr)
        for it in issues:
            print("  -", it, file=sys.stderr)
        return 1

    in_text = schema.dumps(inputs)
    gold_text = schema.dumps(golds)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "input.jsonl").write_text(in_text, encoding="utf-8", newline="\n")
    (OUT / "gold.jsonl").write_text(gold_text, encoding="utf-8", newline="\n")

    frozen = {
        "version": VERSION,
        "samples": len(inputs),
        "families": len({r["family_id"] for r in inputs}),
        "input_sha256": _sha(in_text),
        "gold_sha256": _sha(gold_text),
    }
    (HERE / "FROZEN.json").write_text(
        json.dumps(frozen, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8", newline="\n",
    )
    (HERE / "build_report.md").write_text(_report(inputs, golds), encoding="utf-8", newline="\n")

    print(f"OK samples={frozen['samples']} families={frozen['families']}")
    print(f"input_sha256={frozen['input_sha256'][:16]}...")
    print(f"gold_sha256 ={frozen['gold_sha256'][:16]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
