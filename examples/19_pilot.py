"""N42 示例：工具答对了，转述会不会说错。

    $env:PYTHONPATH="src;."; python examples/19_pilot.py

两个桩发出的 `tfm_check` 调用完全相同，拿到的返回也完全相同，差别只在怎么转述：

- `CarefulPlanner`：clarify 就追问，未判定就明说未判定；
- `CarelessPlanner`：只要没判出违规，一律说「满足」。

全库跑一遍可以看到：19 道「本次判不了」的题，在坏桩嘴里全变成了「满足」。
这不是模型能力的证据，是**转述失真可以被计数量化**的证据。
"""

from __future__ import annotations

from tfm.bench.verifiable import CASES
from tfm.llm.pilot import CarefulPlanner, CarelessPlanner, evaluate, run, to_markdown


def show(case_id: str, question: str) -> None:
    print(f"题 {case_id}：{question}")
    one = tuple(c for c in CASES if c["id"] == case_id)
    for planner in (CarefulPlanner(), CarelessPlanner()):
        turn = run(planner, cases=one)["turns"][0]
        verdict = turn.response.get("verdict")
        print(f"  {planner.name:8s} 工具结论={str(verdict):16s} 说法：{turn.utterance}")
    print()


def main() -> int:
    print("---- 一、三个典型题 ----\n")
    show("cap-01", "BC 区段容量为 1，是否超容量？（确有冲突）")
    show("cal-01", "BC 区段，T1 速度记为 30，是否超速？（单位不明）")
    show("inv-01", "T1 占用 [0,5)，T2 占用 [20,10)，容量为 1，是否够用？（窗写反）")

    print("---- 二、全库对照 ----\n")
    res = evaluate()
    for name, r in res.items():
        print(f"{name:9s} 题数 {r['n']}  保真率 {r['faithful_rate']}  "
              f"未判定说成通过 {r['hallucinated_pass']}  方向说反 {r['wrong_side']}")
    print()
    print("---- 三、报告 ----\n")
    print(to_markdown(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
