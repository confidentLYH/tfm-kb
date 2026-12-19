"""N3–N7 端到端演示：一句中文 → 编译 → 守门/数值 → 解释 / 澄清 / 拒答。

这是整个工程**唯一**一个从自然语言走到可核验答复的入口。运行：

    $env:PYTHONPATH="src;."
    python examples/03_end_to_end.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tfm.explain import answer  # noqa: E402
from tfm.knowledge import FactStore, RuleStore  # noqa: E402
from tfm.tsrl import ast as A  # noqa: E402
from tfm.tsrl import parse  # noqa: E402
from tfm.tsrl.ontology import Ontology  # noqa: E402

KB = """
class Train { HasTrainSpeed(Train, Float); };
relation Limit(Train, Float);
relation SpeedWarning(Train);
rule R1 <超速> SpeedWarning(t) :- HasTrainSpeed(t, v), Limit(t, l), v > l priority 5;
"""


def build_kb(src: str):
    stmts = parse(src)
    onto = Ontology()
    onto.compile(stmts)
    store = FactStore.load([s for s in A.iter_statements(stmts)], source="kb")
    return store, RuleStore.from_statements(stmts)[0], onto


def show(label: str, text: str, **kw) -> None:
    got = answer(text, **kw)
    print(f"\n=== {label} ===")
    print("输入：", text)
    print("动作：", got.action, "｜轨迹：", " → ".join(got.trace))
    print("-" * 60)
    print(got.text)


def main() -> int:
    store, rules, onto = build_kb(KB)
    show("① 可证成立（需并入本轮陈述）", "T1 速度 132 km/h，限速 120 km/h，是否超速？",
         store=store, rules=rules, ontology=onto)
    show("② 可证不成立", "T1 速度 100 km/h，限速 120 km/h，是否超速？",
         store=store, rules=rules, ontology=onto)
    show("③ 数值题（K5 + 独立复算）", "T1 依次在三个区间产生延误 2 min、3 min、1.5 min。"
         "问：总延误是多少分钟？")
    show("④ 参数不足（澄清，不许猜）", "请尽量减少总延误。")
    show("⑤ 指代缺失（澄清）", "T8 占用区段 A—B。")
    show("⑥ 域外（拒答）", "今天天气不错。")
    show("⑦ 结构约束（N8：容量峰值扫描）",
         "区段 B—C 容量为 1。T1 占用 [10,20)，T2 占用 [18,23)。是否存在资源冲突？")
    show("⑧ 否定句（N4：拒绝误译）", "T1 红灯，不必停车。")
    print("\n说明：①的「并入后再判」只做一次；②的否证由规则比较条件失败得到；"
          "③的数值附独立复算；④⑤⑧都不会给出猜测；")
    print("      ⑦走结构检查层（不是推理层），⑧的关键是**不把「不必」抽成「必须」。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
