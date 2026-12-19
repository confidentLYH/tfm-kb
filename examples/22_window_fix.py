"""N44 自检补丁：窗写错了，重说一句就能改。

自检时发现的问题：
  空窗题报 `clarify`，槽位却是 `occupancy_fix`。这个槽位的意思是「去改事实库」——
  可纯文本题根本没有事实库，用户重说一句「T1 占用 [0,5)」就完了。
  系统等于把一个一句话能解决的问题，说成了一件用户做不到的事。

改法：
  1. 文本路径的空窗、写反窗改用 `window_fix`（可补）；
  2. `occupancy_fix` 留给真正的库改动，仍然不可补；
  3. 同名窗「后者覆盖前者」——补全的注入句追加在题面之后，正好覆盖旧窗；
  4. `_inverted` 也只看最终生效的窗，否则旧的反序窗会一直挡着。

跑：python examples/22_window_fix.py
"""

from tfm.check.core import check_text
from tfm.llm.dialog import ClarifySession, SupplyRejected, can_supply

EMPTY = "T1 占用 [0,0)，T2 占用 [0,5)，B—C 区段容量为 1，是否超容量？"
INV = "T1 占用 [20,10)，T2 占用 [0,5)，B—C 区段容量为 1，是否超容量？"


def rule(title):
    print(f"\n{'=' * 66}\n{title}\n{'=' * 66}")


def turn(s, answer):
    """补一句，把结果压成一行。"""
    try:
        out = s.supply(answer)
        return f"{out['verdict']}"
    except SupplyRejected as e:
        return f"拒收[{e.reason}] {e}"


def main():
    rule("① 空窗：槽位从「改库」改成「改这句话」")
    r = check_text(EMPTY)
    print(f"题面：{EMPTY}")
    print(f"结论：{r.status}  码：{r.codes}  槽位：{r.missing[0]['slot']}")
    print(f"问法：{r.missing[0]['ask']}")
    print(f"能补吗：{can_supply(r.missing[0]['slot'])}"
          f"（旧版是 occupancy_fix → {can_supply('occupancy_fix')}，"
          f"系统会说「需要改事实库」）")

    rule("② 补一句 `[0,5)`，车名会自动带上")
    s = ClarifySession(EMPTY)
    s.ask()
    print(f"只说 `[0,5)`        → {turn(s, '[0,5)')}")
    s2 = ClarifySession(EMPTY)
    s2.ask()
    print(f"说 `T1 占用 [0,5)`  → {turn(s2, 'T1 占用 [0,5)')}")

    rule("③ 补完后旧空窗不再出现（同名后者覆盖前者）")
    s3 = ClarifySession(EMPTY)
    s3.ask()
    out = s3.supply("[0,5)")
    print(f"码：{out['check']['codes']}")
    print("`empty_window` 在不在码里：", "empty_window" in (out["check"]["codes"] or ()))

    rule("④ 写反的窗同样一句话改掉")
    r = check_text(INV)
    print(f"题面：{INV}")
    print(f"结论：{r.status}  码：{r.codes}  槽位：{r.missing[0]['slot']}")
    s4 = ClarifySession(INV)
    s4.ask()
    print(f"补 `[10,20)` → {turn(s4, '[10,20)')}")

    rule("⑤ 答得不像一条窗，拒收，但可以接着答")
    s5 = ClarifySession(EMPTY)
    s5.ask()
    print(f"答「就按原样吧」→ {turn(s5, '就按原样吧')}")
    print(f"再答 `[0,5)`    → {turn(s5, '[0,5)')}")

    rule("⑥ 不能说的话")
    for line in [
        "不是「系统能自动修窗」——要用户重说，系统只负责把话拼回题面。",
        "不是「窗的语义定清了」——只认起止两个数，跨零点仍是拒判。",
        "不是「库路径也修了」——`knowledge/windows` 那条路没动。",
        "不是「槽位改名没影响」——已有调用方若按 `occupancy_fix` 分支处理空窗，必须跟着改。",
    ]:
        print(" ·", line)


if __name__ == "__main__":
    main()
