"""N77（D-92）转交模式 / N78（D-93）术语扩源 / N79（D-94）计算题型扩容 的验收测试。

三条主线：
    1. 转交：四族各命中一次、带数字不进转交、交接单字段齐、契约里 `handoff` 有值、
       正文不许出现"能解决/保证"这类话术。
    2. 术语：新 7 条可查、全是 P 级、不重名、别名不撞车、标准 42 条一条没动。
    3. 计算：三种新题型能解、能**独立复算**、卡片字段齐；且它们**没有抢**已有的判定题。

注意本仓库的真实接口形状（别按直觉写）：
    solve(text) -> NumericResult(task, status, value, proof, diagnostics, note)
    verify(res) -> list[Check]，吃的是 NumericResult（不是 text+value）
    card(text) -> dict，成功时 passed 是**校验通过条数**，配 n_checks / all_passed
"""

from __future__ import annotations

import pytest

from tfm.explain import answer
from tfm.llm.contract import SCHEMA_VERSION, ask_json
from tfm.modes import handoff as H
from tfm.modes import terms
from tfm.numeric import card, solve, verify

# ---------------------------------------------------------------- N77 转交

FAMILY_CASES = [
    ("明天早高峰会不会堵", "prediction"),
    ("下周客流会涨吗", "prediction"),
    ("帮我排个运行图", "optimization"),
    ("这个站怎么优化股道运用", "optimization"),
    ("现在几列车在线上", "realtime"),
    ("此刻现场情况怎么样", "realtime"),
    ("你觉得这个方案好吗", "chitchat"),
    ("给我讲个笑话", "chitchat"),
]


class TestHandoffRouting:
    @pytest.mark.parametrize("q,kind", FAMILY_CASES)
    def test_四族各命中(self, q, kind):
        assert H.family_of(q) == kind
        assert H.looks_handoff(q) is True
        a = answer(q)
        assert a.mode == "handoff"
        assert a.grade == "D"
        assert a.action == "refuse"
        assert a.verdict == "NOT_APPLICABLE"

    def test_带数字不进转交(self):
        """「T1 [0,8) 会不会晚点」已经给了对象、指望我判，走原管线。"""
        q = "T1 [0,8) 进入 BC，会不会晚点"
        assert H.looks_handoff(q) is False
        assert answer(q).mode != "handoff"

    def test_释义优先于转交(self):
        """「晚点是什么意思」是问定义，不是问预测。"""
        assert answer("晚点是什么意思").mode == "definition"

    def test_自述优先于转交(self):
        assert answer("你能干什么").mode == "capability"

    def test_空串与纯空白(self):
        assert H.looks_handoff("") is False
        assert H.looks_handoff("   ") is False

    def test_多族命中取最先出现那个(self):
        assert H.family_of("怎么优化，明天会不会堵") == "optimization"
        assert H.family_of("明天会不会堵，怎么优化") == "prediction"


class TestHandoffPayload:
    @pytest.mark.parametrize("kind", list(H.FAMILIES))
    def test_交接单字段齐(self, kind):
        box = H.handoff_payload(kind)
        assert set(box) == {"kind", "kind_cn", "need", "from_where", "why_not", "instead"}
        assert box["kind"] == kind
        assert box["kind_cn"] == H.FAMILIES[kind]["cn"]
        assert box["need"] and box["from_where"] and box["why_not"]
        assert box["instead"], "「我能答的那一小块」不能空——这是交接单里最有用的部分"
        assert "\n" not in box["why_not"]

    def test_契约里带交接单(self):
        assert SCHEMA_VERSION == "1.4"
        p = ask_json("明天早高峰会不会堵")
        assert p["schema_version"] == "1.4"
        assert p["mode"] == "handoff"
        assert p["handoff"]["kind"] == "prediction"
        assert p["handoff"]["instead"]
        assert p["compute"] is None

    def test_非转交时_handoff_为空(self):
        p = ask_json("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert p["handoff"] is None

    def test_caveat_说清不是能力评价(self):
        p = ask_json("帮我排个运行图")
        joined = "".join(p["caveats"])
        assert "转交" in joined
        assert "不代表别处一定能解" in joined

    @pytest.mark.parametrize("kind", list(H.FAMILIES))
    def test_不许替别人打包票(self, kind):
        box = H.handoff_payload(kind)
        blob = box["why_not"] + box["need"] + box["from_where"]
        for bad in ("保证", "一定能", "肯定能", "必然解决", "包解决"):
            assert bad not in blob

    def test_回述取最有信息量的词(self):
        """「明天早高峰会不会堵」不许回述成「「明天」这件事我不做」——那像在拒绝日期。"""
        text = answer("明天早高峰会不会堵").text
        assert text.startswith("「会不会堵」"), text.splitlines()[0]
        assert answer("帮我排个运行图").text.startswith("「排个运行图」")

    def test_正文包含四要素(self):
        text = answer("明天早高峰会不会堵").text
        for key in ("缺什么", "从哪来", "为什么", "我能答"):
            assert key in text


# ---------------------------------------------------------------- N78 术语

NEW_TERMS = ["余量", "需求", "开闭区间", "方向口径", "晚点", "拥堵", "转交"]


class TestTermExpansion:
    @pytest.mark.parametrize("name", NEW_TERMS)
    def test_新条目可查且为P级(self, name):
        t = terms.exact(name)
        assert t is not None, f"{name} 没进表"
        assert t.kind == "project", f"{name} 必须是 P 级项目定义，不许冒充标准条文"
        assert t.definition and t.quote

    def test_不覆盖的条目要说清不覆盖(self):
        for name in ("晚点", "拥堵"):
            assert "不判" in terms.exact(name).definition

    def test_条目不重名(self):
        names = [t.term for t in terms.load()]
        assert len(names) == len(set(names))

    def test_别名不撞车(self):
        seen: dict[str, str] = {}
        for t in terms.load():
            for alias in (t.term, *t.aliases):
                key = alias.strip()
                assert key not in seen or seen[key] == t.term, (
                    f"别名 {key} 被 {seen.get(key)} 与 {t.term} 共用"
                )
                seen[key] = t.term

    def test_标准条目引文仍逐字可查(self):
        """A 级靠原文，扩源不许动它。抽查三条。"""
        for name in ("列车", "线路段", "列车位置"):
            t = terms.exact(name)
            assert t is not None and t.kind != "project"
            assert t.quote and t.line > 0

    def test_总数与构成(self):
        rows = terms.load()
        n_std = sum(1 for t in rows if t.kind != "project")
        assert len(rows) >= 56
        assert n_std == 42, "标准条目数变化了——扩源只许加 P 级"


# ---------------------------------------------------------------- N79 计算

CALC_CASES = [
    ("T1 从 A 到 B 距离 120 km，速度 80 km/h，需要多长时间", "travel_time", 90.0),
    ("T1 走 120 km 用了 1.5 小时，平均速度是多少", "speed_from_time", 80.0),
    ("最小间隔 3 分钟，一小时最多能开多少列", "headway_capacity", 20.0),
]


class TestCalcTasks:
    @pytest.mark.parametrize("q,task,want", CALC_CASES)
    def test_能解且能复算(self, q, task, want):
        res = solve(q)
        assert res.task == task
        assert res.value == pytest.approx(want, abs=1e-6)
        checks = verify(res)
        assert checks, "复算必须给出逐项校验"
        assert all(c.ok for c in checks), f"复算未过：{[c for c in checks if not c.ok]}"

    @pytest.mark.parametrize("q,task,_w", CALC_CASES)
    def test_卡片字段齐(self, q, task, _w):
        c = card.card(q)
        assert c["task"] == task
        assert c["status"] == "ENTAILED"
        assert c["all_passed"] is True
        assert c["passed"] == c["n_checks"] >= 2
        assert c["task_cn"] and c["formula"]
        assert c["reproduce"].startswith("python -m tfm.numeric.card")
        assert c["inputs"]

    def test_答案带复算卡(self):
        a = answer("T1 从 A 到 B 距离 120 km，速度 80 km/h，需要多长时间")
        assert a.mode == "compute"
        assert a.grade == "B"
        assert a.detail["compute"]["all_passed"] is True

    def test_单位换算没被新题型抢走(self):
        r = solve("任务要求列车在站停留 45 s。系统输出停留时间为 0.75 min。问：换算是否正确？")
        assert r.task == "unit_convert"

    def test_间隔判定没被抢走(self):
        """「最小间隔 3 分钟，BC 段是否满足间隔」是判定题，不是算每小时能力。"""
        assert solve("最小间隔 3 分钟，BC 段是否满足间隔").task == "none"

    def test_缺单位不硬猜(self):
        """没有单位的「距离 120 / 速度 80」不许当成 km 与 km/h。"""
        r = solve("距离 120，速度 80，需要多长时间")
        assert r.task == "none"
        assert card.card("距离 120，速度 80，需要多长时间")["grade"] == "D"

    def test_公式表覆盖全部题型(self):
        from tfm.numeric.tasks import TASKS

        assert len(TASKS) >= 8
        assert len(card.TASK_CN) == len(card.FORMULA) >= 9
        for name in ("travel_time", "speed_from_time", "headway_capacity"):
            assert name in card.TASK_CN and name in card.FORMULA

    def test_转交没有吃掉计算题(self):
        for q, _t, _w in CALC_CASES:
            assert answer(q).mode == "compute"

    def test_量纲换算正确(self):
        """120 km ÷ 80 km/h = 1.5 h = 90 min；错成 90 s 就会被复算抓住。"""
        c = card.card(CALC_CASES[0][0])
        assert c["inputs"]["distance_m"] == pytest.approx(120000.0)
        assert c["inputs"]["speed_mps"] == pytest.approx(80 / 3.6, rel=1e-5)
        assert c["value"] == pytest.approx(90.0)
