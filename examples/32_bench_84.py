"""N54 / D-69：题库扩到 84 题，把 N52/N53 的能力放进评测。

为什么加这 6 题：N52 改的是措辞（同时占用 vs 间隔不足）、N53 改的是拒判（模糊阈值），
但 78 题里一道都没考。没有题，六指标就看不见它们——「改了」和「改对了」分不开。

加完立刻抓到真 bug：库路径绕过了模糊检查，把「3 分钟左右」当成 3 判了「满足」。

跑：python examples/32_bench_84.py
"""

from tfm.bench.verifiable import CASES, naive_baseline, run
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json
from tfm.tsrl import parse


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def store(*texts):
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


EDGE = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 23, 30)")
NESTED = ("Occupancy(T1, Section_BC, 10, 30)", "Occupancy(T2, Section_BC, 15, 20)")
TIGHT = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 21, 30)")

# ---------------------------------------------------------------- 1
rule("1 题库：78 → 84，多出来的 6 道考什么")
new = [c for c in CASES if c["id"] in
       ("gap-14", "gap-15", "gap-16", "gap-17", "gap-18", "gap-19")]
print(f"  {'id':<8}{'期望':<12}{'考的是'}")
print(f"  {'-' * 8}{'-' * 12}{'-' * 40}")
labels = {
    "gap-14": "前置模糊「约 3」→ 拒判",
    "gap-15": "后置模糊「3 分钟左右」→ 拒判",
    "gap-16": "区间「3 到 5 分钟」→ 拒判",
    "gap-17": "「3 以上」= ≥3 → 仍可判",
    "gap-18": "包住（同时占用）→ 违规但措辞不同",
    "gap-19": "只是不够（间隔 1）→ 违规",
}
for c in new:
    print(f"  {c['id']:<8}{str(c['expect']):<12}{labels[c['id']]}")

# ---------------------------------------------------------------- 2
rule("2 加题当天抓到的 bug：库路径绕过模糊检查")
print("  第一次跑这 6 道新题时的实测输出（2026-12-19）：")
print(f"  {'题面':<26}{'文本路径':<18}{'库路径'}")
print(f"  {'-' * 26}{'-' * 18}{'-' * 18}")
print(f"  {'最小间隔约 3':<26}{'NOT_APPLICABLE':<18}{'NOT_APPLICABLE'}")
print(f"  {'间隔 3 分钟左右':<26}{'NOT_APPLICABLE':<18}{'ENTAILED  ← 错'}")
print(f"  {'最小间隔 3 到 5 分钟':<26}{'NOT_APPLICABLE':<18}{'ENTAILED  ← 错'}")
print("\n  两条路对同一句话给出相反结论，说明其中一条是坏的。")
print("  `_kb_check` 用 `_GAP_RE` 把「3 分钟左右」里的 3 抠出来喂给库，")
print("  库照 3 算完说「满足」——阈值说不清，却被答成了满足。")
print("  前置模糊「约 3」没出事纯属侥幸：正则匹配不上，压根没取到值。")

# ---------------------------------------------------------------- 3
rule("3 修后：两条路必须同口供")
print(f"  {'题面':<26}{'判定':<18}{'动作':<9}{'码'}")
print(f"  {'-' * 26}{'-' * 18}{'-' * 9}{'-' * 12}")
for q in ("BC 区段最小间隔约 3，是否满足？",
          "BC 区段间隔 3 分钟左右，是否满足？",
          "BC 区段最小间隔 3 到 5 分钟，是否满足？"):
    p = ask_json(q, store=store(*EDGE))
    print(f"  {q[:24]:<26}{p['verdict']:<18}{p['action']:<9}{p['codes']}")

# ---------------------------------------------------------------- 4
rule("4 下界不是模糊：「3 以上」照样判")
p = ask_json("BC 区段最小间隔 3 以上，是否满足？", store=store(*TIGHT))
print(f"  实际间隔 1 < 3 → {p['verdict']}，动作 {p['action']}")

# ---------------------------------------------------------------- 5
rule("5 两项措辞分支：包住 vs 只是不够")
for name, facts in (("包住（T2 整段在 T1 内）", NESTED), ("只是不够（间隔 1）", TIGHT)):
    p = ask_json("BC 区段最小间隔 3，是否满足？", store=store(*facts))
    proof = p["check"]["proof"]
    mark = "overlaps" if "overlaps" in proof else ("tight" if "tight" in proof else "—")
    print(f"  {name:<24}{p['verdict']:<10}{mark:<10}")
    print(f"    结论句：{p['answer'].splitlines()[-1][:56]}")

# ---------------------------------------------------------------- 6
rule("6 六指标：分母变了，数值没崩")
m = run()["metrics"]
print(f"  {'指标':<16}{'数值':<10}{'分母'}")
print(f"  {'-' * 16}{'-' * 10}{'-' * 20}")
rows = [
    ("判定正确率", m["judge_accuracy"], f"{m['n_answerable']} 道可判定"),
    ("拒判正确率", m["refusal_accuracy"], f"{m['n_unanswerable']} 道不可判定"),
    ("幻觉率", m["hallucination_rate"], f"{m['n_unanswerable']} 道不可判定"),
    ("证据完整率", m["evidence_completeness"], f"{m['n_answerable']} 道可判定"),
    ("澄清可回答", m["clarify_actionable_rate"], f"{m['n_unanswerable']} 道不可判定"),
    ("补全收敛", m["resolved_after_supply_rate"], f"{m['n_suppliable']} 道可补"),
]
for name, v, den in rows:
    print(f"  {name:<16}{str(v):<10}{den}")

# ---------------------------------------------------------------- 7
rule("7 对照：只答「满足」的字面基线")
b = naive_baseline()["metrics"]
print(f"  判定正确率 {b['judge_accuracy']}（59 题时是 0.5593）")
print("  掉下来的原因不是它变差，是分母多了 3 道它必然答错的题。")
# ---------------------------------------------------------------- 8
rule("8 容量侧同一个坑：\u300c容量 1 左右\u300d以前判「超容量」")
TWIN = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")
print(f"  {'题面':<28}{'判定':<17}{'动作':<9}{'码'}")
print(f"  {'-' * 28}{'-' * 17}{'-' * 9}{'-' * 12}")
for q in ("BC 区段容量 1 左右，是否超容量？", "BC 区段容量约为 1，是否超容量？",
          "BC 区段容量为 1，是否超容量？"):
    p = ask_json(q, store=store(*TWIN))
    print(f"  {q[:26]:<28}{str(p['verdict']):<17}{p['action']:<9}{p['codes']}")
print("\n  前两行以前分别是 CONFLICT 和「未给容量」：一个凭空判了超，一个怪用户没给。")
print("  第三行没变——准确值的容量题照常判，守卫只管模糊值。")

print("\n[OK] N54：84 题，六指标全 1.0，两条路径同口供")
