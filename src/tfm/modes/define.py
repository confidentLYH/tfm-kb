"""释义模式：回答「X 是什么」（N74 / D-89）。

这一格以前是空的，所以「交通是什么」被判定器的兜底接走，输出「这句我没读准」。
现在它有专门的出口，输出形态只有三种：**查到原文**、**查到项目定义**、**没收录**。
三种都必须让人看见来源——编一条定义比拒答更坏，因为用户会把它当标准。

刻意不做的事：不归纳「一句话区别」、不引申、不举例编数据。术语表里没有的，就说没有。
"""

from __future__ import annotations

import re

from . import router, terms

#: N111：中英混写的「capacity 是 Occupancy 吗」——左边是术语、右边是已登记谓词，不是同一个东西。
_PRED_COMPARE_RE = re.compile(
    r"^\s*(.+?)\s*(?:是|是不是|等于)\s*([A-Za-z][A-Za-z0-9_]*)\s*吗[？?]?\s*$")


def _term_vs_predicate(text: str):
    """术语 vs 谓词的辨析；不是这种问法或任一边查不到就返回 None（不猜）。"""
    if not text or re.search(r"\d|\[", text):
        return None
    m = _PRED_COMPARE_RE.match(text.strip())
    if not m:
        return None
    left, right = m.group(1).strip(), m.group(2).strip()
    t = terms.lookup(left)
    alias = None
    if t is None:
        from . import terms_en  # 延迟导入，避免循环
        got = terms_en.lookup(left)
        if got is not None:
            t, _g = got
            alias = left
    if t is None:
        return None
    from . import meta as _meta  # 延迟导入：只查已登记谓词，不猜
    pred = _meta._pred_in(right)
    if pred is None or pred.lower() != right.lower():
        return None
    who = f"「{left}」在英文侧车对应术语「{t.term}」" if alias else f"「{left}」对应术语「{t.term}」"
    body = "\n".join([
        f"不是同一个东西：{who}，而 `{pred}` 是本系统的谓词名——术语是概念/阈值，谓词是事实或规则里的关系名。",
        f" · 术语「{t.term}」—— {t.definition}（{t.source_text}）",
        " · 谓词说明：",
        _meta._answer_clause(pred),
        "〔模式〕definition〔等级〕P",
    ])
    return body, t, pred


def _ask_snippet() -> str:
    return "「BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗」"


def _render(t: terms.Term, *, intro: str = "") -> str:
    head = f"{t.term} —— {t.definition}"
    lines = [intro + head if intro else head]
    if t.authoritative:
        lines.append(f"出处：{t.source_text}")
        lines.append(f"原句：「{t.quote}」")
    else:
        lines.append("来源：项目定义（本系统）〔不是标准条文〕")
        if t.quote:
            lines.append(f"依据：{t.quote}")
    if t.note:
        lines.append(f"补充：{t.note}")
    lines.append(f"〔模式〕definition〔等级〕{t.grade}")
    near = terms.related(t, 3)
    if near:
        lines.append("还可以问：" + " / ".join(f"{x.term}是什么" for x in near))
    return "\n".join(lines)


def _pair(a: str, b: str):
    ta, tb = terms.lookup(a), terms.lookup(b)
    if ta is None or tb is None:
        return None
    if ta.term == tb.term:
        alias = b if a == ta.term else a
        return (f"「{ta.term}」和「{alias}」是同一条术语——「{alias}」是别名。\n"
                f"定义：{ta.definition}\n"
                f"出处：{ta.source_text}\n"
                f"〔模式〕definition〔等级〕{ta.grade}", ta.grade)
    lines = ["两条都在库里，差别就是各自的定义："]
    for t in (ta, tb):
        lines.append(f" · {t.term} —— {t.definition}（{t.source_text}）")
    # 只有这一对本系统自己辨析过（两条 note 里写明了），别的对不替用户归纳。
    if {ta.term, tb.term} == {"容量", "列车容量"}:
        cap = ta if ta.term == "容量" else tb
        other = tb if cap is ta else ta
        lines.append(f"一句话：{other.term} 说的是「一辆车能装多少人」，"
                     f"{cap.term} 说的是「一段轨道同时能放几列车」。")
    else:
        lines.append("本系统不替它们归纳「一句话区别」——要判断，按上面两条原文各自核对。")
    grade = "A" if (ta.authoritative and tb.authoritative) else "P"
    lines.append(f"〔模式〕definition〔等级〕{grade}")
    return "\n".join(lines), grade


def answer(text: str):
    """释义题的答复；不是释义题返回 `None`（交回原管线）。"""
    from ..explain.answer import Answer  # 延迟导入，避开 answer ↔ modes 的循环

    vs = _term_vs_predicate(text)
    if vs is not None:
        body, t, pred = vs
        return Answer("explain", body, None, None, (), (), "define", 0,
                      ("mode:definition", f"term:{t.term}", f"predicate:{pred}", "terms:vs_predicate"),
                      {"mode": "definition", "term": t.term, "predicate": pred},
                      (), "definition", "P")
    if not router.looks_definitional(text):
        return None

    pair = router.split_pair(text)
    if pair:
        made = _pair(*pair)
        if made is not None:
            body, grade = made
            return Answer("explain", body, None, None, (), (), "define", 0,
                          ("mode:definition", "terms:pair"), {"mode": "definition"},
                          (), "definition", grade)

    target = router.target_of(text)
    t = terms.lookup(target)
    if t is not None:
        return Answer("explain", _render(t), None, None, (), (), "define", 0,
                      (f"mode:definition", f"term:{t.term}", f"source:{t.kind}"),
                      {"mode": "definition", "term": t.term,
                       "source": {"kind": t.kind, "ref": t.ref, "line": t.line,
                                  "quote": t.quote}},
                      (), "definition", t.grade)

    # N104：中英混写的「occupancy window 是什么」按英文侧车对照到中文术语再走同一释义；
    # 只认侧车/别名表里登记过的英文键，查不到仍如实说未收录（不猜）。
    if target and all(ord(ch) < 128 for ch in target):
        from . import terms_en  # 延迟导入，避免与 explain.answer 的循环
        got = terms_en.lookup(target)
        if got is not None:
            t_en, _g = got
            intro = f"「{target}」在英文侧车对应术语「{t_en.term}」：\n"
            return Answer("explain", _render(t_en, intro=intro), None, None, (), (), "define", 0,
                          ("mode:definition", f"term:{t_en.term}", f"source:{t_en.kind}",
                           "via:term_en"),
                          {"mode": "definition", "term": t_en.term, "alias": target,
                           "source": {"kind": t_en.kind, "ref": t_en.ref, "line": t_en.line,
                                      "quote": t_en.quote}},
                          (), "definition", t_en.grade)

    everything = terms.load()
    n_clause = sum(1 for x in everything if x.authoritative)
    n_proj = len(everything) - n_clause
    # 落空时给本系统自己的操作性定义（交通 / 容量 / 最小间隔…），而不是按文件顺序
    # 抓前三条——那样会给用户「乘客、乘客的位置、乘客的目的地」，等于没说。
    near = terms.search(target, 3) or [x for x in everything if not x.authoritative][:3]
    lines = [
        f"本库没有收录「{target or '（空）'}」这一术语。",
        f"本库现有 {len(everything)} 条术语：{n_clause} 条取自 ITS 0293.1（6.1–6.4 与附录 B），"
        f"{n_proj} 条是本系统的操作性定义（容量 / 最小间隔 / 占用窗 / 口径 等）。",
        "相近的可以查：" + "、".join(x.term for x in near),
        f"如果你要的是判定（够不够 / 超没超），把区段、列车、占用窗写出来就行，例如：{_ask_snippet()}",
        "〔模式〕definition〔等级〕D",
    ]
    return Answer("refuse", "\n".join(lines), None, None, ("no_term",), (), "define", 0,
                  ("mode:definition", f"terms:miss={target}"),
                  {"mode": "definition", "term": target, "missing": ["term"]},
                  (), "definition", "D")
