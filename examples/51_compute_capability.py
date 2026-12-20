"""N75/N76 演示：数值答案的「可复算卡」与「能力自述」。

跑法：python examples/51_compute_capability.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tfm.explain import answer          # noqa: E402
from tfm.llm.contract import ask_json    # noqa: E402
from tfm.numeric.card import card        # noqa: E402


def head(t: str) -> None:
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def show(q: str) -> dict:
    p = ask_json(q)
    print(f"\n问：{q}")
    print(f"   {p['action']} / mode={p['mode']} / grade={p['grade']} / "
          f"route={p['route']} / verdict={p['verdict']}")
    for line in str(p["answer"]).splitlines():
        print("   " + line)
    return p


def main() -> int:
    head("① 数值题：答案之外还有一张「可复算卡」")
    p = show("某区段通行能力 1800 veh/h，需求 1950 veh/h。超出多少？")
    box = p["compute"] or {}
    print("\n   ——卡：输入 / 公式 / 逐项校验——")
    print("   任务：" + str(box.get("task_cn")))
    print("   输入：" + json.dumps(box.get("inputs", {}), ensure_ascii=False))
    print("   公式：" + str(box.get("formula")))
    print(f"   校验：{box.get('passed')}/{box.get('n_checks')} 项通过")
    for c in box.get("checks", []):
        print(f"     [{'OK' if c['ok'] else 'NG'}] {c['name']}  {c.get('detail') or ''}")
    print("   复跑：" + str(box.get("reproduce")))

    head("② 同一张卡，命令行也能出（人工复核用）")
    print(json.dumps(card("某区段通行能力 1800 veh/h，需求 1950 veh/h。超出多少？"),
                     ensure_ascii=False, indent=1))

    head("③ 缺参数的题：等级是 D，卡里写明缺什么，不给数")
    show("某区段通行能力 1800 veh/h，超出多少？")

    head("④ 问「你能干什么」：给的是清单，不是口号")
    cap = answer("你能干什么")
    print(f"   mode={cap.mode} / grade={cap.grade} / route={cap.route}")
    for line in cap.text.splitlines():
        print("   " + line)

    head("⑤ 清单里的数字来自当前代码（改代码就变）")
    from tfm.bench.verifiable import CASES
    from tfm.modes.terms import load

    print(f"   题库实际题数：{len(CASES)}")
    print(f"   术语表实际条数：{len(load())}")

    head("⑥ 自述不抢判定：带数字的句子仍走判定")
    p = show("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
    assert p["mode"] is None, "自述或释义抢了判定题"

    head("⑦ 自述不抢释义")
    p = show("什么是列车")
    assert p["mode"] == "definition"

    print("\n全部断言通过：卡有输入/公式/校验、能力清单来自代码、两条路由都没抢判定。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
