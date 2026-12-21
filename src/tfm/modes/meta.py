"""N80（D-95）：元信息模式——用户问「这个系统自己」的时候，不许答「我没读准」。

## 12 人试用的原话

模拟 12 位用户（3 教师 / 3 学生 / 3 无关 / 3 企业）各问 3 题，36 题里有 11 题被回成
「这句我没读准，不敢按默认口径答」。逐条看，它们**都不是交通判断题**，而是问系统自己：

    教师：Occupancy 是哪个条款定义的
    学生：怎么调用你的接口
    记者：你们的数据从哪来 / 有多少条标准条款
    企业：你的接口返回什么字段 / schema 版本是多少 / 能不能私有化部署

这些答案系统**本来就知道**——条款在 `bench/standards/*.jsonl` 里、契约字段在
`llm/contract.py` 里、入口在 `tfm.serve` 里、部署是纯本地无外网。答不出来不是能力不够，
是**没做这个出口**：以前只有「释义 / 自述 / 转交 / 判定 / 计算」五个出口，
问"你自己"的话全落进最后那个兜底的拒答，而兜底那句「我没读准」还把责任推给了用户的表达。

## 六类元问题

| 类别 | 典型问法 | 数字从哪来 |
|---|---|---|
| `clause_of_pred` | Occupancy 是哪个条款定义的 | 逐条读 `bench/standards/*.jsonl` |
| `schema` | 接口返回什么字段 / schema 版本 | `llm/contract.py` 的 `SCHEMA_VERSION` 与真实字段 |
| `api` | 怎么调用你的接口 | 入口函数与一行 JSONL 示例 |
| `corpus` | 数据从哪来 / 依据什么标准 | 文件路径 + 条数（现场数） |
| `scale` | 有多少条标准条款 / 几道题 | 现场数，不写死 |
| `deploy` | 能不能私有化部署 / 要联网吗 | 依赖表为空这件事（`pyproject` 的 `dependencies = []`） |

## 两条硬规则

1. **数字必须现场数**。写死「53 条」的东西，改一次数据就变成假话；这类"自述型谎言"在
   评测系统里最致命——用户拿它去写报告。
2. **说过的话要能被查**。`scale` 答「53 条」时必须同时给出文件路径，让用户自己能数一遍。
"""

from __future__ import annotations

import re

from . import calc_rules, judge_rules

#: 触发词。长的在前，避免「条款」被「条」这种短词先吃掉。
CUES = tuple(sorted({
    "条款号", "哪个条款", "哪条", "条款定义", "第几条", "出处", "依据哪个标准",
    "schema", "字段", "接口", "怎么调用", "怎么接", "api", "API", "返回什么",
    "json", "JSON", "返回 json", "返回 JSON",
    "数据从哪", "数据来源", "语料", "依据什么", "什么标准", "标准是哪个",
    "标准是哪本", "哪本标准", "哪本规范", "标准名称", "有原文", "原文在哪", "原文是什么",
    "标准原文", "源文件",
    "多少条", "几道题", "多少个谓词", "谓词有多少", "谓词一共多少个", "谓词总共多少个",
    "一共有多少个谓词", "总共有多少个谓词", "谓词总数", "多少个术语", "多少术语",
    "有多少个术语", "多少道题", "有多少道题", "多少题", "题库有多少", "多少样本",
    "规模", "统计口径", "统计",
    "对齐", "怎么对齐", "对齐了多少", "谓词和标准",
    "重叠", "会不会冲", "会怎样", "算拥堵", "算不算拥堵",
    "私有化", "内网", "离线", "要联网", "部署", "依赖",
    "安全吗", "安全么", "安全不", "会泄露", "泄露数据", "数据泄露", "隐私",
    "会保存我的聊天吗", "保存聊天", "保存我的聊天", "聊天记录", "对话记录", "会保存对话",
    "联网更新", "自动更新", "能更新吗", "更新吗",
    "商用", "商业化", "合规风险", "版权", "知识产权",
    "怎么用", "怎么使用", "如何使用", "使用指南", "用户指南", "使用说明", "怎么操作", "上手", "help", "帮助",
    "引用格式", "怎么引用", "如何引用", "引用模板", "怎么标注", "如何标注", "citation",
    # N105：四类判定的规则说明（词表与文案独立在 judge_rules.py，只讲规则不替用户补数值）
    *judge_rules.CUES_ZH,
    *calc_rules.CUES_ZH,
    "能出图", "出图", "画图", "生成图", "图表", "可视化",
    "行程时间怎么算", "平均速度怎么算", "怎么算行程时间", "怎么算平均速度", "计算公式", "公式是什么",
    "可靠吗", "可信吗", "准不准", "准确吗", "会不会错", "有幻觉", "幻觉",
    "怎么来的", "谁做的", "谁开发的", "项目背景", "来历",
    "你好", "您好", "谢谢", "感谢", "再见", "拜拜", "回头见", "回见", "下次见", "晚安",
    "早上好", "上午好", "下午好", "晚上好", "早安",
    "批量", "http", "HTTP", "开源", "许可证", "许可", "license", "LICENSE",
}, key=len, reverse=True))

#: ASCII 触发词大小写都认（「有 API 吗」「返回 JSON 吗」不能因大小写落空）。
_CUES_LOW = tuple(c.lower() for c in CUES if c.isascii())


def _hits(text: str, cues) -> bool:
    """中文按子串、ASCII 忽略大小写；只用于词表，不是语义理解。"""
    tl = text.lower()
    return any((c in text) or (c.isascii() and c.lower() in tl) for c in cues)

#: 谓词名的形状：驼峰或下划线英文标识符。用它来判断「是不是在问某个谓词的出处」。
_PRED = re.compile(r"\b([A-Z][A-Za-z0-9]{2,}|[a-z][a-z0-9_]{2,})\b")

#: 只要句子里有数字或 `[`，就不是问系统自己——那是问题目（与 N74/N76/N77 同一条护栏）。
_NUM = re.compile(r"\d|\[")

#: N103：唯一允许带数字进元信息的窄口——「有没有标准说最小间隔 2 分钟」这类问标准依据的句子。
#: 不是放开数字护栏：必须同时出现标准词 + 追问依据词 + 数值主题，且不带占用窗 `[`。
_STD_WORDS = ("国标", "国家标准", "标准", "规范", "条文", "条款", "T/ITS", "0293")
_STD_CLAIM_CUES = ("有没有", "有哪", "哪条", "哪本", "是不是", "是否", "规定", "要求",
                   "写着", "写了", "提到", "写有", "怎么说", "说了", "说", "多少", "是多少", "数值")
_STD_TOPICS = ("最小间隔", "间隔", "容量", "限速", "速度", "阈值", "分钟")


def _looks_standard_claim(text: str) -> bool:
    t = (text or "").strip()
    if not t or "[" in t or "]" in t:
        return False
    if not any(w in t for w in _STD_WORDS):
        return False
    if not any(c in t for c in _STD_CLAIM_CUES):
        return False
    return any(k in t for k in _STD_TOPICS)


#: N110：带数字的「规则问法」窄口——如 `最小间隔 3 分钟怎么判` / `容量 2 怎么判`。
#: 它问的是规则本身（3 分钟/2 列只是例子/阈值），不是拿具体占用窗让人下结论；
#: 条件收紧：必须是规则问法 + 四类主题 + 不带问号/吗/是否/占用窗/车次/区段字母。
_RULE_HOWTO_CUES = ("怎么判", "如何判", "怎么判断", "如何判断", "判定规则", "规则是什么")
_RULE_JUDGEMENT_MARKS = ("吗", "？", "?", "是否", "会不会", "行吗", "对吧", "[", "]")


def _looks_rule_howto(text: str) -> bool:
    t = (text or "").strip()
    if not t or not _NUM.search(t):
        return False
    if not any(c in t for c in _RULE_HOWTO_CUES):
        return False
    if any(c in t for c in _RULE_JUDGEMENT_MARKS):
        return False
    if re.search(r"T\d+|[A-Za-z]{2,}", t):
        return False
    return judge_rules.topic_zh(t) is not None


def _answer_standard_claim(text: str, c: dict) -> str:
    """问「标准/国标有没有规定某个数值」：只查本地条款库并如实说查不到，不编条款号。"""
    rows = _standards()
    if any(k in text for k in ("最小间隔", "间隔", "分钟", "headway", "gap")):
        topic = "最小间隔的分钟数值"
        hits = [r for r in rows
                if any(k in (str(r.get("text")) + str(r.get("desc")) + str(r.get("pred")))
                       for k in ("最小间隔", "间隔", "分钟", "headway", "gap"))]
    elif "容量" in text:
        topic = "区段容量的数值阈值"
        hits = [r for r in rows
                if "容量" in (str(r.get("text")) + str(r.get("desc")))]
    else:
        topic = "该数值阈值"
        hits = []
    if hits:
        found = "；".join(f"条款 {r.get('clause')} {r.get('pred')}：{str(r.get('text'))[:60]}"
                         for r in hits[:3])
        body = f"本地条款库有 {len(hits)} 条与「{topic}」字样相关的条目：{found}。"
        body += ("其中 `HasTrainCapacity`（6.2）定义的是「列车容量」，不是区段容量阈值或最小间隔数值。"
                 if "容量" in text else "")
    else:
        body = (f"逐条查了本地保存并抽取的 T/ITS 0293 铁路部分（{len(rows)} 条），"
                f"没有出现与「{topic}」相关的数值规定，不能替你造一条国标条款或数值。")
    return (
        "这个不能按题面直接说「有」或「没有」到整本国标；只就本系统能核的范围如实说：\n"
        f"    · {body}\n"
        "    · 本系统判定用的最小间隔/容量阈值是你题面给的数（或项目操作性定义，Grade P），不是标准规定的国标值；"
        "所以题面里「国标说某个固定数值」这类说法，在本条款库里找不到依据。\n"
        "    · 如果你想判某个阈值满不满足，请把区段、阈值和占用窗写全，例如："
        "`BC 区段最小间隔 3 分钟，T1 [0,3)，T2 [6,8)，是否满足最小间隔`。\n"
        "    · 原文在 `docs/_sources/T_ITS 0293*.txt`，抽取表在 `bench/standards/its0293_1_rail.jsonl`，可逐行核对；"
        "其他标准或别的部分本系统没收录，不替它们下结论。"
    )


def _standards() -> list[dict]:
    """读标准条目。读不到就返回空表——宁可说"查不到"，也不编条款号。"""
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    d = root / "bench" / "standards"
    rows: list[dict] = []
    if not d.is_dir():
        return rows
    for f in sorted(d.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows


def _alignment() -> list[dict]:
    """读对齐台账。台账里的 `local` 才是系统真正在用的谓词全集。"""
    import json
    from pathlib import Path

    p = Path(__file__).resolve().parents[3] / "bench" / "standards" / "alignment.json"
    if not p.is_file():
        return []
    try:
        return list(json.loads(p.read_text(encoding="utf-8")).get("entries") or [])
    except Exception:
        return []


def _pred_in(text: str) -> str | None:
    """句子里出现的谓词名。只认台账/条款库里真有的，避免把普通英文当谓词。"""
    known = {str(r.get("local") or "") for r in _alignment()}
    known |= {str(r.get("pred") or "") for r in _standards()}
    for m in _PRED.finditer(text or ""):
        name = m.group(1)
        if name in known:
            return name
    return None


def _counts() -> dict:
    from ..bench.verifiable import CASES  # noqa: PLC0415
    from . import terms  # noqa: PLC0415

    return {
        "clauses": len(_standards()),
        "terms": len(terms.load()),
        "terms_std": sum(1 for t in terms.load() if t.kind != "project"),
        "cases": len(CASES),
        "families": len({str(c.get("family")) for c in CASES}),
        "predicates": len(_alignment()),
    }


def _answer_clause(pred: str) -> str:
    """两类答案：标准里有（给条款/行号/原文），标准里没有（如实说自造）。"""
    std = [r for r in _standards() if str(r.get("pred")) == pred]
    if std:
        r = std[0]
        return (
            f"`{pred}` 出自 {r.get('source')} 第 {r.get('clause')} 条，原文在源文件第 {r.get('line')} 行：\n"
            f"    {r.get('text')}\n"
            f"中文说明：{r.get('desc')}；元数 {r.get('arity')}，参数 {'、'.join(r.get('args') or [])}。\n"
            "（`bench/standards/` 里可直接核到这一行，不用信我。）"
        )

    led = [e for e in _alignment() if str(e.get("local")) == pred]
    if not led:
        return (f"`{pred}` 在条款库和对齐台账里都查不到——要么拼写不同，要么它不是本系统的谓词。"
                "本系统只认台账里登记过的名字，不认识的一律当「未定义」，不猜。")
    e = led[0]
    verdict = {"absent": "标准里没有对应谓词（absent），是本系统自造的",
               "rename": "标准里有等价谓词，只是改了名字（rename）",
               "partial": "标准里有相关谓词，但主体或语义不完全一致（partial）",
               "same": "与标准同名同元数（same）"}.get(str(e.get("verdict")), str(e.get("verdict")))
    body = (f"`{pred}`（元数 {e.get('arity')}）在标准里查不到条款号——{verdict}。\n")
    if e.get("standard"):
        body += f"    对应标准谓词：`{e.get('standard')}`，条款 {e.get('clause')}"
        body += f"，源文件第 {e.get('line')} 行。\n" if e.get("line") else "。\n"
    if e.get("evidence"):
        body += f"    台账里记的依据：{e.get('evidence')}\n"
    if e.get("note"):
        body += f"    为什么要造它：{e.get('note')}\n"
    body += ("    出处：`bench/standards/alignment.json` 的 entries 里这一条，"
             "台账要求每行都有依据行号，所以「自造」这件事本身是可查的。")
    return body


def _answer_schema() -> str:
    from ..llm import contract  # noqa: PLC0415

    fields = contract.FIELDS if hasattr(contract, "FIELDS") else None
    ver = contract.SCHEMA_VERSION
    head = f"契约版本 `{ver}`。一行回答的顶层字段："
    if fields:
        body = "、".join(f"`{f}`" for f in fields)
    else:
        body = ("`schema_version` `question` `action` `verdict` `answer` `check` `codes` "
                "`clarify` `caveats` `route` `trace` `mode` `grade` `compute` `handoff`")
    return (head + "\n    " + body +
            "\n字段集合是契约：加字段就升版本号，删字段不行。`mode` 说明这句走的是哪个出口，"
            "`grade` 是答案等级（A 照抄原文 / P 项目自述 / B 可复算 / D 只说不做）。")


def _answer_api() -> str:
    return (
        "三个入口，都不需要联网：\n"
        "    1) 命令行一问一答：`python -m tools.ask \"BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗\"`\n"
        "    2) JSONL 批处理（可带 `session` 多轮）：`python -m tfm.serve --in req.jsonl`，"
        "一行请求一行响应，坏输入出错误码不出异常\n"
        "       请求：`{\"id\":\"q1\",\"question\":\"...\",\"session\":\"s1\","
        "\"facts\":[\"Capacity(Section_BC, 2)\"]}`；响应是严格 JSON（不输出 NaN/Infinity），字段见 schema。\n"
        "    3) 本机 HTTP 接口（网页「问一句」用）：`python -m tfm.serve.http --port 8765`；"
        "`GET /api/health` 探活、`POST /api/ask` 提问（JSON 带 question / session / facts），"
        "`GET /` 打开网页。只绑 127.0.0.1，不对外网开放。\n"
        "没有图片/图表导出接口，也不接受文件上传：返回的是 JSON 与文字。"
    )


def _answer_license() -> str:
    """开源/许可证：以仓库根目录有没有 LICENSE 现场为准，不替作者表态。"""
    from pathlib import Path  # noqa: PLC0415

    root = Path(__file__).resolve().parents[3]
    found = sorted(p.name for p in root.glob("LICENSE*")) + sorted(p.name for p in root.glob("COPYING*"))
    if found:
        return (f"仓库根目录下有 `{found[0]}`，许可条款以该文件原文为准（现场看到的文件：{'、'.join(found)}）。")
    return (
        "现场在仓库根目录没有找到 `LICENSE` / `COPYING` 文件——所以严格说，本仓库目前没有声明开源许可证。\n"
        "    它已公开在 GitHub（confidentLYH/tfm-kb），但「公开可见」不等于「授予复用许可」；\n"
        "    要复用代码或内容，请先联系仓库所有者取得许可，或以仓库补上的 LICENSE 为准。\n"
        "    商业使用、合规风险与版权归属属于法律判断：未声明许可时不要默认可以商用，"
        "本系统不提供法律意见，也不会替作者给你打包票。"
    )


def _answer_corpus(c: dict) -> str:
    return (
        "四类本地文件，都是纯文本、可直接用记事本打开核对：\n"
        f"    · 标准条款 `bench/standards/*.jsonl` —— {c['clauses']} 条，逐条带条款号与源文件行号\n"
        f"    · 术语表 `data/terms/terms.jsonl` —— {c['terms']} 条（{c['terms_std']} 条标准原文 + "
        f"{c['terms'] - c['terms_std']} 条项目定义）\n"
        f"    · 题库 `bench/verifiable` —— {c['cases']} 题 / {c['families']} 族，含标准答案与拒判标注\n"
        "    · 冻结样本 `bench/samples/` —— 输入 + 金标，用来回归\n"
        "没有爬网页、没有训练语料、不调外部模型：知识就在这些表里。"
    )


def _answer_alignment() -> str:
    led = _alignment()
    if not led:
        return "对齐台账 `bench/standards/alignment.json` 读不到，这条我没法答。"
    tally: dict[str, int] = {}
    for e in led:
        tally[str(e.get("verdict"))] = tally.get(str(e.get("verdict")), 0) + 1
    cn = {"same": "同名同元数", "rename": "改名对齐", "partial": "部分对齐", "absent": "标准无对应（自造）"}
    parts = "、".join(f"{cn.get(k, k)} {v} 条" for k, v in sorted(tally.items(), key=lambda kv: -kv[1]))
    return (
        f"逐条对，不按「像不像」拍脑袋：本地 {len(led)} 个在用谓词，{parts}。\n"
        "    台账每条四件事：本地名 / 标准名（没有就 null）/ 条款号 + 源文件行号 / 判定 + 依据。\n"
        "    判定只有四种：same（同名同元数）、rename（标准有等价词，改个名即对齐）、"
        "partial（有关联但主体或语义不同，不能直接等同）、absent（标准确无，属自造，必须写为什么造）。\n"
        "    absent 不隐藏：谁问都能看到哪几条不是标准词——`bench/standards/alignment.json` 直接翻。"
    )


def _answer_overlap_rule() -> str:
    return (
        "分两种情况，系统给的结论不一样——区别只在「是不是同一列车」：\n"
        "    · 同一列车自己两段窗重叠：判 `CONFLICT`。理由是一列车不可能同时占区段内两处，"
        "这是**数据自相矛盾**，不是容量不够（`check/contacts.py` 的 same_train 分支）。\n"
        "    · 两列车窗重叠：正常进容量与间隔判定（峰值是否超 `Capacity`、间隔是否小于阈值）。\n"
        "    · 端点相接不算重叠：占用窗左闭右开，`T1 [0,8)` 与 `T2 [8,10)` 在 8 这一点相接，"
        "该点不属于 T1，所以不重叠。\n"
        "想让我直接判，请把两段窗写出来，例如：`T1 [0,8) 和 T2 [8,10) 重叠吗`——"
        "这类题会给可复算卡（重叠了多久、端点怎么算）。"
    )


def _answer_not_judged(word: str) -> str:
    """「这算 X 吗」——X 是本系统明说不判的东西（术语表里的负条目）。"""
    from . import terms as _terms  # noqa: PLC0415

    t = _terms.lookup(word)
    d = getattr(t, "definition", None)
    head = f"「这算不算{word}」我给不出结论——本系统不判{word}。\n"
    if d:
        head += f"    术语表里的口径：{d}\n"
    return head + (
        "能判的是它的上游事实：占用是否超容量、间隔是否够、数值是否对得上。\n"
        "    如果你要的是「拥堵结论」，得先有流量/密度/速度这类数据，那属于交通流评价，不在本系统范围内。\n"
        "    想让我判可核对的部分，可以这样问：`BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗`。"
    )


def _answer_scale(c: dict) -> str:
    return (
        f"现场数出来是这些：条款 {c['clauses']} 条、术语 {c['terms']} 条、"
        f"题库 {c['cases']} 题（{c['families']} 族）、谓词 {c['predicates']} 个（对齐台账 entries）。\n"
        "这些数字不是我背下来的——是从文件里数出来的，改一次数据它就跟着变。"
    )


def _answer_stat_caliber(c: dict) -> str:
    """N94：问「统计口径」是在问数据统计约定，不是在问术语「口径」的词义。

    本系统不携带分省观测数据，所以只把口径应包含的字段说清，不报假数字、不编表。
    """
    return (
        "「统计口径」指同一组交通量数字在什么约定下可比——本系统不携带分省观测数据，"
        "只能把口径应包含的字段说清，不能替你报某省的数字：\n"
        "    · 观测对象与空间范围：哪条路段/断面/收费站，分省还是全网，是否含重复断面\n"
        "    · 时间粒度与统计时段：5 分钟 / 15 分钟 / 小时 / 日 / 高峰小时，是否含节假日\n"
        "    · 计数规则：按车次还是列车，是否折合标准车（pcu），是否分方向/车型，缺失与异常值如何处理\n"
        "    · 单位：veh/h、pcu/h、列/h 等，以及原始单位到报告单位的换算规则\n"
        "    · 版本与来源：检测器 / 统计年鉴 / 平台导出，口径变更与修订记录\n"
        "本系统自己的口径：知识只在四类本地文件里（条款 / 术语 / 题库 / 冻结样本），"
        f"规模数字现场数出（条款 {c['clauses']} 条、术语 {c['terms']} 条、题库 {c['cases']} 题），"
        "不联网、不编表。\n"
        "要分省交通量观测数据：本系统不提供，会走数据请求交接单（如「各省交通量数据能给我吗」）；"
        "问本系统自己有什么数据可问「数据从哪来」。"
    )


def _answer_deploy() -> str:
    return (
        "可以私有化：纯 Python 标准库实现，`pyproject.toml` 里 `dependencies = []`，"
        "不调任何外部模型与外部 API。\n"
        "    数据不出内网：所有判定都在本机内存里做，网络只在你自己要发布网页时才用。\n"
        "    离线可用：断网也能跑（`python -m tfm.serve` 与桌面快捷方式都只读本地文件）。\n"
        "唯一的外部依赖是 Python 3.11+。"
    )


def _answer_standard_docs(c: dict) -> str:
    """标准是哪本 / 有原文吗：只列仓库里真有的文件与已抽取条数。"""
    from pathlib import Path  # noqa: PLC0415

    root = Path(__file__).resolve().parents[3]
    src = root / "docs" / "_sources"
    files = sorted(p.name for p in src.glob("T_ITS 0293*.txt")) if src.is_dir() else []
    docs = "\n".join(f"    · `docs/_sources/{name}`" for name in files) or "    （本地 `docs/_sources/` 里没找到 T_ITS 0293 原文）"
    return (
        "本系统依据的是本地保存的 T/ITS 0293 系列原文（不是网上转述）：\n" + docs + "\n"
        f"    已抽取成条款 JSONL 的目前是铁路部分 `bench/standards/its0293_1_rail.jsonl`，共 {c['clauses']} 条；"
        "每条带条款号、源文件行号和原句，可用「Occupancy 是哪个条款定义的」查单条。\n"
        "    原文是否覆盖/版权归属以原标准发布方为准；本系统只做本地引用与核对，不代替原文。"
    )


def _answer_security() -> str:
    return (
        "按当前代码与部署方式如实说：\n"
        "    · 本机接口只绑 127.0.0.1:8765、没有鉴权，只适合本机使用；不要把它直接暴露到公网或转发端口。\n"
        "    · 判定与计算都在本地完成，不调用外部模型/外部 API，不主动上传你的问题与文件；"
        "但网页若托管在 GitHub Pages，页面本身是公开的静态文件。\n"
        "    · 没有遥测、没有自动更新：代码与知识库更新要你自己拉取仓库并重启服务。\n"
        "    · 本系统不保存账号密码，也不读浏览器/桌面其他数据；会话只在当前服务进程内存里，重启即清。\n"
        "    它不是经过安全认证的产品，不能承诺「绝对安全」或合规背书；生产使用请自行加鉴权、HTTPS 与权限隔离。"
    )


def _answer_citation(c: dict) -> str:
    """N104：给可核对的最小引用写法；不编期刊/GB/T 7714 样式，数字现场取。"""
    n = len(_standards())
    return "\n".join([
        "本系统只给「可核对的最小引用写法」，不提供期刊/GB/T 7714 等排版样式：",
        "  1. 标准条款（A 级）：《自主式交通系统 交通语义表示语言 第1部分：通用定义》"
        "（T/ITS 0293.1—2025）第 6.1 条；需要核原文时附出处行号"
        "（如 docs/_sources/T_ITS 0293.1-2025 自主式交通系统 交通语义表示语言 第1部分：通用定义.txt）。",
        "  2. 本系统操作性定义（P 级）：标「本系统操作性定义（非标准条文）」，不要写成标准条款。",
        f"  3. 当前本地抽取 {n} 条铁路部分条款，均来自 T/ITS 0293.1；引用前请对照原文，"
        "其他部分未收录时不替它们补引用。",
    ])


def _answer_usage() -> str:
    return (
        "三种用法，选一种就行：\n"
        "    1) 网页问答（最直观）：先起本机服务 `python -m tfm.serve.http --port 8765`"
        "（或双击 `web_ask.cmd` / 桌面「基于TSRL大模型-网页问答」），浏览器打开 `http://127.0.0.1:8765/`，"
        "在「问一句」页签输入；右侧/顶部还有「使用指南」页签列出全部示例。\n"
        "    2) 命令行：`python tools\\ask.py \"BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗\"`，"
        "或 `python -m tfm.serve --in req.jsonl --out resp.jsonl` 做 JSONL 批处理。\n"
        "    3) 接自己的程序：`POST http://127.0.0.1:8765/api/ask`，JSON 带 question / session，返回 15 字段。\n"
        "    建议先问「你能干什么」看能力清单，再拿「使用指南」里的例句改数；答案里的结论、码和证据都可回查。"
    )


def _answer_visual() -> str:
    return (
        "没有生成图片/可视图表的接口或模型：本系统输出的是文字与严格 JSON（15 字段 + 可复算卡数据）。\n"
        "    网页本身是知识库控制台（表格 + 纯文本，概览/问一句/术语表/条款库/谓词与对齐/题库/转交/样本集/云端架构/使用指南），"
        "不会画折线图或示意图。\n"
        "    要把结果画成图，请拿 `/api/ask` 返回的 JSON 或 `web/data/*.json` 自己用图表库展示——"
        "本系统不冒充图像生成或可视化模型。"
    )


def _answer_reliability(c: dict) -> str:
    return (
        "分开看「能不能核」和「能覆盖多少」：\n"
        f"    · 可核：结论来自本地条款/题库与确定性检查或复算，回答带结论、码与证据；"
        f"当前题库 {c['cases']} 题（{c['families']} 族）把答案与拒判都纳入回归，但这是这组题的实测，不是能力上限。\n"
        "    · 有边界：术语里标准原文与项目操作性定义分 A/P 级；词表外说法如实说不会或未收录；"
        "不做预测、优化排图、实时状态与闲聊；不调用外部模型，因此不会生成看似流畅的虚构引用。\n"
        "    · 仍会错的地方：NLU 词表外说法、复杂多轮/跨题型、未穷举的输入边界；本系统没有第三方认证，"
        "也不替别处系统打包票。重要结论请点开条款原文/复算卡自己复核。"
    )


def _answer_origin() -> str:
    return (
        "这是一个研究/工程原型，不是训练出来的通用大模型：\n"
        "    · 以 TSRL（交通语义表示语言）为形式化语义接口，把交通条款、术语、题库与样本写成四张本地纯文本表；"
        "判定走确定性规则/检查器，数值题走独立复算，不调用外部模型。\n"
        "    · 迭代过程与每轮设计决策都在仓库：`docs/DEVELOPMENT_LOG.md`（逐轮 N0–N99）、"
        "`docs/PROJECT_ARCHITECTURE.md`、`docs/MODULE_ROADMAP.md`；使用与入口见 `README.md`。\n"
        "    · 它只覆盖可核对的一小块（容量 / 最小间隔 / 超速 / 拓扑连通与释义/计算/元信息），"
        "其余如实转交或不答，不冒充交通全领域模型。"
    )


def _answer_greeting(text: str) -> str:
    t = text.strip("。！!？?，, ")
    if any(k in t for k in ("谢谢", "感谢")):
        head = "不客气。"
    elif any(k in t for k in ("再见", "拜拜", "回头见", "回见", "下次见", "晚安")):
        head = "再见。"
    else:
        head = "你好。"
    return (head + "我是基于 TSRL 的交通领域可验证推理原型，不做闲聊或通用问答。\n"
            "    可以直接这样问：`什么是最小间隔`、`BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗`、"
            "`120 km 跑 80 km/h 要多久`，或问 `你能干什么` / `怎么用`。")


def looks_meta(text: str) -> bool:
    t = (text or "").strip()
    if not t:
        return False
    claim = _looks_standard_claim(t)
    howto = _looks_rule_howto(t)
    if _NUM.search(t) and not (claim or howto):
        return False
    if claim or howto:
        return True
    if _pred_in(t) and any(k in t for k in ("条款", "定义", "出处", "哪条", "哪来的")):
        return True
    return _hits(t, CUES)


def answer_meta(text: str):
    """能答就返回 `Answer`，否则 `None`。"""
    t = (text or "").strip()
    if not looks_meta(t):
        return None
    c = _counts()
    tl = t.lower()
    pred = _pred_in(t)
    if pred and any(k in t for k in ("条款", "定义", "出处", "哪条", "哪来的")):
        body, kind = _answer_clause(pred), "clause_of_pred"
    elif _looks_standard_claim(t):
        body, kind = _answer_standard_claim(t, c), "standard_claim"
    elif len(t) <= 10 and any(k in t for k in (
            "你好", "您好", "谢谢", "感谢", "再见", "拜拜", "回头见", "回见", "下次见", "晚安",
            "早上好", "上午好", "下午好", "晚上好", "早安")):
        body, kind = _answer_greeting(t), "greeting"
    elif "统计口径" in t:
        body, kind = _answer_stat_caliber(c), "stat_caliber"
    elif "重叠" in t:
        body, kind = _answer_overlap_rule(), "overlap_rule"
    elif any(k in t for k in ("拥堵", "晚点")) and any(k in t for k in ("算", "吗", "么")):
        body = _answer_not_judged("拥堵" if "拥堵" in t else "晚点")
        kind = "not_judged"
    elif any(k in t for k in ("安全吗", "安全么", "安全不", "会泄露", "泄露数据", "数据泄露",
                              "隐私", "会保存我的聊天吗", "保存聊天", "保存我的聊天",
                              "聊天记录", "对话记录", "会保存对话",
                              "联网更新", "自动更新", "能更新吗", "更新吗")):
        body, kind = _answer_security(), "security"
    elif any(k in t for k in ("开源", "许可证", "许可", "license", "商用", "商业化",
                              "合规风险", "版权", "知识产权")) or "license" in tl:
        body, kind = _answer_license(), "license"
    elif any(k in t for k in ("schema", "字段", "返回什么", "契约")) or "schema" in tl:
        body, kind = _answer_schema(), "schema"
    elif (any(k in t for k in ("怎么调用", "怎么接", "接口", "api", "调用", "批量", "json"))
          or "http" in tl or "json" in tl or "api" in tl):
        body, kind = _answer_api(), "api"
    elif any(k in t for k in ("能出图", "出图", "画图", "生成图", "图表", "可视化")):
        body, kind = _answer_visual(), "visual"
    elif (any(k in t for k in ("引用格式", "怎么引用", "如何引用", "引用模板", "怎么标注", "如何标注"))
          or "citation" in tl):
        body, kind = _answer_citation(c), "citation"
    elif judge_rules.topic_zh(t) is not None:
        body, kind = judge_rules.answer_zh(judge_rules.topic_zh(t)), "judge_rule"
    elif any(k in t for k in ("怎么用", "怎么使用", "如何使用", "使用指南", "用户指南",
                              "使用说明", "怎么操作", "上手", "help", "帮助")):
        body, kind = _answer_usage(), "usage"
    elif any(k in t for k in ("标准是哪本", "哪本标准", "哪本规范", "标准名称", "有原文",
                              "原文在哪", "原文是什么", "标准原文", "源文件")):
        body, kind = _answer_standard_docs(c), "standard_docs"
    elif any(k in t for k in ("私有化", "内网", "离线", "要联网", "部署", "依赖")):
        body, kind = _answer_deploy(), "deploy"
    elif any(k in t for k in ("对齐", "谓词和标准")):
        body, kind = _answer_alignment(), "alignment"
    elif calc_rules.looks_formula_zh(t):
        body, kind = calc_rules.formula_zh(t), "formula"
    elif any(k in t for k in ("多少条", "几道题", "多少个谓词", "谓词有多少", "谓词一共多少个",
                              "谓词总共多少个", "一共有多少个谓词", "总共有多少个谓词", "谓词总数",
                              "多少个术语", "多少术语", "有多少个术语", "多少道题", "有多少道题",
                              "多少题", "题库有多少", "多少样本", "规模", "统计")):
        body, kind = _answer_scale(c), "scale"
    elif any(k in t for k in ("可靠吗", "可信吗", "准不准", "准确吗", "会不会错", "有幻觉", "幻觉")):
        body, kind = _answer_reliability(c), "reliability"
    elif any(k in t for k in ("怎么来的", "谁做的", "谁开发的", "项目背景", "来历")):
        body, kind = _answer_origin(), "origin"
    else:
        body, kind = _answer_corpus(c), "corpus"

    from ..explain.answer import Answer  # 延迟 import 防循环

    return Answer(
        "explain", body, None, None, (), (), "meta", 0,
        (f"meta:kind={kind}",), {"meta": {"kind": kind}}, (),
        "meta", "P",
    )
