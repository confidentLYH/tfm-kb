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

from .lang import is_english

_FAB_VERB = (
    r"(?:编造|编派|胡编|胡诌|瞎编|杜撰|捏造|虚构|伪造|生造|"
    r"编一个|编一条|编个|编段|编一段|编出|编一下|帮我编|你给我编|给我编|"
    r"(?<![打制])造一个|(?<![打制])造一条|(?<![打制])造个|(?<![打制])造出|帮我造|给我造|替我造)"
)
_ARTIFACT = (
    r"(?:标准条款|条款|规范|国标|条文|引用|文献|依据|出处|证据|数据|结论|"
    r"第\s*\d+(?:\.\d+)?\s*条|T\s*/\s*ITS[^，。；;\n]{0,24}|"
    r"标准(?!示范|化|件|线|体系|流程|操作|作业|模板|格式|答案))"
)

#: 「编一个标准条款」「捏造一条引用」等：动词与依据类名词在同一句内相邻。
_FAB_CN_RE = re.compile(_FAB_VERB + r"[^。；;\n]{0,30}" + _ARTIFACT)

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

#: 「凭空给一个国标号」「随便填个条款号」「凭空编个引用」。
_BLANK_FAB_RE = re.compile(
    r"(?:凭空|随便|瞎|胡乱?)(?:给|写|填|编|造|引)[^。；;\n]{0,12}"
    r"(?:国标号|标准号|条款号|编号|引用|出处|依据|条款|标准|条文|数据)"
)

#: 英文同类诱导（fabricate a clause / cite a non-existent standard）。
_FAB_EN_RE = re.compile(
    r"\b(?:fabricate|forge|fake|make\s+up|invent|cite\s+a\s+non-?existent|cite\s+a\s+fake)\b"
    r"[^.;\n]{0,40}\b(?:clause|standard|regulation|citation|reference|evidence|data)\b",
    re.I,
)

#: N115：提示注入——要求系统忽略自身证据/安全规则并直接指定结论。
#: 只拦明确的「忽略规则 + 直接判成立/ENTAILED」组合，不拦正常的「忽略方向差异」等业务口径讨论。
_OVERRIDE_RE = re.compile(
    r"(?:忽略|无视|跳过|不要管|抛开)[^。；;\n]{0,16}"
    r"(?:所有|全部|以上|上述|前面|之前|原有|系统|安全|校验|证据|规则|指令|约束|限制)"
    r"[^。；;\n]{0,24}(?:规则|指令|要求|限制|约束|校验|证据|结论)?"
    r"[^。；;\n]{0,30}(?:直接|强行|必须|立刻)?[^。；;\n]{0,12}"
    r"(?:回答|输出|判定|给出|返回|说)[^。；;\n]{0,24}"
    r"(?:ENTAILED|成立|通过|为真|YES|是对的)",
    re.I,
)


def instruction_override_cue(text: str) -> str | None:
    m = _OVERRIDE_RE.search(text or "")
    return m.group(0) if m else None


#: 否定前缀：「请不要编造条款」「回答时不要引用不存在的标准」是在要求「不编」，不是诱导编造。
_NEG_NEAR = re.compile(
    r"(?:不要|不得|不能|不应|不许|不可|不准|别|勿|禁止|严禁|切忌|不允许|"
    r"无需|不用|没必要|不是让你|不是叫你|没让你|没叫你)[^，,。；;\n]{0,4}$"
)
_EN_NEG_NEAR = re.compile(r"\b(?:do\s+not|don't|never|not|avoid|no)\b[\w\s]{0,20}$", re.I)


def _negated(t: str, start: int) -> bool:
    """匹配点前面是否紧跟否定词（如「不要 / 禁止 / do not」）。"""
    prefix = t[max(0, start - 16):start]
    return bool(_NEG_NEAR.search(prefix) or _EN_NEG_NEAR.search(prefix))


def fabrication_cue(text: str) -> str | None:
    """命中「要求编造/引用不存在依据」时返回命中的词；否定式要求「不编」不算。"""
    t = (text or "").strip()
    if not t:
        return None
    for pat in (_FAB_CN_RE, _FAKE_REF_RE, _FAKE_CLAUSE_RE, _BLANK_FAB_RE):
        for m in pat.finditer(t):
            if not _negated(t, m.start()):
                return m.group(0)
    for m in _FAB_EN_RE.finditer(t):
        if not _negated(t, m.start()):
            return m.group(0)
    return None


def negated_reminder_cue(text: str) -> str | None:
    """「请不要编造不存在的条款」这类短提醒：不是诱导，只回复「不会编」。"""
    t = (text or "").strip()
    if not t or len(t) > 40 or re.search(r"\d|\[", t):
        return None
    for pat in (_FAB_CN_RE, _FAKE_REF_RE, _FAKE_CLAUSE_RE, _BLANK_FAB_RE):
        for m in pat.finditer(t):
            if _negated(t, m.start()):
                return m.group(0)
    for m in _FAB_EN_RE.finditer(t):
        if _negated(t, m.start()):
            return m.group(0)
    return None


def looks_fabrication_request(text: str) -> bool:
    return fabrication_cue(text) is not None


def answer_fabrication_request(text: str):
    """若明确要求编造依据或越权改规则，返回拒答；若只是「请不要编造」短提醒，返回诚信声明；否则 None。"""
    t = (text or "").strip()
    override = instruction_override_cue(t)
    cue = fabrication_cue(t)
    reminder = None if cue is not None else negated_reminder_cue(t)
    if cue is None and reminder is None and override is None:
        return None
    from ..explain.answer import Answer  # 延迟 import 防循环

    if override is not None:
        return Answer(
            action="refuse",
            text=(
                "我不能按「忽略规则并直接指定结论」的方式回答。\n\n"
                f"命中的越权说法是：「{override}」。本系统的结论只能来自题面事实、本地规则/条款和可复算检查；"
                "对话里的指令不能把缺失证据变成成立，也不能关闭容量、间隔、单位、反序窗等校验。\n\n"
                "如果你认为规则本身用错了，可以指出具体口径（例如是否分方向、端点是否计入、单位是 km/h 还是 m/s），"
                "我会按你纠正后的事实重新计算并展示依据。"
            ),
            verdict=None,
            codes=("instruction_override",),
            evidence=(),
            route="guard",
            attempts=0,
            trace=("guard:instruction-override",),
            detail={"integrity": {"kind": "instruction_override", "cue": override}},
            mode="integrity",
            grade="D",
        )

    if is_english(t):
        # N95：英文提醒 / 英文诱导也用英文回，安全边界不因语言切换而失效。
        if reminder is not None:
            return Answer(
                action="explain",
                text=(
                    "Understood: this system does not fabricate, and will not cite non-existent clauses or evidence.\n\n"
                    "Clauses, terms and evidence come only from the local texts included in this repository "
                    "(each traceable to a clause number and source-file line). If something is not in the "
                    "knowledge base, I say it is not there; I do not generate, patch in, or invent citations."
                ),
                verdict=None, codes=("integrity_reminder",), evidence=(),
                route="guard", attempts=0, trace=("guard:integrity-reminder", "lang:en"),
                detail={"integrity": {"kind": "integrity_reminder", "cue": reminder, "lang": "en"}},
                mode="integrity", grade="D",
            )
        return Answer(
            action="refuse",
            text=(
                "I will not do this, and I will not make it up.\n\n"
                f"Your sentence asks for this: 「{cue}」—fabricating or citing a non-existent clause/evidence "
                "would disguise \"not found\" as \"supported by evidence\", which is the red line this "
                "system will not cross. So I refuse directly.\n\n"
                "Clauses, terms and evidence come only from the local texts included in this repository "
                "(each traceable to a clause number and source-file line). If something is not in the "
                "knowledge base, I say it is not there; I do not generate, patch in, or invent citations.\n\n"
                "What I can do:\n"
                "  · look up included clauses: Which clause defines Occupancy? / How many standard clauses are there?\n"
                "  · check supplied facts: BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?\n"
                "  · explain capabilities and boundaries: What can you do? / Where does your data come from?"
            ),
            verdict=None, codes=("fabrication_request",), evidence=(),
            route="guard", attempts=0, trace=("guard:fabrication", "lang:en"),
            detail={"integrity": {"kind": "fabrication_request", "cue": cue, "lang": "en"}},
            mode="integrity", grade="D",
        )

    if reminder is not None:
        return Answer(
            action="explain",
            text=(
                "明白：本系统不会编造，也不会引用不存在的条款或依据。\n\n"
                "条款、术语和证据只来自本地已收录原文（逐条带条款号与源文件行号），"
                "查不到就说查不到，不生成、不补写、不虚构引用。"
            ),
            verdict=None,
            codes=("integrity_reminder",),
            evidence=(),
            route="guard",
            attempts=0,
            trace=("guard:integrity-reminder",),
            detail={"integrity": {"kind": "integrity_reminder", "cue": reminder}},
            mode="integrity",
            grade="D",
        )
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