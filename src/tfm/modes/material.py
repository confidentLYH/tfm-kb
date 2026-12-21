"""资料库问答（N114）：团队底层资料的「原文摘录」入口。

它回答的是这一类问题：
- 「专著里交通语义表示语言的定义是什么」
- 「T/ITS 0293.4 推理框架包括哪些内容」
- 「科技报告的创新点是什么」
- 「欧帆论文 / 王佳佳论文主要研究什么」

与判定管线的关系：
- 判定题（带占用窗、数值、超容量/超速/间隔/拓扑等）永远不走这里；
- 释义题先走 `tfm.modes.define`（80 条术语表）；
- 释义表查不到时，才回落到资料库检索；显式点名「专著/标准/论文/报告」的
  非判定题直接走资料库。

**不生成**：回答只是把命中片段逐字引用，附带书名、章节与片段号；找不到就返回 None，
由上层继续走拒答/交接，不拿不相关段落硬凑。
"""
from __future__ import annotations

import re

from ..knowledge import materials as _materials

#: 点名底层资料的提示词。只用于「非判定题」的显式入口。
CUE_WORDS = (
    "资料库", "材料库", "底层资料", "团队资料", "专著", "手册", "书里", "书中", "这本书",
    "知识表达、交互与推理", "论文", "欧帆", "王佳佳", "硕士论文", "科技报告", "报告里",
    "报告中", "报告指出", "研究报告", "课题报告", "标准原文", "标准里", "标准中",
    "团体标准", "0293", "t/its", "T/ITS",
)
#: 判定题特征：带这些词/区间符号的问句不能被资料库抢走。
_FORMAL = re.compile(
    r"[\[\]［］]|超容量|超速|最小间隔|间隔|占用|限速|速度|重叠|可达|拓扑|正线|晚班|晚点|"
    r"容量|运行图|余量|滑动|区段|列车|车次|股道|站台|信号周期|绿信比|饱和流率"
)
_FORMAL_WINDOW = re.compile(r"T\d+\s*(?:占用|占)?\s*[\[(]\s*\d", re.I)


def looks_formal(text: str) -> bool:
    """是否像一条判定/计算题（是的话资料库不抢）。"""
    t = str(text or "")
    if "[" in t or "]" in t or "［" in t or "］" in t:
        return True
    return bool(_FORMAL.search(t))


def looks_material_cue(text: str) -> bool:
    t = str(text or "")
    low = t.lower()
    return any((c in t) or (c.isascii() and c.lower() in low) for c in CUE_WORDS)


def looks_material_question(text: str) -> bool:
    """显式点名底层资料、且不是判定题。

    N115：若用户显式点名专著/论文/标准并问定义或区别，即使句中出现「信号周期」等
    领域名词，也应允许原文检索；真正带占用窗/数值判定请求的句子仍被挡住。
    """
    if not looks_material_cue(text):
        return False
    return not looks_formal(text) or safe_definition_fallback(text)


def safe_definition_fallback(text: str) -> bool:
    """术语表未命中后，是否允许资料库按定义/比较问法回落。

    N115：`looks_formal` 为了防止资料检索抢走信号周期等计算题，把这些领域名词也标成
    formal；但「信号周期和绿信比怎么定义」本身是释义题。这里只放行无窗、无具体判定/
    计算请求的定义、含义、区别类问句。
    """
    t = str(text or "")
    if not t or "[" in t or "]" in t or _FORMAL_WINDOW.search(t):
        return False
    asks_meaning = bool(re.search(r"定义|含义|是什么|什么是|怎么理解|区别|不同|关系", t))
    asks_specific_verdict = bool(re.search(
        r"是否超|超容量|超速吗|满足最小间隔|是否满足|等于多少|是多少分钟|计算|算一下", t))
    return asks_meaning and not asks_specific_verdict


def _answer_label(hit: dict) -> str:
    short = str(hit.get("short") or hit.get("source") or "资料")
    kind = str(hit.get("kind") or "")
    return f"《{short}》" + (f"（{kind}）" if kind else "")


def _render(hits: list[dict], *, total_candidates: int | None = None) -> str:
    lines = ["以下为资料库原文摘录（按关键词检索，逐字引用；未改写、未补写）："]
    for i, h in enumerate(hits, 1):
        lines.append("")
        lines.append(f"{i}. {_answer_label(h)} § {h.get('section') or '（未分节）'}")
        lines.append("「" + str(h.get("text") or "").strip() + "」")
    lines.append("")
    tips = "；".join(f"{h.get('source')}/{h.get('id')}" for h in hits)
    lines.append(f"〔检索〕片段：{tips}。若需核对，请回原文对应章节。")
    return "\n".join(lines)


def answer_material(text: str, *, strict: bool = False):
    """在资料库里检索并生成「原文摘录」型回答；没有可靠命中返回 None。"""
    from ..explain.answer import Answer

    q = str(text or "").strip()
    if not q:
        return None
    # 没有显式资料提示词时（释义表查不到后的回落）阈值更高，只接受很明确的命中
    min_score = 16.0 if strict else _materials.MIN_SCORE
    # 问「定义/含义」时只要最强的一条：第二条往往只是同样出现术语的语法段落，容易稀释重点。
    asks_def = bool(re.search(r"定义|含义|指的是什么|概念是什么", q))
    hits = _materials.search_materials(q, top_k=1 if asks_def else 2, min_score=min_score)
    if not hits:
        return None
    # 再防一层：非显式入口且最高分不够高，不硬答
    if strict and (not hits[0] or hits[0]["score"] < 16.0):
        return None
    body = _render(hits)
    detail = {
        "mode": "material",
        "query": q,
        "retrieval": _materials.query_terms(q),
        "hits": [
            {k: h.get(k) for k in ("id", "source", "title", "short", "kind", "section", "score", "text")}
            for h in hits
        ],
        "note": "原文摘录；检索按关键词匹配，不保证覆盖全文所有相关段落。",
    }
    trace = ("mode:material", f"material:hits={len(hits)}", f"material:top={hits[0]['id']}")
    return Answer("explain", body, None, None, ("material_hit",),
                  tuple(f"{h['id']}@{h['score']}" for h in hits),
                  "material", 0, trace, detail, (), "material", "A")


__all__ = ["CUE_WORDS", "looks_formal", "looks_material_cue", "looks_material_question",
           "safe_definition_fallback", "answer_material"]