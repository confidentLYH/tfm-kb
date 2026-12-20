# -*- coding: utf-8 -*-
"""12 位模拟用户试用（3 教师 / 3 相关专业学生 / 3 无关人士 / 3 企业）。

跑法（仓库根）：
    $env:PYTHONPATH="src;."; python tools\\sim_users.py

每位用户 3 个问题，全部走真实入口 `tfm.explain.answer`（与桌面快捷方式、`run.ps1` 同一条路径）。
脚本只做两件事：把问题问出去、把回答的第一行记下来。**满意与否不在这里自动打分**——
打分要人看回答，机器自评"我很好"没有意义。
"""

from __future__ import annotations

import json
import sys

from tfm.explain import answer
from tfm.llm.contract import ask_json

# (角色, 身份, 他会怎么问, 他真正想拿到什么)
USERS = [
    # ---------------- 3 位专业课教师 ----------------
    ("师-1", "交通运输专业课教师（讲铁路行车组织）",
     ["什么是占用窗", "Occupancy 是哪个条款定义的", "BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗"],
     "课上要能指着条款号讲；学生问「凭什么」时有出处"),
    ("师-2", "计算机学院教师（讲形式化方法与知识表示）",
     ["你们的谓词和标准怎么对齐的", "最小间隔是什么意思", "同一列车两段窗重叠了会怎样"],
     "想知道这套东西的形式化程度，能不能当教学案例"),
    ("师-3", "交通工程教师（讲通行能力与服务水平）",
     ["容量是什么意思", "通行能力 1800 veh/h，需求 1950 veh/h，超出多少", "余量是什么"],
     "关心「能力 / 需求」的口径，怕学生把「超容量」当成「拥堵」"),

    # ---------------- 3 位相关专业学生 ----------------
    ("生-1", "交通运输本科生（在做课程作业）",
     ["BC 段容量 2，T1 [0,8)，T2 [8,10)，超容量吗", "120 km 跑 80 km/h 要多久", "间隔 3 分钟，一小时最多开几列"],
     "作业要算式和结论，最好能自己复算"),
    ("生-2", "计算机研究生（想把接口接到自己的脚本里）",
     ["你能干什么", "怎么调用你的接口", "BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗"],
     "要能程序化调用，要 JSON，要能批量"),
    ("生-3", "数学系学生（做形式化语义的课程报告）",
     ["TSRL 是什么", "开闭区间是什么意思", "T1 [0,8) 和 T2 [8,10) 会不会被判成重叠"],
     "关心语义定义是否严格、边界是否说清"),

    # ---------------- 3 位无关专业 ----------------
    ("外-1", "中文系学生（被同学拉来看看）",
     ["交通是什么", "你能干什么", "讲个笑话"],
     "十分钟内搞懂这是个什么东西、能干什么"),
    ("外-2", "家长（孩子学交通，想了解）",
     ["这个系统能预测火车晚点吗", "晚点是什么", "以后能替代调度员吗"],
     "想知道这东西到底有没有用、靠不靠谱"),
    ("外-3", "记者（写一篇交通数字化的稿子）",
     ["拥堵是什么", "你们的数据从哪来", "有多少条标准条款"],
     "要能引用的说法和数字，不要吹"),

    # ---------------- 3 位企业人士 ----------------
    ("企-1", "铁路局调度所工程师",
     ["现在几列车在线上", "最小间隔 3 分钟，BC 段是否满足间隔", "帮我排个运行图"],
     "关心能不能接实时数据、能不能替代人工判读"),
    ("企-2", "设计院交通规划师",
     ["某区段通行能力 1800 veh/h，需求 1950 veh/h，超出多少", "这算拥堵吗", "能不能做方案比选"],
     "要能进报告的数，且口径经得起评审追问"),
    ("企-3", "创业公司技术负责人（想集成）",
     ["你的接口返回什么字段", "schema 版本是多少", "能不能私有化部署"],
     "关心集成成本、契约稳定性、数据是否出内网"),
]


def first_line(text: str, width: int = 88) -> str:
    line = (text or "").strip().splitlines()
    head = line[0] if line else ""
    return head[:width]


def main() -> int:
    rows = []
    for uid, who, qs, want in USERS:
        got = []
        for q in qs:
            a = answer(q)
            p = ask_json(q)
            got.append({
                "q": q,
                "mode": a.mode,
                "grade": a.grade,
                "action": a.action,
                "verdict": a.verdict,
                "head": first_line(a.text),
                "has_check": bool(p.get("check")),
                "has_compute": bool(p.get("compute")),
                "has_handoff": bool(p.get("handoff")),
                "caveats": len(p.get("caveats") or ()),
            })
        rows.append({"id": uid, "who": who, "want": want, "asks": got})

    for r in rows:
        print("=" * 78)
        print(f"{r['id']}  {r['who']}")
        print(f"   他想要：{r['want']}")
        for a in r["asks"]:
            flags = []
            if a["has_check"]:
                flags.append("check")
            if a["has_compute"]:
                flags.append("compute")
            if a["has_handoff"]:
                flags.append("handoff")
            print(f"   问：{a['q']}")
            print(f"     → mode={a['mode'] or '-'} grade={a['grade'] or '-'} "
                  f"action={a['action']} verdict={a['verdict']}")
            print(f"       {a['head']}")
            print(f"       字段：{'/'.join(flags) or '—'}；caveats={a['caveats']}")
    print("=" * 78)
    n_q = sum(len(r["asks"]) for r in rows)
    n_handoff = sum(1 for r in rows for a in r["asks"] if a["has_handoff"])
    n_check = sum(1 for r in rows for a in r["asks"] if a["has_check"])
    n_compute = sum(1 for r in rows for a in r["asks"] if a["has_compute"])
    print(f"合计 {len(rows)} 位用户 / {n_q} 个问题；"
          f"带判定 {n_check}、带复算卡 {n_compute}、转交交接单 {n_handoff}")

    out = sys.argv[1] if len(sys.argv) > 1 else ""
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)
        print(f"明细已写入 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
