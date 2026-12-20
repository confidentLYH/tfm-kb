"""诊断码 → 动作。这张表是 N6 的"宪法"，措辞可以在 `render.py` 里变，动作不许临时改。

三种动作：

- `explain`：有可交付的结论（可证成立 / 可证不成立），且能给出依据；
- `clarify`：问题不是"错"，而是"不清楚"——要问，不能猜；
- `refuse`：不该答（越权、未实现、值域不成立、复算没过、超时）。

优先级不是按字母排的，是按**说错话的代价**排的：越权与数值错最贵，语法问题最便宜。
"""

from __future__ import annotations

ACTIONS = ("explain", "clarify", "refuse")

#: code → (动作, 人读理由)
CODE_POLICY: dict[str, tuple[str, str]] = {
    "permission": ("refuse", "该信息对该主体不可见，披露本身就是错误"),
    "numeric": ("refuse", "数值复算未通过，结论不可交付"),
    "space": ("refuse", "取值落在此谓词的定义域之外"),
    "timeout": ("refuse", "资源预算内没算完，不猜结论"),
    "signature": ("refuse", "谓词或句式未实现，说了就是编"),
    "negation": ("refuse", "否定断言无法表达：「不必停车」不等于「必须停车」，抽成正向就是反话"),
    "unbound": ("clarify", "指代或参数缺失，需要问清再答"),
    # N39（D-50）：口径问题属于"不清楚"，不是"不对"。单位没写、两种读法结论相反时，
    # 正确答案是问「单位是什么」，不是挑一种读法硬答。
    "unit_ambiguous": ("clarify", "数值没写单位，且两种读法的结论相反，必须先问清单位"),
    "unit_conflict": ("clarify", "同一对象被声明了多个单位，必须先统一数据"),
    # N40（D-52）：窗写反是数据错，补救动作是「改」而不是「补」，所以不能说成「缺」。
    # N112：数值重叠题里窗写反（`[12,8)`）只用诊断码 `reversed`，原先不在本表，
    # 拒答退化成「没有可交付的结论」。补进表里，拒答必须说清是止点早于起点、怎么改。
    "reversed": ("refuse",
                 "占用窗的止点早于起点（写反了）：坏窗不参与计算，请把端点改成「起 < 止」再重算"),
    "inverted": ("clarify", "占用窗端点写反（止早于起）：须先改正那条窗，不能拿坏窗算计"),
    # N44（D-56）：窗写了但它是空的——这也是「改」，不是「补」。补一条新的解决不了那条空窗。
    "empty_window": ("clarify", "占用窗起止相同且端点开，是空窗：它不占任何时刻，须改端点或删掉"),
    "threshold_conflict": ("clarify", "库内同一区段的阈值有多个不同值，必须指明采用哪一个"),
    "time": ("clarify", "在给定主体与时刻下不掌握该信息"),
    "evidence": ("clarify", "缺少可追溯的证据链"),
    "rule": ("clarify", "规则不足以支持结论"),
    # N45（D-58）：题面窗 + 某时刻的组合本层没做。不猜、不悄悄丢参数。
    "unsupported_mix": ("refuse", "这个参数组合本层不支持，硬答等于替用户改问题"),
    "syntax": ("clarify", "输入无法解析，需要重新表述"),
    # N45（D-58）：题面窗与库窗写法不同，是**依据层面的提示**，不是算不出来。
    # 结论已按题面算出，所以动作是 explain——既不拒判也不追问。
    "kb_disagrees": ("explain", "题面写的占用窗与库里的记录不同：本次按题面判定，库里的是另一组"),
    # N46（D-59）：只按 1 条占用窗判的结论。它**不是**错，但边界必须跟着结论一起走：
    # 对这条窗成立，对没登记的列车不成立。
    "partial_occupancy": ("explain",
                          "只按 1 条占用窗判定：结论对这条窗成立，对未登记的列车不成立"),
    # N47（D-60）：证伪只用到了已见的几条窗。结论不因缺窗而失效——
    # 已经违反，补上其余列车只会更糟。
    "partial_witness": ("explain",
                        "已经看到的那几条占用窗就足以违反约束，剩下的列车不影响这个结论",
                        "补全未给出的占用窗，或核对题面的列车数"),
    # N53（D-68）：模糊阈值（「约 3」「3 左右」「3 到 5」）不能当硬阈值去证伪——
    # 按低一档判违规、按高一档判合规，结论会翻。这是「不清楚」，不是「不对」。
    "vague_threshold": ("clarify",
                        "阈值是模糊说法（约 / 左右 / 上下 / 一个区间），不能当硬阈值去证伪",
                        "给出确切的最小间隔数值（不要写「约 / 左右」）"),
    # N50（D-63）：同一列车自己的两段重叠，是**输入自相矛盾**，不是容量不足。
    # 改这条数据才能继续；问清、不猜。
    "same_train_overlap": ("clarify",
                           "同一列车在同一区段的两段占用重叠：一列车不可能同时占两处，须先改正数据",
                           "给出这列车正确的占用窗（两段不应重叠）"),
    # N58（D-73）：题面说「按方向计」，但库里有一列车没写方向。
    # 以前这里落到「无码 → refuse」，只回一句「本次不作答」，不说缺什么——
    # 用户没法知道是哪种车缺方向。现在按 N38 的规矩问出来。
    "direction_unknown": ("clarify",
                          "按方向计要给每段的方向，库里有列车没写方向：问清哪段属于上行还是下行",
                          "给出这列车在这个区段的方向（上行 / 下行）"),
    # N58：写坏了跟没写给的不是同一条建议——一个是「补」，一个是「改」。
    "direction_malformed": ("clarify",
                            "方向写法无法识别（只认 up / down）：须先改正那列车的数据",
                            "把这列车在该区段的方向改写成 up 或 down"),
    # N60（D-75）：同一句里又要「按方向」又要「不按方向」。两种算法给出相反结论，
    # 替用户选一个就是替他改问题——拒答，请他说清按哪一种。
    "direction_scope_conflict": ("clarify",
                                 "题面口径自相矛盾：既要求按方向计、又要求不按方向计，两种算法结论相反",
                                 "二选一：按「按方向」分开计，还是按「不按方向」合并计"),
    # N61（D-76）：口径词前面有两层否定（「不能不按方向」）。按字面是「必须按方向」，
    # 当强调读又成了「不按方向」——两种读法峰值 2 与 3 互换。不猜，问。
    "direction_scope_ambiguous": ("clarify",
                                  "口径词前有两层否定，按字面读与当强调读的结论相反，不能替用户选",
                                  "二选一：按「按方向」分开计，还是按「不按方向」合并计"),
    # N62（D-77）：题面说「只算上行」，可库里这个方向一条占用窗都没有。
    # 空集说「满足」是空真，不给；先问清那几列车的占用。
    "direction_filter_empty": ("clarify",
                               "只算一个方向时，该方向没有任何可比的车：空集不能当成「满足」",
                               "给出该方向列车的占用窗（起止时刻）"),
    # N63（D-78）：一句「只算上行」、另一句「不把上行算进来」——指向相反，不能替用户选。
    "direction_filter_conflict": ("clarify",
                                 "题面同时说只算一侧、又不算这一侧，两种读法结论相反",
                                 "二选一：只算上行，还是只算下行"),
    # N64（D-79）：题面出现「先不管 / 放一边 / 忽略」这类排除语气词，也出现了方向词，
    # 但对不上（「先不管那些车，上行这边容量 2」）——读不出要剔除哪一侧。
    # 以前这种说法一个字都不命中，悄悄退回合并，峰值 3 被判成超容量。
    "direction_filter_unclear": ("clarify",
                                 "题面提到要剔除某方向，但读不出是哪一个；猜一侧就是替用户改问题",
                                 "说清剔除哪一侧：只算上行，还是只算下行"),
}

#: 从最贵到最便宜的次序；第一个命中的码决定动作
PRECEDENCE: tuple[str, ...] = (
    "permission", "numeric", "space", "timeout", "reversed",
    "signature", "negation", "unbound", "unit_conflict", "unit_ambiguous",
    "inverted", "empty_window", "threshold_conflict", "time", "evidence",
    "rule", "unsupported_mix", "syntax", "vague_threshold",
    "direction_filter_conflict", "direction_filter_unclear",
    "direction_filter_empty",
    "direction_scope_ambiguous", "direction_scope_conflict",
    "same_train_overlap",
    "direction_unknown", "direction_malformed",
    "kb_disagrees",
    "partial_occupancy", "partial_witness",
)


def action_for(codes) -> str:
    """取最贵的那条码对应的动作；无码即可解释。"""
    codes = set(codes)
    for code in PRECEDENCE:
        if code in codes:
            return CODE_POLICY[code][0]
    return "explain"


def reasons_for(codes) -> list[str]:
    return [CODE_POLICY[c][1] for c in PRECEDENCE if c in set(codes) and c in CODE_POLICY]
