# -*- coding: utf-8 -*-
"""N106：计算题的公式/规则说明出口（中英双语）。

只复述 `numeric/tasks.py` 实际执行的确定性算式与输入要求，不替具体题算数；
带具体数值的计算题仍走原数值管线并附独立复算卡。
"""

from __future__ import annotations

CUES_ZH = (
    "行程时间怎么算", "平均速度怎么算", "怎么算行程时间", "怎么算平均速度",
    "每小时能力怎么算", "每小时能发几列怎么算",
    "通行能力怎么算", "通行能力怎么计算", "怎么算通行能力", "怎么计算通行能力",
    "通行能力超出怎么算", "需求超出怎么算", "超出能力多少怎么算", "需求超出能力怎么算",
    "通行能力与需求比怎么算",
    "速度换算怎么算", "速度单位换算怎么算", "怎么换算速度单位", "速度单位怎么换算",
    "km/h 换算 m/s 怎么算", "km/h换算m/s怎么算",
    "单位换算怎么算", "单位换算核对怎么算", "时间单位换算怎么算", "换算核对怎么算",
    "同单位求和怎么算", "同类量求和怎么算", "总和怎么算", "总延误怎么算",
    "延误累加怎么算", "求和怎么算",
    "区间重叠怎么算", "占用窗重叠怎么算", "重叠怎么算", "怎么判断重叠",
    "两个区间会不会重叠怎么算",
    "单线延误怎么算", "最小延误怎么算", "怎么算最小延误", "顺序占用怎么算",
    "最小总延误怎么算", "单线顺序占用怎么算",
)

CUES_EN = (
    "capacity demand formula", "how do you calculate capacity vs demand",
    "how is capacity demand calculated", "how to calculate capacity vs demand",
    "how do you calculate the excess demand",
    "speed unit conversion formula", "how to convert km/h to m/s",
    "how do you convert speed units", "how to convert m/s to km/h",
    "how do you check unit conversion", "time unit conversion formula",
    "how to convert hours to minutes", "how is unit conversion checked",
    "how do you sum same units", "how is total delay calculated", "how to calculate total delay",
    "how do you sum delays", "interval overlap formula", "how do you check overlap",
    "how is overlap calculated", "how is minimum delay calculated",
    "how do you calculate minimum delay", "single track delay formula",
    "how is single-track delay calculated",
)


def looks_formula_zh(text: str) -> bool:
    t = text or ""
    old = ("行程时间怎么算", "平均速度怎么算", "怎么算行程时间", "怎么算平均速度",
           "公式是什么", "计算公式", "每小时能力怎么算", "每小时能发几列怎么算")
    return any(k in t for k in old) or any(k in t for k in CUES_ZH)


def looks_formula_en(text: str) -> bool:
    low = (text or "").lower()
    old = ("formula", "how is travel time calculated", "how is average speed calculated",
           "how do you calculate", "calculation formula")
    return any(k in low for k in old) or any(k in low for k in CUES_EN)


def formula_zh(text: str) -> str:
    t = text or ""
    tl = t.lower()
    speed_unit = any(k in tl or k in t for k in (
        "km/h", "m/s", "千米/时", "公里/小时", "米/秒", "速度换算", "速度单位"))
    time_word = any(k in t for k in ("时间", "小时", "分钟", "秒", "核对", "停留"))
    if "平均速度" in t:
        body = "平均速度 = 距离 ÷ 用时（距离用 km、用时统一成小时，结果单位 km/h）。示例：`120 km 用了 2 小时，平均速度是多少`。"
    elif "行程时间" in t:
        body = ("行程时间 = 距离 ÷ 速度（单位先统一：km 对 km/h，结果小时再换算成分钟）。"
                "示例：`120 km 跑 80 km/h 要多久` → 1.5 小时 = 90 min，系统会附独立复算卡。")
    elif "通行能力" in t or ("需求" in t and ("超出" in t or "比" in t)):
        body = ("超出量 = max(需求 − 通行能力, 0)；需求 > 通行能力判「超出」并给出差值，否则超出量为 0。"
                "示例：`某区段通行能力 1800 veh/h，需求 1950 veh/h，超出多少` → 150 veh/h。")
    elif "单位换算" in t and not speed_unit and not time_word:
        body = ("本系统有两类单位换算：① 速度换算：1 m/s = 3.6 km/h，km/h → m/s 除以 3.6，m/s → km/h 乘 3.6"
                "（如 `90 km/h 等于多少 m/s` → 25 m/s）；② 时间/量换算核对：两边都换成秒再比较，"
                "1 小时 = 60 分钟 = 3600 秒（如 `任务要求列车在站停留 45 s。系统输出停留时间为 0.75 min。问：换算是否正确？`）。")
    elif speed_unit and ("换算" in t or "等于" in t):
        body = ("1 m/s = 3.6 km/h：km/h → m/s 用数值 ÷ 3.6，m/s → km/h 用数值 × 3.6。"
                "示例：`90 km/h 等于多少 m/s` → 25 m/s。")
    elif "单位换算" in t or ("换算" in t and time_word):
        body = ("把题面两个时间量都换算成秒再比较：1 小时 = 60 分钟 = 3600 秒；两者相等判「换算正确」，"
                "不等判「换算错误」并列出两边秒数。"
                "示例：`任务要求列车在站停留 45 s。系统输出停留时间为 0.75 min。问：换算是否正确？` → 45 s = 45 s，换算正确。")
    elif any(k in t for k in ("求和", "总和", "累加")) or ("总延误" in t and "最小" not in t):
        body = ("同单位的量直接数值相加（原单位不变）；单位混杂时不硬加，先提示统一单位。"
                "示例：`T1 延误 2 分钟，T2 延误 3 分钟，总延误是多少` → 5 分钟。")
    elif any(k in t for k in ("重叠", "相交", "交叠")):
        body = ("左闭右开区间 [a,b) 与 [c,d) 重叠 ⇔ max(a,c) < min(b,d)；端点相接不算重叠"
                "（闭端点会在端点处算重叠）。示例：`T1 [0,8) 和 T2 [8,10) 会重叠吗` → 不重叠。")
    elif ("最小" in t and "延误" in t) or "单线" in t or "顺序占用" in t:
        body = ("在给定列车（计划进入时刻、占用时长）上枚举先后次序，并满足最小间隔（题面没给按 0）："
                "每列车实际开始 = max(前车结束 + 最小间隔, 本车计划进入)，延误 = 实际开始 − 计划进入，"
                "取总延误最小的次序；列车太多（全排列超上限）会明说拒绝枚举。"
                "示例：`T1（计划 0 时进入，占用 2）、T2（计划 1 时进入，占用 2），最小间隔 1，最小总延误是多少` → 2。")
    elif "每小时" in t or "一小时" in t or "能力" in t:
        body = "每小时能力 = 60 ÷ 最小间隔（分钟），向下取整；示例：`最小间隔 3 分钟，每小时能发几列`。"
    else:
        body = ("已登记的确定性算式：行程时间 / 平均速度 / 每小时能力 / 通行能力与需求比 / "
                "速度单位换算 / 时间单位换算核对 / 同单位求和 / 区间重叠 / 单线顺序占用最小延误；"
                "具体题型见「你能干什么」里的计算清单，单条问法如「通行能力怎么算」。")
    return (
        "这是本系统已登记的确定性算式，不是拍脑袋估：\n    " + body + "\n"
        "    没有给全带单位的数值时，系统只追问缺的量（不猜单位）；没有对应题型的公式不会被硬套。"
    )


def formula_en(text: str) -> str:
    low = (text or "").lower()
    if "average speed" in low:
        body = ("average speed = distance ÷ time (distance in km, time converted to hours; result in km/h). "
                "Example: \"120 km takes 2 hours, what is the average speed?\".")
    elif "travel" in low or "duration" in low:
        body = ("travel time = distance ÷ speed (unify units first: km with km/h; convert the hour result to minutes). "
                "Example: \"120 km at 80 km/h, how long does it take?\" → 1.5 hours = 90 min; the system attaches an "
                "independent recomputation card.")
    elif ("capacity" in low and "demand" in low) or "excess demand" in low:
        body = ("excess demand = max(demand − capacity, 0); demand > capacity is reported as exceeding capacity "
                "with the difference, otherwise the excess is 0. Example: \"section capacity 1800 veh/h, "
                "demand 1950 veh/h, how much is exceeded?\" → 150 veh/h.")
    elif ("convert" in low or "conversion" in low) and ("km/h" in low or "m/s" in low):
        body = ("1 m/s = 3.6 km/h; km/h → m/s: divide by 3.6; m/s → km/h: multiply by 3.6. "
                "Example: \"90 km/h equals how many m/s?\" → 25 m/s.")
    elif ("convert" in low or "conversion" in low) and any(
            k in low for k in ("hour", "minute", "second", "unit conversion")):
        body = ("convert both time quantities to seconds: 1 hour = 60 min = 3600 s; equal values are reported as "
                "conversion correct, unequal values as incorrect with both second values. Example: \"Required stop "
                "45 s; system output 0.75 min; is the conversion correct?\" → 45 s = 45 s, correct.")
    elif any(k in low for k in ("sum", "total delay", "add")) and "minimum" not in low:
        body = ("add values only when units match (unit unchanged); mixed units are not summed. "
                "Example: \"T1 delay 2 min, T2 delay 3 min, total delay?\" → 5 min.")
    elif any(k in low for k in ("overlap", "intersect")):
        body = ("for half-open windows [a,b) and [c,d): overlap iff max(a,c) < min(b,d); touching endpoints do not "
                "overlap. Example: \"Do T1 [0,8) and T2 [8,10) overlap?\" → no.")
    elif "minimum" in low and "delay" in low or "single track" in low or "single-track" in low or "ordering" in low:
        body = ("enumerate orderings of the given trains (planned entry time, occupancy duration) subject to the "
                "minimum gap (default 0): actual start = max(previous end + gap, planned entry), delay = actual "
                "start − planned entry, choose the order with minimum total delay; refuse enumeration when the "
                "train count exceeds the limit. Example: \"T1 (planned 0, duration 2), T2 (planned 1, duration 2), "
                "gap 1, minimum total delay?\" → 2.")
    elif "per hour" in low or "trains" in low or "capacity" in low:
        body = ("trains per hour = floor(60 ÷ minimum headway in minutes); example: "
                "\"minimum headway 3 minutes, how many trains per hour?\".")
    else:
        body = ("registered deterministic formulas: travel time / average speed / trains per hour / capacity vs "
                "demand / speed unit conversion / time unit conversion check / same-unit sum / interval overlap / "
                "single-track minimum total delay; see the computation list under 'What can you do?'.")
    return (
        "This is a registered deterministic formula, not a guess:\n    " + body + "\n"
        "    When the required unit-bearing values are missing, the system only asks for the missing quantity "
        "(it does not guess units); no formula is forced onto an unregistered question type."
    )