"""分支小模型（N114）：按题型选更窄的确定性子管线，失败自动回退完整管线。

这里的「小模型」不是神经网络权重，而是**任务专用的确定性分支**：
- `judge`：只跑判定/结构检查（`_answer_once`），跳过快问、术语、元信息、双语等分支；
- `calc`：只跑数值层（可复算卡），不进入规则推理；
- `info`：只跑术语表 + 资料库原文检索；
- `meta`：只跑能力自述 / 系统元信息 / 规则说明；
- `en`：英文问句直接进双语兼容层（仍是同一条确定性内核）。

准确度约束（为什么「小」不等于「弱」）：
1. 每个分支先做**窄前置条件**；条件不满足，直接回退完整 `answer()`；
2. 分支结果若不像该分支的成品（例如 judge 只拿到拒答、info 没命中），也回退完整管线；
3. 回退在 trace 里如实写 `branch:used=fallback`，界面会显示「已回退完整管线」；
4. 多轮补格/追问由 `answer()` 外层正常处理；分支只负责当前这一句。

如实说明：这些分支减少的是**无关检查阶段**，不是量化压缩；速度收益以界面实测毫秒为准。
"""
from __future__ import annotations

import re
from typing import Any

from ..nlu.followup import _is_why as _is_why_like

#: 界面与 `/api/ask` 的模型分支清单。顺序即界面展示顺序。
BRANCHES: dict[str, dict[str, Any]] = {
    "auto": {
        "label": "自动路由（完整管线）",
        "short": "自动",
        "tag": "默认 · 最稳",
        "desc": "自动判断题型后走完整规则管线；不预设分支，适合混合问题与不确定怎么选时。",
        "examples": ["BC 区段容量 2，是否超容量？", "专著里交通语义表示语言的定义是什么"],
    },
    "judge": {
        "label": "判定小模型",
        "short": "判定",
        "tag": "更快 · 同精度",
        "desc": "只跑编译/结构检查/守门：容量、间隔、超速、拓扑、可达。若该问法需要同义归一或别的分支，自动回退完整管线，结论不变。",
        "examples": ["BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗", "T1 速度记为 30 km/h，限速 80，是否超速？"],
    },
    "calc": {
        "label": "计算小模型",
        "short": "计算",
        "tag": "更快 · 可复算",
        "desc": "只跑数值层与独立复算：行程时间、单位换算、占用窗重叠长度/容量峰值。不进入规则推理；不成品则回退。",
        "examples": ["120 km 跑 80 km/h 要多久", "T1 [0,8) 和 T2 [3,10) 重叠吗"],
    },
    "info": {
        "label": "术语·资料小模型",
        "short": "资料",
        "tag": "更快 · 原文可溯",
        "desc": "只查 80 条术语表与底层资料库（专著手册、5 部标准、两篇硕士论文、科技报告）；回答为逐字原文摘录，找不到则回退完整管线。",
        "examples": ["专著里交通语义表示语言的定义是什么", "科技报告的创新点是什么", "什么是服务水平"],
    },
    "meta": {
        "label": "元信息小模型",
        "short": "元信息",
        "tag": "更快 · 只查系统自身",
        "desc": "只回答「这个系统自己」：能力清单、判定规则、条款出处、规模统计、怎么调用。问交通判定题时不抢，自动回退。",
        "examples": ["你能做什么", "超速怎么判", "谓词一共多少个"],
    },
    "en": {
        "label": "双语小模型",
        "short": "English",
        "tag": "更快 · 同内核",
        "desc": "English questions go through the bilingual adapter into the same deterministic kernel; unregistered phrasings say so rather than guessing.",
        "examples": ["BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?", "What is an occupancy window?"],
    },
}

MODEL_IDS = tuple(BRANCHES.keys())


def normalize_model(value: Any) -> str:
    """把请求里的 model 归一成合法分支 id；不认识的一律 auto（不报错、不猜）。"""
    v = str(value or "").strip().lower()
    return v if v in BRANCHES else "auto"


def _looks_judge(text: str) -> bool:
    if _is_why_like(text) or re.search(r"^(?:换成|改成|改成|去掉|再问|请问刚才|为什么呢|为什么)", text.strip()):
        return False
    return bool(re.search(
        r"超容量|容量.*(?:是否|超|够|能放|最多)|超速|限速|最小间隔|满足间隔|间隔|可达|拓扑|必须停靠|"
        r"正线|冲突|区段容量|占用窗", text))


def _looks_calc(text: str) -> bool:
    if _is_why_like(text):
        return False
    if re.search(r"超容量|超速|限速|最小间隔|满足间隔|可达|拓扑|必须停靠", text):
        return False
    return bool(re.search(r"多久|行程时间|要多久|多少分钟|多少小时|换算|km/h|m/s|公里|千米|重叠|重叠长度|长度", text)
                and re.search(r"\d", text))


def _looks_meta(text: str) -> bool:
    t = text.strip().lower()
    return bool(re.search(
        r"你是谁|你是什么|你能|你会|可以做|干什么|做什么|怎么用|如何使用|如何使用|规则是什么|怎么判|"
        r"判定规则|统计口径|条款出处|哪一条|契约|schema|字段|接口|怎么调用|api|数据来源|数据哪来|"
        r"规模|多少条|多少个|总数|词表|术语表|谓词|部署|私有化|离线|开源|许可|license|"
        r"模型里存|存了什么|知识库|输入格式|请求字段|响应字段|会话|并发|ttl|"
        r"片段.*编号|向量|embedding|中英文|双语|通用大模型|分支模型|model", t))


def _fallback(selected: str, reason: str) -> tuple[None, dict]:
    return None, {"selected": selected, "used": "fallback", "label": BRANCHES[selected]["label"],
                  "fallback": reason}


def try_branch(text: str, model: str | None, *, store=None, rules=None, ontology=None,
               as_of: float | None = None, agent: str | None = None,
               allow_repair: bool = True):
    """尝试按所选分支作答。返回 `(Answer|None, info)`；None 表示回退完整管线。"""
    branch = normalize_model(model)
    if branch == "auto":
        return None, {"selected": "auto", "used": "auto", "label": BRANCHES["auto"]["label"],
                      "fallback": None}
    from .lang import is_english
    english = is_english(text)

    # 任何分支遇到英文且不是 en：交给完整管线（里面有双语层），避免分支误吃英文。
    if english and branch != "en":
        return _fallback(branch, "英文问句交给双语/完整管线")
    if branch == "en":
        if not english:
            return _fallback(branch, "不是英文问句")
        from . import bilingual as _bi
        ans = _bi.answer_english(text, store=store, rules=rules, ontology=ontology,
                                 as_of=as_of, agent=agent, allow_repair=allow_repair)
        return ans, {"selected": "en", "used": "en", "label": BRANCHES["en"]["label"], "fallback": None}

    if branch == "judge":
        if not _looks_judge(text) or not re.search(r"\d|\[", text):
            return _fallback(branch, "不像容量/间隔/超速/拓扑判定题")
        from ..explain.answer import _answer_once
        ans = _answer_once(text, store=store, rules=rules, ontology=ontology,
                           as_of=as_of, agent=agent, allow_repair=allow_repair)
        good = ans.action == "explain" and ans.mode != "compute"
        # 澄清/拒答不进小分支：同义归一、简写窗补全、跨轮补格都可能把它救回来；
        # 为了「小模型不降准确度」，一律回退完整管线再给最终答复。
        if not good:
            return _fallback(branch, "判定分支未直接得出结论，回退完整管线保准确")
        return ans, {"selected": "judge", "used": "judge", "label": BRANCHES["judge"]["label"], "fallback": None}

    if branch == "calc":
        if not _looks_calc(text):
            return _fallback(branch, "不像纯数值/复算题")
        from ..explain.answer import _answer_once
        ans = _answer_once(text, store=store, rules=rules, ontology=ontology,
                           as_of=as_of, agent=agent, allow_repair=allow_repair)
        good = ans.mode == "compute" or ans.route == "numeric"
        if not good:
            return _fallback(branch, "数值层未给出可复算卡，回退完整管线")
        return ans, {"selected": "calc", "used": "calc", "label": BRANCHES["calc"]["label"], "fallback": None}

    if branch == "info":
        from . import material as _material
        # 显式点名「专著/标准/论文/报告」时，原文摘录优先于术语表（用户要的是出处原文）
        if _material.looks_material_question(text):
            got = _material.answer_material(text)
            if got is not None:
                return got, {"selected": "info", "used": "info", "label": BRANCHES["info"]["label"],
                             "fallback": None}
        from . import answer_definition as _define
        defined = _define(text)
        if defined is not None and not (getattr(defined, "action", None) == "refuse"
                                        and "no_term" in (getattr(defined, "codes", ()) or ())):
            return defined, {"selected": "info", "used": "info", "label": BRANCHES["info"]["label"],
                             "fallback": None}
        if not _material.looks_formal(text):
            got = _material.answer_material(text, strict=not _material.looks_material_cue(text))
            if got is not None:
                return got, {"selected": "info", "used": "info", "label": BRANCHES["info"]["label"],
                             "fallback": None}
        return _fallback(branch, "术语表与资料库都未命中，回退完整管线")

    if branch == "meta":
        if not _looks_meta(text):
            return _fallback(branch, "不像系统元信息/能力问法")
        from . import answer_capability as _cap
        cap = _cap(text)
        if cap is not None:
            return cap, {"selected": "meta", "used": "meta", "label": BRANCHES["meta"]["label"],
                         "fallback": None}
        from .product_faq import answer_product_faq as _faq
        faq = _faq(text)
        if faq is not None:
            return faq, {"selected": "meta", "used": "meta", "label": BRANCHES["meta"]["label"],
                         "fallback": None}
        from . import answer_meta as _meta
        meta_ans = _meta(text)
        if meta_ans is not None:
            return meta_ans, {"selected": "meta", "used": "meta", "label": BRANCHES["meta"]["label"],
                              "fallback": None}
        return _fallback(branch, "元信息分支未命中，回退完整管线")

    return _fallback(branch, "未知分支")


def model_info_from_trace(trace, requested: str | None = None) -> dict:
    """从答案 trace 中还原本次实际用了哪个分支（给界面/管线视图用）。"""
    tr = [str(x) for x in (trace or ())]
    sel = None
    used = None
    fallback = None
    for x in tr:
        if x.startswith("branch:selected="):
            sel = x.split("=", 1)[1]
        elif x.startswith("branch:used="):
            used = x.split("=", 1)[1]
        elif x.startswith("branch:fallback="):
            fallback = x.split("=", 1)[1]
    if sel is None:
        sel = normalize_model(requested)
    if used is None:
        used = "auto" if sel == "auto" else "fallback"
    if fallback is None and sel not in ("auto",) and used == "fallback":
        fallback = "未记录原因"
    item = BRANCHES.get(sel) or BRANCHES["auto"]
    item_used = BRANCHES.get(used) or BRANCHES["auto"]
    used_label = "完整管线（回退）" if used == "fallback" else item_used["label"]
    return {
        "selected": sel,
        "used": used,
        "label": item["label"],
        "used_label": used_label,
        "fallback": fallback,
        "saved_stages": bool(used == sel and sel != "auto"),
    }


def answer_with_model(full, text: str, *, store=None, rules=None, ontology=None,
                      as_of: float | None = None, agent: str | None = None,
                      allow_repair: bool = True, paraphrase: bool = True,
                      shorthand_windows: bool = True, model: str | None = None):
    """N114 对外入口的分支包装：`full` 是完整规则管线 `_answer_full`。

    - `model=None`：与旧行为完全一致（trace 不追加 branch 记录）；
    - `auto`：走完整管线，只追加 branch 记录供界面展示；
    - 指定分支：先走窄分支，不成品/命中诚信边界则回退完整管线，并如实记录原因。
    无论走哪条，答案都来自同一套确定性内核，不产生第二套结论。
    """
    from dataclasses import replace as _dc_replace

    kw = dict(store=store, rules=rules, ontology=ontology, as_of=as_of,
              agent=agent, allow_repair=allow_repair)
    if model is None:
        return full(text, paraphrase=paraphrase, shorthand_windows=shorthand_windows, **kw)
    branch = normalize_model(model)
    if branch == "auto":
        ans = full(text, paraphrase=paraphrase, shorthand_windows=shorthand_windows, **kw)
        return _dc_replace(ans, trace=tuple(ans.trace) + ("branch:selected=auto", "branch:used=auto"))

    from .integrity import looks_fabrication_request
    if looks_fabrication_request(text):
        ans = full(text, paraphrase=paraphrase, shorthand_windows=shorthand_windows, **kw)
        return _dc_replace(ans, trace=tuple(ans.trace) + (
            f"branch:selected={branch}", "branch:used=fallback",
            "branch:fallback=诚信边界优先，回退完整管线"))

    b_ans, info = try_branch(text, branch, **kw)
    if b_ans is not None:
        tr = tuple(b_ans.trace) + (f"branch:selected={branch}", f"branch:used={info.get('used', branch)}")
        return _dc_replace(b_ans, trace=tr)

    ans = full(text, paraphrase=paraphrase, shorthand_windows=shorthand_windows, **kw)
    reason = str(info.get("fallback") or "分支未命中").replace("\n", " ")
    return _dc_replace(ans, trace=tuple(ans.trace) + (
        f"branch:selected={branch}", "branch:used=fallback", f"branch:fallback={reason}"))


__all__ = ["BRANCHES", "MODEL_IDS", "normalize_model", "try_branch", "model_info_from_trace", "answer_with_model"]