"""N6 评测：8 个端到端场景的动作是否恰当，附完整答复文本与轨迹。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bench.n6_scenarios import run_all  # noqa: E402


def main() -> int:
    rows = run_all()
    ok = sum(1 for r in rows if r["ok"])
    L = ["# N6 评测（解释 / 澄清 / 拒答）", "",
         f"**场景准确率：{ok}/{len(rows)}**", "",
         "| 场景 | 动作 | 期望 | 诊断码 | 修复次数 | 轨迹 | 一致 |",
         "|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['name']} | {r['action']} | {r['expect_action']} | "
                 f"{r['codes'] or '[]'} | {r['attempts']} | "
                 f"{' → '.join(r['trace'])} | {'✅' if r['ok'] else '❌'} |")
    L += ["", "## 答复全文", ""]
    for r in rows:
        L += [f"### {r['name']}", "", f"输入意图：{r['why']}", "", "```text", r["text"], "```", ""]

    text = "\n".join(L)
    print(f"场景 {ok}/{len(rows)} 通过")
    for r in rows:
        if not r["ok"]:
            print("  失败：", r["name"], r["action"], r["codes"])
    out = Path(__file__).resolve().parents[1] / "outputs"
    out.mkdir(exist_ok=True)
    (out / "n6_report.md").write_text(text + "\n", encoding="utf-8")
    (out / "n6_detail.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
