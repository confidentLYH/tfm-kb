"""多轮澄清：拒判之后，把缺的那一格问回来（N38 / D-48）。

## 为什么要有它

N37 的 60 题里有 12 道"判不出来"。到这为止系统只会说"参数缺失"——这是一台检查器的
本分，不是一个大模型该有的样子。真正的差别在下一句：

    检查器：「参数缺失，无法判定。」
    语言层：「BC 区段的容量上限是几列？给我数就能判。」

本模块只做后一句，并且**做完就重判**，让"问"产生后果。

## 只补能补的

槽位分两类，本层不装作用同一套办法处理：

| 类 | 槽位 | 怎么补 |
|---|---|---|
| 文本可补 | `capacity` `min_gap` `speed_limit` `topology` `section` | 把答案拼成一句陈述，追加到原问句后重跑 |
| 文本可补 | `window_fix` | 空窗/写反的窗来自题面，重说一句窗写法即可（N44） |
| 必须改库 | `occupancy` `occupancy_end` `occupancy_fix` | **不代劳**：占用窗是事实库条目，改它等于改数据源，不是"补一句话" |

第二类如果硬接一句"我补上 T2 从 20 到 25"，那就是让语言层去改写事实库，
一旦写错，后面所有结论都带着一个没人复核的假事实。所以这里显式拒绝，并说清该去改什么。

## 边界

- 一次只补一个槽位。多槽位需要多轮，本层不合并（合并就不知道哪句对应哪格）。
- 补进去的值**先过受理门槛**（N43 / D-55）：抽数先剔年份与编号，再按槽位校验数值域；
  不合格就拒收、不注入，`turns` 里留一条 `reject` 说明理由。只校验类型与下限，
  **不校验与事实库是否矛盾**。
- 不改原问句，只在后面追加一句。原问句留在 `turns[0].question` 里，可复核。
"""

from __future__ import annotations

import re
from typing import Any

from .contract import ask_json
from .win_supply import supply_windows
from .winparse import WIN_RE, WindowError, fmt_num, parse_one, to_facts
from ..check.core import _train_count
from ..knowledge import direction as _dir
from ..knowledge.facts import Fact, FactStore
from ..tsrl import parse

#: 能靠"补一句话"解决的槽位
SUPPLIABLE = ("capacity", "min_gap", "speed_limit", "topology", "section",
              "window_fix", "other_trains", "train",
              # N60（D-75）：口径二选一——摘掉题面旧口径说法，再写回用户选的那一个。
              "direction_scope")

#: N46（D-59）：「还有别的车吗」只要一个是否；词表故意窄，宁可拒收也不替用户表态。
_YES_RE = re.compile(r"有(?:的|别的|其他|车)?|是的|还有|存在")
#: 「不」不进这张表：「不确定」「不敢说」必须落到拒收，不能读成「没有」。
_NO_RE = re.compile(r"没(?:有|别的|其他)?|无|否|仅(?:一|有)?|只(?:有|是)|就(?:这|是)?一")
#: N69（D-84）：否定的说法远不止「没有」。这几族要么含否定字、要么含肯定字，
#: 靠一条正则判不了，必须显式分支、且**有先后**。
#: 「不止 / 不仅 / 不只」含「不」，语义却是**肯定**——必须最先判，否则会被读成「没有」。
_NOT_MORE_RE = re.compile(r"不止|不仅|不只")
#: 「只有 / 就 / 仅 / 唯一 / 就这些 / 全在这」都是「没有别的车」。
#: 原来这些词会被 `_YES_RE` 里那颗裸「有」误认成肯定，落到「既非有也非无」被拒收。
_ONLY_ONE_RE = re.compile(
    r"只有|仅有|只此|只这|就这|就那|就它|唯一|就一|仅此|仅一"
    r"|就这些|就这么多|全在这|就\s*[A-Za-z]\d")
#: 明确否定、但含「不」的两条（「不确定」「不敢说」仍不在表里，见 N46）
_NO_EXTRA_RE = re.compile(r"不是|不多")
#: 整句才算表态，不做子串匹配（「对不上」不能被读成「对」）
_BARE_YES = re.compile(r"^(?:对|嗯|好|行|可以|是)$")
#: 中文数字的列车数（「两列」「三趟」）
_CN_COUNT = re.compile(r"^([一两二三四五六七八九十])\s*(?:列|趟|辆|列车)?$")
_CN_DIGIT = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5,
             "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
#: 必须改事实库的槽位（本层不代劳）
#: N59（D-74）：`direction` 已从这里移走——它不再是「改不了」，而是「换个通道补」。
#: N70（D-85）：`occupancy` 同理移走，改由 `_supply_occupancy` 收一条占用窗。
NEEDS_LIBRARY = ("occupancy_end", "occupancy_fix")

#: N59（D-74）：能补、但补的是**一条事实**，不是题面里的一句话。
#: 两者分开，是因为「追加陈述」那条通道检查层读不到方向：追加「T2 是上行」，
#: 检查层照旧 `direction_unknown`，会变成「用户答了、系统还在问同一格」。
SUPPLIABLE_FACT = ("direction", "occupancy")

#: 方向词表（**窄名单**）：去空白、转小写后全串匹配，不做子串搜索。
#: 「T2 是上行」这种整句一律拒收——认句子就得再写一个中文解析器，那是另一个工程。
_DIR_WORDS = {"up": "up", "上行": "up", "上行方向": "up",
              "down": "down", "下行": "down", "下行方向": "down"}
#: N39（D-50）：须先明确口径的槽位。人一句话就能答（"是 m/s"），但**本层接不住**——
#: 补全的注入句是"追加一条陈述"，而单位不是一个可以被追加成事实的值：
#: 它是读法，不是数据。硬拼一句「速度单位是 m/s」进题面，检查层也不会去读。
#: 所以单独列一类：能问、但明确说"我不代劳"，不假装收敛。
NEEDS_CALIBER = ("speed_unit",)

#: N63（D-78）：二选一的**口径选择**槽位。用户答「上行 / 下行」当然答得出，
#: 但这一格不是往题面追加一句陈述能解决的——要改的是用户在题面里写的那句
#: 「只算上行，不把上行算进来」。本层不代写用户的话，所以能问、明确拒收。
NEEDS_CHOICE = ("direction_filter",)

_NUM = re.compile(r"-?\d+(?:\.\d+)?")

#: 拒收理由闭集（N43 / D-55）
SUPPLY_REJECTS = ("no_number", "no_text", "not_integer", "below_min",
                  "need_window", "no_yes_no", "needs_caliber", "needs_choice",
                  # N58（D-73）：这一格要改事实库（不是补一句话）。
                  # 原来它抛的是裸 `ValueError`，拒收**不落记录**——
                  # 用户看不出「我答了、系统为什么没理我」。
                  "needs_library",
                  # N59（D-74）：方向这一格的三种拒收——词不认识、与库里冲突、槽位没车名。
                  "no_direction_word", "direction_conflict", "no_train",
                  # N60（D-75）：口径答复认不出（既不是「按方向」也不是「不按方向」）。
                  "no_scope_word",
                  # N71（D-86）：一批窗的四种新拒收——超条数、有一条没认出来、
                  # 同一列车报了两遍、以及「有区间但没车次」。
                  "too_many", "bad_batch", "duplicate_train",
                  # N99：section 槽位只收「区段名」这一种短答；整句新问题不能当区段名拼进去。
                  "bad_section")

#: 「是数字但不是量」的片段：年份、序号、编号。
#: 剔不掉就会把「2026 年大概是 2 列」听成容量 2026——那是**把结论方向带反**，
#: 不是判不了（N43 探针 A 实测）。
_NOISE = (
    re.compile(r"\d{4}\s*年"),
    re.compile(r"第\s*\d+\s*[号期版]"),
    re.compile(r"\d+\s*号(?:线|方案|文件)"),
)

#: 数值槽位的受理域：必须整数 / 下界 / 下界是否可取 / 中文名
_DOMAIN = {
    "capacity": (True, 1, True, "容量"),
    "min_gap": (False, 0, True, "最小间隔"),
    "speed_limit": (False, 0, False, "限速"),
}

_SECTION = re.compile(r"([A-Z]{1,3})\s*区段")
#: N99：`section` 槽位补答只认区段短答（BC / BC 区段 / B—C / Section_BC），整串匹配不搜子串
_SECTION_INPUT = re.compile(
    r"^(?:Section_[A-Z]{1,3}|[A-Z]{1,3}(?:\s*区段)?|"
    r"[A-Z]\s*[-—–~→]+\s*[A-Z](?:\s*区段)?)$")
#: N47（D-60）：用户可能只回一个数（「3」「3 列车」），也算报了列车数
_BARE_COUNT = re.compile(r"^(\d{1,2})\s*[列趟]?\s*车?$")
#: 一条占用窗的样子（只要形如 `[10,20)` 就算，开闭由检查层自己去读）
_WIN = re.compile(r"[\[\(]\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*[\]\)]")


class SupplyRejected(ValueError):
    """补进来的这句话不能受理。拒绝要说清理由，且**不改变会话状态**。

    继承 `ValueError`：既有调用方（`converse`）本来就 `except ValueError`，不必改。
    """

    def __init__(self, reason: str, slot: str, answer: str, hint: str):
        self.reason = reason
        self.slot = slot
        self.answer = answer
        self.hint = hint
        super().__init__(f"[{reason}] {hint}")

    def as_dict(self) -> dict:
        return {"role": "reject", "slot": self.slot, "supplied": self.answer,
                "reason": self.reason, "hint": self.hint}


def _travels_text(train: str, section: str, value: str) -> str:
    """拼一条 `Travels` 事实的文本。方向值**必须带引号**，否则会被读成变量。"""
    return f'Travels({train}, {section}, "{value}")'


#: N60（D-75）：口径答复的两个方向。先查「合并」——「不按方向」里含「按方向」，
#: 顺序反了会把否定读成肯定，正是本题要修的那个错。
_SCOPE_MERGED = ("不按方向", "不分方向", "不区分", "不分开", "合并", "一起算", "双向")
_SCOPE_PER = ("按方向", "分方向", "分开", "单向", "区分上下行", "区分方向")


def _scope_choice(raw: str) -> tuple[str, str]:
    """把用户的口径答复归一成 `("merged"|"per_direction", 题面里要写回的句子)`。"""
    text = raw.strip()
    if any(w in text for w in _SCOPE_MERGED):
        return "merged", "不按方向计"
    if any(w in text for w in _SCOPE_PER):
        return "per_direction", "按方向计"
    raise SupplyRejected(
        "no_scope_word", "direction_scope", raw,
        "只认两种答复：「按方向」（上下行分开计）或「不按方向」（上下行合并计）")


def _direction_word(raw: str, slot: str) -> str:
    """把一句回答读成 `up` / `down`。**只做窄词表全串匹配**，认不出就拒收。

    不认「T2 是上行」这种整句：那需要中文解析器，本层没有，也不假装有。
    """
    text = raw.strip().strip("。．.，,；;！! ").replace(" ", "").lower()
    if text in _DIR_WORDS:
        return _DIR_WORDS[text]
    raise SupplyRejected(
        "no_direction_word", slot, raw,
        f"「{raw.strip()}」里没有可用的方向；请只答其中一个：上行 / 下行 / up / down")


def _quantity(raw: str, slot: str) -> str:
    """从一句话里取「量」：先抹掉年份与编号，再取第一个数。取不到就 `no_number`。"""
    text = raw
    for pat in _NOISE:
        text = pat.sub(" ", text)
    m = _NUM.search(text)
    if m is None:
        raise SupplyRejected("no_number", slot, raw,
                             f"没从「{raw.strip()}」里读到数；{slot} 需要一个数")
    return m.group(0)


def _check_domain(slot: str, text: str, raw: str) -> str:
    """类型与下限。不做语义合理性判断（容量 1e9 也收）。"""
    must_int, lo, inclusive, label = _DOMAIN[slot]
    try:
        value = float(text)
    except ValueError:                                  # pragma: no cover
        raise SupplyRejected("no_number", slot, raw, f"{label}需要一个数")
    if must_int and value != int(value):
        raise SupplyRejected("not_integer", slot, raw,
                             f"{label}必须是整数，「{text}」不是")
    ok = value >= lo if inclusive else value > lo
    if not ok:
        how = "不小于" if inclusive else "大于"
        raise SupplyRejected("below_min", slot, raw,
                             f"{label}必须{how} {lo}，「{text}」不合规")
    return text


def _clean_target(slot: dict, question: str) -> str | None:
    """槽位指向的对象。知识库侧的 `Section_BC` 要先还原成人话里的 `BC`。"""
    target = slot.get("target")
    if target:
        return str(target).replace("Section_", "")
    m = _SECTION.search(question)
    return m.group(1) if m else None


def _looks_like_section(target: object) -> bool:
    """这个 target 是区段还是列车？N71（D-86）用来决定能不能拿它补车次。

    「BC 区段」「该区段」「BC」都是区段；「T1」不是。宁可认不出，也不把一个
    区段名当成车次拼进窗里——那会拼出一句主体错位、语法不成立的话。
    """
    t = str(target or "").strip()
    if not t:
        return True
    if "区段" in t:
        return True
    return re.fullmatch(r"[A-Z]{1,3}", t) is not None


def _window_from_library(slot: dict) -> bool:
    """这一格 `window_fix` 的窗该在**库里**，还是在用户的**题面**里（N71 / D-86）。

    优先看槽位自报的 `source`；没标的按 target 判：target 指向区段（「BC 区段」）、
    或压根没有 target，都说明这句话里连车次都没有——窗不可能是「题面里写坏的」，
    只能是「库里没有的」。反过来 target 是车次（`T1`）就是题面里那条窗写坏了。
    """
    src = slot.get("source")
    if src == "library":
        return True
    if src == "text":
        return False
    return _looks_like_section(slot.get("target"))


def _section_name(target: object, question: str = "") -> str | None:
    """槽位里的区段标签 → `Section_BC` 这种内部名。

    `window_fix` 库空那一格的 target 是人话标签（「BC 区段」「B—C 区段」），而
    `Occupancy` 第一维要的是区段内部名。只认「区段字样 + 1~3 个大写字母」，
    认不出就返回 None —— 认错了会把窗写到不存在的区段上。
    """
    t = str(target or "").strip()
    if t.startswith("Section_"):
        return t
    m = re.match(r"([A-Z])\s*[-—–~]\s*([A-Z])", t)
    if m:
        return f"Section_{m.group(1)}{m.group(2)}"
    m = re.match(r"([A-Z]{1,3})(?:\s*区段)?\s*$", t)
    if m:
        return f"Section_{m.group(1)}"
    m2 = _SECTION.search(question or "")
    return f"Section_{m2.group(1)}" if m2 else None


def _sentence(slot_name: str, target: str | None, raw: str) -> str:
    """把用户那句话变成一条可被检查层读到的陈述。

    只做拼接，不做理解：数值用正则取第一个数，文本原样放进去。
    取不到数就抛 `ValueError`，**不猜**。
    """
    # N46（D-59）：这是一句**声明**，不是一个量。「没有」本身就是完整答案——
    # 检查层靠「只有这一列车」这句话认出"单窗可判"，所以注入句式必须和它对齐。
    if slot_name == "other_trains":
        text = raw.strip()
        if not text:
            raise SupplyRejected("no_text", slot_name, raw, "请答「有」或「没有」")
        # N47（D-60）：`need_window` 的提示一直在教用户「把那条窗写出来」，
        # 那这一格就必须收一条窗——否则提示与受理自相矛盾（探针 P6 实测）。
        if _WIN.search(text):
            if not re.search(r"[A-Za-z]\d+", text):  # target 是区段名，不拿来补车名；宁可不收
                if not target or "区段" in str(target):
                    raise SupplyRejected("no_text", slot_name, raw, "这条窗没写车次：请写成「T2 占用 [5,10)」")
                text = f"{target} 占用 {text}"
            elif "占用" not in text:  # N113：等待态简写窗「T2 [5,8)」已有车次，只缺「占用」
                text = re.sub(r"([A-Za-z]\d+)\s*(?=\s*[\[\(])", r"\1 占用 ", text, count=1)
            return text
        # N47（D-60）：报个总数也是有效回答（「共 3 列车」「3」），不必逼人逐条报窗
        count = _train_count(text)
        if count is None:
            m = _BARE_COUNT.match(text)
            count = int(m.group(1)) if m else None
        if count is None:
            # N69（D-84）：「两列」「三趟」也是报数
            m = _CN_COUNT.match(text)
            count = _CN_DIGIT[m.group(1)] if m else None
        if count:
            return f"{target or '该区段'}共 {count} 列车占用"
        who = target or "该区段"
        # N69（D-84）：判定顺序有讲究。
        # ① 「不止 / 不仅 / 不只」含否定字、却是肯定——必须最先判。
        if _NOT_MORE_RE.search(text):
            raise SupplyRejected(
                "need_window", slot_name, raw,
                "还有别的车就把那条窗写出来，例如「T2 占用 [5,10)」；"
                "一次问一条，不要求你一次给两条")
        # ② 「只有 / 就 / 仅 / 唯一 / 就这些」都是「没有别的车」。
        #    这一支必须在 `_YES_RE` 之前，否则「只有」里的「有」会把它顶成肯定。
        if _ONLY_ONE_RE.search(text):
            return f"{who}只有这一列车占用"
        # ③ 普通否定。「不」单字不在表里（「不确定」必须拒收，见 N46）。
        if _NO_RE.search(text) and not _YES_RE.search(text.replace("没有", "")):
            return f"{who}只有这一列车占用"
        if _NO_EXTRA_RE.search(text):
            return f"{who}只有这一列车占用"
        # ④ 整句表态（「对」「嗯」「是」）——只认整句，不做子串
        if _BARE_YES.match(text):
            raise SupplyRejected(
                "need_window", slot_name, raw,
                "还有别的车就把那条窗写出来，例如「T2 占用 [5,10)」；"
                "一次问一条，不要求你一次给两条")
        if _YES_RE.search(text) and not _NO_RE.search(text):
            raise SupplyRejected(
                "need_window", slot_name, raw,
                "还有别的车就把那条窗写出来，例如「T2 占用 [5,10)」；"
                "一次问一条，不要求你一次给两条")
        raise SupplyRejected("no_yes_no", slot_name, raw,
                             f"「{text}」不是「有」也不是「没有」；这一格只收这两种回答")

    # 容量与间隔的注入句必须带「区段」二字：检查层靠「XX 区段」认区段名，少这两个字就
    # 退回文本路径，时刻口径会静默失效（N38 实测：注入「BC 容量为 1」走了峰值口径）。
    # 限速不同：它挂在列车上，「T1 区段限速」是错的，只能说「T1 限速」。
    if slot_name in ("capacity", "min_gap"):
        who = f"{target} 区段" if target else ""
    else:
        who = target or ""
    if slot_name in ("capacity", "min_gap", "speed_limit"):
        value = _check_domain(slot_name, _quantity(raw, slot_name), raw)
        if slot_name == "capacity":
            return f"{who}容量为 {value}。"
        if slot_name == "min_gap":
            return f"{who}最小间隔 {value}。"
        return f"{who} 限速 {value} km/h。"
    if slot_name == "train":
        m = re.search(r"\b([A-Za-z]\d+)\b", raw or "")
        if not m:
            raise SupplyRejected("bad_train", slot_name, raw, "这一格只收车次（如 T1）")
        return m.group(1)
    if slot_name == "window_fix":
        # N44（D-56）：空窗来自**题面**，用户重说一句就能改，不必去动事实库。
        text = raw.strip()
        if not text:
            raise SupplyRejected("no_text", slot_name, raw,
                                 "占用窗要写成「T1 占用 [起,止)」")
        if not re.search(r"[A-Za-z]\d+", text):
            # N71（D-86）：这里原来只要 target 非空就拿它当车次拼，而库空那格的
            # target 是「BC 区段」——拼出来是「BC 区段 占用 [0,5)」，一句主体错位
            # 的假话。占用的主体只能是列车，没车次就明确要车次。
            if not target or _looks_like_section(target):
                raise SupplyRejected(
                    "no_train", slot_name, raw,
                    "这条窗没写车次：请写成「T1 占用 [起,止)」——占用的主体是列车，不是区段")
            text = f"{target} 占用 {text}"
        elif "占用" not in text:
            # 「T1 [0,5)」也是窗，只是省了两个字：中间补回「占用」，
            # 免得拼出「BC 区段 占用 T1 [0,5)」这种车次在后、区段在前的语序。
            text = re.sub(r"([A-Za-z]\d+)\s*(?=[\[\(])", r"\1 占用 ", text, count=1)
        if not _WIN.search(text):
            raise SupplyRejected("no_text", slot_name, raw,
                                 f"「{text}」不像一条占用窗（要带起止，如 [0,5)）")
        return text
    if slot_name in ("topology", "section"):
        text = raw.strip()
        if not text:
            raise SupplyRejected("no_text", slot_name, raw, f"{slot_name} 给了空串，没法拼成陈述")
        if slot_name == "topology":
            return f"运行区段：{text}。"
        # N99：只认区段短答，认不出就拒收（连拒两次后 session 放行当新问题），不再整句拼「… 区段。」
        short = text.strip("。．.，,；;！! ")
        if not _SECTION_INPUT.match(short):
            raise SupplyRejected(
                "bad_section", slot_name, raw,
                "这一格只要区段名：写成 BC、B—C 或 BC 区段（如 BC），不要写整句话")
        return f"{short}。" if short.endswith("区段") else f"{short} 区段。"
    raise ValueError(f"槽位 {slot_name} 不能靠补一句话解决")


def can_supply(slot_name: str) -> bool:
    """能补吗？两类都算：追加一句话（`SUPPLIABLE`）、追加一条事实（`SUPPLIABLE_FACT`）。"""
    return slot_name in SUPPLIABLE or slot_name in SUPPLIABLE_FACT


#: 一句补答里的「车名 + 占用窗」
_WIN_SENTENCE = re.compile(r"(T\d+)\s*占用\s*[\[\(][^\]\)]*[\]\)]")


def _merge_window(question: str, sentence: str) -> tuple[str, list[tuple[str, str, str]]]:
    """把补答里的一条或多条窗拼进题面；N99：按车逐条替换题面已有窗（不重复粘回），没有的车才追加。"""
    matches = list(_WIN_SENTENCE.finditer(sentence))
    if not matches:
        return f"{question}\n{sentence}", []
    # 同一句里同一车写了多遍时，以最后一次为准；顺序按首次出现
    lasts: dict[str, str] = {}
    order: list[str] = []
    for m in matches:
        train = m.group(1)
        if train not in lasts:
            order.append(train)
        lasts[train] = m.group(0)
    merged = question
    replaced: list[tuple[str, str, str]] = []
    additions: list[str] = []
    for train in order:
        snippet = lasts[train]
        pat = re.compile(rf"{re.escape(train)}\s*占用\s*[\[\(][^\]\)]*[\]\)]")
        spans = [(x.start(), x.end()) for x in pat.finditer(merged)]
        if not spans:
            additions.append(snippet)
            continue
        start, end = spans[-1]
        old = merged[start:end]
        merged = f"{merged[:start]}{snippet}{merged[end:]}"
        if old != snippet:
            replaced.append((train, old, snippet))
    if additions:
        merged = f"{merged}\n{'，'.join(additions)}"
    return merged, replaced


class ClarifySession:
    """一轮问答：先问 → 若判不出，暴露槽位 → 补一句 → 重判。"""

    def __init__(self, question: str, *, store=None, **kwargs):
        self.question = question
        self.store = store
        self.kwargs = kwargs
        self.turns: list[dict] = []
        # N61（D-76）：会话级的叠加快照。补进来的事实落在这上面，**第二次补的时候第一格还在**。
        self._overlay = None
        self.supplied_facts: list[str] = []

    def _facts_base(self):
        """取本会话的叠加快照（第一次用到时建），之后的补丁都落在同一张上。"""
        if self._overlay is None:
            self._overlay = self.store.snapshot() if self.store is not None else FactStore()
        return self._overlay

    def _store_now(self):
        """当前该拿哪份库去判：有补丁就是叠加层，没有就是原库。"""
        return self._overlay if self._overlay is not None else self.store

    # ---------------------------------------------------------------- 第一步
    def ask(self) -> dict:
        payload = ask_json(self.question, store=self.store, **self.kwargs)
        self.turns.append({"role": "ask", "question": self.question,
                           "action": payload["action"], "verdict": payload["verdict"],
                           "clarify": payload.get("clarify")})
        return payload

    # ---------------------------------------------------------------- 第二步
    def supply(self, answer_text: str, *, slot: dict | None = None) -> dict:
        """补一条信息后重判。`slot` 不给时用上一轮的槽位。

        返回与 `ask_json` 同构的 dict，额外带 `turns`（每轮的问题、动作、结论），
        便于上游把整段对话回放给用户或写进日志。
        """
        # 拒收会往 turns 里插一条 reject，所以不能只看最后一条：
        # 往回找最近一条带 clarify 的记录，这样「拒收之后重答同一格」才能走通。
        last = next((t for t in reversed(self.turns) if t.get("clarify")), None)
        if last is None:
            raise ValueError("没有待补的槽位：先 ask() 拿到 clarify")
        slots = last.get("clarify") or []
        target_slot = slot or (slots[0] if slots else None)
        if not target_slot:
            raise ValueError("上一轮没有给出任何槽位，无法定位要补哪一格")

        name = str(target_slot.get("slot"))
        if name in NEEDS_CHOICE:
            # N63（D-78）：题面自相矛盾时问「保留哪一边」。这一句要改的是用户自己的话，
            # 本层不代写；拒收也留记录，让用户知道「问了但不收」。
            exc = SupplyRejected(
                "needs_choice", name, answer_text,
                f"槽位 {name} 是二选一：请把题面改成「只算上行」或「只算下行」再问一次；"
                "本层不改写你的题面")
            self.turns.append(exc.as_dict())
            raise exc
        if name in NEEDS_CALIBER:
            # N58（D-73）：拒收要落一条记录，否则用户看不出「我答了、系统为什么没理我」。
            exc = SupplyRejected(
                "needs_caliber", name, answer_text,
                f"槽位 {name} 是口径问题，不是数值：请在事实库里声明 `SpeedUnit(主体, \"m/s\")`，"
                "或把题面写成带单位的数；本层不代劳")
            self.turns.append(exc.as_dict())
            raise exc
        if not can_supply(name):
            # N58（D-73）：改事实库这类槽位（occupancy / direction）照旧不受理，
            # 但要留一条 reject 记录：拒收本身也是对话的一部分。
            exc = SupplyRejected(
                "needs_library", name, answer_text,
                f"槽位 {name} 需要改事实库，不能靠补一句话解决；"
                f"可补的是：{'、'.join(SUPPLIABLE)}")
            self.turns.append(exc.as_dict())
            raise exc

        if name == "direction_scope":
            # N60（D-75）：口径二选一——要改写题面，不能只追加一句话。
            return self._supply_scope(answer_text)

        if name in SUPPLIABLE_FACT:
            # N59（D-74）：这一格补的是**事实**，不是题面里的一句话。
            return self._supply_fact(name, target_slot, answer_text)

        if name == "window_fix" and _window_from_library(target_slot) \
                and self.store is not None:
            # N71（D-86）：这一格的窗不在题面里，在数据源里。窗该在库、库里却没有，
            # 那是「补事实」，不是「补一句话」——往题面后面粘一句窗，知识库路径根本不读。
            # 没有数据源（`store is None`）时不走这条：那时用户的话就是唯一证据，
            # 追加到题面才是对的。
            return self._supply_windows(target_slot, answer_text)

        if name == "other_trains" and self.store is not None \
                and WIN_RE.search(answer_text or ""):
            # N71（D-86）：「还有别的车吗」的回话里带了窗，说明它不是「有/没有」而是
            # 又给了一条数据。这时追加到题面没有用（库里有窗，知识库路径不看题面），
            # 必须当事实收下，否则补完第一条就永远卡在这一格。
            return self._supply_windows(target_slot, answer_text)

        try:
            sentence = _sentence(name, _clean_target(target_slot, self.question), answer_text)
        except SupplyRejected as exc:
            exc.slot = exc.slot or name
            self.turns.append(exc.as_dict())
            raise
        merged, replaced = _merge_window(self.question, sentence)
        # N71（D-86）：这里原来传 `self.store`，把会话叠加层丢了——先补一条窗、
        # 再答一句「没有别的车」，第二次重判就看不见刚补的窗，又绕回「请给窗」。
        payload = ask_json(merged, store=self._store_now(), **self.kwargs)
        payload = dict(payload)
        if replaced:
            payload["caveats"] = list(payload.get("caveats") or ()) + [
                f"{train} 的占用窗由「{old}」改成「{new}」（这次是改写，不是新增一段）"
                for train, old, new in replaced]
        payload["turns"] = self.turns + [{
            "role": "supply", "slot": name, "supplied": answer_text,
            "injected": sentence, "action": payload["action"],
            "verdict": payload["verdict"], "clarify": payload.get("clarify"),
            "replaced": replaced,
        }]
        self.turns = payload["turns"]
        self.question = merged
        return payload

    # ---------------------------------------------------------------- 改口径
    def _supply_scope(self, answer_text: str) -> dict:
        """口径二选一：先摘掉题面里原有的口径说法，再写回用户选的那一个（N60 / D-75）。

        为什么不能直接追加一句：「按方向计，不按方向计」这两句同时在场，`direction_scope`
        仍然是 `conflict`——用户答了、系统还问同一格，正是 N59 修掉的那种毛病。
        """
        from ..explain.answer import strip_scope

        try:
            choice, clause = _scope_choice(answer_text)
        except SupplyRejected as exc:
            self.turns.append(exc.as_dict())
            raise
        base = strip_scope(self.question)
        if "，是否" in base:
            head, _, tail = base.rpartition("，是否")
            merged = f"{head}，{clause}，是否{tail}"
        else:
            merged = f"{base}，{clause}"
        payload = dict(ask_json(merged, store=self._store_now(), **self.kwargs))
        payload["caveats"] = list(payload.get("caveats") or ()) + [
            f"口径按你选的「{clause}」重算（原题面的口径说法已摘掉，不留两种口径同时在场的题面）"]
        payload["turns"] = self.turns + [{
            "role": "supply", "slot": "direction_scope", "supplied": answer_text,
            "scope": choice, "injected": clause, "action": payload["action"],
            "verdict": payload["verdict"], "clarify": payload.get("clarify"),
        }]
        self.turns = payload["turns"]
        self.question = merged
        return payload

    # ---------------------------------------------------------------- 补事实
    def _supply_fact(self, name: str, slot: dict, answer_text: str) -> dict:
        """把回答落成一条事实，再重判。

        两条通道（N59 / D-74、N70 / D-85）：
        - `direction` → `Travels/3`
        - `occupancy` → `Occupancy/4`（必要时连同方向）

        三条硬规矩对所有通道一致：
        1. 只用窄格式认，认不出就拒收——不猜；
        2. 库里已有**冲突**数据就拒收，不覆盖别人的数据；
        3. 事实只加在 `snapshot()` 上，**不改调用方的库**，并在 `caveats` 里说清。
        """
        if name == "direction":
            return self._supply_direction(slot, answer_text)
        if name == "occupancy":
            return self._supply_occupancy(slot, answer_text)
        exc = SupplyRejected(
            "needs_library", name, answer_text,
            f"槽位 {name} 还没有「补事实」的通道；能补事实的只有：{', '.join(SUPPLIABLE_FACT)}")
        self.turns.append(exc.as_dict())
        raise exc

    def _finish_supply(self, name: str, answer_text: str, store2,
                       facts: list[str], caveats: list[str]) -> dict:
        """补完重判，并把「补了什么」记账交回去。两条通道共用这一截。"""
        payload = dict(ask_json(self.question, store=store2, **self.kwargs))
        for fact_text in facts:
            if fact_text not in self.supplied_facts:
                self.supplied_facts.append(fact_text)
        payload["supplied_facts"] = list(self.supplied_facts)
        payload["caveats"] = list(payload.get("caveats") or ()) + caveats
        payload["turns"] = self.turns + [{
            "role": "supply", "slot": name, "supplied": answer_text,
            "fact": "；".join(facts), "action": payload["action"],
            "verdict": payload["verdict"], "clarify": payload.get("clarify"),
        }]
        self.turns = payload["turns"]
        return payload

    def _supply_direction(self, slot: dict, answer_text: str) -> dict:
        name = "direction"
        train = slot.get("train")
        section = slot.get("target")
        if not train or not section:
            exc = SupplyRejected(
                "no_train", name, answer_text,
                "这个槽位没带车名与区段，不知道该给哪列车补方向；请重新提问一次")
            self.turns.append(exc.as_dict())
            raise exc

        try:
            value = _direction_word(answer_text, name)
        except SupplyRejected as exc:
            exc.slot = exc.slot or name
            self.turns.append(exc.as_dict())
            raise
        base = self._facts_base()
        raw = _dir.raw_of(base, train, section)
        if raw in _dir.DIRECTIONS and raw != value:
            exc = SupplyRejected(
                "direction_conflict", name, answer_text,
                f"库里已经写着 {train} 在 {section} 是 {raw}，与这次答的 {value} 相反；"
                "不覆盖既有数据——请先确认哪一条是对的")
            self.turns.append(exc.as_dict())
            raise exc

        fact_text = _travels_text(train, section, value)
        store2 = base
        caveats: list[str] = []
        if raw == value:
            caveats.append(f"库里本来就有 {fact_text}，这次没有新加，直接按它重判")
        else:
            if raw is not None:
                old = _dir.find(base, train, section)
                if old is not None and old.key:
                    store2.retract(old.key)
                caveats.append(
                    f"原来那条方向写法读不懂（「{raw}」），已在本会话内替换为 {fact_text}")
            else:
                caveats.append(
                    f"方向是这一轮补进来的（{fact_text}）：只活在本次会话，"
                    "换一个会话、换一个问题都会重新问起")
            store2.add(Fact.from_ast(parse(f"fact {fact_text};")[0].atom))

        return self._finish_supply(name, answer_text, store2, [fact_text], caveats)

    def _supply_occupancy(self, slot: dict, answer_text: str) -> dict:
        """把「T5 占用 [8,9)」落成 `Occupancy/4`，必要时连方向一起记（N70 / D-85）。

        为什么只认 `[起,止)`：`Occupancy/4` 只存两个数，没有开闭位。
        `[8,9]` 含 9、`[8,9)` 不含——丢掉这个信息就可能把「刚好接上」判成「重叠」，
        所以闭区间一律拒收，宁可让用户重写一次。
        """
        name = "occupancy"
        section = slot.get("target")
        want = slot.get("want")
        try:
            train, lo, hi = parse_one(answer_text)
        except WindowError as exc:
            hint = ("请写成「T5 占用 [8,9)」：要有车次，区间用方括号起、圆括号止。"
                    if section else
                    "这个槽位没带区段，不知道该往哪个区段补窗；请重新提问一次")
            if exc.reason == "bad_window":
                hint = f"区间不是正向的：{exc.detail}；不替你调顺序"
            rej = SupplyRejected(exc.reason if exc.reason != "bad_window" else "bad_window",
                                 name, answer_text, hint)
            self.turns.append(rej.as_dict())
            raise rej

        base = self._facts_base()
        prefix = f"Occupancy({train}, {section},"
        for f in base.facts():
            if str(f).startswith(prefix):
                exc = SupplyRejected(
                    "occupancy_conflict", name, answer_text,
                    f"库里已经有 {train} 在 {section} 的占用窗（{f.text}）；"
                    "不覆盖既有数据——如果那条是错的，请直接在数据源里改")
                self.turns.append(exc.as_dict())
                raise exc

        def _num(x: float) -> str:
            return fmt_num(x)

        facts = [f"Occupancy({train}, {section}, {_num(lo)}, {_num(hi)})"]
        caveats = [f"占用窗是这一轮补进来的（{facts[0]}）：只活在本次会话，"
                   "换一个会话、换一个问题都会重新问起"]
        if want in ("up", "down"):
            raw = _dir.raw_of(base, train, section)
            if raw in _dir.DIRECTIONS and raw != want:
                exc = SupplyRejected(
                    "direction_conflict", name, answer_text,
                    f"库里已经写着 {train} 在 {section} 是 {raw}，与题面要的方向 {want} 相反；"
                    "不覆盖既有数据——请先确认哪一条是对的")
                self.turns.append(exc.as_dict())
                raise exc
            if raw != want:
                facts.append(_travels_text(train, section, want))
                caveats.append(
                    f"方向也一并记上了（{facts[-1]}），依据是题面「只算"
                    f"{'上行' if want == 'up' else '下行'}」；同样只活在本次会话")
        store2 = base
        for t in facts:
            store2.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
        return self._finish_supply(name, answer_text, store2, facts, caveats)

    def _supply_windows(self, slot: dict, answer_text: str) -> dict:
        """库空那一格的补事实通道，实现在 `win_supply.supply_windows`（N71 / D-86）。"""
        return supply_windows(self, slot, answer_text)

    # ---------------------------------------------------------------- 便捷
    @property
    def slots(self) -> list[dict]:
        for turn in reversed(self.turns):
            if turn.get("clarify"):
                return list(turn["clarify"])
        return []


def converse(question: str, answers: dict[str, Any], *, store=None, **kwargs) -> dict:
    """按槽位名一次性喂答案（脚本或测试用）。

    `answers` 形如 `{"capacity": "1"}`。按出现顺序逐轮补，直到判出结论或没有槽位。
    返回最后一轮的 payload，`turns` 里留着全过程。

    N48 / R7：一格可以给**多条**（`value` 给 `list`/`tuple`），这时按轮依次补，
    每条都记进 `turns`——`supply` 一次只接一句，序列化在这里做，不改变它的契约。
    """
    session = ClarifySession(question, store=store, **kwargs)
    payload = session.ask()
    guard = 0
    while payload["action"] == "clarify" and session.slots and guard < 5:
        guard += 1
        slot = session.slots[0]
        name = str(slot.get("slot"))
        if name not in answers:
            break
        value = answers[name]
        queue = list(value) if isinstance(value, (list, tuple)) else [value]
        for one in queue:
            try:
                payload = session.supply(str(one), slot=slot)
            except ValueError:
                # 这一格不能靠补一句话解决（要改库，或答案里没有数）：停在澄清，
                # 把现状原样交回去，不替它编一个值
                payload = dict(payload)
                payload["turns"] = list(session.turns)
                return payload
            if payload["action"] != "clarify":
                break
    payload = dict(payload)
    payload["turns"] = list(session.turns)
    return payload
