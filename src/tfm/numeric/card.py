"""N75（D-90）：数值答案的「可复算卡」。

## 为什么要有这张卡

数值题的正文已经写着「独立复算：4/4 项通过」，可那是给**人**看的一句话。
上游大模型或别的程序拿到这句话，能做的只有复述；它没法回答三个必然会被问到的问题：

1. 你用了哪几个数？（口径）
2. 你怎么算的？（公式）
3. 我不信，我怎么自己跑一遍？（复现）

所以把同一份 `NumericResult.proof` 与 `verify()` 的逐项结果摊成一张卡，
**不重算、不改写、不新增字段**——卡里的每个数字都出自 `solve()` 落盘的那份 proof。

## 三个刻意的边界

1. **`passed` 是复算项通过数，不是置信度。** 没有概率输出就不写概率（沿用 N35 的规矩）。
2. **`status` 原样给出**，包括 `NOT_APPLICABLE`——"未判定"绝不能在卡里被抹成"通过"。
3. **`reproduce` 是一句能直接粘进终端的话**，不是伪代码；它必须真的能跑出同一个数。

用法：

    from tfm.numeric.card import card
    card("某区段通行能力 1800 veh/h，需求 1950 veh/h。超出多少？")

命令行（便于人工复现）：

    python -m tfm.numeric.card "某区段通行能力 1800 veh/h，需求 1950 veh/h。超出多少？"
"""

from __future__ import annotations

import json
import sys

from .tasks import NumericResult, solve, verify

#: 任务的中文名。与 `render_numeric` 的措辞保持一致，避免同一件事两种说法。
TASK_CN: dict[str, str] = {
    "milp_order": "单线区段顺序占用（最小总延误）",
    "travel_time": "行程时间（距离 ÷ 速度）",
    "speed_from_time": "平均速度（距离 ÷ 用时）",
    "headway_capacity": "按最小间隔算每小时通过能力",
    "interval_overlap": "两段占用窗是否重叠",
    "capacity_demand": "通行能力与需求比较",
    "unit_convert": "单位换算核对",
    "speed_convert": "速度单位换算（km/h ↔ m/s）",
    "sum": "同单位求和",
    "under_specified": "参数不足（应澄清）",
    "none": "非数值任务",
}

#: 「怎么算的」一句话。刻意写成**可检验的算式**，不是"系统计算得到"。
FORMULA: dict[str, str] = {
    "milp_order": "枚举全部进入次序 → 按就绪时刻顺排、每条占用后加最小间隔 → 累加延误，取最小",
    "travel_time": "时间 = 距离 ÷ 速度（先把 km 化 m、km/h 化 m/s，结果换成分钟）",
    "speed_from_time": "速度 = 距离 ÷ 用时（距离化 km，用时化小时，结果 km/h）",
    "headway_capacity": "每小时列数 = ⌊1 小时 ÷ 最小间隔⌋（向下取整：再开一列就超）",
    "interval_overlap": "重叠 ⇔ max(起) < min(止)；端点相接（max = min）不算重叠，因为占用窗左闭右开",
    "capacity_demand": "差额 = 需求 − 能力；差额 > 0 记「不成立」，否则记「成立」并给余量",
    "unit_convert": "两边都化到秒（1 分 = 60 秒，1 时 = 3600 秒）再比大小",
    "speed_convert": "先化到 km/h（1 m/s = 3.6 km/h），再除以目标单位的系数；反向换回原值核对",
    "sum": "先统一单位，再逐项相加",
    "under_specified": "参数不足，不做计算——只报缺哪几项",
    "none": "题面不含可计算的数值结构",
}


def _checks(res: NumericResult) -> list[dict]:
    """复算逐项结果。`verify()` 是另一条代码路径，这里只做搬运。"""
    return [{"name": c.name, "ok": bool(c.ok), "detail": c.detail} for c in verify(res)]


def card(text: str) -> dict:
    """一句话 → 可复算卡。字段固定，便于上游按 key 取用。"""
    res = solve(text)
    checks = _checks(res)
    passed = sum(1 for c in checks if c["ok"])
    return {
        "task": res.task,
        "task_cn": TASK_CN.get(res.task, res.task),
        "status": str(getattr(res.status, "value", res.status)),
        "value": res.value,
        "inputs": dict(res.proof),
        "formula": FORMULA.get(res.task, ""),
        "checks": checks,
        "passed": passed,
        "n_checks": len(checks),
        "all_passed": bool(checks) and passed == len(checks),
        "note": res.note,
        "reproduce": f'python -m tfm.numeric.card "{text}"',
        # 等级：只有"真算过且复算全过"才是 B（可复算）；缺参数/非数值任务一律 D，
        # 不能因为 `verify()` 对"确实缺参数"也返回全过，就把 D 说成 B。
        "grade": "B" if _is_recomputable(res, checks) else "D",
    }


def _is_recomputable(res: NumericResult, checks: list[dict]) -> bool:
    if res.task in ("none", "under_specified"):
        return False
    if str(getattr(res.status, "value", res.status)) == "NOT_APPLICABLE":
        return False
    return bool(checks) and all(c["ok"] for c in checks)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(__doc__.strip().split("用法：")[-1].strip())
        return 0 if args else 2
    text = args[0]
    print(json.dumps(card(text), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
