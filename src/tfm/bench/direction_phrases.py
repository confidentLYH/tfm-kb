"""N66（D-81）：方向性说法的**唯一真值源**。

这张清单不是文档，是数据：`outputs/n66_coverage.py` 用它生成覆盖表，
`tests/test_n66_coverage.py` 用它断言「声明的期望 == 实测」。

为什么要有它：N62→N63→N64 三轮都是「换个说法就静默退回合并口径」，每次靠踩坑发现。
70 条说法沉在这一个文件里，缺了哪一格一眼能看见，不用等下一道假违规把它撞出来。

字段：
- `text`    —— 说法本身，套进题面 `BC 区段容量 2，{text}，是否超容量？`
- `keep`    —— 期望保留哪一侧（`up`/`down`）；`None` 表示**不该**被认成过滤
- `via`     —— 期望的来源标签（`only`/`exclude`/`conflict`/`None`）
- `verdict` —— 在 `DIR3` 夹具上的期望结论
- `note`    —— 为什么是这条期望（给下一个人看）

**夹具**：`DIR3` = T1/T2 上行、T3 下行，容量 2。合并峰值 3（超）、只留上行峰值 2（不超）、
只留下行峰值 1（不超，但只有 1 列车，会撞 N46 单窗规则 → `NOT_APPLICABLE`）。
所以 `ENTAILED` 与 `CONFLICT` 的差别就是「有没有按用户说的方向算」。
"""

from __future__ import annotations

from typing import Any

TEMPLATE = "BC 区段容量 2，{}，是否超容量？"

PHRS: tuple[dict[str, Any], ...] = (
    # ---------------------------------------------------------------- A 正只说
    {"id": "A1", "family": "正只说", "text": "只算上行", "keep": "up", "via": "only",
     "verdict": "ENTAILED", "note": ""},
    {"id": "A2", "family": "正只说", "text": "仅算上行", "keep": "up", "via": "only",
     "verdict": "ENTAILED", "note": ""},
    {"id": "A3", "family": "正只说", "text": "只看上行", "keep": "up", "via": "only",
     "verdict": "ENTAILED", "note": ""},
    {"id": "A4", "family": "正只说", "text": "仅看下行", "keep": "down", "via": "only",
     "verdict": "NOT_APPLICABLE",
     "note": "解析对；离开 1 列车撞 N46 单窗规则（unbound），不是没听懂"},
    {"id": "A5", "family": "正只说", "text": "只统计上行", "keep": "up", "via": "only",
     "verdict": "ENTAILED", "note": ""},
    {"id": "A6", "family": "正只说", "text": "只考虑上行", "keep": "up", "via": "only",
     "verdict": "ENTAILED", "note": ""},
    {"id": "A7", "family": "正只说", "text": "只管上行", "keep": "up", "via": "only",
     "verdict": "ENTAILED", "note": ""},
    {"id": "A8", "family": "正只说", "text": "只计上行", "keep": "up", "via": "only",
     "verdict": "ENTAILED", "note": ""},
    {"id": "A9", "family": "正只说", "text": "只问上行", "keep": "up", "via": "only",
     "verdict": "ENTAILED", "note": ""},
    # ---------------------------------------------------------------- B 否定把字
    {"id": "B1", "family": "否定把字", "text": "不把下行算进来", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "B2", "family": "否定把字", "text": "别把下行算进来", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "B3", "family": "否定把字", "text": "不将下行计入", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "B4", "family": "否定把字", "text": "不把下行纳入", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "B5", "family": "否定把字", "text": "不把下行的车算进来", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "中间插「的车」也能认（窗口 8 字）"},
    # ---------------------------------------------------------------- C 处置式
    {"id": "C1", "family": "处置式", "text": "把下行放一边", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "C2", "family": "处置式", "text": "将下行搁置", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "C3", "family": "处置式", "text": "把下行撇开", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "C4", "family": "处置式", "text": "把下行先放着", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "C5", "family": "处置式", "text": "把下行放旁边", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    # ---------------------------------------------------------------- D 排除动词
    {"id": "D1", "family": "排除动词", "text": "排除下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D2", "family": "排除动词", "text": "剔除下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D3", "family": "排除动词", "text": "去掉下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D4", "family": "排除动词", "text": "去除下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D5", "family": "排除动词", "text": "不计下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D6", "family": "排除动词", "text": "不算下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D7", "family": "排除动词", "text": "不考虑下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D8", "family": "排除动词", "text": "不包含下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D9", "family": "排除动词", "text": "不纳入下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D10", "family": "排除动词", "text": "忽略下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D11", "family": "排除动词", "text": "抛开下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D12", "family": "排除动词", "text": "搁置下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D13", "family": "排除动词", "text": "不用管下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "D14", "family": "排除动词", "text": "别管下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    # ---------------------------------------------------------------- E 方向+尾巴
    {"id": "E1", "family": "方向+尾巴", "text": "下行不算", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "E2", "family": "方向+尾巴", "text": "下行先不管", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "N64 补"},
    {"id": "E3", "family": "方向+尾巴", "text": "下行先不看", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "N64 补"},
    {"id": "E4", "family": "方向+尾巴", "text": "下行不参与", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "E5", "family": "方向+尾巴", "text": "下行除外", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "E6", "family": "方向+尾巴", "text": "下行在外", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "E7", "family": "方向+尾巴", "text": "下行不计入", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "E8", "family": "方向+尾巴", "text": "下行不用管", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "E9", "family": "方向+尾巴", "text": "下行别管", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "E10", "family": "方向+尾巴", "text": "下行不管了", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": ""},
    {"id": "E11", "family": "方向+尾巴", "text": "下行这边不算", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "语序自由：中间插「这边」"},
    {"id": "E12", "family": "方向+尾巴", "text": "下行方向不参与", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "语序自由：中间插「方向」"},
    {"id": "E13", "family": "方向+尾巴", "text": "下行这块撇开", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "语序自由：中间插「这块」"},
    # ---------------------------------------------------------------- F 连词反例（不该认）
    {"id": "F1", "family": "连词反例", "text": "不管下行怎样", "keep": None, "via": None,
     "verdict": "CONFLICT", "note": "「不管」是连词，不是排除；认了就会剔掉下行"},
    {"id": "F2", "family": "连词反例", "text": "无论下行如何", "keep": None, "via": None,
     "verdict": "CONFLICT", "note": "词表本来就不收「无论」，确认没被新词误伤"},
    {"id": "F3", "family": "连词反例", "text": "不管怎样", "keep": None, "via": None,
     "verdict": "CONFLICT", "note": "没有方向词，不该有任何过滤"},
    {"id": "F4", "family": "连词反例", "text": "不管下行有多少车", "keep": None, "via": None,
     "verdict": "CONFLICT", "note": "负向断言（怎/如/何/多/是/有/什）要挡住这条"},
    # ---------------------------------------------------------------- G 口径（不是过滤）
    {"id": "G1", "family": "口径", "text": "按方向计", "keep": None, "via": None,
     "verdict": "ENTAILED", "note": "口径类：两向各算一次，交给 direction_scope"},
    {"id": "G2", "family": "口径", "text": "不按方向计", "keep": None, "via": None,
     "verdict": "CONFLICT", "note": "否定式口径 → merged_explicit，合并后峰值 3"},
    {"id": "G3", "family": "口径", "text": "上下行分开", "keep": None, "via": None,
     "verdict": "ENTAILED", "note": "N60 补的同义说法"},
    {"id": "G4", "family": "口径", "text": "不区分上下行", "keep": None, "via": None,
     "verdict": "CONFLICT", "note": "否定式"},
    {"id": "G5", "family": "口径", "text": "不能不按方向计", "keep": None, "via": None,
     "verdict": "NOT_APPLICABLE", "note": "两层否定 → ambiguous，去问"},
    # ---------------------------------------------------------------- H 冲突
    {"id": "H1", "family": "冲突", "text": "只算上行，不把上行算进来", "keep": None,
     "via": "conflict", "verdict": "NOT_APPLICABLE", "note": "两种说法指向相反 → 追问"},
    # ---------------------------------------------------------------- I 含糊
    {"id": "I1", "family": "含糊", "text": "先不管那些车，上行这边", "keep": None, "via": None,
     "verdict": "NOT_APPLICABLE", "note": "语气词有、方向归属不明 → filter_unclear 追问"},
    # ---------------------------------------------------------------- J X之外（N66 新增，修读反）
    {"id": "J1", "family": "X之外", "text": "上行之外不算", "keep": "up", "via": "only",
     "verdict": "ENTAILED",
     "note": "修前读成 exclude=down（剔掉上行），方向正好反了；这是本轮最严重的一条"},
    {"id": "J2", "family": "X之外", "text": "上行以外都不算", "keep": "up", "via": "only",
     "verdict": "ENTAILED", "note": "「以外」同义"},
    {"id": "J3", "family": "X之外", "text": "除下行外", "keep": "down", "via": "only",
     "verdict": "NOT_APPLICABLE", "note": "只算下行；离开 1 列车落 unbound"},
    {"id": "J4", "family": "X之外", "text": "除了下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "与 J3 方向相反，必须分开测"},
    {"id": "J5", "family": "X之外", "text": "除去下行", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "同 J4"},
    {"id": "J6", "family": "X之外", "text": "除了下行外", "keep": "down", "via": "only",
     "verdict": "NOT_APPLICABLE", "note": "带「外」就翻回 only——与 J4 只差一个字"},
    # ---------------------------------------------------------------- K 就按（N66 新增）
    {"id": "K1", "family": "就按", "text": "就按上行算", "keep": "up", "via": "only",
     "verdict": "ENTAILED", "note": "没有「只/仅」，但语义明确"},
    # ---------------------------------------------------------------- L 第二族补词（N66 新增）
    {"id": "L1", "family": "补词", "text": "把下行剔掉", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "处置式 + 剔掉"},
    {"id": "L2", "family": "补词", "text": "下行不用算", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "尾巴补「不用算」"},
    {"id": "L3", "family": "补词", "text": "下行不必算", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "尾巴补「不必算」"},
    {"id": "L4", "family": "补词", "text": "下行不看了", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "尾巴补「不看了」"},
    {"id": "L5", "family": "补词", "text": "下行就别算了", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "尾巴补「别算了」，中间插「就」"},
    {"id": "L6", "family": "补词", "text": "下行可以忽略", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "修前只能靠 filter_unclear 追问"},
    {"id": "L7", "family": "补词", "text": "下行忽略掉", "keep": "up", "via": "exclude",
     "verdict": "ENTAILED", "note": "修前只能靠 filter_unclear 追问"},
    # ---------------------------------------------------------------- 不该被当成过滤的保护例
    {"id": "Z1", "family": "保护例", "text": "上行都准点，先不管延误", "keep": None, "via": None,
     "verdict": "NOT_APPLICABLE",
     "note": "确认没被当成方向过滤（keep=None）；filter_unclear 命中「先不管」→ 追问一句，宁多问"},
)


def by_family() -> dict[str, list[dict[str, Any]]]:
    """按族分组（覆盖表用）。"""
    out: dict[str, list[dict[str, Any]]] = {}
    for row in PHRS:
        out.setdefault(row["family"], []).append(row)
    return out


def question(text: str) -> str:
    return TEMPLATE.format(text)
