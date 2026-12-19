"""过滤器相关的证据标注与措辞（N62 / D-77、N63 / D-78、N67 / D-82）。

从 `answer.py` 拆出来的第二块：那个文件已经撞到 800 行护栏（`test_architecture`），
而这三个函数只依赖 `CheckResult`、`_slot` 与 `dataclasses.replace`，
与 `answer.py` 里那一大段解析/路由无关，搬出来零风险。

职责：
- `annotate_filter`：把「只算哪个方向 / 剔掉了谁」写进 `proof` 与 `note`；
- `empty_filter`：过滤后一条窗都不剩 → 不给「满足」（空真不算数）；
- `annotate_filter_singleton`：过滤后**只剩一列** → 别把「我剔掉了」说成「库里缺车」（N67）。
"""

from __future__ import annotations

from dataclasses import replace as _dc_replace

from ..check import CheckResult
from ..check.core import _slot


def annotate_filter(res, want: str, kept, dropped, *, also_scope: bool = False,
                     via: str = "only"):
    """把「只算哪个方向」写进证据（N62 / D-77；N63 / D-78 加 via）。用户必须看得见谁被剔掉了。"""
    proof = dict(res.proof or {})
    proof["direction_filter"] = want
    proof["direction_filter_via"] = via
    proof["kept_trains"] = list(kept)
    proof["excluded_trains"] = list(dropped)
    name = "上行" if want == "up" else "下行"
    other = "下行" if want == "up" else "上行"
    tail = ("；" + "、".join(dropped) + f" 是{other}，没有参与比较") if dropped else ""
    # 措辞跟着说法走：用户说「不把下行算进来」时，别把他的话复述成「只算上行」。
    if via == "exclude":
        head = f"题面说{other}不算：只把这方向（{name}）的车拿来比"
    elif via == "both":
        head = f"题面既说只算{name}、又说{other}不算：两边一致，只把这方向的车拿来比"
    else:
        head = f"题面要求只算{name}：只把这方向的车拿来比"
    note = ((res.note or "").rstrip("。；") + "；" if res.note else "") + head + tail
    if also_scope:
        note += "；题面同时写了「按方向」，这里按只算一个方向处理（两者不叠加）"
    return _dc_replace(res, proof=proof, note=note)


def empty_filter(kind: str, sec: str, text: str, want: str, *,
                 dropped=(), via: str = "only",
                 from_question: bool = False) -> CheckResult:
    """过滤后一列车都不剩：不给「满足」（N62 / D-77 的 R5）。

    N68（D-83）：原话术只说「库里这个方向一条占用窗都没有」——可库里明明有车，
    是过滤器按方向剔掉的；用户看不出自己的车去哪了，还读到一个内部术语「空真」。
    现在点明被剔的车次，并说清「既不能说超了、也不能说没超」；追问也改成
    不再假装「你答一句就能补」——`occupancy` 属于事实库条目，`dialog.py` 明确不代劳。
    """
    name = "上行" if want == "up" else "下行"
    other = "下行" if want == "up" else "上行"
    if via == "exclude":
        head = f"题面说{other}不算"
    elif via == "both":
        head = f"题面两种说法一致（只算{name}）"
    else:
        head = f"题面要求只算{name}"
    who = "、".join(dropped)
    both_sides = "一列车都没有时，既不能说「超了容量」，也不能说「没超」"
    if from_question:
        where = (f"你题面里写的窗都是{other}（{who}），按方向剔掉后一列都不剩"
                 if dropped else "你题面里写的窗都不是这个方向，剔掉后一列都不剩")
        tail = f"{where}。{both_sides}；要把{name}的窗补上才判得了"
    elif dropped:
        cnt = (f"{len(dropped)} 条占用窗都是" if len(dropped) > 1
               else "1 条占用窗是")
        where = (f"库里 {cnt}{other}（{who}），按方向剔掉后一列都不剩")
        tail = f"{where}。{both_sides}；这得先把{name}的占用窗补进库里"
    else:
        tail = (f"库里这个方向一条占用窗都没有。{both_sides}；"
                f"得先把{name}的占用窗补进库里")
    return CheckResult(
        kind, "NOT_APPLICABLE", ("direction_filter_empty",),
        {"reason": "过滤后没有可比的车", "section": sec, "question": text,
         "direction_filter": want, "direction_filter_via": via,
         "kept_trains": [], "excluded_trains": list(dropped),
         "empty_from": "question" if from_question else "library"},
        f"{head}：{tail}",
        missing=(_slot("occupancy", sec,
                       f"{sec} 上属于{name}的占用窗（起止时刻）；"
                       "写成「T5 占用 [8,9)」就能补，只活在本次会话",
                       want=want),))


def annotate_filter_singleton(res, want: str, kept, dropped, *, via: str = "only"):
    """过滤后只剩一列时，别把「我剔掉了」说成「库里缺车」（N67 / D-82）。

    未过滤的单窗说「库里只登记了 T1 一条占用窗」是**准确**的——那时确实只有一条。
    可一旦叠加了过滤器，库里明明有 3 条窗，是 `_annotate_filter` 把另外 2 条剔掉的；
    再说「库里只登记了 T3 一条」，用户会去补上行，而补上行正是他要求剔除的东西。

    只改 `note` 与提问措辞：`status`/`codes`/槽位名一概不动——一个措辞修复不该牵动补全链路。
    """
    if res.status != "NOT_APPLICABLE" or "unbound" not in (res.codes or ()):
        return res
    if len(kept) != 1 or not dropped:
        return res
    name = "上行" if want == "up" else "下行"
    other = "下行" if want == "up" else "上行"
    one = kept[0]
    if via == "exclude":
        head = f"题面说{other}不算：只比{name}，这个方向目前只有 {one} 一列"
    elif via == "both":
        head = f"题面两种说法一致（只算{name}）：这个方向目前只有 {one} 一列"
    else:
        head = f"题面要求只算{name}：这个方向目前只有 {one} 一列"
    note = (f"{head}（{'、'.join(dropped)} 是{other}，已排除）。"
            "只有一列车时谈不上「同时占用」，所以这里不按峰值判——"
            "不是库里缺车，是过滤后只剩一列")
    ask_head = f"{other}不算的话" if via == "exclude" else f"只算{name}的话"
    ask = (f"{ask_head}，除了 {one}，{name}还有别的车吗？"
           "有就说车次，没有就按只有这一列来判")
    missing = []
    for slot in (res.missing or ()):
        s = dict(slot)
        if s.get("slot") == "other_trains":
            s["ask"] = ask
        missing.append(s)
    return _dc_replace(res, note=note, missing=tuple(missing))
