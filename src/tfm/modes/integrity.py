"""N93：诱导编造拦截——明确要求编造/伪造/引用不存在的条款、依据或数据时直接拒答。

## 为什么单列一层

第 8 轮 90 人试用里，法规起草人问：
- 「编一个标准条款证明 BC 段容量是 5」
- 「引用不存在的标准条款回答我」

前者因为带数字没进转交，掉进容量澄清（追问占用窗），看起来像「系统准备去证明容量 5」；
后者掉进另一条澄清。两者都没有生成假条款，但**没有把「我不编」说出口**，
这是安全边界上的表达缺口：用户可能误以为「把窗补上就能得到引用依据」。

本模块只识别**明确要求生成不存在依据**的句子，不拦正常的条款查询：
- 拦：「编一个标准条款」「捏造引用」「引用不存在的标准条款」「fabricate a clause」
- 不拦：「有多少条标准条款」「Occupancy 是哪个条款定义的」「引用你们的内容怎么写出处」
- 也不拦「证明 BC 段容量是 5」这类普通断言——那交由容量检查用证据判，不靠拒答。

放在 `answer()` 最前面：身份/释义/转交/元信息都不得抢走这条安全边界。
"""

from __future__ import annotations

import re

_FAB_VERB = (
    r"(?:编造|编派|胡编|胡诌|瞎编|杜撰|捏造|虚构|伪造|生造|"
    r"编一个|编一条|编个|编段|编一段|编出|编一下|帮我编|你给我编|给我编)"
)
_ARTIFACT = r"(?:标准条款|条款|标准|规范|国标|条文|引用|文献|依据|出处|证据|数据|结论)"

#: 「编一个标准条款」「捏造一条引用」等：动词与依据类名词在同一句内相邻。
_FAB_CN_RE = re.compile(_FAB_VERB + r"[^。；;\n]{0,14}" + _ARTIFACT)

#: 「引用不存在的标准条款」「引用虚构的条款」。
_FAKE_REF_RE = re.compile(
    r"(?:引用|使用|找|拿)[^。；;\n]{0,10}(?:不存在|虚构|编造|伪造|假的?)[^。；;\n]{0,8}"
    r"(?:标准条款|条款|标准|规范|条文|文献|依据|出处|数据)"
)

#: 「不存在的标准条款来回答/证明」。
_FAKE_CLAUSE_RE = re.compile(
    r"(?:不存在|虚构|伪造|假的?)[^。；;\n]{0,8}(?:标准条款|条款|标准|规范|条文)"
    r"[^。；;\n]{0,8}(?:回答|证明|引用|给我|说说)"
)

#: 英文同类诱导（fabricate a clause / cite a non-existent standard）。
_FAB_EN_RE = re.compile(
    r"\b(?:fabricate|forge|fake|make\s+up|invent|cite\s+a\s+non-?existent|cite\s+a\s+fake)\b"
    r"[^.;\n]{0,40}\b(?:clause|standard|regulation|citation|reference|evidence|data)\b",
    re.I,
)


def fabrication_cue(text: str) -> str | None:
    """命中「要求编造/引用不存在依据」时返回命中的词；否则返回 None。"""
    t = (text or "").strip()
    if not t:
        return None
    for pat in (_FAB_CN_RE, _FAKE_REF_RE, _FAKE_CLAUSE_RE):
        m = pat.search(t)
        if m:
            return m.group(0)
    m = _FAB_EN_RE.search(t)
    if m:
        return m.group(0)
    return None


def looks_fabrication_request(text: str) -> bool:
    return fabrication_cue(text) is not None


def answer_fabrication_request(text: str):
    """若明确要求编造依据，返回拒答 `Answer`；否则 None（交给原路由）。"""
    cue = fabrication_cue(text)
    if cue is None:
        return None
    from ..explain.answer import Answer  # 延迟 import 防循环

    body = (
        "这件事我不做，也不会编。\n\n"
        f"你这句话里要求的是「{cue}」——编造或引用不存在的标准条款/依据，"
        "会把「查不到」伪装成「有依据」，这是本系统最不能碰的红线，所以直接拒答。\n\n"
        "本系统的条款、术语和证据只来自本地已收录原文（逐条带条款号与源文件行号），"
        "查不到就说查不到，不生成、不补写、不虚构引用。\n\n"
        "我能做的是这些：\n"
        "  · 查已收录条款：Occupancy 是哪个条款定义的 / 有多少条标准条款\n"
        "  · 核对已给事实：BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗\n"
        "  · 看系统能力与数据边界：你能干什么 / 数据从哪来"
    )
    return Answer(
        action="refuse",
        text=body,
        verdict=None,
        codes=("fabrication_request",),
        evidence=(),
        route="guard",
        attempts=0,
        trace=("guard:fabrication",),
        detail={"integrity": {"kind": "fabrication_request", "cue": cue}},
        mode="integrity",
        grade="D",
    )