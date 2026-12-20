"""示例 53（N80 / N81）：12 人试用暴露的两类缺口——问"系统自己"和问"两段窗重不重叠"。

跑法：

    $env:PYTHONPATH="src;."
    python examples/53_meta_overlap_trial.py

七段：
  1 教师问条款出处（标准里有 → 条款号 + 行号）
  2 教师问条款出处（标准里没有 → 如实说自造，给台账依据）
  3 学生问接口 / 企业问契约（字段与版本取自代码，不写死）
  4 记者问数据来源与规模（现场数出来）
  5 企业问私有化部署（依赖表为空这件事）
  6 数学系学生问两段窗重不重叠（可复算，端点相接不算）
  7 企-2 问"这算拥堵吗"（本系统明说不判的东西，说清上游能判什么）
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tfm.explain import answer  # noqa: E402
from tfm.numeric.card import card  # noqa: E402


def show(tag: str, q: str) -> None:
    a = answer(q)
    head = f"[{tag}] 问：{q}"
    print(head)
    print(f"  mode={a.mode} grade={a.grade} verdict={a.verdict}")
    for line in (a.text or "").splitlines():
        print("  " + line)
    if a.detail.get("compute"):
        box = a.detail["compute"]
        print(f"  复算卡：{box['task_cn']} / {box['passed']} 项通过 / 等级 {box['grade']}")
        print(f"  复跑：{box['reproduce']}")
    print()


def main() -> int:
    print(__doc__)
    show("师-1", "HasTrainSpeed 是哪个条款定义的")
    show("师-1", "Occupancy 是哪个条款定义的")
    show("生-2 / 企-3", "怎么调用你的接口")
    show("企-3", "你的接口返回什么字段")
    show("外-3", "你们的数据从哪来")
    show("企-3", "能不能私有化部署")
    show("生-3", "T1 [0,8) 和 T2 [8,10) 会不会被判成重叠")
    show("生-3", "T1 [10,20) 和 T2 [12,16) 重叠吗")
    # 卡也可以单独取：JSON 里字段固定，便于接到别的程序
    box = card("T1 [10,20) 和 T2 [12,16) 重叠吗")
    print(f"[卡] task={box['task']} value={box['value']} all_passed={box['all_passed']}")
    show("企-2", "这算拥堵吗")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
