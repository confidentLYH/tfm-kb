"""方向族的题库（N58–N63）：题面里「哪一侧参与比较」的那些题。

原来这些都挤在 `verifiable.py` 一个文件里。N62 加 4 题后它顶到 804 行、撞了 800 行
护栏（`test_architecture`）；N63 再加 4 题必然再撞。方向这一族已经自成体系
（`dir-cap` 按方向计、`dir-neg` 口径的否定式、`dir-flt` 只算/不算某一侧），
拆出来单独维护：往后再加方向题只改这个文件。

约定：`DIR3` 是本族共用的夹具——两上一下，合并峰值 3、上行峰值 2、下行 1。
"""

from __future__ import annotations

from typing import Any

#: N58（D-72）：两上一下。不分方向 [6,10) 上三段同时占用（峰值 3）；
#: 按方向：上行 T1、T2 在 [5,10) 同时（2 列），下行只有 T3（1 列）。
DIR3 = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
        'Travels(T3, Section_BC, "down")',
        "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
        "Occupancy(T3, Section_BC, 6, 12)")

DIR_CASES: tuple[dict[str, Any], ...] = (
    # ================================================== 容量 · 按方向计（N58 / D-72）
    # 三列车：T1、T2 上行，T3 下行。不分方向时 [6,10) 上三段同时占用，峰值 3；
    # 按方向时上行 2（T1、T2 在 [5,10) 同时）、下行 1。
    # 这两题是一对：同一组数据、同一句「按方向计」，只改容量，结论一正一反。
    {"id": "dir-cap-01", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，按方向计，是否超容量？", "expect": "ENTAILED",
     "why": "按方向：上行峰值 2、下行峰值 1，各自都不超过容量 2；不按方向会算成 3 并误判违规"},
    {"id": "dir-cap-02", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 1，按方向计，是否超容量？", "expect": "CONFLICT",
     "why": "按方向不等于放水：上行 T1 与 T2 在 [5,10) 确实同时占用，2 > 1"},
    {"id": "dir-cap-03", "family": "capacity",
     "facts": ('Travels(T1, Section_BC, "up")',
               "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)"),
     "question": "BC 区段容量 2，按方向计，是否超容量？", "expect": None,
     "why": "要按方向计就得知道每段的方向，但 T2 的方向库里没有 → 不猜方向、也不混算双向",
     # N59（D-74）：补一句「上行」之后应当收敛
     "supply": {"value": "上行", "expect_after": "ENTAILED",
                "note": "T1、T2 都上行 → 上行峰值 2 = 容量 2"}},
    {"id": "dir-cap-04", "family": "capacity",
     "facts": ('Travels(T1, Section_BC, "up")',
               "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)"),
     "question": "BC 区段容量 1，按方向计，是否超容量？", "expect": None,
     "why": "同一组数据换成容量 1：答「上行」则两车同上行、峰值 2 > 1（超容量），"
            "答「下行」则各 1 列（不超）——方向真的决定结论，不是记下来就算完",
     "supply": {"value": "上行", "expect_after": "CONFLICT", "note": "上行峰值 2 > 1"}},
    # ================================================== 容量 · 口径的否定式（N60 / D-75）
    # N57 的口径识别只问「有没有出现口径词」，不问前面有没有「不」——「不按方向计」
    # 命中「按方向」，把合并峰值 3 算成按方向峰值 2，一条超容量被答成「不超」。
    # 01/02 成对：听懂否定 ≠ 否定就判违规；03 钉住自相矛盾；04 走题面自带的窗。
    {"id": "dir-neg-01", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，不按方向计，是否超容量？", "expect": "CONFLICT",
     "why": "用户明说不分开：三段在 [6,10) 同时占用，合并峰值 3 > 2。"
            "以前这句话会命中「按方向」，答成 ENTAILED——该报的没报"},
    {"id": "dir-neg-02", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 3，不按方向计，是否超容量？", "expect": "ENTAILED",
     "why": "听懂否定不等于「否定就判违规」：合并峰值 3 恰等于容量 3，仍不超"},
    {"id": "dir-neg-03", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，按方向计，不按方向计，是否超容量？", "expect": None,
     "why": "同一句里两种口径并存、结论相反；系统不替用户选 → 问一句 direction_scope_conflict",
     "supply": {"value": "不按方向", "expect_after": "CONFLICT",
                "note": "答「不按方向」后题面口径被改写，合并峰值 3 > 2"}},
    {"id": "dir-neg-04", "family": "capacity", "facts": DIR3,
     "question": "T1 占用 [0,10)，T2 占用 [5,15)，T3 占用 [6,12)，BC 区段容量 2，不按方向计，是否超容量？",
     "expect": "CONFLICT",
     "why": "题面自带窗 + 不按方向：本来就没有「每段属于哪个方向」这回事，按三段合并峰值 3 > 2；"
            "这里要是按方向算，反倒会拒判要方向（N57 的老限制在否定式这一侧被绕开）"},
    # ================================================== 容量 · 只算一个方向（N62 / D-77）
    # 「只算上行」不是「按方向」：只把这一方向的车拿来跟容量比，另一边完全不参与。
    {"id": "dir-flt-01", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，只算上行，是否超容量？", "expect": "ENTAILED",
     "why": "只算上行：上行峰值 2 = 容量 2，不超；合并峰值 3 会误判成超容量（N62 之前的假违规）"},
    {"id": "dir-flt-02", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 1，只算上行，是否超容量？", "expect": "CONFLICT",
     "why": "过滤不等于放水：上行 T1、T2 在 [5,10) 确实同时占用，2 > 1"},
    {"id": "dir-flt-03", "family": "capacity",
     "facts": ('Travels(T1, Section_BC, "up")', 'Travels(T3, Section_BC, "down")',
               "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
               "Occupancy(T3, Section_BC, 6, 12)"),
     "question": "BC 区段容量 2，只算上行，是否超容量？", "expect": None,
     "why": "只算上行要先知道每列车属于哪一边，T2 的方向库里没有 → 不猜它该不该被剔",
     "supply": {"value": "上行", "expect_after": "ENTAILED",
                "note": "T2 答成上行李后，上行峰值 2 = 容量 2"}},
    # ================================================== 间隔 · 只算一个方向（N62）
    # 上行 T1[0,10)、T2[20,30) 隔 10；下行 T3[11,19) 与两者各隔 1。
    {"id": "dir-flt-04", "family": "gap",
     "facts": ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
               'Travels(T3, Section_BC, "down")',
               "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 20, 30)",
               "Occupancy(T3, Section_BC, 11, 19)"),
     "question": "BC 区段最小间隔 3，只算上行，是否均满足？", "expect": "ENTAILED",
     "why": "只算上行时只剩 T1、T2，间隔 10 ≥ 3；把下行的 T3 掺进来会变成 1 < 3（假违规）"},
    # ================================================== 容量 · 否定式过滤（N63 / D-78）
    # 用户更常说「把下行去掉」。三种说法都要落到同一个方向，且不是「放水」。
    {"id": "dir-flt-05", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，不把下行算进来，是否超容量？", "expect": "ENTAILED",
     "why": "排除式与「只算上行」等价：上行峰值 2 = 容量 2；以前认不出这句，合并峰值 3 判成超容量"},
    {"id": "dir-flt-06", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 1，下行不算，是否超容量？", "expect": "CONFLICT",
     "why": "换一种说法也不放水：上行 T1、T2 在 [5,10) 同时占用，2 > 1"},
    {"id": "dir-flt-07", "family": "gap",
     "facts": ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
               'Travels(T3, Section_BC, "down")',
               "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 20, 30)",
               "Occupancy(T3, Section_BC, 11, 19)"),
     "question": "BC 区段最小间隔 3，排除下行，是否均满足？", "expect": "ENTAILED",
     "why": "排除式也走间隔路径：只剩 T1、T2，间隔 10 ≥ 3；掺进 T3 会变成 1 < 3"},
    {"id": "dir-flt-08", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，只算上行，不把上行算进来，是否超容量？", "expect": None,
     "why": "两句指向相反（只算上行 / 不算上行），按前者 2 = 2、按后者下行 1 = 1，都「不超」但理由不同；"
            "不替用户选 → 问一句 direction_filter_conflict（这一格不在补全表里，答了也不改库）"},
    {"id": "dir-neg-05", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，不能不按方向，是否超容量？", "expect": None,
     "why": "两层否定（N61 / D-76）：「不能不按方向」字面是「必须按方向」，当强调读又成了「不按方向」，"
            "峰值 2 与 3 互换；不猜 → 问一句 direction_scope_ambiguous",
     "supply": {"value": "按方向", "expect_after": "ENTAILED",
                "note": "答「按方向」后题面口径被改写，按上行峰值 2 = 容量 2，不超"}},
    # ================================================== 容量 · 排除式词表（N64 / D-79）
    # 「先不管」「放一边」「忽略」是同一件事的第三、四种说法。N63 只接「算/考虑」这一族，
    # 这三种一个字都不命中 → 悄悄退回合并 → 峰值 3 判成超容量（同一类假违规换说法再来一次）。
    {"id": "dir-flt-09", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，下行先不管，是否超容量？", "expect": "ENTAILED",
     "why": "「先不管」与「不算」等价：上行峰值 2 = 容量 2；以前不认这句，合并峰值 3 判成超容量"},
    {"id": "dir-flt-10", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 1，把下行放一边，是否超容量？", "expect": "CONFLICT",
     "why": "处置式（把…放一边）不含否定词，也要落到同一个方向，同样不放水：上行 2 > 1"},
    {"id": "dir-flt-11", "family": "gap",
     "facts": ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
               'Travels(T3, Section_BC, "down")',
               "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 20, 30)",
               "Occupancy(T3, Section_BC, 11, 19)"),
     "question": "BC 区段最小间隔 3，忽略下行，是否均满足？", "expect": "ENTAILED",
     "why": "「忽略」也走间隔路径：只剩 T1、T2，间隔 10 ≥ 3；同题不声明则 1 < 3 判 REFUTED"},
    {"id": "dir-flt-12", "family": "capacity", "facts": DIR3,
     "question": "先不管那些车，BC 区段上行这边容量 2，是否超容量？", "expect": None,
     "why": "说了「先不管」，可「那些车」没有方向归属，读不出要剔除哪一侧：既不猜（挑一半算）、"
            "也不沉默退回合并（峰值 3 会判成超容量）→ 问一句 direction_filter_unclear"},
    # ================================================== 「X 之外」（N66 / D-81）
    {"id": "dir-flt-13", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，上行之外不算，是否超容量？", "expect": "ENTAILED",
     "why": "「上行之外不算」= 只算上行（峰值 2）。D-81 之前被尾巴规则读成「上行不算」"
            "（剔掉上行、留下一列），方向正好反了——本条钉住这个反向错误"},
    {"id": "dir-flt-14", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，除了下行，是否超容量？", "expect": "ENTAILED",
     "why": "「除了下行」= 排除下行（保留上行，峰值 2）。它与「除了下行外」（只算下行）"
            "只差一个字，方向相反，两条必须都在题库里"},
    {"id": "dir-flt-15", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，把下行剔掉，是否超容量？", "expect": "ENTAILED",
     "why": "处置式 + 「剔掉」：D-81 之前处置动词表只有「放一边/搁置/撇开」，这条落回合并判成超容量"},
    {"id": "dir-flt-16", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，就按上行算，是否超容量？", "expect": "ENTAILED",
     "why": "「就按上行算」没有「只/仅」，是一句正说（峰值 2）；D-81 之前完全认不出"},
    # ================================================== 过滤后只剩一列（N67 / D-82）
    {"id": "dir-flt-17", "family": "capacity", "facts": DIR3,
     "question": "BC 区段容量 2，只算下行，是否超容量？", "expect": None,
     "why": "只算下行后只剩 T3 一列，一条窗谈不上「同时占用」→ clarify。"
            "重点不在这个结论（N46 单窗规则早就这样），而在**措辞**：D-82 之前说"
            "「库里只登记了 T3 一条占用窗」，把过滤说成数据缺失，还接着问全区段「还有别的列车吗」"},
)

__all__ = ["DIR3", "DIR_CASES"]
