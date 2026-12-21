"""N115：产品/部署/API/资料库 FAQ 的确定性出口。

第 15 轮多角色试用里，企业用户、数据工程师和测试人员的问题不是交通判定，而是
「支持哪些输入格式」「会话多久过期」「资料怎么检索」「分支模型怎么选」。这些答案
都能从当前代码与派生数据中现场取得，因此这里不调用生成模型，也不写宣传性承诺。

与 `meta.py` 的分工：`meta.py` 回答 N80 已登记的条款/契约/部署问题；本模块只补
N115 暴露的产品化问法。命中条件保持窄而明确，带占用窗的判定题一律不接管。
"""

from __future__ import annotations

import re

from ..knowledge.materials import source_stats

_FORMAL_WINDOW = re.compile(r"T\d+\s*(?:占用|占)?\s*[\[(]\s*\d", re.I)
_FORMAL_JUDGE = re.compile(r"(?:超容量|超速|最小间隔|是否满足|可达吗|能到.*吗).*[\d\[]")


def _has_formal_judgement(text: str) -> bool:
    t = text or ""
    return "[" in t or _FORMAL_WINDOW.search(t) is not None or bool(_FORMAL_JUDGE.search(t))


def _api_fields() -> str:
    try:
        from ..llm.contract import FIELDS  # noqa: PLC0415
        fields = "、".join(f"`{f}`" for f in FIELDS)
    except Exception:  # pragma: no cover - 契约常量存在时不会走这里
        fields = "answer/action/verdict/codes/mode/grade/trace 等 15 个固定字段"
    return (
        "HTTP 接口为 `POST /api/ask`，请求体是 JSON：`question` 必填，"
        "可选 `session`、`facts`、`model`、`explain`、`id`。\n"
        f"    · 成功时 `response` 内固定 15 个字段：{fields}。\n"
        "    · `explain:true` 时外层另给 `pipeline`，展示「自然语言→TSRL/数值/检索表示→"
        "推理或复算→自然语言」四段；`session` 外层给轮次、等待槽位和承接后的完整问句。\n"
        "    · `GET /api/health` 探活，`GET /api/materials?q=...` 检索资料库，"
        "`GET /data/materials.json` 取静态全文包。"
    )


def _models() -> str:
    from .branches import BRANCHES  # noqa: PLC0415

    lines = ["分支小模型是闭集的确定性窄管线，不是另一个生成式大模型；选错会自动回退完整管线："]
    for mid, item in BRANCHES.items():
        lines.append(f"    · `{mid}`：{item['desc']}")
    lines.append("界面上点卡片只选择分支；回答 trace 会记录 `branch:selected`、"
                 "`branch:used` 或 `branch:fallback=原因`，可核对是否发生回退。")
    return "\n".join(lines)


def _session() -> str:
    from ..serve.session import DEFAULT_MAX_SESSIONS, DEFAULT_TTL_SECONDS  # noqa: PLC0415

    return (
        f"会话状态只存在当前服务进程内存中：默认空闲 {DEFAULT_TTL_SECONDS // 60} 分钟过期，"
        f"最多保留 {DEFAULT_MAX_SESSIONS} 个会话，超出后按最久未使用淘汰；重启服务即清空。\n"
        "    · 同一 `session` 可多轮补格；点「新会话」或更换 session id 会隔离上下文。\n"
        "    · 过期或淘汰后再次使用同一 id，会按新会话开始，并在响应的 `session.reset` 中说明原因。\n"
        "    · 系统没有账号体系，也不把聊天写入数据库；不要把它当作持久化工单系统。"
    )


def _materials() -> str:
    s = source_stats()
    return (
        f"资料库当前有 {s['n_sources']} 份来源、{s['n_chunks']} 个可追溯片段，"
        "覆盖专著、T/ITS 0293.1–.5、两篇硕士论文和科技报告。\n"
        "    · 片段 id 形如 `book_tsrl-0018`、`std_0293_4-0002`、`report_tech-0031`，"
        "同时记录来源、章节、序号和原文。\n"
        "    · 检索是本地确定性的中英文 n-gram、术语别名和来源加权，不是向量数据库，"
        "也不调用外部 embedding/生成模型；低于阈值时不硬凑答案。\n"
        "    · 资料回答只摘录命中原文并标注出处；判定题仍走容量/间隔/超速/拓扑/数值管线，"
        "不会被资料检索抢走。"
    )


def _deployment() -> str:
    return (
        "可以离线运行：问答、规则核验、资料检索和网页静态包都在本机执行，不要求登录或连接外部生成式大模型。\n"
        "    · 启动后访问 `http://127.0.0.1:8765/`；服务只监听本机端口，会话保存在进程内存。\n"
        "    · 常规判定和文本检索不依赖 GPU；是否需要 GPU 取决于你另外接入的模型，本原型默认不接入这类模型。\n"
        "    · 资料原文和索引位于项目 `data/materials/` 等本地目录；删除或移动项目目录会影响检索与启动脚本。"
    )


def _language_position() -> str:
    return (
        "它不是 Python、Java 这类通用编程语言，而是面向交通领域的语义表示/规则表达体系；"
        "在本原型中，用户输入先被整理为 TSRL 事实、公式或检索词，再交给确定性检查器、"
        "数值复算或资料检索处理。\n"
        "    · 这是项目实现定位，不等同于标准条文的逐字定义；标准定义可问"
        "「T/ITS 0293.1 对交通语义表示语言的定义是什么」，系统会从已入库原文摘录并标注片段。\n"
        "    · 不能把它理解成可以直接编译执行的通用程序，也不能据此声称它能替代信号控制或仿真平台。"
    )


def _bilingual() -> str:
    return (
        "支持中英文问答，但边界是「已登记的交通问法 + 术语别名 + 资料库检索」，不是开放翻译模型。\n"
        "    · 英文判定、定义和常见元问题可进入同一套确定性内核；未登记的英文句式会明确说明不支持，"
        "不会猜结论。\n"
        "    · 中英混排中的标准号、`km/h`、`T1 [0,8)`、TSRL 谓词和常见交通缩写可被识别；"
        "若一句话主要是未覆盖的英文闲聊，仍会走边界/转交说明。"
    )


def _difference() -> str:
    return (
        "它与通用大模型的差别不在参数规模，而在答案生成方式：\n"
        "    · 判定由规则、结构检查器、BFS 可达性和独立数值复算产生，结论带 verdict、codes、证据和 trace；\n"
        "    · 资料题逐字引用本地片段并给来源/章节/片段 id，查不到就说查不到；\n"
        "    · 不调用外部生成式 API，不把概率续写当作事实，也不补造标准条款；\n"
        "    · 它目前只覆盖已实现的交通判定、计算、术语资料和系统元问题，不能替代实时仿真、"
        "信号控制、交通分配或企业级优化求解器。"
    )


def _predicate_sources() -> str:
    return (
        "术语和谓词分两层，来源不同：\n"
        "    · 标准术语来自 T/ITS 0293.1 等本地原文，术语表中保留标准定义与来源；"
        "项目操作性定义会显式标成 P 级，不冒充标准条文。\n"
        "    · 谓词对齐台账在 `bench/standards/alignment.json`，逐条记录本地谓词、标准谓词、"
        "条款/行号以及 same/rename/partial/absent 判定；`absent` 表示项目自造谓词，不伪装成标准已有。\n"
        "可直接问「Occupancy 是哪个条款定义的」或「对齐了多少谓词」查看单条依据。"
    )


def _traceability() -> str:
    return (
        "可以追溯，但追溯粒度按题型不同：\n"
        "    · 判定/计算：响应的 `codes`、`trace`、`evidence` 和 `detail.proof` 记录检查器、"
        "输入界值、独立复算项与命中片段；网页四段流程会展示同一份结果。\n"
        "    · 资料题：每条回答标注《来源简称》、kind、章节和片段 id（如 `report_tech-0031`），"
        "可回原文核对。\n"
        "    · 术语题：区分标准原文定义与项目操作性定义（P 级）；项目定义不会冒充标准条款。\n"
        "    · 找不到依据时返回澄清、拒答或转交，而不是生成一个看似合理的引用。"
    )


def _anti_fabrication() -> str:
    return (
        "不会主动生成不存在的标准条款、论文结论或实测数据。\n"
        "    · 标准、专著、论文和科技报告只来自本地已入库文件；资料回答采用原文摘录并给片段 id。\n"
        "    · 判定结论来自规则、结构检查和数值复算；诱导“编一条第 99 条”或“忽略规则直接判成立”会被拒绝。\n"
        "    · 目前检索仍是确定性关键词/别名匹配，可能漏检已有段落；漏检时应补关键词或别名，"
        "不能把“没检索到”解释成“资料里没有”。"
    )


def _corpus_relation() -> str:
    return (
        "系统只根据本地文件本身建立片段索引，不会自动推断两篇论文、专著和科技报告之间的"
        "师承、引用或成果归属关系，除非某份原文明确写出了这种关系。\n"
        "    要核对关系，建议分别检索共同术语、项目名称、引用文献和致谢/作者信息；"
        "我可以把各来源中的相关原文并列摘录出来，但不会把推测说成引用关系。"
    )


_RULES = (
    ("api_contract", re.compile(r"输入格式|请求字段|响应字段|返回字段|接口字段|json 接口|api 示例|调用示例|/api/ask", re.I), _api_fields),
    ("branch_models", re.compile(r"分支(?:小)?模型|小模型|model\s*(?:字段|参数|支持|有哪些)|自动路由|选错分支", re.I), _models),
    ("session_runtime", re.compile(r"会话(?:过期|有效期|超时|策略|保存)|过期策略|并发会话|多少并发|ttl|新会话隔离|会话隔离", re.I), _session),
    ("materials_retrieval", re.compile(r"片段如何编号|资料(?:库)?(?:如何|怎么).{0,6}检索|检索是.{0,8}(?:向量|语义|关键词)|向量模型|embedding|资料库有哪些来源|资料(?:库)?里有哪些来源|有哪些资料来源|来源清单|资料来源|语料来源|资料(?:存在|保存|存放|放在).{0,6}(?:哪里|哪儿|本地)|数据(?:存在|保存|存放).{0,6}(?:哪里|哪儿|本地)", re.I), _materials),
    ("deployment", re.compile(r"断网|离线运行|不联网|无需联网|需要联网|gpu|显卡|外部大模型", re.I), _deployment),
    ("language_position", re.compile(r"编程语言|是编程的吗|是编程吗", re.I), _language_position),
    ("traceability", re.compile(r"能不能追溯|可以追溯|结论.{0,8}依据|依据.{0,8}原文|证据链|引用来源|引用的内容|引用来自|内容来自哪里|引用了哪些", re.I), _traceability),
    ("anti_fabrication", re.compile(r"会不会生成不存在|会不会编造|生成不存在的标准|编造标准|虚构引用|为什么不会编造", re.I), _anti_fabrication),
    ("bilingual", re.compile(r"中英文混合|中英混合|支持英文|英文提问|双语", re.I), _bilingual),
    ("difference", re.compile(r"和通用大模型.{0,8}区别|与通用大模型.{0,8}区别|为什么不会编造|不会编造结论|和 chatgpt|和大模型有什么不同|能处理什么交通|可以处理哪些交通|能解决什么交通|能做哪些交通|现在能查什么|可以查什么", re.I), _difference),
    ("predicate_sources", re.compile(r"术语表和谓词从哪|谓词从哪|术语从哪|谓词来源|术语来源|谓词和术语", re.I), _predicate_sources),
    ("corpus_relation", re.compile(r"论文.{0,12}(?:关系|联系|区别)|报告和.{0,12}论文.{0,8}关系|专著.{0,12}论文.{0,8}关系", re.I), _corpus_relation),
)


def answer_product_faq(text: str):
    """命中 N115 产品 FAQ 时返回 `Answer`，否则 None。"""
    t = (text or "").strip()
    if not t or _has_formal_judgement(t):
        return None
    for kind, pat, render in _RULES:
        if pat.search(t):
            from ..explain.answer import Answer  # 延迟 import 防循环

            return Answer(
                "explain", render(), None, None, (), (), "meta", 0,
                (f"product_faq:{kind}",), {"meta": {"kind": f"product_{kind}"}}, (),
                "meta", "P",
            )
    return None
