"""N76（D-91）：能力自述——"你能干什么"要有结构化的答案。

## 为什么这件事不能靠一句"我只会判四类"

用户在问"你能干什么"时，真正想知道三件事：**能答哪些类型的问题、每类怎么问、哪些事你不会**。
如果只回一句"本系统只判四类"，他既不知道该怎么开口，也不知道"算不算容量"该找谁。

所以这个模块不写宣传语，只做一件事：**从当前代码里读出真实清单，再拼成一张表。**
数字全部来自运行时（题库题数、术语条数、数值任务种类），改代码就会跟着变——
这就是它不会撒谎的原因：**它没有自己的知识，只有对自身配置的转述。**

## 三条硬边界

1. **不承诺能力上限**：只说"现在能做的"，不说"以后能做"或"大部分都能做"。
2. **不吞掉边界**：解得出的三类（判定 / 计算 / 释义）和"不会的"必须同时出现，
   且"不会"要给出转交建议（该查什么、该找谁），而不是只说"不支持"。
3. **不抢判定**：句子里有数字或 `[` 就不是能力询问，交给原管线。
"""

from __future__ import annotations

import re

#: 能力询问的说法。按长度降序匹配，避免「能干什么」被「什么」抢先。
CUES: tuple[str, ...] = tuple(sorted({
    "你能做什么", "你能干什么", "你能回答什么", "你能回答哪些", "你会什么", "你会做什么",
    "你能帮我做什么", "你能帮我干什么", "能帮我做什么", "能帮我干什么", "能帮我什么",
    "能回答什么问题", "能回答哪些问题", "支持哪些问题", "支持什么问题", "能问什么",
    "有什么功能", "有哪些功能", "你的功能", "你的能力", "你能判断什么", "能判断什么",
    "怎么用你", "如何使用你", "怎么问你", "能算什么", "能解释什么",
    # N89：70 人试跑里非专业用户的自然说法（「这系统是干嘛的」「你是什么」）
    "这系统是干嘛的", "这个系统是干嘛的", "这系统是干什么的", "这个系统是干什么的",
    "这系统是用来干嘛的", "这个系统有什么用", "这系统有什么用",
    "这个系统是什么", "这系统是什么", "系统是什么", "这个系统是啥", "这系统是啥",
    "介绍一下这个系统", "这个系统介绍", "这个系统介绍一下", "这是什么系统",
    "这系统靠谱吗", "这个系统靠谱吗", "系统靠谱吗", "这系统可靠吗", "这个系统可靠吗",
    "你是干嘛的", "你是干什么的", "你是做什么的", "你是谁", "你是什么",
    "你是哪一位", "介绍一下你自己", "介绍一下你", "介绍下你自己",
}, key=len, reverse=True))

#: 只要句子里有数字或区间括号，就不是"问能力"，而是"问结论"。
_NUM = re.compile(r"\d|\[")

#: 数值任务的中文名（与 `numeric.card.TASK_CN` 同源口径，这里只取要展示的三类）
_NUMERIC_CN = {
    "capacity_demand": "通行能力与需求比",
    "travel_time": "行程时间",
    "speed_from_time": "平均速度",
    "headway_capacity": "每小时能力（间隔反算）",
    "unit_convert": "单位换算核对",
    "speed_convert": "速度单位换算（km/h ↔ m/s）",
    "sum": "同单位求和",
    "milp_order": "单线顺序占用最小延误",
}


def cue_of(text: str) -> str | None:
    t = (text or "").strip()
    for cue in CUES:
        if cue in t:
            return cue
    return None


def looks_capability(text: str) -> bool:
    """是不是"问能力"。带数字的一律不是（那是在问题目）。"""
    t = (text or "").strip()
    if not t or _NUM.search(t):
        return False
    return cue_of(t) is not None


def _judge_families() -> tuple[int, int, list[str]]:
    """题库真实规模与族数（拿不到就返回 0，绝不编一个数）。"""
    try:
        from ..bench.verifiable import CASES  # noqa: PLC0415
    except Exception:
        return 0, 0, []
    fams = sorted({str(c.get("family")) for c in CASES})
    return len(CASES), len(fams), fams


def _terms() -> tuple[int, int]:
    try:
        from .terms import load  # noqa: PLC0415
        items = load()
    except Exception:
        return 0, 0
    std = sum(1 for t in items if t.authoritative)
    return len(items), std


def render() -> str:
    """拼正文。每一行都是"当前事实"，不是承诺。"""
    n_cases, n_fam, fams = _judge_families()
    n_terms, n_std = _terms()
    numeric = "、".join(_NUMERIC_CN[k] for k in _NUMERIC_CN)

    lines = [
        "我能答三类问题，每类的可靠程度不一样——下面把「怎么问」和「凭什么」一起写清。",
        "",
        "① 判定（最强的能力，A 级证据：条款 + 行号）",
        "   能判：容量是否超、最小间隔是否够、超速、拓扑连通。",
        "   怎么问：「BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗」。",
        f"   依据：本地条款库 + 谓词对齐；题库 {n_cases} 题{f'（{n_fam} 族：' + '、'.join(fams) + '）' if fams else ''}上实测，"
        "六项指标分开报，不合成一个分。",
        "   想看判定规则：问「超速怎么判」「判定规则是什么」等（只讲规则，不替具体题下结论）。",
        "",
        f"② 计算（B 级：可复算）——{numeric}",
        "   怎么问：「某区段通行能力 1800 veh/h，需求 1950 veh/h，超出多少」"
        "「120 km 跑 80 km/h 要多久」「间隔 3 分钟，一小时最多开几列」。",
        "   每条答案都附「用了哪些数 / 怎么算的 / 复算几项通过」，可以自己跑一遍核对；"
        "复算不过就不交数。",
        "   想看公式/规则：问「通行能力怎么算」「单线延误怎么算」等（只讲算式，不替具体题算数）。",
        "",
        f"③ 释义（A 级照抄 / P 级自述）——术语表 {n_terms} 条，其中 {n_std} 条是标准原文",
        "   怎么问：「什么是列车」「占用窗是什么」「容量和列车容量有什么区别」。",
        "   表里没有的，我会说「没收录」并给出库的构成，不会现编一条定义。",
        "",
        "我不会的（这几件请别指望我——我会给一张转交交接单：缺什么 / 这类数据从哪来 / "
        "同一件事里我能答的那一小块）：",
        "   · 预测类：会不会晚点、明天堵不堵——需要历史数据与模型，我这里没有。",
        "   · 优化类：怎么排运行图最好——我只在很小的单线例子上枚举次序，不做全线排布。",
        "   · 实时类：现在几列车在线上——我没有实时数据源。",
        "   · 开放闲聊与主观评价——我只做可核对的判断。",
        "   （转交不等于能力评价：它只说我不做这一类，不替别的系统打包票。）",
        "",
        "共同边界：结论都带等级与出处；「未判定」不等于「通过」；100% 是题库实测，不是泛化能力。",
    ]
    return "\n".join(lines)


def answer_capability(text: str):
    """能答就返回 `Answer`，否则 `None`。延迟 import 防循环依赖。"""
    if not looks_capability(text):
        return None
    from ..explain.answer import Answer  # 延迟 import：answer 会 import modes

    return Answer(
        "explain", render(), None, None, (), (), "capability", 0,
        ("capability:self-report",), {"capability": True}, (), "capability", "P",
    )
