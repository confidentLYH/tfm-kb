"""N50 / D-63：同一列车不能同时占两段——数据矛盾只挡证成。

N48 让同车多段各算一段（按段计数），这是对的。但**按段计数**被直接拿去判容量，
就出了下面这种结论：

    B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，是否超容量？
    → CONFLICT ｜ 同时占用峰值 2，容量 1；交叠：T1 第 1 段∩T1 第 2 段=[3,8)
      余量 -1 列（超员 1 列）

一句话里同时写着「同一列车和自己重叠」和「超员 1 列」。实际只有 1 列车，
没超容量——这份数据根本不成立。把数据错误说成运力不足，会让人去加车。

本单元分离两个计数：
    按段 peak（`_peak`）      —— 有几条占用窗
    按列车 peak（`_train_peak`）—— 同时有几列车
判定改用后者；同车自重叠单独报为数据矛盾（`same_train_overlap`）。

跑：python examples/28_same_train.py
"""

from tfm.check.core import _peak, _same_train_overlaps, _train_peak, _windows, check_text
from tfm.explain import answer
from tfm.check.kb import check_capacity_kb
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

OVERLAP = "B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，是否超容量？"
DISJOINT = "B—C 区段容量为 1，T1 占用 [0,5]，T1 占用 [10,15]，是否超容量？"
POINT = "B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [5,5]，是否超容量？"
CROSS_OVER = "B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，T2 占用 [4,9]，是否超容量？"
PLAIN = "B—C 区段容量为 1，T1 占用 [0,5]，T2 占用 [3,8]，是否超容量？"


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def windows(q):
    return {n: i for n, i, r in _windows(q) if r in ("normal", "point")}


# ---------------------------------------------------------------- 1
rule("1 两个计数：按段几条窗，按列车几列车")
for tag, q in [("同车重叠", OVERLAP), ("同车不重叠", DISJOINT),
               ("跨车重叠", PLAIN), ("三车同时", "容量为 1，T1 占用 [0,10]，T2 占用 [0,10]，"
                                            "T3 占用 [0,10]，是否超容量？")]:
    iv = windows(q)
    print(f"  {tag:<8} 按段 {_peak(iv)} ｜ 按列车 {_train_peak(iv)} ｜ "
          f"同车重叠 {_same_train_overlaps(iv)}")

# ---------------------------------------------------------------- 2
rule("2 那条题，改前是什么结论")
iv = windows(OVERLAP)
print(f"  按段峰值 {_peak(iv)} > 容量 1 → 旧判定：CONFLICT「超容量」")
print(f"  可是同一列车只有一列：按列车峰值 {_train_peak(iv)}")

# ---------------------------------------------------------------- 3
rule("3 改后：不说超容量，说数据矛盾")
r = check_text(OVERLAP)
print(f"  判定 {r.status} ｜ 码 {r.codes}")
print(f"  peak={r.proof['peak']}（按段）｜ peak_trains={r.proof['peak_trains']}（按列车）")
print(f"  slack={r.proof['slack']}（按列车算，没被重复占用吃掉）")
print(f"  same_train_overlap={r.proof['same_train_overlap']}")
print(f"  要补：{[(s['slot'], s['target']) for s in r.missing]}")
print()
print(answer(OVERLAP).text)

# ---------------------------------------------------------------- 4
rule("4 该判的没少判：同车两段不重叠照样 ENTAILED")
r = check_text(DISJOINT)
print(f"  {DISJOINT}\n  → {r.status} ｜ peak={r.proof['peak']} ｜ "
      f"proof 里没有 peak_trains：{'peak_trains' not in r.proof}")

# ---------------------------------------------------------------- 5
rule("5 点窗落在自己另一段里：同一刻占两处，也算矛盾")
r = check_text(POINT)
print(f"  {POINT}\n  → {r.status} ｜ {r.note}")

# ---------------------------------------------------------------- 6
rule("6 跨车真的超了：照样 CONFLICT，顺带说出那条矛盾")
r = check_text(CROSS_OVER)
print(f"  {CROSS_OVER}\n  → {r.status} ｜ 码 {r.codes}")
print(f"  peak={r.proof['peak']}（按段）｜ peak_trains={r.proof['peak_trains']}（按列车）")
print()
print(answer(CROSS_OVER).text)

# ---------------------------------------------------------------- 7
rule("7 库路径同构")


def store(*texts):
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


for tag, facts in [
    ("同车重叠", ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 15, 25)")),
    ("同车不重叠", ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 20, 30)")),
]:
    r = check_capacity_kb(store(*facts), section="Section_BC", capacity=1)
    print(f"  {tag:<8} → {r.status:<16} peak={r.proof['peak']} "
          f"peak_trains={r.proof.get('peak_trains', r.proof['peak'])}")

# ---------------------------------------------------------------- 8
rule("8 能说 / 不能说")
for line in [
    "能说：同一列车两段重叠时，系统不再判「超容量」，改判「数据矛盾、不下结论」",
    "能说：判定改用按列车计数，余量不再被同车重复占用吃掉",
    "能说：跨车确实超容量时，结论仍是 CONFLICT，并同时点出那条数据矛盾",
    "不能说：同车重叠已经能自动识别（只在容量路径、同 base 名的段之间）",
    "不能说：数据质量检查已具备（只查了这一种矛盾）",
    "不能说：峰值口径统一了（按段 2 与按列车 1 两个数并存）",
]:
    print(f"  · {line}")
