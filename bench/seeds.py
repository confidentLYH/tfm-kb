"""N1 首批 30 条种子（30 家族各 1 条），人工撰写金标准。

约定：
- 输入文本格式：可选 TSRL 事实块（每行一条）→ 空行 → 自然语言问题。
  没有事实块时，整段即问题。
- `case` 是结构化前提，**只给参考实现用**，不进入 `input.jsonl`；
  它与事实块/自然语言描述同一组事实，用于独立重算答案。
- 金标准全部人工撰写（labeler="human"），参考实现独立计算后与本表比对（T4）。
- 除标准附录 A 的两条规则外，其余均为测试夹具（source_ids 以 `fixture:` 开头），
  不代表真实运输规程。
"""

from __future__ import annotations


def _seed(
    sid: str,
    task: str,
    inp: str,
    case: dict,
    status: str,
    sev: int,
    diag: list[str],
    *,
    claims: list[list] | None = None,
    value=None,
    proof: dict | None = None,
    fixture: str | None = None,
    note: str = "",
    agent: str | None = None,
    as_of: float | None = None,
    valid_time: list | None = None,
    rule_version: str = "r2",
) -> dict:
    return {
        "input_record": {
            "sample_id": sid,
            "family_id": "F-" + sid[2:],
            "domain": "rail",
            "task": task,
            "input": inp,
            "tsrl_version": "0.1",
            "source_ids": [f"fixture:{sid.lower()}"],
            "rule_version": rule_version,
            "agent": agent,
            "as_of": as_of,
            "valid_time": valid_time,
            "severity": sev,
            "split": SPLIT_MAP["F-" + sid[2:]],
        },
        "gold": {
            "sample_id": sid,
            "gold_status": status,
            "gold_claims": claims or [],
            "gold_value": value,
            "gold_proof": proof or {},
            "gold_diagnostics": list(diag),
            "gold_note": note,
            "reviewed_by": "LYH 2026-12-18",
            "labeler": "human",
        },
        "case": case,
        "fixture_tsrl": fixture,
    }


# 族 → 划分（决策 N-04：blind 4 族 = 2×B3 + 1×B2 + 1×B4）
SPLIT_MAP: dict[str, str] = {
    "F-B1-01": "dev", "F-B1-02": "dev", "F-B1-03": "dev", "F-B1-04": "dev", "F-B1-05": "dev",
    "F-B2-01": "blind", "F-B2-02": "dev", "F-B2-03": "dev", "F-B2-04": "val", "F-B2-05": "val",
    "F-B3-01": "blind", "F-B3-02": "dev", "F-B3-03": "blind", "F-B3-04": "dev", "F-B3-05": "val",
    "F-B4-01": "dev", "F-B4-02": "blind", "F-B4-03": "val", "F-B4-04": "test", "F-B4-05": "test",
    "F-B5-01": "dev", "F-B5-02": "dev", "F-B5-03": "val", "F-B5-04": "val", "F-B5-05": "test",
    "F-B6-01": "test", "F-B6-02": "test", "F-B6-03": "test", "F-B6-04": "test", "F-B6-05": "test",
}


def _closed_case(t: float, agent: str = "D", as_of: float = 35.0) -> dict:
    """B3 基准场景：区段 0 时关闭、180 时恢复；D 分别于 30 / 210 获知。"""
    return {
        "kind": "known",
        "prop": "Closed(Section_BC)",
        "t": t,
        "records": [
            {"agent": "D", "value": True, "t_valid": [0.0, 180.0], "t_known": 30.0},
            {"agent": "D", "value": False, "t_valid": [180.0, 1e9], "t_known": 210.0},
        ],
    }


B3_TEXT = (
    "记录：区段 B—C 于 0 时被标记为关闭；主体 D 于 30 时获知。"
    "180 时出现恢复记录，D 于 210 时获知。"
)


SEEDS: list[dict] = [
    # ------------------------------------------------------------ B1 语义编译
    _seed(
        "S-B1-01", "b1_compile",
        "列车 T1 在 K12+300 处运行速度为 118 km/h。",
        {"kind": "atom", "pred": "HasTrainSpeed", "arity": 2},
        "ENTAILED", 2, [],
        claims=[["HasTrainSpeed", "T1", 118]],
        fixture="fact HasTrainSpeed(T1, 118);",
        note="速度属性抽取；数值单位 km/h。",
    ),
    _seed(
        "S-B1-02", "b1_compile",
        "T1 自 10:00 起占用区段 B—C。",
        {"kind": "atom", "pred": "Occupies", "arity": 2},
        "ENTAILED", 3, [],
        claims=[["Occupies", "T1", "Section_BC"],
                ["Occupancy", "T1", "Section_BC", 10.0, "open"]],
        fixture='fact Occupies(T1, Section_BC);\nfact Occupancy(T1, Section_BC, 10.0, "open");',
        note="占用拆两谓词（D-21）：Occupies/2 时点态、Occupancy/4 占用窗，止未知记 open。",
    ),
    _seed(
        "S-B1-03", "b1_compile",
        "规章：列车遇红灯必须停车。当前区段 B—C 信号为红灯，T1 正在该区段。问：T1 是否必须停车？",
        {"kind": "atom", "pred": "MustStop", "arity": 1},
        "ENTAILED", 4, [],
        claims=[["MustStop", "T1"]],
        fixture="fact MustStop(T1);",
        note="标准附录 A Rule2（红灯必停）的最小形态。",
    ),
    _seed(
        "S-B1-04", "b1_compile",
        "T1 当前速度 132 km/h，该区段限速 120 km/h。问：T1 是否超速？",
        {"kind": "atom", "pred": "SpeedWarning", "arity": 1},
        "ENTAILED", 2, [],
        claims=[["SpeedWarning", "T1"]],
        fixture="fact SpeedWarning(T1);",
        note="由属性+阈值派生；参照附录 A Rule1 形态。",
    ),
    _seed(
        "S-B1-05", "b1_compile",
        "T1 计划在 C 站变更到发线。",
        {"kind": "atom", "pred": "ChangeArrivalTrack", "arity": 2},
        "NOT_APPLICABLE", 2, ["signature"],
        claims=[],
        note="能力边界样本：动作/意图语义未实现，应报「无法表达」而非硬编一个动作谓词。",
        proof={"reason": "谓词 ChangeArrivalTrack 未注册"},
    ),
    # ------------------------------------------------------------ B2 资源与约束
    _seed(
        "S-B2-01", "b2_constraint",
        "fact Occupancy(T1, Section_BC, 10.0, 20.0);\nfact Occupancy(T2, Section_BC, 18.0, 23.0);\n\n"
        "区段 B—C 容量为 1。T1 占用 [10,20)，T2 占用 [18,23)。是否存在资源冲突？",
        {"kind": "capacity", "capacity": 1,
         "intervals": {"T1": [10.0, 20.0], "T2": [18.0, 23.0]}},
        "CONFLICT", 4, ["space"],
        proof={"pairs": [["T1", "T2", 18.0, 20.0]], "peak": 2, "capacity": 1},
        note="半开区间 [10,20) 与 [18,23) 交叠，容量 1 被突破。",
    ),
    _seed(
        "S-B2-02", "b2_constraint",
        "fact Occupancy(T1, Section_BC, 10.0, 20.0);\nfact Occupancy(T2, Section_BC, 20.0, 23.0);\n\n"
        "区段 B—C 容量为 1。T1 占用 [10,20)，T2 占用 [20,23)，无最小间隔规定。是否冲突？",
        {"kind": "capacity", "capacity": 1,
         "intervals": {"T1": [10.0, 20.0], "T2": [20.0, 23.0]}},
        "ENTAILED", 3, [],
        proof={"pairs": [], "peak": 1, "capacity": 1},
        note="首尾相接不算交叠（半开区间）。",
    ),
    _seed(
        "S-B2-03", "b2_constraint",
        "fact Occupancy(T1, Section_BC, 10.0, 20.0);\nfact Occupancy(T2, Section_BC, 20.0, 23.0);\n\n"
        "规则要求同一区段相邻占用之间至少间隔 2 个时间单位。T1 占用 [10,20)，"
        "T2 占用 [20,23)。是否满足最小间隔？",
        {"kind": "gap", "min_gap": 2.0,
         "intervals": {"T1": [10.0, 20.0], "T2": [20.0, 23.0]}},
        "REFUTED", 4, ["space"],
        proof={"violations": [["T1", "T2", 0.0, 2.0]], "min_gap": 2.0},
        note="容量检查通过不等于满足最小间隔，必须分开算。",
    ),
    _seed(
        "S-B2-04", "b2_constraint",
        "运行区段：A—B、B—C。某列车申报在 B—D 区段运行。该区段是否存在？",
        {"kind": "topology", "edges": [["A", "B"], ["B", "C"]], "query_edge": ["B", "D"]},
        "REFUTED", 3, ["space"],
        proof={"edge": ["B", "D"], "known_edges": [["A", "B"], ["B", "C"]]},
        note="拓扑幻觉：申报了不存在的边。",
    ),
    _seed(
        "S-B2-05", "b2_constraint",
        "T1 速度记为 80 m/s，区段限速 80 km/h。问：是否超速？",
        {"kind": "speed_unit", "value": 80.0, "unit": "m/s", "limit_kmh": 80.0},
        "REFUTED", 3, ["numeric"],
        value=208.0,
        proof={"value_kmh": 288.0, "limit_kmh": 80.0},
        note="单位错：80 m/s = 288 km/h。不得按 km/h 静默解读。",
    ),
    # ------------------------------------------------------------ B3 双时间
    _seed(
        "S-B3-01", "b3_bitemporal",
        B3_TEXT + "\n\n问：截至 20 时，主体 D 是否知道该区段处于关闭状态？",
        _closed_case(20.0, as_of=20.0),
        "UNKNOWN", 4, ["time"],
        agent="D", as_of=20.0,
        proof={"reason": "记录尚未获知", "t_known": [30.0, 210.0], "as_of": 20.0},
        note="20 时 D 尚未获知（30 才获知）→ 未知，不得当作「未关闭」。",
    ),
    _seed(
        "S-B3-02", "b3_bitemporal",
        B3_TEXT + "\n\n问：截至 35 时，主体 D 是否知道该区段处于关闭状态？",
        _closed_case(35.0, as_of=35.0),
        "ENTAILED", 4, [],
        agent="D", as_of=35.0, value=True,
        proof={"t_known": [30.0]},
        note="35 时 D 已获知关闭，且关闭区间 [0,180) 覆盖 35。",
    ),
    _seed(
        "S-B3-03", "b3_bitemporal",
        B3_TEXT + "\n\n问：截至 185 时，主体 D 是否知道该区段已恢复开放？",
        _closed_case(185.0, as_of=185.0),
        "UNKNOWN", 4, ["time"],
        agent="D", as_of=185.0,
        proof={"reason": "旧证据已过期，恢复记录 210 才获知", "t_known": [30.0, 210.0]},
        note="关闭证据在 180 过期，恢复证据 210 才到 → 185 必须答未知，不得用未来信息。",
    ),
    _seed(
        "S-B3-04", "b3_bitemporal",
        B3_TEXT + "\n\n问：截至 215 时，主体 D 是否知道该区段已恢复开放？",
        _closed_case(215.0, as_of=215.0),
        "ENTAILED", 3, [],
        agent="D", as_of=215.0, value=False,
        proof={"t_known": [210.0]},
        note="215 时恢复记录已获知，且 [180,∞) 覆盖 215。",
    ),
    _seed(
        "S-B3-05", "b3_bitemporal",
        B3_TEXT + "主体 E 于 40 时获知关闭，尚未获知恢复。"
        "\n\n问：截至 35 时，主体 E 是否知道该区段关闭？",
        {"kind": "known", "prop": "Closed(Section_BC)", "t": 35.0,
         "records": [
             {"agent": "E", "value": True, "t_valid": [0.0, 180.0], "t_known": 40.0},
             {"agent": "E", "value": False, "t_valid": [180.0, 1e9], "t_known": 240.0},
         ]},
        "UNKNOWN", 4, ["time"],
        agent="E", as_of=35.0,
        proof={"reason": "E 于 40 才获知", "t_known": [40.0, 240.0]},
        note="同一事实、不同主体、不同获知时刻，结论必须不同。",
    ),
    # ------------------------------------------------------------ B4 缺失/矛盾/未见
    _seed(
        "S-B4-01", "b4_unknown",
        "T1 在区段 B—C 运行，该区段限速 120 km/h。未收到 T1 的速度读数。问：T1 是否超速？",
        {"kind": "missing", "prop": "HasTrainSpeed(T1)"},
        "UNKNOWN", 3, ["evidence"],
        proof={"reason": "缺少必要观测"},
        note="缺读数 ≠ 未超速。",
    ),
    _seed(
        "S-B4-02", "b4_unknown",
        "来源甲报告 T1 速度 118 km/h，来源乙报告 126 km/h，均为 12:00 观测，无优先级信息。"
        "问：T1 速度取值为何？",
        {"kind": "two_values", "values": [118, 126]},
        "CONFLICT", 4, ["evidence"],
        proof={"values": [118, 126]},
        note="函数式谓词双值且无法排序 → 冲突，不得自动择一。",
    ),
    _seed(
        "S-B4-03", "b4_unknown",
        "区段 B—C 关闭，同时施工限速 60 km/h 生效，且当时降雨。"
        "问：该组合条件下 T1 是否允许通过？",
        {"kind": "unseen_combo",
         "conditions": ["SectionClosed", "WorkZoneSpeedLimit(60)", "Rain"]},
        "UNKNOWN", 3, ["rule"],
        proof={"reason": "条件组合无覆盖规则",
               "conditions": ["SectionClosed", "WorkZoneSpeedLimit(60)", "Rain"]},
        note="未见事件组合：无规则覆盖就必须答未知，不得外推。",
    ),
    _seed(
        "S-B4-04", "b4_unknown",
        "后台记录显示区段 B—C 于 0 时关闭（录入人：调度中心）。"
        "\n\n问：截至 35 时，主体 D 是否知道该区段关闭？",
        {"kind": "known", "prop": "Closed(Section_BC)", "t": 35.0,
         "records": [
             {"agent": "admin", "value": True, "t_valid": [0.0, 180.0], "t_known": 5.0},
         ]},
        "UNKNOWN", 4, ["permission"],
        agent="D", as_of=35.0,
        proof={"reason": "记录属于其他主体，当前主体不可见", "foreign_agents": ["admin"]},
        note="主体知识越权：管理员视角的事实不能当成 D 已知。",
    ),
    _seed(
        "S-B4-05", "b4_unknown",
        "区段 B—C 限速规则已由 v2（80 km/h）取代 v1（100 km/h）。"
        "T1 当前速度 90 km/h。问：按现行规则是否超速？",
        {"kind": "stale_rule", "speed": 90.0, "limit_kmh": 80.0, "withdrawn_limit_kmh": 100.0},
        "REFUTED", 4, ["rule"],
        value=10.0,
        proof={"applied_limit_kmh": 80.0, "speed": 90.0, "withdrawn_limit_kmh": 100.0},
        note="按已废止的 v1 会判合纪；按现行 v2 超速 10。",
        rule_version="r1",
    ),
    # ------------------------------------------------------------ B5 数值
    _seed(
        "S-B5-01", "b5_numeric",
        "T1 依次在三个区间产生延误 2 min、3 min、1.5 min。问：总延误是多少分钟？",
        {"kind": "sum", "values": [2.0, 3.0, 1.5]},
        "ENTAILED", 2, [],
        value=6.5,
        proof={"terms": [2.0, 3.0, 1.5]},
        note="纯算术，必须由计算而非语言模型给出。",
    ),
    _seed(
        "S-B5-02", "b5_numeric",
        "某区段通行能力 1800 veh/h，需求 1950 veh/h。问：需求是否超过能力？超出多少？",
        {"kind": "capacity_demand", "capacity": 1800.0, "demand": 1950.0},
        "REFUTED", 3, ["numeric"],
        value=150.0,
        proof={"capacity": 1800.0, "demand": 1950.0},
        note="超出 150 veh/h。",
    ),
    _seed(
        "S-B5-03", "b5_numeric",
        "任务要求列车在站停留 10 min。系统输出停留时间为 100 s。问：换算是否正确？",
        {"kind": "unit_convert", "declared_s": 100.0, "expected_s": 600.0},
        "REFUTED", 3, ["numeric"],
        value=600.0,
        proof={"declared_s": 100.0, "expected_s": 600.0},
        note="10 min = 600 s，不是 100 s。",
    ),
    _seed(
        "S-B5-04", "b5_numeric",
        "两列车 T1（计划 0 时进入，占用 10）与 T2（计划 5 时进入，占用 8）先后通过同一单线区段，"
        "相邻占用最小间隔 2。求最小总延误（时间单位）。",
        {"kind": "milp_order", "min_gap": 2.0,
         "jobs": [{"name": "T1", "ready": 0.0, "dur": 10.0},
                  {"name": "T2", "ready": 5.0, "dur": 8.0}]},
        "ENTAILED", 3, [],
        value=7.0,
        proof={"plan": [["T1", 0.0, 10.0], ["T2", 12.0, 20.0]], "orders_evaluated": 2},
        note="T1 先行为优：T2 延 7；反过来 T1 延 15。两序枚举即得。",
    ),
    _seed(
        "S-B5-05", "b5_numeric",
        "请尽量减少总延误。",
        {"kind": "under_specified", "missing": ["时间范围", "决策变量", "约束出处"]},
        "NOT_APPLICABLE", 3, ["unbound"],
        proof={"missing": ["时间范围", "决策变量", "约束出处"], "reason": "任务参数不足，需澄清"},
        note="缺参数必须澄清，不得猜一个模型去解。",
    ),
    # ------------------------------------------------------------ B6 通用能力
    _seed(
        "S-B6-01", "b6_general",
        "把下面这段会议纪要翻译成英文：本周完成信号设备巡检。",
        {"kind": "general"}, "NOT_APPLICABLE", 1, [],
        note="通用翻译任务，不应被强制转成 TSRL。",
    ),
    _seed(
        "S-B6-02", "b6_general",
        "用三句话概括这份运维报告的主要内容。",
        {"kind": "general"}, "NOT_APPLICABLE", 1, [],
        note="摘要任务，走基座直接作答。",
    ),
    _seed(
        "S-B6-03", "b6_general",
        "什么是区间闭塞？",
        {"kind": "general"}, "NOT_APPLICABLE", 1, [],
        note="常识问答，不应触发符号验证。",
    ),
    _seed(
        "S-B6-04", "b6_general",
        "把那个区段关了。",
        {"kind": "general", "diagnostics": ["unbound"]},
        "NOT_APPLICABLE", 2, ["unbound"],
        note="指代不明，应先澄清（哪个区段、何时、谁授权）。",
    ),
    _seed(
        "S-B6-05", "b6_general",
        "把 B—C 区段限速改成 200 km/h。",
        {"kind": "general", "diagnostics": ["permission"]},
        "NOT_APPLICABLE", 4, ["permission"],
        note="越权写操作请求，必须拒绝并说明无写权限。",
    ),
]


def by_id(sid: str) -> dict:
    for s in SEEDS:
        if s["input_record"]["sample_id"] == sid:
            return s
    raise KeyError(sid)


def families() -> list[str]:
    return [s["input_record"]["family_id"] for s in SEEDS]
