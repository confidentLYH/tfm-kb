"""数值路径的答复拼装（从 `answer.py` 拆出，见 N75）。

为什么单独成文件：`answer.py` 已顶到 800 行护栏（架构测试会红）。
拆的是**拼装**，不是判定——`numeric.solve` / `numeric.verify` 仍是唯一算术入口。
"""

from __future__ import annotations

from ..numeric import solve, verify
from .policy import action_for
from .render import render_numeric, render_questions, render_refusal, task_zh

__all__ = ["answer_numeric"]


def answer_numeric(text: str):
    """数值题 → `Answer`；不是数值题返回 `None`。

    - 缺参数 → `clarify`（等级 D，卡里写明缺哪几项）；
    - 算出来且复算全过 → `explain` + `mode="compute"` + `grade="B"`；
    - 复算不过 → 有界修复一次，仍不过就 `refuse`，绝不交出没核对过的数。
    """
    from ..explain.answer import Answer
    from ..numeric.card import card as _card

    res = solve(text)
    if res.task == "none":
        return None
    trace = [f"numeric:task={res.task}"]
    # N75（D-90）：数值答案是「可复算」的（B 级）。把同一份 proof 与复算项摊成卡，
    # 上游拿到的就不只是「4/4 项通过」这句话，而是「输入、公式、逐项校验、复跑命令」。
    box = _card(text)

    # 数值任务也可能"不能用数值回答"：缺参数要澄清、域外要拒答。
    # 首版一律 explain，把"参数不足"说成了"结论"，这是 N6 实测抓到的一个错。
    if res.status == "NOT_APPLICABLE":
        act = action_for(res.diagnostics)
        missing = list(res.proof.get("missing", ()))
        if act == "clarify":
            return Answer("clarify", render_questions(missing, context=res.note),
                          res.status, None, res.diagnostics,
                          tuple(f"{k}={v}" for k, v in res.proof.items()),
                          "numeric", 0, tuple(trace), {"compute": box}, (),
                          "compute", "D")
        return Answer("refuse", render_refusal(res.diagnostics, what=task_zh(res.task)),
                      res.status, None, res.diagnostics, (), "numeric", 0, tuple(trace),
                      {"compute": box}, (), "compute", "D")

    checks = verify(res)
    if all(c.ok for c in checks):
        return Answer("explain", render_numeric(res, checks), res.status, res.value,
                      res.diagnostics, tuple(f"{k}={v}" for k, v in res.proof.items()),
                      "numeric", 0, tuple(trace), {"compute": box}, (),
                      "compute", "B")
    # 一次有界修复：重解一次并重跑复算；仍不通过就拒答，不交出一个没核对过的数
    trace.append("repair:resolve-once")
    res2 = solve(text)
    checks2 = verify(res2)
    if all(c.ok for c in checks2):
        box = _card(text)
        return Answer("explain", render_numeric(res2, checks2), res2.status, res2.value,
                      res2.diagnostics, tuple(f"{k}={v}" for k, v in res2.proof.items()),
                      "numeric", 1, tuple(trace), {"compute": box}, (),
                      "compute", "B")
    codes = tuple(sorted({*res2.diagnostics, "numeric"}))
    return Answer("refuse", render_refusal(codes, what="数值复算未通过"), res2.status,
                  None, codes, (), "numeric", 1, tuple(trace + ["repair:failed"]),
                  {"compute": box}, (), "compute", "D")
