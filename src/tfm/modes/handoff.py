"""N77（D-92）：转交模式——不会的时候，要说清"该找谁、缺什么"。

## 为什么"不支持"不是答案

用户问「明天早高峰会不会堵」「帮我排个运行图」「现在几列车在线上」，系统只能拒答。
一句「不在本系统能力范围」在信息量上等于零：他不知道下一步该做什么，也不知道换个问法能不能被我答。

转交模式要做的是把一次拒答变成**一张交接单**：

    kind       缺的是数据 / 模型 / 权限 / 还是"这不是一个能对错的问题"
    need       具体缺什么（字段级，不是"缺数据"三个字）
    from_where 这类东西通常从哪儿来（调度系统 / 时刻表 / 仿真器 / 人工台账）
    why_not    我为什么不做（是"没这个能力"，不是"不肯答"）
    instead    同一件事里**我能答的那一小块**（附示例问法）

## 三条红线

1. **转交不等于替对方承诺**：不写"XX 系统可以解决"，只写"这类数据通常在 XX 环节产生"。
2. **`instead` 必须真的可答**：写进去的例句是能跑通的问法，不是安慰话。
3. **不抢判定、不抢释义、不抢计算**：带数字的句子一律不进转交。
"""

from __future__ import annotations

import re

#: 四类"我做不了"的族。键即 `kind`。
FAMILIES: dict[str, dict] = {
    "prediction": {
        "cn": "预测",
        "cues": ("会不会晚点", "会不会堵", "堵不堵", "预测", "预计", "明天", "下周", "未来",
                 "高峰会", "客流会", "延误多少", "晚点多久", "多久恢复", "会不会延误",
                 "什么时候晚点", "啥时候晚点", "何时晚点", "什么时候会堵"),
        "need": "历史运行数据（到发时刻、延误记录）+ 天气/事件等外部变量 + 一个标定过的预测模型",
        "from_where": "调度系统的历史日志、AFC/卡口流水、气象与事件台账",
        "why_not": "预测要的是「未来会怎样」，而本系统只核「已给的数是否自相矛盾」——"
                   "它没有时间序列，也没有概率模型，硬答就是编。",
        "instead": [
            "给定占用窗，判「会不会超容量」：BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗",
            "给定限速与实际速度，判「是否超速」：BC 段限速 80，T1 跑 90，超速了吗",
        ],
    },
    "optimization": {
        "cn": "优化",
        "cues": ("怎么排", "如何排", "最优", "怎么优化", "如何优化", "排个运行图", "调整方案",
                 "怎么调度", "如何调度", "时刻表怎么定", "加几列车", "开行方案", "怎么调整",
                 "方案比选", "比选", "多方案", "做方案", "信号配时", "配时", "信号周期怎么"),
        "need": "决策变量、目标函数（最小化总延误？最大化通过量？）、约束集合、以及求解器",
        "from_where": "运行图编制软件、优化求解器（MILP/CP）、或经验规则库",
        "why_not": "本系统只在小规模单线例子上枚举次序（≤8 列车）算最小总延误，"
                   "不做全线排布，也不替你选目标函数——那是运营决策，不是事实核对。",
        "instead": [
            "小规模顺序占用最小延误：T1（计划 0 时进入，占用 2）、T2（计划 1 时进入，占用 2），最小间隔 1，最小化总延误",
            "给定方案判合规：BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗",
        ],
    },
    "realtime": {
        "cn": "实时状态",
        "cues": ("现在几列车", "实时", "当前在线", "此刻", "现在到哪", "在途", "正晚点",
                 "现场情况", "现在有多少"),
        "need": "实时数据接入（列车位置、信号状态、占用状态），以及更新频率与延迟的约定",
        "from_where": "调度集中系统（CTC）、信号系统、车载定位",
        "why_not": "本系统的知识是**静态条款 + 你给的事实**，没有数据流。"
                   "它能把「你给的这组窗」算出结论，但不知道线上此刻到底几列车。",
        "instead": [
            "把当前占用告诉我，我来判：BC 段容量 2，T1 [8,9)，T2 [9,10)，超容量吗",
        ],
    },
    "chitchat": {
        "cn": "开放问答/主观评价",
        "cues": ("你觉得", "你怎么看", "讲个笑话", "你是谁", "陪我聊", "心情", "天气怎么样",
                 "写首诗", "翻译一下", "翻译", "translate", "帮我写", "写一段", "写一篇", "文案", "科普稿", "写个"),
        "need": "——（不是缺数据，是这类问题不属于「可核对」的范畴）",
        "from_where": "通用对话模型",
        "why_not": "本系统只做可核对的判断：结论要么能指到条款与行号，要么能复算，"
                   "要么明说缺什么。主观评价与创作没有对错，它答了也没法验。",
        "instead": [
            "问定义：什么是列车 / 占用窗是什么",
            "问能力：你能干什么",
        ],
    },
    "boundary": {
        # N83：家长问「以后能替代调度员吗」——这不是闲聊，是问能力边界。
        # 归到 chitchat 会说成「主观评价，从哪来：通用对话模型」，答不到点上。
        "cn": "能力边界（能不能替代人）",
        "cues": ("能替代", "会取代", "取代调度员", "替代调度", "代替调度", "替代人工",
                 "取代人工", "能代替", "会替代"),
        "need": "——（不是缺数据：本系统没有实时数据接入，也不做预测与运行图重排）",
        "from_where": "实时数据在调度集中系统（CTC）/ 信号系统；排图在运行图编制软件——本系统都不接",
        "why_not": "它只做四类可核对的判断：容量 / 最小间隔 / 超速 / 拓扑连通。"
                   "结论是「你给的这组数和这条约束是否自洽」，不是「线上此刻怎么样」，也不替你排图。",
        "instead": [
            "问它到底能干什么：你能干什么",
            "把占用告诉我，我来判：BC 段容量 2，T1 [8,9)，T2 [9,10)，超容量吗",
        ],
    },
}

_NUM = re.compile(r"\d|\[")


def family_of(text: str) -> str | None:
    """命中哪一族。多族同时命中时取**最先出现**的那个 cue（位置优先，不靠字典顺序）。"""
    t = text or ""
    best: tuple[int, str] | None = None
    for kind, spec in FAMILIES.items():
        for cue in spec["cues"]:
            i = t.find(cue)
            if i >= 0 and (best is None or i < best[0]):
                best = (i, kind)
                break
    return best[1] if best else None


def cue_of(text: str, kind: str) -> str:
    """命中的那个词（回述用）。用户看到自己的词被念出来，才知道我没读错。

    取**最长**的那个命中词，不取最先出现的：「明天早高峰会不会堵」里位置最靠前的是
    「明天」，念回去变成「「明天」这件事我不做」——读着像在拒绝日期，而不是在拒绝预测。
    """
    t = text or ""
    hits = [c for c in FAMILIES[kind]["cues"] if c in t]
    if not hits:
        return FAMILIES[kind]["cn"]
    return max(hits, key=lambda c: (len(c), -t.find(c)))


def looks_handoff(text: str) -> bool:
    """是不是该转交。

    与释义/自述/判定同一条规矩：**带数字或 `[` 的句子不进转交**——那多半是
    「T1 [0,8) 会不会晚点」这种已经给了具体对象、指望我判的题，交给原管线说清缺什么。
    """
    t = (text or "").strip()
    if not t or _NUM.search(t):
        return False
    return family_of(t) is not None


def _render(kind: str, cue: str = "") -> str:
    spec = FAMILIES[kind]
    if kind == "boundary":
        # 「能替代调度员吗」不是「我不做这类题」，是问边界——措辞不能照抄转交那句
        head = (f"「{cue}」这件事给不了「能」这个回答" if cue
                else "这件事给不了「能」这个回答")
    else:
        head = f"「{cue}」这件事我不做，但能说清该找谁" if cue else "这件事我不做，但能说清该找谁"
    lines = [
        f"{head}——你问的属于「{spec['cn']}」类。",
        "",
        f"缺什么：{spec['need']}",
        f"从哪来：{spec['from_where']}",
        f"为什么不是我不肯答：{spec['why_not']}",
        "",
        "本系统只判四类：容量 / 最小间隔 / 超速 / 拓扑连通——其余一律不猜。",
        "同一件事里我能答的那一小块：",
    ]
    for eg in spec["instead"]:
        lines.append(f"   · {eg}")
    lines.append("")
    lines.append("提示：把问题改成「给定这组数和这条约束，是否成立 / 结果是多少」，我就能给"
                 "带出处或带复算的结论。")
    return "\n".join(lines)


def handoff_payload(kind: str) -> dict:
    """给上游的结构化交接单（契约里的 `handoff` 字段）。"""
    spec = FAMILIES[kind]
    return {
        "kind": kind,
        "kind_cn": spec["cn"],
        "need": spec["need"],
        "from_where": spec["from_where"],
        "why_not": spec["why_not"].replace("\n", ""),
        "instead": list(spec["instead"]),
    }


def answer_handoff(text: str):
    """能转交就返回 `Answer`，否则 `None`。"""
    kind = family_of(text) if looks_handoff(text) else None
    if kind is None:
        return None
    from ..explain.answer import Answer  # 延迟 import 防循环

    payload = handoff_payload(kind)
    cue = cue_of(text, kind)
    payload["cue"] = cue
    return Answer(
        "refuse", _render(kind, cue), "NOT_APPLICABLE", None,
        ("handoff",), (), "handoff", 0,
        (f"handoff:kind={kind}",), {"handoff": payload}, (),
        "handoff", "D",
    )
