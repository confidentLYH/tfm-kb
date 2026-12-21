"""把"问法归一"接进主管线（N73 / D-88）。

## 接入原则：只补位，不改判

`retry()` 只在**原来那条路没给出结论**时动手：

    explain            → 原样返回（一个字都不改）
    clarify / refuse   → 先读懂这句话在问什么：
                          读全了  → 拼规范句，重判**一次**（判定逻辑不变）
                          读不全  → 说清"你在问什么、还缺什么、可以怎么说"
                          读不出  → 说清范围（四类），不套默认口径

这条边界是为了不伤已经通过的 116 题：它们的路径上压根不会进入本模块。

## 为什么要"重判一次"而不是"就地改判"

规范句交回原管线，意味着判定、证据、caveat 全部由同一套代码产出；
如果在 NLU 层顺手给个结论，就会出现"两套推理各说各话"——本仓库从 N4 起就在防这件事。
"""

from __future__ import annotations

import re
from dataclasses import replace as _replace

from ..check.segments import CAP_VALUE_RE, GAP_VALUE_RE

from ..explain.render import render_slots
from . import lexicon as LX
from .utterance import Reading, read, slots_of

#: 题类的中文名（给人看）
KIND_CN = {"capacity": "容量（够不够放）", "gap": "最小间隔（来得及吗）",
           "speed": "超速", "none": "未识别"}


def _nlu_detail(reading: Reading, canonical: str = "") -> dict:
    return {
        "kind": reading.kind,
        "section": reading.section,
        "trains": list(reading.trains),
        "windows": [[t, lo, hi] for t, lo, hi in reading.windows],
        "cap": reading.cap, "gap": reading.gap,
        "speed": reading.speed, "limit": reading.limit,
        "direction": reading.direction or None,
        "hits": list(reading.hits),
        "missing": list(reading.missing),
        "canonical": canonical or None,
        "source_text": reading.text,
    }


def _annotated(res, reading: Reading, canonical: str):
    """在已判定的结果上挂一条"我按同义说法读成什么"，不改结论。"""
    detail = dict(res.detail or {})
    detail["nlu"] = _nlu_detail(reading, canonical)
    trace = tuple(res.trace) + (f"nlu:canonical={canonical}",)
    text = res.text.rstrip() + f"\n（已按同义说法归一为：「{canonical}」后判定）"
    return _replace(res, text=text, detail=detail, trace=trace)


def _slots_of_answer(res) -> tuple:
    """`Answer.slots` 与 `detail["missing"]` 是两条路各写的（N46 / D-59），这里合并。"""
    got = tuple(getattr(res, "slots", ()) or ())
    if got:
        return got
    return tuple((getattr(res, "detail", None) or {}).get("missing") or ())


def _gain(text: str, reading: Reading) -> bool:
    """这条路读出了**原来那条路没读出**的关键取值吗（阈值 / 速度 / 限速）。

    只在这个条件下才允许覆盖原来的追问：原来的追问会说"题面未给间隔值"，
    而这句话其实是给了的（"要求是 3 分钟"）——那种追问把用户带偏，必须换掉。
    若原路本来就看到了这个值（只是缺窗），那追问是对的，不动。
    """
    if reading.kind == "capacity":
        return reading.cap is not None and not CAP_VALUE_RE.search(text)
    if reading.kind == "gap":
        return reading.gap is not None and not GAP_VALUE_RE.search(text)
    if reading.kind == "speed":
        if reading.speed is not None and not re.search(r"速度(?:记为|为|是)", text):
            return True
        return reading.limit is not None and not re.search(r"限速", text)
    return False


def _ask(text: str, reading: Reading, res):
    """听懂了在问什么，但槽位不全 → 问具体那一格，并给一句可照抄的问法。"""
    slots = slots_of(reading)
    if not slots:
        return res
    head = f"我听出你在问「{KIND_CN.get(reading.kind, reading.kind)}」"
    where = (reading.section or "").replace("Section_", "")
    if where == "未命名":
        head += "（该区段）"
    elif where:
        head += f"（{where} 区段）"
    head += f"，但还差 {len(slots)} 项才能判。"
    body = render_slots(list(slots), context=head)
    body += f"\n可以照这样说：「{reading.advice()}」"
    if reading.note:
        body += f"\n（{reading.note}）"
    detail = dict(res.detail or {})
    detail["nlu"] = _nlu_detail(reading)
    # N111：按类追问的码是「缺信息」，不沿用编译器拒答的 signature——
    # 否则网页诊断把正常澄清误统计成未读懂签名。
    return _replace(res, action="clarify", text=body, detail=detail,
                    codes=("missing",),
                    slots=tuple(dict(s) for s in slots),
                    trace=tuple(res.trace) + ("nlu:clarify-by-kind",))


def _unsupported(text: str, reading: Reading, res):
    """读不出是哪一类 → 说清范围，别让"签名未实现"背锅。"""
    hit_scope = [w for w in LX.OUT_OF_SCOPE if w in text]
    lines = ["这句我没读准，不敢按默认口径答——那会把「不成立」说成「成立」。",
             "本系统只判四类：容量（这一段够不够放）、最小间隔（两车来得及吗）、"
             "超速、拓扑连通。"]
    if hit_scope:
        lines.append(f"句子里有「{'、'.join(hit_scope)}」，这不在判定范围内"
                     "（本系统不做晚点预测、客流或运行图优化）。")
    lines.append(f"如果你要问的是容量，可以这样写：「{reading.advice()}」")
    detail = dict(res.detail or {})
    detail["nlu"] = _nlu_detail(reading)
    return _replace(res, text="\n".join(lines), detail=detail,
                    trace=tuple(res.trace) + ("nlu:unsupported",))


def retry(text: str, res, again, *, enabled: bool = True, shorthand_windows: bool = True):
    """管线结果 → （必要时）归一后重判一次。

    `again` 是"重新走一遍管线"的可调用对象，由 `explain.answer` 传入；
    这样本模块不 import 管线，避免循环依赖。
    """
    if not enabled or getattr(res, "action", None) == "explain":
        return res

    reading = read(text)
    # N113：反序简写窗（`T1 [8,2)`）原路径说「还没有任何占用窗」——用户明明写了一条，只是写反了。
    # 补上「占用」再走一次结构检查，让已有的 inverted 追问说出端点写反；不改判定。
    if (shorthand_windows and "还没有任何占用窗" in (res.text or "")
            and re.search(r"[\u4e00-\u9fff]", text or "")
            and re.search(r"[A-Za-z]\d+\s*[\[\(]\s*\d+(?:\.\d+)?\s*[,，]\s*\d+(?:\.\d+)?\s*[\]\)]", text or "")):
        norm = re.sub(r"([A-Za-z]\d+)\s*(?=[\[\(])", r"\1 占用 ", text)
        res_norm = again(norm)
        if res_norm.action == "clarify" and "inverted" in (res_norm.codes or ()):
            return _replace(res_norm, text=res_norm.text.rstrip()
                            + f"\n（已按同义说法归一为：「{norm}」）",
                            trace=tuple(res_norm.trace) + ("nlu:shorthand-reversed",))
    if reading.kind == "none":
        # 只给"句式和谓词都没实现"这种**没读懂**的拒答换文案；像「红灯，不必停车」
        # 这种**有理由的拒答**（否定翻译风险）一个字都不许动——理由比措辞重要。
        if res.action == "refuse" and "signature" in set(res.codes):
            return _unsupported(text, reading, res)
        return res

    if not reading.usable:
        # N108：超速题缺「是哪一列车」时，旧路径会回编译器那句含糊的「速度或限速缺失」；
        # 改走按类追问，点名缺车次并给带用户自己数值的例句（仍不替用户补主体）。
        if res.action == "refuse" or (res.action == "clarify" and reading.kind == "speed"):
            return _ask(text, reading, res)
        return res

    canonical = reading.canonical()
    res2 = again(canonical)
    if getattr(res2, "action", None) == "explain":
        return _annotated(res2, reading, canonical)

    def _adopt(msg: str):
        detail = dict(res2.detail or {})
        detail["nlu"] = _nlu_detail(reading, canonical)
        return _replace(res2, detail=detail,
                        trace=tuple(res2.trace) + ("nlu:canonical",),
                        text=res2.text.rstrip() + f"\n（{msg}：「{canonical}」）")

    # ① 原来拒答：规范句只能追问，那也比"签名未实现"有用
    if res.action == "refuse":
        if res2.action == "clarify" and _slots_of_answer(res2):
            return _adopt("已按同义说法归一为")
        return _ask(text, reading, res)
    # ② 原来追问：只有在"我们读出了它没读出的数值"时才换，避免把更准的追问换掉
    if res.action == "clarify" and res2.action == "clarify":
        # N112：结构检查只认「T1 占用 [0,2)」，同义归一已读出简写窗（如单条 `T1 [0,2)`），
        # 原追问却会说「还没有任何占用窗」——把用户写了的窗说成没写。这是事实性误报，
        # 与阈值是否已读出无关，必须换成规范化后的追问（如「只看到 T1 一条占用窗」）。
        # 只限中文整句：英文题走独立的双语渲染通道，不能被中文规范追问顶掉。
        zh_text = re.search(r"[\u4e00-\u9fff]", text or "") is not None
        if _gain(text, reading) or (shorthand_windows and zh_text
                                    and "还没有任何占用窗" in (res.text or "")
                                    and bool(getattr(reading, "windows", ()))):
            return _adopt("已按同义说法归一为")
    return res


__all__ = ["retry", "KIND_CN"]
