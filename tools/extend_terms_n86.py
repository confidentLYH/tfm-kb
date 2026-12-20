"""N86（D-101）：术语表走出铁路——补 10 条道路交通 / 城市交通 / 综合运输的通用术语。

12 人真机复跑的遗留短板之一：「术语表只覆盖铁路」。查原句只能靠标准语料（本地只有
T/ITS 0293.1 的一面），所以这 10 条**全部是 P 级（项目定义）**，不冒充标准条文；
每条都把「本系统判不判、算不算」写进 note，免得被读成「系统能算信号配时 / 服务水平」。
标准条目仍为 42 条一条没动（测试钉死）。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data" / "terms" / "terms.jsonl"

REF = "项目定义（本系统）：非铁路通用术语——通用教科书口径，本系统判定管线未接入"
NONE_IN = "本系统不判此项：只作术语说明，不参与容量/间隔/超速/拓扑四类判定。"

ENTRIES = [
    {"term": "信号周期", "aliases": ["周期时长", "signal cycle"],
     "def": "道路交通信号灯一个完整循环所用的时间，等于各相位绿灯、黄灯、红灯时长之和，常用单位为秒。",
     "quote": "信号配时属于交通信号控制；本系统没有信号相位与配时模型。", "note": NONE_IN},
    {"term": "绿信比", "aliases": ["green ratio"],
     "def": "在一个信号周期内，某一相位的绿灯时间占整个信号周期的比例（取值 0–1）。",
     "quote": "绿信比 = 有效绿灯时间 ÷ 信号周期。", "note": NONE_IN},
    {"term": "饱和流率", "aliases": ["saturation flow"],
     "def": "在信号控制交叉口，一条车道在绿灯期间假定始终有排队车辆时，所能通过的最大流率，常用单位 pcu/h。",
     "quote": "饱和流率用于估算车道通行能力；本系统不做交叉口通行能力计算。", "note": NONE_IN},
    {"term": "服务水平", "aliases": ["服务水平等级", "LOS", "level of service"],
     "def": "对交通设施运行质量的分级评价（国际上常用的机动车道分级为 A–F 级）；不同设施类型的评价指标与阈值不同。",
     "quote": "服务水平需要交通量、速度、密度等实测数据与相应手册的阈值。",
     "note": "本系统不做服务水平评价。别与铁路的「容量」「余量」混着用——那些是占用窗模型，不是交通流模型。"},
    {"term": "车头时距", "aliases": ["headway"],
     "def": "同一条车道（或同一方向）上，连续两辆车先后通过同一断面的时间间隔。",
     "quote": "车头时距是交通流参数；铁路语境下类似的约束叫「最小间隔」（见该条）。",
     "note": "本系统只判给定的占用窗之间是否满足最小间隔，不估计车头时距分布。"},
    {"term": "交通量", "aliases": ["流量", "traffic volume"],
     "def": "单位时间内通过道路某一断面（或路段）的车辆数，常用单位 veh/h 或 pcu/h。",
     "quote": "交通量是观测值；本系统的「需求」只指数值题里给定的到达量。", "note": NONE_IN},
    {"term": "交通密度", "aliases": ["车流密度", "density"],
     "def": "某一时刻单位长度道路上的车辆数，常用单位 veh/km。",
     "quote": "交通密度 = 交通量 ÷ 区间平均速度（单车道口径）。", "note": NONE_IN},
    {"term": "公共交通", "aliases": ["公共运输", "公交", "public transit"],
     "def": "面向公众提供、按固定线路与班次（或规定方式）运营的客运服务，包括公共汽电车、城市轨道交通等。",
     "quote": "公共交通是运输组织方式的概念，不是某一条线路或某一种制式。", "note": NONE_IN},
    {"term": "多式联运", "aliases": ["multimodal transport"],
     "def": "使用两种及以上运输方式衔接完成全程运输，并由一份全程运输合同（或单一责任人）组织的运输方式。",
     "quote": "多式联运强调「两种及以上方式 + 一次组织、一票到底」。", "note": NONE_IN},
    {"term": "换乘", "aliases": ["转乘", "transfer"],
     "def": "乘客在一次出行途中，由一种交通方式（或一条线路）转换到另一种交通方式（或另一条线路）的过程。",
     "quote": "换乘是客运组织概念；本系统不计算换乘时间与换乘惩罚。", "note": NONE_IN},
]


def main() -> int:
    rows = [json.loads(l) for l in P.read_text(encoding="utf-8").splitlines() if l.strip()]
    names = {r["term"] for r in rows}
    aliases = {a for r in rows for a in (r.get("aliases") or [])}
    added = 0
    for e in ENTRIES:
        if e["term"] in names or set(e["aliases"]) & (names | aliases):
            print(f"撞名，跳过：{e['term']}")
            continue
        rows.append({
            "term": e["term"], "aliases": e["aliases"], "def": e["def"],
            "source": {"kind": "project", "ref": REF, "line": 0, "quote": e["quote"]},
            "note": e["note"],
        })
        names.add(e["term"])
        aliases.update(e["aliases"])
        added += 1
    P.write_bytes(b"".join((json.dumps(r, ensure_ascii=False) + "\n").encode("utf-8") for r in rows))
    print(f"术语 {len(rows) - added} → {len(rows)}（新增 {added} 条，全为 P 级项目定义）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())