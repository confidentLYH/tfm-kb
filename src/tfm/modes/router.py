"""模式路由：先判断「这是哪一类问题」，再决定用哪条管线（N74 / D-89）。

以前只有一条管线（判定），于是释义题掉进判定器的兜底，被说成「我没读准」——
用户看到的是"你不会"，实际是"我没有这条路"。

这里刻意**不用分类模型**：只看问句里有没有释义标记（是什么 / 什么叫 / 定义 / 区别），
并且要求句子里**没有**数字与区间符号。理由是可靠的：判定题必须带数值或占用窗，
释义题通常不带；反过来判错的代价很不对称——把判定题误判成释义，用户会拿到一段
术语定义而不是结论（明显不对，立刻能发现）；把释义题误判成判定，就退回现在这种
"我没读准"（用户以为系统笨）。所以宁可在释义这一侧窄一点。
"""

from __future__ import annotations

import re

#: 释义标记。按长度降序匹配，避免「什么是」被「是什么」抢先切开。
CUES = (
    "是什么意思", "的定义是什么", "的定义", "的含义", "含义是什么",
    "怎么定义", "如何定义", "定义是什么", "概念是什么",
    "什么是", "什么叫", "啥叫", "何谓", "指的是什么", "指的是", "是指什么", "是指",
    "是什么", "有啥区别", "有什么区别", "区别是什么", "区别在哪", "怎么区分", "如何区分",
    # N88：留学生「What is capacity?」原来掉进容量判定。只认最常见的英文定义句式；
    # 整句英文问答仍不支持（答案仍是中文），见 docs/TRIAL_12_USERS.md §11。
    "what is ", "what's ", "define ",
)

#: 出现数字或区间符号就说明是判定题（要数值 / 占用窗），不许被释义抢走。
#: 只查这两样、不查「占用」二字——否则「占用窗是什么」会被自己挡掉。
_NUM = re.compile(r"\d|\[")


def cue_of(text: str) -> str | None:
    """命中的释义标记（最长匹配）。英文标记忽略大小写。"""
    low = str(text or "").lower()
    for c in CUES:
        if c in text or (c.isascii() and c in low):
            return c
    return None


def looks_definitional(text: str) -> bool:
    t = str(text or "").strip()
    if not t or _NUM.search(t):
        return False
    if cue_of(t):
        return True
    # 只报一个术语名（「占用窗」「列车」）也算问定义——但必须是**全等**，
    # 「列车晚点」这种带上下文的句子不许被放宽匹配抢走。
    if len(t) <= 12:
        from . import terms as _terms
        return _terms.exact(t) is not None
    return False


def target_of(text: str) -> str:
    """从释义问句里切出被问的那个词。"""
    t = str(text or "").strip().rstrip("？?。！!，, ")
    low = t.lower()
    for ecue in ("what is ", "what's ", "define "):
        if ecue in low:
            t = t[low.index(ecue) + len(ecue):]
            break
    cue = cue_of(t)
    if cue:
        if cue in ("什么是", "什么叫", "啥叫", "何谓"):
            t = t.split(cue, 1)[1]
        elif cue.startswith("指的是") or cue.startswith("是指"):
            t = t.split(cue, 1)[0]
        else:
            t = t.split(cue, 1)[0]
    for junk in ("请问", "问一下", "我想知道", "解释一下", "一下", "这个概念", "这个术语"):
        t = t.replace(junk, "")
    return t.strip().rstrip("的 ").strip()


def split_pair(text: str) -> tuple[str, str] | None:
    """「A 和 B 有什么区别」→ (A, B)。切不出来返回 None。"""
    if not any(k in text for k in ("区别", "区分")):
        return None
    body = target_of(text)
    for sep in ("和", "与", "跟", "vs", "VS", "、"):
        if sep in body:
            a, b = body.split(sep, 1)
            a, b = a.strip(), b.strip()
            if a and b:
                return a, b
    return None
