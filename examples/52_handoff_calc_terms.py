"""示例 52：转交（N77）+ 术语扩源（N78）+ 计算题型扩容（N79）。

七段：
    1. 四类做不了的事——各给一张交接单，而不是一句"不支持"
    2. 交接单的回述：用户得听见自己的词
    3. 契约里的 `handoff` 字段
    4. 新术语（P 级项目定义 vs A 级条文）
    5. 三种新计算题型：解、复算、卡
    6. 边界：带数字不进转交；缺单位不硬猜；判定题不被抢
    7. 收口：这一层到底解决什么

跑法（仓库根）：
    $env:PYTHONPATH="src;."; python examples\\52_handoff_calc_terms.py
"""

from __future__ import annotations

from tfm.explain import answer
from tfm.llm.contract import ask_json
from tfm.modes import handoff as H
from tfm.modes import terms
from tfm.numeric import card, solve


def rule(title: str) -> None:
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


# ---------------------------------------------------------------- 1
rule("1. 四类做不了的事：交接单，不是一句「不支持」")
for q in ("明天早高峰会不会堵", "帮我排个运行图", "现在几列车在线上", "给我讲个笑话"):
    a = answer(q)
    kind = a.detail["handoff"]["kind"]
    print(f"\n问：{q}")
    print(f"   模式={a.mode} 等级={a.grade} 族={kind}")
    print("   " + a.text.splitlines()[0])
assert answer("明天早高峰会不会堵").detail["handoff"]["kind"] == "prediction"
assert answer("帮我排个运行图").detail["handoff"]["kind"] == "optimization"
assert answer("现在几列车在线上").detail["handoff"]["kind"] == "realtime"
assert answer("给我讲个笑话").detail["handoff"]["kind"] == "chitchat"

# ---------------------------------------------------------------- 2
rule("2. 回述：把用户自己的词念回去")
t = answer("这趟车会不会晚点").text
print(t)
assert "会不会晚点" in t, "没回述触发词，用户会以为被读错"
assert "只判四类" in t, "必须重申口径，别让人以为系统什么都能问"

# ---------------------------------------------------------------- 3
rule("3. 契约里的 handoff")
p = ask_json("帮我排个运行图")
print("schema_version =", p["schema_version"])
print("mode / grade   =", p["mode"], "/", p["grade"])
print("handoff.need   =", p["handoff"]["need"])
print("handoff.instead=", p["handoff"]["instead"][0])
print("caveats        =", p["caveats"])
assert p["schema_version"] == "1.4"
assert p["handoff"]["kind"] == "optimization"
assert p["compute"] is None
assert any("转交" in c for c in p["caveats"]), "必须说清转交不是能力评价"
# 反向：判定题不带交接单
assert ask_json("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")["handoff"] is None

# ---------------------------------------------------------------- 4
rule("4. 新术语：P 级项目定义，不许冒充条文")
for name in ("余量", "开闭区间", "方向口径", "晚点", "拥堵", "转交", "需求"):
    te = terms.exact(name)
    print(f"  {name:<6} 等级={te.kind:<8} {te.definition[:38]}…")
    assert te.kind == "project"
assert "不判" in terms.exact("拥堵").definition
# A 级仍靠原文
std = terms.exact("列车")
assert std.kind != "project" and std.line > 0
print(f"  A 级抽查：列车 ← {std.ref} 第 {std.line} 行")
print(f"  术语总数：{len(terms.load())} 条（标准 "
      f"{sum(1 for x in terms.load() if x.kind != 'project')} + 项目定义 "
      f"{sum(1 for x in terms.load() if x.kind == 'project')}）")

# ---------------------------------------------------------------- 5
rule("5. 三种新计算题型")
CASES = [
    ("T1 从 A 到 B 距离 120 km，速度 80 km/h，需要多长时间", "travel_time", 90.0),
    ("T1 走 120 km 用了 1.5 小时，平均速度是多少", "speed_from_time", 80.0),
    ("最小间隔 3 分钟，一小时最多能开多少列", "headway_capacity", 20.0),
]
for q, task, want in CASES:
    res = solve(q)
    c = card.card(q)
    print(f"\n问：{q}")
    print(f"   任务={task} 结果={res.value} (期望 {want}) 复算={c['passed']}/{c['n_checks']} 等级={c['grade']}")
    print(f"   公式：{c['formula']}")
    print(f"   复跑：{c['reproduce']}")
    assert res.value == want
    assert c["all_passed"] is True and c["grade"] == "B"

# ---------------------------------------------------------------- 6
rule("6. 边界：不许抢、不许猜")
neg = [
    ("T1 [0,8) 进入 BC，会不会晚点", "-", False),            # 带数字 → 不进转交（走原判定管线）
    ("晚点是什么意思", "definition", False),                  # 问定义 → 释义，转交不许抢
    ("距离 120，速度 80，需要多长时间", "-", None),            # 没单位 → 不算（task=none）
    ("最小间隔 3 分钟，BC 段是否满足间隔", "-", None),          # 判定题 → 不被算力题抢
]
for q, expect_mode, is_handoff in neg:
    a = answer(q)
    mode = a.mode or "-"
    print(f"  {q:<34} → mode={mode:<11} task={solve(q).task}")
    assert mode == expect_mode
    if is_handoff is not None:
        assert H.looks_handoff(q) is is_handoff
    if is_handoff is not None:
        assert H.looks_handoff(q) is is_handoff

# ---------------------------------------------------------------- 7
rule("7. 这一层解决什么")
print("""
拒答的三种质量：
   最差：不知道 / 不在范围内            —— 用户没有下一步
   中：  说出来但只说"不支持"           —— 用户知道不行，不知道怎么办
   本系统：说清缺什么、从哪来、我能答哪一小块 —— 用户能自己决定下一步

转交模式的代价是**必须诚实**：不许说"某系统能解决"（那是打包票），
不许把"我没有数据"说成"这问题无解"，也不许在 `instead` 里写跑不通的例句。
""")

print("样例 52 全部断言通过。")
