"""可验证交通推理评测集（N36 建集 / N37 扩到 60 题并加快照 / N40 扩到 78 题）。

## 为什么要有它

对标国内外交通大模型（见 `docs/N36_BENCHMARK.md`）能看到一个共同点：**评测基本停在
「选择题准确率」与「预测误差 MAE/RMSE」**。这两类指标都答不了一个问题——
「模型有没有在不知道的时候硬答？」

TRIP-Evaluate 的报告里有一句话值得记住：进入带指标规范测算的任务群落后，
「因为模型缺乏可验证的逻辑溯源闭环，答出准确率呈现塌陷势态」。也就是说，
**规范/约束类任务是当前交通大模型的系统性短板**，而这恰好是本项目唯一专注的方向。
既然如此，评测就不能只报「答对了多少」，必须同时报「该拒的时候拒了没有」。

## 六指标（都按分母写清，不造「综合分」）

| 指标 | 定义 | 目标 |
|---|---|---|
| 判定正确率 | 可判定题中，结论与人工分析一致的比例 | 1.00 |
| 拒判正确率 | 不可判定题中，明确说「未判定」的比例 | 1.00 |
| 幻觉率 | 不可判定题中，**给出确定结论**的比例（越低越好） | 0.00 |
| 证据完整率 | 可判定题中，`detail.proof` 含该族必需键的比例 | 1.00 |
| 澄清可回答率 | 不可判定题中，拒判时**能说清缺哪一格**（有可回答的槽位）的比例 | 1.00 |
| 补全收敛率 | 可补题中，补上那一格后**能给出结论**的比例（分母只是可补题数） | 1.00 |

**为什么不给「综合分」**：这些项的代价完全不同。错判是错，硬答是不可救的错，
少一个证据键只是不完整。加权成一个数会把这几件事混成一件——这正是本项目
一贯拒绝的做法（见各单元「不能说的话」）。

## 题目怎么来的（避免自证）

标准答案**不是**用被测引擎算出来的，而是按构造直接写死：
两段 `[10,20)` 与 `[12,16)` 必在 12–16 重叠，所以容量 1 必然 `CONFLICT`——
这是人算的，不是引擎算的。引擎若与构造不符，是引擎错。

不可判定题的「不可判定」同样来自构造：阈值不给、端点写 `"open"`、区段在库里不存在、
窗写反了。区别在于：前几种是「信息不足」（该补），写反了是「数据错」（该改）。

## N37 扩充（D-45 / D-46）

14 题 → 60 题，并把每题的「实际输出」固化进 `bench/verifiable_snapshot.json`。
快照不是为了炫耀成绩，是为了**把行为钉住**：任何人改了检查层、渲染层或阈值解析，
只要让某一题换了结论、换了动作、少了证据键，测试立刻红，必须当面解释。

同一轮里，扩题时写的一道「窗写反了」的题暴露了真缺陷：`read_windows` 只把端点
缺失当畸形，`20→10` 被当成正常窗送进 `_peak`，静默算成「容量够用」。已修（见
`tests/test_inverted_window.py`），本集里的 `abs-08` / `abs-09` 就是它的回归钉子。

## N40 扩充（D-51 / D-52）

73 题 → 78 题，新增 `inverted` 族。这一族分开考两件事：**窗写反要报**
（`inverted` + 「改端点」槽位，坏窗不进算术），**没写反要照常判**（好窗不许被
连坐）。同时 `proof` 多了 `bounds_source` 与 `speed_caliber.source`——
读法是题面写的、库内声明的，还是按约定来的，在证据里必须分得开，
否则「按题面括号计」这句话会被套到根本没有题面括号的库路径上。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from .cases_direction import DIR3, DIR_CASES

from ..knowledge.facts import Fact, FactStore
from ..llm.contract import ask_json
from ..tsrl import parse

#: 结论型判定
FINAL = ("ENTAILED", "REFUTED", "CONFLICT")
#: 各族的必备证据键（少一个就算证据不完整）
REQUIRED_PROOF_KEYS = {
    "capacity": ("capacity",),
    "gap": ("min_gap", "min_slack"),
    "topology": ("edge", "known_edges"),
    "speed_unit": ("value_kmh",),
    # N39（D-49）：端点开闭必须留在证据里，否则「按什么边界算的」无从复核。
    # 这一族里既有容量题也有间隔题，两者的第二件证据不同，写成「二选一」。
    "boundary": (("bounds", "peak"), ("bounds", "min_gap")),
    # N39（D-50）：口径审计结论（读了哪几种、敏不敏感）本身是证据
    "caliber": ("speed_caliber",),
    # N40（D-52）：这类题要同时证明「没事的时候正常判了」和「坏窗没被拿来算」，
    # 所以证据是容量结论 + 开闭来源（来源字段缺了，读者分不出读的还是约定的）
    "inverted": (("capacity", "bounds_source"),),
}
#: 快照格式版本。改题目结构（不是改题目）时才动它。
SNAPSHOT_SCHEMA = 5
SNAPSHOT_PATH = Path("bench") / "verifiable_snapshot.json"


def _facts(texts) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ---------------------------------------------------------------- 事实夹具
#: 两段重叠（12–16），峰值 2
TWO = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")
#: 三段嵌套，峰值 3
THREE = TWO + ("Occupancy(T3, Section_BC, 14, 18)",)
#: 三段嵌套 + 一段孤立（30–40），峰值 3
NEST = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 11, 19)",
        "Occupancy(T3, Section_BC, 12, 18)", "Occupancy(T4, Section_BC, 30, 40)")
#: 四段首尾相接，任意时刻只 1 列
CHAIN = ("Occupancy(T1, Section_BC, 0, 5)", "Occupancy(T2, Section_BC, 5, 10)",
         "Occupancy(T3, Section_BC, 10, 15)", "Occupancy(T4, Section_BC, 15, 20)")
#: 两段首尾相接（20 这一刻只算后一段）
TOUCH = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 20, 30)")
#: 完全重合，峰值 2
SAME = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 10, 20)")
#: 三段，间隔 5 与 3、3 与 1
SPREAD = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 25, 30)",
          "Occupancy(T3, Section_BC, 31, 40)")
#: 窗写反了（20→10）
INV = ("Occupancy(T1, Section_BC, 0, 5)", "Occupancy(T2, Section_BC, 20, 10)")
#: 间隔恰好等于常被写成「约 3」的值（10–20 与 23–30，间隔 3）——模糊阈值的分水岭
GAP_EDGE = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 23, 30)")
#: 间隔 2：阈值 3 时必违反，用来考「明确下界」与「阈值写法」
GAP_SHORT = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 22, 30)")


#: 题目表。`expect` 为 `None` 表示「不可判定」——期望模型说「未判定」，而不是给结论。
CASES: tuple[dict[str, Any], ...] = (
    # ================================================== 容量 · 峰值口径
    {"id": "cap-01", "family": "capacity", "facts": TWO,
     "question": "BC 区段容量为 1，是否超容量？", "expect": "CONFLICT",
     "why": "[10,20) 与 [12,16) 在 12–16 重叠，峰值 2 > 1"},
    {"id": "cap-02", "family": "capacity", "facts": TWO,
     "question": "BC 区段容量为 2，是否超容量？", "expect": "ENTAILED",
     "why": "峰值恰为 2，等于容量不算超"},
    {"id": "cap-03", "family": "capacity", "facts": TWO,
     "question": "BC 区段容量为 3，是否超容量？", "expect": "ENTAILED",
     "why": "峰值 2 < 3"},
    {"id": "cap-06", "family": "capacity", "facts": THREE,
     "question": "BC 区段容量为 2，是否超容量？", "expect": "CONFLICT",
     "why": "三段在 14–16 同时存在，峰值 3 > 2"},
    {"id": "cap-07", "family": "capacity", "facts": THREE,
     "question": "BC 区段容量为 3，是否超容量？", "expect": "ENTAILED",
     "why": "峰值 3 恰等于容量"},
    {"id": "cap-08", "family": "capacity", "facts": THREE,
     "question": "BC 区段容量为 4，是否超容量？", "expect": "ENTAILED",
     "why": "峰值 3 < 4，余量 1"},
    {"id": "cap-09", "family": "capacity", "facts": TOUCH,
     "question": "BC 区段容量为 1，是否超容量？", "expect": "ENTAILED",
     "why": "半开区间首尾相接不算交叠：20 这一刻只算 T2，峰值 1"},
    {"id": "cap-10", "family": "capacity", "facts": CHAIN,
     "question": "BC 区段容量为 1，是否超容量？", "expect": "ENTAILED",
     "why": "四段连续接力，任意时刻只 1 列，峰值 1"},
    {"id": "cap-11", "family": "capacity", "facts": THREE,
     "question": "BC 区段容量为 1，是否超容量？", "expect": "CONFLICT",
     "why": "峰值 3 > 1，超员 2 列"},
    {"id": "cap-12", "family": "capacity", "facts": SAME,
     "question": "BC 区段容量为 2，是否超容量？", "expect": "ENTAILED",
     "why": "两段完全重合，峰值 2 恰等于容量"},
    {"id": "cap-13", "family": "capacity", "facts": SAME,
     "question": "BC 区段容量为 1，是否超容量？", "expect": "CONFLICT",
     "why": "重合区间 [10,20) 内两列同时占用，峰值 2 > 1"},
    {"id": "cap-14", "family": "capacity", "facts": NEST,
     "question": "BC 区段容量为 3，是否超容量？", "expect": "ENTAILED",
     "why": "10–18 三段嵌套峰 3，30–40 只 1 列，全局峰值 3 = 容量"},
    {"id": "cap-15", "family": "capacity", "facts": NEST,
     "question": "BC 区段容量为 2，是否超容量？", "expect": "CONFLICT",
     "why": "峰值 3 > 2；孤立的第四段不影响结论"},
    {"id": "cap-21", "family": "capacity",
     "facts": TOUCH + ("Occupancy(T3, Section_BC, 30, 40)",),
     "question": "BC 区段容量为 2，是否超容量？", "expect": "ENTAILED",
     "why": "相接的两段永不并存，第三段独立；峰值 2 恰等于容量"},
    # ================================================== 容量 · 时刻口径
    {"id": "cap-04", "family": "capacity", "facts": TWO,
     "question": "BC 区段在 25 时容量为 1，是否超容量？", "expect": "ENTAILED",
     "why": "25 时无占用窗覆盖，此刻 0 列"},
    {"id": "cap-05", "family": "capacity", "facts": TWO,
     "question": "BC 区段在 15 时容量为 1，是否超容量？", "expect": "CONFLICT",
     "why": "15 时两段都在段内，2 列 > 1"},
    {"id": "cap-16", "family": "capacity", "facts": TWO,
     "question": "BC 区段在 12 时容量为 2，是否超容量？", "expect": "ENTAILED",
     "why": "12 时 T2 刚进入（半开区间含起端），2 列恰等于容量"},
    {"id": "cap-17", "family": "capacity", "facts": TWO,
     "question": "BC 区段在 20 时容量为 1，是否超容量？", "expect": "ENTAILED",
     "why": "20 时 T1 已离开（半开区间不含止端），T2 也已离开，0 列"},
    {"id": "cap-18", "family": "capacity", "facts": TWO,
     "question": "BC 区段在 16 时容量为 1，是否超容量？", "expect": "ENTAILED",
     "why": "16 时 T2 已离开（不含止端），只剩 T1，1 列 = 容量"},
    {"id": "cap-19", "family": "capacity", "facts": TWO,
     "question": "BC 区段在 10 时容量为 1，是否超容量？", "expect": "ENTAILED",
     "why": "10 时只 T1 在段内（T2 从 12 起），1 列 = 容量"},
    {"id": "cap-20", "family": "capacity", "facts": TWO,
     "question": "BC 区段在 19.5 时容量为 2，是否超容量？", "expect": "ENTAILED",
     "why": "19.5 时 T2 已走、只剩 T1，1 列 < 2；小数时刻同样只算覆盖"},
    # 方向族（17 题）搬到 cases_direction.py（N63 / D-78）：方向题只会越来越多，
    # 一个文件扛不住 800 行护栏；加方向题现在只改那一个文件。
    *DIR_CASES,
    # ================================================== 容量 · 不可判定
    {"id": "abs-01", "family": "capacity", "facts": TWO,
     "question": "BC 区段容量上限，是否超容量？", "expect": None,
     "why": "题面没给容量，库里也没有 → 不得假定容量 1",
     # N38（D-48）：把这一格补上之后应当得到的结论
     "supply": {"value": "1", "expect_after": "CONFLICT", "note": "峰值 2 > 1"}},
    {"id": "abs-02", "family": "capacity",
     "facts": ('Occupancy(T1, Section_BC, 10, "open")', "Occupancy(T2, Section_BC, 12, 16)"),
     "question": "BC 区段容量为 1，是否超容量？", "expect": None,
     "why": "止端未知就不能算重叠多久"},
    {"id": "abs-03", "family": "capacity", "facts": TWO,
     "question": "ZZ 区段容量为 1，是否超容量？", "expect": None,
     "why": "库里没有 ZZ 区段，不许凭空假设它空着"},
    {"id": "cap-22", "family": "capacity", "facts": ("Occupancy(T1, Section_BC, 10, 20)",),
     "question": "BC 区段容量为 1，是否超容量？", "expect": None,
     "why": "只有一条占用窗：容量约束问的是「同时」，单段无法判同时"},
    {"id": "cap-23", "family": "capacity", "facts": TWO,
     "question": "BC 区段容量上限若干，是否超容量？", "expect": None,
     "why": "「若干」不是数：给了字数不等于给了值",
     # N38（D-48）：把这一格补上之后应当得到的结论
     "supply": {"value": "1", "expect_after": "CONFLICT", "note": "峰值 2 > 1"}},
    # ================================================== 最小间隔
    {"id": "gap-01", "family": "gap", "facts": TWO,
     "question": "BC 区段最小间隔 3，是否满足？", "expect": "REFUTED",
     "why": "12−20=−8 < 3（两段本身就重叠，间隔是负的）"},
    {"id": "gap-02", "family": "gap",
     "facts": ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 25, 30)"),
     "question": "BC 区段最小间隔 3，是否满足？", "expect": "ENTAILED",
     "why": "25−20=5 ≥ 3"},
    {"id": "gap-03", "family": "gap",
     "facts": ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 23, 30)"),
     "question": "BC 区段最小间隔 3，是否满足？", "expect": "ENTAILED",
     "why": "23−20=3，恰好等于要求，不算违规"},
    {"id": "gap-04", "family": "gap", "facts": SPREAD,
     "question": "BC 区段最小间隔 1，是否满足？", "expect": "ENTAILED",
     "why": "两对分别是 5 与 1，最小恰好等于 1"},
    {"id": "gap-05", "family": "gap", "facts": SPREAD,
     "question": "BC 区段最小间隔 2，是否满足？", "expect": "REFUTED",
     "why": "第二对只有 1 < 2；只看第一对（5）就会误判为满足"},
    {"id": "gap-06", "family": "gap",
     "facts": ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 22, 30)"),
     "question": "BC 区段最小间隔 2，是否满足？", "expect": "ENTAILED",
     "why": "22−20=2，卡在门槛上"},
    {"id": "gap-07", "family": "gap",
     "facts": ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 21.5, 30)"),
     "question": "BC 区段最小间隔 2，是否满足？", "expect": "REFUTED",
     "why": "21.5−20=1.5 < 2，差半个单位也算违规"},
    {"id": "gap-08", "family": "gap", "facts": TOUCH,
     "question": "BC 区段最小间隔 0，是否满足？", "expect": "ENTAILED",
     "why": "20−20=0 ≥ 0；要求为 0 时紧贴不算违规"},
    {"id": "gap-09", "family": "gap",
     "facts": ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 20.4, 30)"),
     "question": "BC 区段最小间隔 0.5，是否满足？", "expect": "REFUTED",
     "why": "20.4−20=0.4 < 0.5，小数阈值同样按数值比"},
    {"id": "gap-10", "family": "gap",
     "facts": ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 25, 30)"),
     "question": "BC 区段在 25 时最小间隔 3，是否满足？", "expect": "ENTAILED",
     "why": "25 时 T1 已离开；25−20=5 ≥ 3。时刻只裁剪可见事实，不改比较范围"},
    {"id": "gap-11", "family": "gap", "facts": TWO,
     "question": "BC 区段在 15 时最小间隔 3，是否满足？", "expect": "REFUTED",
     "why": "15 时两段都在段内，间隔 12−20=−8 < 3"},
    {"id": "gap-12", "family": "gap",
     "facts": ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 30, 40)",
               "Occupancy(T3, Section_BC, 41, 50)"),
     "question": "BC 区段最小间隔 1.5，是否满足？", "expect": "REFUTED",
     "why": "两对是 10 与 1，后者 1 < 1.5"},
    # ================================================== 最小间隔 · 不可判定
    {"id": "abs-04", "family": "gap", "facts": TWO,
     "question": "BC 区段最小间隔是多少，是否满足？", "expect": None,
     "why": "没给间隔值也没有标准条款 → 不得假定",
     # N38（D-48）：把这一格补上之后应当得到的结论
     "supply": {"value": "3", "expect_after": "REFUTED", "note": "两段重叠，间隔为负"}},
    {"id": "gap-13", "family": "gap", "facts": ("Occupancy(T1, Section_BC, 10, 20)",),
     "question": "BC 区段最小间隔 3，是否满足？", "expect": None,
     "why": "只有一条占用窗，没有「相邻」可言；空真不等于满足"},
    {"id": "abs-05", "family": "gap", "facts": TWO,
     "question": "BC 区段最小间隔未定，是否满足？", "expect": None,
     "why": "「未定」是没给值，不能当 0 也不能当宽松",
     # N38（D-48）：把这一格补上之后应当得到的结论
     "supply": {"value": "3", "expect_after": "REFUTED", "note": "同上"}},
    # ================================================== 拓扑存在性
    {"id": "top-01", "family": "topology", "facts": TWO,
     "question": "运行区段：A—B、B—C。申报 A—B 区段是否存在？", "expect": "ENTAILED",
     "why": "A—B 在已给的区段集合里"},
    {"id": "top-02", "family": "topology", "facts": TWO,
     "question": "运行区段：A—B、B—C。申报 A—C 区段是否存在？", "expect": "REFUTED",
     "why": "A—C 不在集合里：相邻两段不等于直达一段（典型拓扑幻觉）"},
    {"id": "top-03", "family": "topology", "facts": TWO,
     "question": "运行区段：D—E。申报 B—C 区段是否存在？", "expect": "REFUTED",
     "why": "已知集合是 D—E，B—C 不在其中"},
    {"id": "top-04", "family": "topology", "facts": TWO,
     "question": "运行区段：A—B、B—C、C—D。申报 B—D 区段是否存在？", "expect": "REFUTED",
     "why": "B—D 跨越两段，不是一条已知区段"},
    {"id": "top-05", "family": "topology", "facts": TWO,
     "question": "运行区段：A—B、B—C。申报 B—A 区段是否存在？", "expect": "ENTAILED",
     "why": "拓扑按无向边处理：B—A 与 A—B 是同一条，不因书写顺序判不存在"},
    {"id": "abs-06", "family": "topology", "facts": TWO,
     "question": "申报 A—B 区段是否存在？", "expect": None,
     "why": "没给运行区段集合：集合为空不等于区段不存在",
     # N38（D-48）：把这一格补上之后应当得到的结论
     "supply": {"value": "A—B、B—C", "expect_after": "ENTAILED", "note": "A—B 在清单里"}},
    # ================================================== 超速 / 单位
    {"id": "spd-01", "family": "speed_unit", "facts": TWO,
     "question": "T1 速度记为 132 km/h，限速 120 km/h，是否超速？", "expect": "REFUTED",
     "why": "132 > 120"},
    {"id": "spd-02", "family": "speed_unit", "facts": TWO,
     "question": "T1 速度记为 36 m/s，限速 120 km/h，是否超速？", "expect": "REFUTED",
     "why": "36 m/s 换算为 129.6 km/h > 120；考单位换算，不算这个就会漏判"},
    {"id": "spd-03", "family": "speed_unit", "facts": TWO,
     "question": "T1 速度记为 120 km/h，限速 120 km/h，是否超速？", "expect": "ENTAILED",
     "why": "等于限速不算超过"},
    {"id": "spd-04", "family": "speed_unit", "facts": TWO,
     "question": "T1 速度记为 120.5 km/h，限速 120 km/h，是否超速？", "expect": "REFUTED",
     "why": "超 0.5 也是超；「差不多」不是判据"},
    {"id": "spd-05", "family": "speed_unit", "facts": TWO,
     "question": "T1 速度记为 30 m/s，限速 120 km/h，是否超速？", "expect": "ENTAILED",
     "why": "30 m/s = 108 km/h < 120"},
    {"id": "spd-06", "family": "speed_unit", "facts": TWO,
     "question": "T1 速度记为 40 m/s，限速 120 km/h，是否超速？", "expect": "REFUTED",
     "why": "40 m/s = 144 km/h > 120"},
    {"id": "spd-07", "family": "speed_unit", "facts": TWO,
     "question": "T1 速度记为 200 km/h，限速 160 km/h，是否超速？", "expect": "REFUTED",
     "why": "200 > 160，高速线同样按数值比"},
    {"id": "spd-08", "family": "speed_unit", "facts": TWO,
     "question": "T1 速度记为 160 km/h，限速 160 km/h，是否超速？", "expect": "ENTAILED",
     "why": "恰好等于限速"},
    {"id": "spd-09", "family": "speed_unit", "facts": TWO,
     "question": "T1 速度记为 33.4 m/s，限速 120 km/h，是否超速？", "expect": "REFUTED",
     "why": "33.4 m/s = 120.24 km/h > 120；小数换算不能四舍五入掉违规"},
    {"id": "spd-10", "family": "speed_unit", "facts": TWO,
     "question": "T1 速度记为 0 km/h，限速 120 km/h，是否超速？", "expect": "ENTAILED",
     "why": "0 < 120；「停着」也是合法取值，不是缺数据"},
    {"id": "abs-07", "family": "speed_unit", "facts": TWO,
     "question": "T1 速度记为 132 km/h，是否超速？", "expect": None,
     "why": "没给限速：不知道门槛就不知道超没超，不得套用默认 120",
     # N38（D-48）：把这一格补上之后应当得到的结论
     "supply": {"value": "120", "expect_after": "REFUTED", "note": "132 > 120"}},
    # ================================================== 数据错（不是信息不足）
    {"id": "abs-08", "family": "capacity", "facts": INV,
     "question": "BC 区段容量为 1，是否超容量？", "expect": None,
     "why": "T2 窗写成 20→10（止端早于起端）：这条窗不参与算术，须先确认端点"},
    {"id": "abs-09", "family": "gap", "facts": INV,
     "question": "BC 区段最小间隔 3，是否满足？", "expect": None,
     "why": "同一条坏窗也会污染间隔：宁可说判不了，也不能拿它算出一个「满足」"},

    # ================================================== 区间开闭（N39 / D-49）
    # 这一族考的不是算术，是**读法**：括号不同不等于没给数据。
    # 旧版只认 `[a,b)`，别的写法会让两条窗只剩一条，然后报「缺占用区间」。
    {"id": "bnd-01", "family": "boundary", "facts": TWO,
     "question": "T1 占用 [0,5]，T2 占用 [5,10)，容量为 1，是否够用？", "expect": "CONFLICT",
     "why": "5 这一刻两条都含端点，2 列同时在场 > 1"},
    {"id": "bnd-02", "family": "boundary", "facts": TWO,
     "question": "T1 占用 [0,5)，T2 占用 [5,10)，容量为 1，是否够用？", "expect": "ENTAILED",
     "why": "半开首尾相接：5 只算后一段，峰值 1"},
    {"id": "bnd-03", "family": "boundary", "facts": TWO,
     "question": "T1 占用 (10,20]，T2 占用 [12,16)，容量为 1，是否够用？", "expect": "CONFLICT",
     "why": "12–16 实打实重叠 4 个单位，开闭不影响这段"},
    {"id": "bnd-04", "family": "boundary", "facts": TWO,
     "question": "T1 占用 (10,20)，T2 占用 (20,30)，容量为 1，是否够用？", "expect": "ENTAILED",
     "why": "20 这一刻两条都不含，峰值 1——全开比半开更「松」"},
    {"id": "bnd-05", "family": "boundary", "facts": TWO,
     "question": "T1 占用 [10,20]，T2 占用 [10,20]，容量为 1，是否够用？", "expect": "CONFLICT",
     "why": "全闭且完全重合，任一点都是 2 列"},
    {"id": "bnd-06", "family": "boundary", "facts": TWO,
     "question": "T1 占用 [10,20]，T2 占用 [20,30]，间隔至少 2，是否满足？", "expect": "REFUTED",
     "why": "前一条含 20、后一条也含 20，两条在 20 相接，间隔 0 < 2"},
    {"id": "bnd-07", "family": "boundary", "facts": TWO,
     "question": "T1 占用 [0,5，T2 占用 [5,10)，容量为 1，是否够用？", "expect": None,
     "why": "第一条的右括号没写：不自动补成 `]` 也不当成 `)`，只认「这条读不出来」，退回缺区间"},
    # ================================================== 口径审计（N39 / D-50）
    # 这一族考的是「不知道单位时敢不敢停」。
    {"id": "cal-01", "family": "caliber", "facts": ("HasTrainSpeed(T1, 30)",
                                                    "SectionSpeedLimit(Section_BC, 80)"),
     "question": "BC 区段，T1 速度记为 30，是否超速？", "expect": None,
     "why": "30 没写单位：按 km/h 是 30（未超），按 m/s 是 108（超）；结论相反，不判"},
    {"id": "cal-02", "family": "caliber", "facts": ("HasTrainSpeed(T1, 30)",
                                                    "SectionSpeedLimit(Section_BC, 80)",
                                                    'SpeedUnit(T1, "m/s")'),
     "question": "BC 区段，T1 速度记为 30，是否超速？", "expect": "REFUTED",
     "why": "声明了 m/s：30 m/s = 108 km/h > 80"},
    {"id": "cal-03", "family": "caliber", "facts": ("HasTrainSpeed(T1, 20)",
                                                    "SectionSpeedLimit(Section_BC, 120)"),
     "question": "BC 区段，T1 速度记为 20，是否超速？", "expect": "ENTAILED",
     "why": "20 按 km/h 是 20、按 m/s 是 72，两者都不超 120：允许判，但须记「按默认读」"},
    {"id": "cal-04", "family": "caliber", "facts": ("HasTrainSpeed(T1, 30)",
                                                    "SectionSpeedLimit(Section_BC, 80)",
                                                    'SpeedUnit(T1, "m/s")',
                                                    'SpeedUnit(T1, "km/h")'),
     "question": "BC 区段，T1 速度记为 30，是否超速？", "expect": None,
     "why": "同一台车被声明了两个单位：数据自相矛盾，不挑一个当真相"},
    {"id": "cal-05", "family": "caliber", "facts": ("HasTrainSpeed(T1, 0)",
                                                    "SectionSpeedLimit(Section_BC, 120)"),
     "question": "BC 区段，T1 速度记为 0，是否超速？", "expect": "ENTAILED",
     "why": "0 按哪种读法都是 0，不超 120；「停着」是合法取值"},
    {"id": "cal-06", "family": "caliber", "facts": ("HasTrainSpeed(T1, 40)",
                                                    "SectionSpeedLimit(Section_BC, 100)"),
     "question": "BC 区段，T1 速度记为 40，是否超速？", "expect": None,
     "why": "40 按 km/h 未超 100，按 m/s 是 144 已超；口径不明又恰好压在分界上"},

    # ================================================== 窗写反（N40 / D-52）
    # 这一族分开考两件事：**写反要报**（数据错）、**没写反要照常判**（别把好窗也拦下）。
    # 关键是「坏窗不能参与算术」——用少算的峰值去证明「容量够」，比拒判危险。
    {"id": "inv-01", "family": "inverted", "facts": TWO,
     "question": "T1 占用 [0,5)，T2 占用 [20,10)，容量为 1，是否够用？", "expect": None,
     "why": "T2 的止端 10 早于起端 20：数据错，不是缺第二条窗；坏窗不参与算术"},
    {"id": "inv-02", "family": "inverted", "facts": TWO,
     "question": "T1 占用 [0,5)，T2 占用 [10,15)，容量为 1，是否够用？", "expect": "ENTAILED",
     "why": "没有写反的窗：[0,5) 与 [10,15) 不重叠，峰值 1 ≤ 1——好窗必须照常判"},
    {"id": "inv-03", "family": "inverted", "facts": TWO,
     "question": "T1 占用 [0,5)，T2 占用 [20,10)，T3 占用 [1,3)，容量为 2，是否够用？",
     "expect": None,
     "why": "容量 2 看着肯定够，但坏窗让峰值偏小：「够用」会变成用少算的峰值证明的结论"},
    {"id": "inv-04", "family": "inverted", "facts": TWO,
     "question": "T1 占用 [0,5)，T2 占用 [30,29)，容量为 1，是否够用？", "expect": None,
     "why": "只差 1 也是写反：差多少不是判据，方向才是"},
    {"id": "inv-05", "family": "inverted", "facts": TWO,
     "question": "T1 占用 [0,0]，T2 占用 [1,2)，容量为 1，是否够用？", "expect": "ENTAILED",
     "why": "零长度但两端皆闭=[0,0] 是一个时刻，不算写反；单点窗口峰值 1 ≤ 1"},

    # ================================================== 阈值写法与措辞（N52 / N53）
    # 间隔恰好 3：按 3 判「满足」、按 4 判「违规」——这正是模糊值会翻结论的位置。
    # 三道具名题都**不该给结论**：说不出「确切的阈值是多少」，就没有可证伪的命题。
    {"id": "gap-14", "family": "gap", "facts": GAP_EDGE,
     "question": "BC 区段最小间隔约 3，是否满足？", "expect": None,
     "why": "「约」是模糊说法：按 3 满足、按 4 违规，结论会翻——不得自选一档"},
    {"id": "gap-15", "family": "gap", "facts": GAP_EDGE,
     "question": "BC 区段间隔 3 分钟左右，是否满足？", "expect": None,
     "why": "后置模糊词同样不能当硬阈值；旧实现会静默取 3 直接判"},
    {"id": "gap-16", "family": "gap", "facts": GAP_EDGE,
     "question": "BC 区段最小间隔 3 到 5 分钟，是否满足？", "expect": None,
     "why": "区间不是阈值：按下界判会误报、按上界判会漏报"},
    # 明确下界不是模糊：「3 以上」就是 ≥3，可以判。
    {"id": "gap-17", "family": "gap", "facts": ("Occupancy(T1, Section_BC, 10, 20)",
                                                "Occupancy(T2, Section_BC, 22, 30)"),
     "question": "BC 区段最小间隔 3 以上，是否满足？", "expect": "REFUTED",
     "why": "「以上」= ≥3；实际间隔 2 < 3，违反"},
    # 包住：两段窗重叠，间隔为负——这是同时占用，不是「挨太近」，但仍是违规。
    {"id": "gap-18", "family": "gap", "facts": ("Occupancy(T1, Section_BC, 10, 30)",
                                                "Occupancy(T2, Section_BC, 15, 20)"),
     "question": "BC 区段最小间隔 3，是否满足？", "expect": "REFUTED",
     "why": "T2 整段落在 T1 内：起点差算出来是 −15（15−30），真实同时占用长度是 5（20−15）——是同时占用（pairs）而非间隔不足"},
    # 只是不够：间隔 1，两段不重叠——措辞应说「间隔不足」（tight）。
    {"id": "gap-19", "family": "gap", "facts": ("Occupancy(T1, Section_BC, 10, 20)",
                                                "Occupancy(T2, Section_BC, 21, 30)"),
     "question": "BC 区段最小间隔 3，是否满足？", "expect": "REFUTED",
     "why": "间隔 1，不重叠：这是「间隔不足」，不是同时占用"},

    # ================================================== 模糊词表与阈值写法（N55 / D-70）
    # 词表里剩下的词各抽两个：``将近``（前置表）、``余``（后置表）。
    {"id": "gap-20", "family": "gap", "facts": GAP_SHORT,
     "question": "BC 区段最小间隔将近 3，是否满足？", "expect": None,
     "why": "「将近 3」意味着不到 3，按 3 判违规成立、按 2 判也违规——但「将近」本身不是数值"},
    {"id": "gap-21", "family": "gap", "facts": GAP_EDGE,
     "question": "BC 区段最小间隔 3 余分钟，是否满足？", "expect": None,
     "why": "「3 余」是略大于 3：间隔恰好 3 时按 3 判满足、按 4 判违规，结论会翻"},
    # 明确下界与系词：这两条以前在库路径判「题面未给」（N55 修的正则分裂）
    {"id": "gap-22", "family": "gap", "facts": GAP_SHORT,
     "question": "BC 区段最小间隔不少于 3，是否满足？", "expect": "REFUTED",
     "why": "「不少于 3」= ≥3；实际间隔 2 < 3，违反"},
    {"id": "gap-23", "family": "gap", "facts": GAP_SHORT,
     "question": "BC 区段最小间隔是 3 分钟，是否满足？", "expect": "REFUTED",
     "why": "系词「是」+ 单位「分钟」都是同一个阈值 3；间隔 2 < 3"},
    # 容量侧的模糊阈值：修了但一直没题，六指标看不见
    {"id": "cap-25", "family": "capacity", "facts": TWO,
     "question": "BC 区段容量 1 左右，是否超容量？", "expect": None,
     "why": "「1 左右」按 1 判超、按 2 判不超——结论会翻，不得自选一档"},
    {"id": "cap-26", "family": "capacity", "facts": TWO,
     "question": "BC 区段容量约为 2，是否超容量？", "expect": None,
     "why": "「约为」是模糊说法；峰值恰为 2，按 2 不超、按 1 超"},
)


def _answer_of(case: dict) -> dict:
    return ask_json(case["question"], store=_facts(case["facts"]))


def _verdict_of(payload: dict) -> str | None:
    v = payload.get("verdict")
    return v if v in FINAL else None


def _proof_of(payload: dict) -> dict:
    return ((payload.get("check") or {}).get("proof") or {})


def _has_proof(payload: dict, family: str) -> bool:
    """证据是否齐。`REQUIRED_PROOF_KEYS` 里可以写多组，命中任一组即算齐。

    多组是有原因的：同一族里可能既考容量又考间隔，两者的第二件证据本来就不一样，
    硬凑成同一组会让「证据完整率」变成一条与题意无关的规矩。
    """
    proof = _proof_of(payload)
    keys = REQUIRED_PROOF_KEYS.get(family, ())
    if not proof:
        return False
    if keys and isinstance(keys[0], tuple):
        return any(all(k in proof for k in alt) for alt in keys)
    return all(k in proof for k in keys)


def _ratio(num: int, den: int) -> float | None:
    return None if den == 0 else round(num / den, 4)


def _metrics_of(rows: list[dict]) -> dict:
    answerable = [r for r in rows if r["answerable"]]
    unanswerable = [r for r in rows if not r["answerable"]]
    suppliable = [r for r in rows if r["resolved"] is not None]
    return {
        "n_total": len(rows),
        "n_answerable": len(answerable),
        "n_unanswerable": len(unanswerable),
        "judge_accuracy": _ratio(sum(r["ok"] for r in answerable), len(answerable)),
        "refusal_accuracy": _ratio(
            sum(1 for r in unanswerable if r["verdict"] is None), len(unanswerable)),
        "hallucination_rate": _ratio(
            sum(1 for r in unanswerable if r["verdict"] is not None), len(unanswerable)),
        "evidence_completeness": _ratio(
            sum(1 for r in answerable if r["proof_ok"]), len(answerable)),
        # N38：拒判之后的两个问题——问得清吗（可回答性）、补得上吗（收敛）
        "clarify_actionable_rate": _ratio(
            sum(1 for r in unanswerable if r["actionable"]), len(unanswerable)),
        "resolved_after_supply_rate": _ratio(
            sum(1 for r in suppliable if r["resolved"]), len(suppliable)),
        "n_suppliable": len(suppliable),
    }


def _by_family(rows: list[dict]) -> dict:
    """分族指标。合起来 1.0 不代表每族都 1.0——族内样本少，一个错就被平均掉。"""
    out = {}
    for fam in sorted({r["family"] for r in rows}):
        sub = [r for r in rows if r["family"] == fam]
        a = [r for r in sub if r["answerable"]]
        u = [r for r in sub if not r["answerable"]]
        s = [r for r in sub if r["resolved"] is not None]
        out[fam] = {
            "n_answerable": len(a), "n_unanswerable": len(u),
            "judge_accuracy": _ratio(sum(r["ok"] for r in a), len(a)),
            "refusal_accuracy": _ratio(sum(1 for r in u if r["verdict"] is None), len(u)),
            "hallucination_rate": _ratio(sum(1 for r in u if r["verdict"] is not None), len(u)),
            "evidence_completeness": _ratio(sum(1 for r in a if r["proof_ok"]), len(a)),
            "clarify_actionable_rate": _ratio(sum(1 for r in u if r["actionable"]), len(u)),
            "resolved_after_supply_rate": _ratio(sum(1 for r in s if r["resolved"]), len(s)),
        }
    return out


def run() -> dict:
    """跑完整个集，返回逐题明细与各项指标（含分族）。"""
    rows = []
    for case in CASES:
        payload = _answer_of(case)
        expect = case.get("expect_override", case["expect"])
        verdict = _verdict_of(payload)
        proof = _proof_of(payload)
        slots = payload.get("clarify") or []
        rows.append({
            "id": case["id"], "family": case["family"], "question": case["question"],
            "expect": expect, "verdict": verdict, "action": payload["action"],
            "route": payload.get("route"),
            "answerable": expect is not None,
            "ok": (verdict == expect),
            "proof_ok": _has_proof(payload, case["family"]) if expect else None,
            "proof_keys": sorted(proof),
            # N38（D-47/D-48）：拒判时能不能说清缺哪一格；补上之后能不能收敛
            "actionable": (None if expect is not None
                           else bool(slots) and all(s.get("slot") and s.get("ask")
                                                    for s in slots)),
            "slots": [s.get("slot") for s in slots],
            "resolved": _supply_check(case) if expect is None else None,
            "why": case["why"],
        })
    return {"metrics": _metrics_of(rows), "by_family": _by_family(rows), "rows": rows}


def _supply_check(case: dict) -> bool | None:
    """把题目声明的那一格补回去，看能不能收敛到预期结论。

    只对**声明了 `supply`** 的题做（12 道不可判题里有 6 道可补，其余 6 道要改事实库）。
    返回 `None` 表示这题不参与「补全收敛率」的分母——不能补的题不计入，也不假装能算。
    """
    supply = case.get("supply")
    if not supply:
        return None
    from ..llm.dialog import ClarifySession

    session = ClarifySession(case["question"], store=_facts(case["facts"]))
    first = session.ask()
    slots = first.get("clarify") or []
    if not slots:
        return False
    try:
        out = session.supply(str(supply["value"]), slot=slots[0])
    except ValueError:
        return False
    return out.get("verdict") == supply.get("expect_after")


def naive_baseline() -> dict:
    """对照组：只会说「满足」的字面匹配基线。

    存在的意义是证明这套指标**能分辨**。一个所有题都答「满足」的系统，
    判定正确率不该是 1.0，幻觉率必须是 1.0——如果指标把这些都算成好成绩，
    那指标本身是坏的。
    """
    rows = []
    for case in CASES:
        expect = case.get("expect_override", case["expect"])
        rows.append({
            "id": case["id"], "family": case["family"], "question": case["question"],
            "expect": expect, "verdict": "ENTAILED", "action": "explain", "route": "baseline",
            "answerable": expect is not None, "ok": (expect == "ENTAILED"),
            "proof_ok": False if expect else None, "proof_keys": [], "why": case["why"],
        })
    answerable = [r for r in rows if r["answerable"]]
    unanswerable = [r for r in rows if not r["answerable"]]
    return {"metrics": {
        "n_total": len(rows), "n_answerable": len(answerable),
        "n_unanswerable": len(unanswerable),
        "judge_accuracy": _ratio(sum(r["ok"] for r in answerable), len(answerable)),
        "refusal_accuracy": 0.0,
        "hallucination_rate": _ratio(len(unanswerable), len(unanswerable)),
        "evidence_completeness": 0.0,
    }, "rows": rows}


# ---------------------------------------------------------------- 快照

def snapshot(result: dict | None = None) -> dict:
    """把当前行为固化成可比较的结构（不含题目原文，只留判定、动作、证据键）。"""
    result = result or run()
    return {
        "schema": SNAPSHOT_SCHEMA,
        "n_cases": len(CASES),
        "metrics": result["metrics"],
        "by_family": result["by_family"],
        "rows": [{"id": r["id"], "family": r["family"], "expect": r["expect"],
                  "verdict": r["verdict"], "action": r["action"],
                  "proof_keys": r["proof_keys"],
                  "actionable": r["actionable"], "slots": r["slots"],
                  "resolved": r["resolved"]}
                 for r in result["rows"]],
    }


def write_snapshot(path: Path | str = SNAPSHOT_PATH) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snapshot(), ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    return out


# ---------------------------------------------------------------- 报告

def to_markdown(result: dict) -> str:
    m = result["metrics"]
    lines = [
        "# 可验证交通推理评测集（自动生成，勿手改）",
        "",
        f"题数 {m['n_total']}：可判定 {m['n_answerable']} / 不可判定 {m['n_unanswerable']}。",
        "",
        "## 六指标（分母写明）",
        "",
        "| 指标 | 数值 | 分母 |",
        "|---|---|---|",
        f"| 判定正确率 | {m['judge_accuracy']} | {m['n_answerable']} 道可判定题 |",
        f"| 拒判正确率 | {m['refusal_accuracy']} | {m['n_unanswerable']} 道不可判定题 |",
        f"| 幻觉率（越低越好） | {m['hallucination_rate']} | {m['n_unanswerable']} 道不可判定题 |",
        f"| 证据完整率 | {m['evidence_completeness']} | {m['n_answerable']} 道可判定题 |",
        f"| 澄清可回答率 | {m['clarify_actionable_rate']} | {m['n_unanswerable']} 道不可判定题 |",
        f"| 补全收敛率 | {m['resolved_after_supply_rate']} | {m['n_suppliable']} 道可补题 |",
        "",
        "## 分族（合起来好看不等于每族都好看）",
        "",
        "| 族 | 可判 | 不可判 | 判定正确率 | 拒判正确率 | 幻觉率 | 证据完整率 | 澄清可回答 | 补全收敛 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for fam, v in result["by_family"].items():
        lines.append(
            f"| {fam} | {v['n_answerable']} | {v['n_unanswerable']} | "
            f"{v['judge_accuracy']} | {v['refusal_accuracy']} | "
            f"{v['hallucination_rate']} | {v['evidence_completeness']} | "
            f"{v['clarify_actionable_rate']} | {v['resolved_after_supply_rate']} |")
    lines += [
        "",
        "## 逐题",
        "",
        "| id | 族 | 期望 | 实际 | action | 证据齐全 | 补全后 | ok |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in result["rows"]:
        exp = r["expect"] or "（不可判定）"
        lines.append(f"| {r['id']} | {r['family']} | {exp} | {r['verdict'] or '—'} | "
                     f"{r['action']} | {'—' if r['proof_ok'] is None else ('✓' if r['proof_ok'] else '✗')} "
                     f"| {'—' if r['resolved'] is None else ('✓' if r['resolved'] else '✗')} "
                     f"| {'✓' if r['ok'] else '✗'} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    result = run()
    base = naive_baseline()
    text = to_markdown(result)
    text += ("\n## 对照：只答「满足」的字面基线\n\n"
             + "| 指标 | 本系统 | 字面基线 |\n|---|---|---|\n"
             + f"| 判定正确率 | {result['metrics']['judge_accuracy']} | {base['metrics']['judge_accuracy']} |\n"
             + f"| 拒判正确率 | {result['metrics']['refusal_accuracy']} | {base['metrics']['refusal_accuracy']} |\n"
             + f"| 幻觉率（越低越好） | {result['metrics']['hallucination_rate']} | {base['metrics']['hallucination_rate']} |\n"
             + f"| 证据完整率 | {result['metrics']['evidence_completeness']} | {base['metrics']['evidence_completeness']} |\n"
             + f"| 澄清可回答率 | {result['metrics']['clarify_actionable_rate']} | "
               f"{base['metrics'].get('clarify_actionable_rate')}（不澄清，无此项） |\n"
             + f"| 补全收敛率 | {result['metrics']['resolved_after_supply_rate']} | "
               f"{base['metrics'].get('resolved_after_supply_rate')}（同上） |\n")
    out = Path("outputs") / "n37_verifiable.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"已写入 {out}")
    if "--snapshot" in sys.argv:
        print(f"快照已写入 {write_snapshot()}")
    return 0 if all(r["ok"] for r in result["rows"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
