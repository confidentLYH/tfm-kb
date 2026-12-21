"""大模型侧的输出契约（N35 / D-43）。

## 为什么要有这一层

到此为止系统已经能给出可信的判定、可核对的证据、以及诚实的限制（"余量不等于可加车"）。
但这些**只写在中文散文里**。上游大模型拿到一段话，能做的最多是复述；一旦它要拼接、
要跨轮引用、要把结论喂给别的工具，就必须重新解析中文——限定语第一个被丢掉，
于是「余量 1 列（不等于可加开一列车）」很容易变成「可以加一列车」。

本层的职责不是推理，而是**把同一次推理的结果同时摊成人类可读与机器可读两份**，
并且让两份出自同一个 `CheckResult`（`Answer.detail`），不允许各写一份。

## 三条设计取舍

1. **`caveats` 由证据派生，不是手写的免责声明堆**。写死的免责声明会与结论脱节
   （结论变成"满足"了，声明还在说"可能不满足"）。这里每条 caveat 都挂在具体字段上：
   有 `slack > 0` 才出"不等于可加车"，有 `as_of` 才出"按时刻计"。
2. **`NOT_APPLICABLE` 必须转成 caveat**。"未判定"最容易被上游当成"通过"——这是
   整套系统里最危险的一次语义漂移，所以强制出现在 `caveats` 里。
3. **不假装有置信度**。没有概率输出就绝不输出 `confidence: 0.87` 这种数；
   可信度只通过 `status` / `codes` / `caveats` 表达。

## 本层不做的事

- 不调用任何模型，也不生成"更自然"的措辞（那会把可核验性换掉）；
- 不做多轮对话管理：`clarify` 只把**缺哪一格**结构化给出（`clarify[].slot`），
  追问与补全由上游或 `tfm.llm.dialog` 负责。
"""

from __future__ import annotations

import json
import math
from typing import Any

from ..explain.answer import answer as _answer

#: 契约版本。字段增删必须升版本号，上游据此判断能否解析。
#: 1.2（N74 / D-89）：新增 `mode` / `grade`——回答不再只有"判定"一种。
#: 1.3（N75 / D-90）：新增 `compute`——数值答案的可复算卡（输入/公式/逐项校验/复跑命令）。
#: 1.4（N77 / D-92）：新增 `handoff`——做不了的四类事给结构化交接单。
SCHEMA_VERSION = "1.4"

#: 工具名（function calling 用）
TOOL_NAME = "tfm_check"


def _jsonable(value: Any) -> Any:
    """把任意结构压成 JSON 安全的形态。

    NaN / ±Inf 一律转 `None`：JSON 没有这两个值，`json.dumps` 默认会写出 `NaN`
    这种非法字面量，别的语言解析器会直接报错。
    """
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return None if (math.isnan(value) or math.isinf(value)) else value
    if isinstance(value, str):
        return value
    return str(value)


def clarify_of(ans) -> list[dict] | None:
    """澄清时缺的槽位（N38 / D-47）。不是澄清就返回 `None`，不返回空列表——

    「没有要问的」和「要问但列不出来」必须能分开：前者是 `None`，
    后者是空列表，两者在上游的处理完全不同。
    """
    if getattr(ans, "action", None) != "clarify":
        return None
    # N46（D-59）：先看 `Answer.slots`（编译路径与兜底走这里），再看 `detail.missing`
    # （`route=check` 走这里）。都没有才返回空列表——它表示"要问但列不出来"。
    slots = getattr(ans, "slots", ()) or (getattr(ans, "detail", None) or {}).get("missing")
    return [dict(s) for s in slots] if slots else []


def handoff_of(ans) -> dict | None:
    """转交交接单（N77 / D-92）。不是转交就 `None`。

    交接单要说清四件事：缺的是数据/模型/权限、通常从哪个系统来、我为什么不做、以及
    「同一件事里我能答的那一小块」——最后这条最容易被省掉，而它恰恰是用户下一步要用的。
    """
    if getattr(ans, "mode", None) != "handoff":
        return None
    detail = getattr(ans, "detail", None) or {}
    box = detail.get("handoff")
    return dict(box) if isinstance(box, dict) else None


def compute_of(ans) -> dict | None:
    """数值答案的可复算卡（N75 / D-90）。不是计算题就返回 `None`。

    卡里给的是**同一份 proof**：输入、公式、逐项复算结果、一句能直接粘进终端的复跑命令。
    上游要核数时不必解析中文，也不必相信"4/4 项通过"这句话。
    """
    if getattr(ans, "mode", None) != "compute":
        return None
    detail = getattr(ans, "detail", None) or {}
    box = detail.get("compute")
    return dict(box) if isinstance(box, dict) else None


def caveats_of(ans) -> list[str]:
    """从检查细节派生"不能说的话"。

    每条都挂在一个具体字段上，字段不在就不出现。顺序固定，便于上游 diff。
    """
    out: list[str] = []

    def add(msg: str) -> None:
        if msg not in out:
            out.append(msg)

    detail = getattr(ans, "detail", None) or {}
    proof = detail.get("proof") or {}
    kind, status = detail.get("kind"), detail.get("status")
    codes = list(getattr(ans, "codes", ()) or ())

    if kind == "capacity":
        slack = proof.get("slack")
        if slack is not None and slack > 0:
            add("余量是瞬时空位，不等于可加开一列车（加车需整段连续空位）")
        if "as_of" in proof:
            add("按判定时刻计，不是历史峰值")
        if proof.get("capacity_source") == "text":
            add("容量取自题面，不是标准条款")
        if status == "CONFLICT":
            add("这是容量约束被违反，不是知识自相矛盾")
        if proof.get("direction_aware"):
            add("按方向分别计（复线假设），未混算双向")
    elif kind == "gap":
        if proof.get("compared") == 0:
            add("没有可比的跨车占用对，本次未作比较")
        if proof.get("min_gap_source") == "text":
            add("间隔取自题面，不是标准条款")
        if "as_of" in proof:
            add("时刻只用于裁剪可见事实，不改变比较范围（间隔是序列性质）")
        if proof.get("min_slack") == 0:
            add("恰好卡在门槛：再紧一点即违规")
    elif kind in ("speed_unit", "topology"):
        if status == "REFUTED":
            add("这是「不成立」，不是「不知道」：证据已足以否定")

    if proof.get("kb_windows"):
        add("本次按题面的占用窗判定；库里记着另一组，两者不一致")
    # N60（D-75）：用户特意说了「不按方向」。结论与默认相同，但这句「按你说的合并算」
    # 必须说出来——否则他无法确认系统有没有听。
    # N61（D-76）：这条提到容量/间隔之外——口径是检查层的公共属性，
    # 以前只写在 capacity 分支，间隔题明明留了 `merged_explicit` 却半个字不说。
    if proof.get("direction_scope") == "merged_explicit":
        add("题面明说不按方向：按上下行合并计，没有套用复线假设")
    # N62（D-77）：题面说「只算上行」。用户必须看见谁被剔掉了，否则「够用」是黑的。
    if proof.get("direction_filter"):
        name = "上行" if proof["direction_filter"] == "up" else "下行"
        other = "下行" if proof["direction_filter"] == "up" else "上行"
        excluded = proof.get("excluded_trains") or ()
        extra = f"；{'、'.join(excluded)} 是{other}，没有参与" if excluded else ""
        via = proof.get("direction_filter_via") or "only"
        if via == "exclude":
            add(f"题面说{other}不算：只按{name}比{extra}")
        elif via == "both":
            add(f"题面既说只算{name}、又说{other}不算：只按{name}比{extra}")
        else:
            add(f"题面要求只算{name}：只把这方向的车拿来比{extra}")
    if proof.get("sole_train"):
        # N46（D-59）：单窗判定的边界。结论对这条窗成立，对没登记的列车不成立；
        # 而「只有这一列车」是**用户说的**，不是系统核过的。
        add("只按 1 条占用窗判定（「只有这一列车」是你说的，系统无法核实未登记的列车）")
    # N47（D-60）：证据是不对称的——证伪只用到已见的几条窗，
    # 证成则要求窗数不少于题面说的列车数。
    if "partial_witness" in codes:
        add("结论只用到了已见的那几条占用窗：已经违反，未见到的列车不会把它救回来")
    known = proof.get("known_trains")
    seen = proof.get("windows_seen")
    if seen is None:
        seen = proof.get("occupancy_count")
    if known and seen is not None and seen < known and status == "NOT_APPLICABLE":
        add(f"题面说共 {known} 列车，只见 {seen} 条占用窗；缺的那几条可能改变结论")
    if proof.get("occupancy_source") == "question":
        add("占用窗取自题面，不是库里的登记记录")
    if status == "NOT_APPLICABLE":
        add("本次未判定：既不是满足也不是违反，不能当成通过")
    if "unbound" in codes:
        add("存在取值未知，结论未成立")
    if getattr(ans, "action", None) == "clarify":
        add("信息不足，尚未作答")
    if getattr(ans, "action", None) == "refuse":
        # N77（D-92）：转交是「不做这一类」，不是「缺证据或缺权限」。
        # 那句通用注释会把"我没这个能力"读成"你没给权限"，试用人当场就问「我要开什么权限？」
        # N93：诱导编造是明确的诚信边界，不是"缺证据"，也不许被读成"补个窗就能编"。
        if getattr(ans, "mode", None) == "integrity":
            add("这是拒绝编造：没有生成、补写或引用任何不存在的条款/依据")
        elif getattr(ans, "mode", None) != "handoff":
            add("已拒答：缺证据或缺权限，不做猜测")
    # N94：对「请不要编造」短提醒的诚信声明，明说这是系统声明（P 级），不是判定结论。
    if (getattr(ans, "action", None) == "explain"
            and getattr(ans, "mode", None) == "integrity"):
        add("这是系统的诚信声明（D 级）：不生成、补写或引用任何不存在的条款/依据")
    # N73（D-88）：归一是"换了个说法再说一遍"，必须让人看见换成了什么。
    # 藏在 detail 里不够——正文里那句结论是照着规范句算出来的。
    nlu = (getattr(ans, "detail", None) or {}).get("nlu") or {}
    if nlu.get("canonical"):
        add(f"已按同义说法归一后判定：{nlu['canonical']}")
    # N74（D-89）：等级不是装饰。P 级必须说清"这不是条文"，否则用户会把它当标准；
    # D 级必须说清"没有这条"，否则"没收录"会被读成"没有这个概念"。
    grade = getattr(ans, "grade", None)
    if grade == "P":
        add("这是本系统的操作性定义（P 级），不是标准条文——引用前请对照原文")
    if grade == "A" and getattr(ans, "mode", None) == "definition":
        add("本条照抄标准原句，未作改写；条款号与行号可回溯")
    # N114：资料库原文摘录（A 级）——逐字引用，但检索是关键词匹配，不等于读遍全文。
    if getattr(ans, "mode", None) == "material":
        add("这是资料库原文摘录（A 级）：按关键词检索命中并逐字引用，未改写、未补写；"
            "检索可能未覆盖全文全部相关段落，核对请回原文对应章节")
    if grade == "D" and getattr(ans, "mode", None) == "definition":
        add("本条未收录：这是「库里没有」，不是「这个概念不存在」")
    # N75（D-90）：B 级 = 可复算。说清"复算通过"只覆盖算式，不覆盖口径选择。
    if grade == "B" and getattr(ans, "mode", None) == "compute":
        add("数值结论来自确定性计算并已独立复算；复算覆盖算式与单位，不覆盖「该不该用这个口径」")
    # N77（D-92）：转交必须说清"我没做"≠"做不到"，也不许替别的系统打包票。
    if getattr(ans, "mode", None) == "handoff":
        add("这是转交，不是能力评价：本系统不做这一类，交接单里写的是缺什么、从哪来，"
            "不代表别处一定能解")
    # N76（D-91）：能力自述是本系统的自报，不是第三方评测。
    if getattr(ans, "mode", None) == "capability":
        add("这是系统的能力自述（P 级）：清单取自当前代码与题库规模，不是第三方评测结论")
    # N95（D-110）：英文结果（trace 带 lang:en）的 caveats 也走英文，避免「答案英文、提醒中文」。
    if "lang:en" in tuple(getattr(ans, "trace", ()) or ()):
        from .caveats_en import translate_caveats
        return translate_caveats(out)
    return out


def ask_json(question: str, *, store=None, **kwargs) -> dict:
    """一句中文 → 结构化结果。文本与细节出自同一次推理。"""
    ans = _answer(question, store=store, **kwargs)
    return _jsonable({
        "schema_version": SCHEMA_VERSION,
        "question": question,
        "action": ans.action,
        "verdict": ans.verdict,
        "answer": ans.text,
        "check": ans.detail or None,
        "codes": list(ans.codes),
        "clarify": clarify_of(ans),
        "caveats": caveats_of(ans),
        "route": ans.route,
        "mode": getattr(ans, "mode", None),
        "grade": getattr(ans, "grade", None),
        "compute": compute_of(ans),
        "handoff": handoff_of(ans),
        "trace": list(ans.trace),
    })


def dumps(payload: dict, *, indent: int | None = None) -> str:
    """序列化成严格 JSON（不允许 NaN/Infinity 这种非标准字面量）。"""
    return json.dumps(_jsonable(payload), ensure_ascii=False, allow_nan=False,
                      indent=indent)


def tool_schema() -> dict:
    """function-calling 工具定义。描述里必须把"未判定≠通过"写进去。"""
    return {
        "type": "function",
        "function": {
            "name": TOOL_NAME,
            "description": ("检查一条铁路区段的容量/最小间隔/超速/拓扑约束是否成立。"
                            "返回三值结论与证据：ENTAILED（成立）、REFUTED（不成立）、"
                            "CONFLICT（容量被违反）、NOT_APPLICABLE（本次未判定，"
                            "**不等于通过**）。只做判定，不做运行图排布。"),
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string",
                                 "description": "中文问句，须点名区段（如「B—C 区段」）。"
                                                "要按上下行分开计（复线）就在问句里说「按方向」，"
                                                "不说则按全跨车对计。"},
                    "as_of": {"type": "number",
                              "description": "判定时刻（无量纲小时，非 24 小时制）。"
                                             "给了就问『那一刻几列』，不给就问『峰值几列』。"},
                    "agent": {"type": "string",
                              "description": "查询主体；给了就按该主体的可见范围裁剪事实。"},
                },
                "required": ["question"],
                "additionalProperties": False,
            },
        },
    }
