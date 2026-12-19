"""N73 / D-88：问法归一（同义说法 → 规范句）的验收。

四组断言，对应四件不同的事：

- **认得出**：同一件事的十来种说法，读出来的题类与取值一致（`test_别名` 逐个点名）；
- **不越界**：模糊阈值、方向口径、带时刻、坏窗四类**必须不归一**——这四类一旦被"改写"
  就会把「约 3」拍成「3」、把「按方向/不按方向」抹成能判；
- **不倒退**：题库 116 题指标一项不降（这是 N73 最重要的一条，改法就靠它兜住）；
- **可解释**：归一过的结果在 `detail.nlu` 里写清读到了什么，正文也念出规范句。
"""

from __future__ import annotations

from tfm.explain import answer
from tfm.llm.contract import ask_json
from tfm.nlu import read
from tfm.nlu import utterance as U


# --------------------------------------------------------------- 认得出
class TestAliases:
    """同一件事的不同说法，读出来必须是同一个槽位。"""

    def test_容量四种说法读同一个值(self):
        for q in (
            "BC 区段容量 2，是否超容量？",
            "闭塞分区 BC 的通过能力是 2 列，够不够用",
            "B到C这一段最多能放 2 列，会不会挤",
            "站间 B—C 通行能力 2，装得下吗",
        ):
            rd = read(q)
            assert rd.kind == "capacity", q
            assert rd.section == "Section_BC", q
            assert rd.cap == 2.0, q

    def test_间隔三种说法(self):
        for q, want in (
            ("BC 区段间隔 3，是否满足？", 3.0),
            ("BC 段两趟车起码要隔 3 分钟，够不够", 3.0),
            ("BC 段要求是 2 分钟，间隔够吗", 2.0),
        ):
            rd = read(q)
            assert rd.kind == "gap", q
            assert rd.gap == want, q

    def test_速度与限速都能读(self):
        rd = read("BC 段限速 80，T1 跑 90，超速了吗")
        assert (rd.kind, rd.speed, rd.limit) == ("speed", 90.0, 80.0)
        rd = read("T1 在 BC 区段开到 100 公里每小时，那里限速 80")
        assert (rd.speed, rd.limit) == (100.0, 80.0)

    def test_区段四种写法(self):
        for q in ("B—C 区段容量 2", "B-C 段容量 2", "B 到 C 之间容量 2",
                  "闭塞分区 BC 容量 2", "区段 BC 容量 2"):
            assert read(q).section == "Section_BC", q

    def test_中文数词只改量词前的数字(self):
        # 「两列车」是计数，不是阈值；阈值仍由数字读
        rd = read("两列车同时在 BC 段，容量是 2，够用不")
        assert rd.cap == 2.0 and rd.kind == "capacity"

    def test_发车时刻不当占用窗(self):
        rd = read("B—C 最小追踪间隔 3 分钟，T1 8:00 发、T2 8:02 发，违反了吗")
        assert rd.windows == ()
        assert rd.departures, "发车时刻要被记下来"
        assert "发车" in rd.note


# --------------------------------------------------------------- 不越界
class TestNotNormalized:
    """这四类**必须**拒绝归一。它们各自的失败方式都很贵：

    - 模糊阈值 → 把「约 3」当 3，直接判出一个用户没说的结论；
    - 方向口径 → 抹掉否定/矛盾，把「读不准」变成「能判」；
    - 带时刻 → 把「那一刻」偷换成「峰值」；
    - 坏窗 → 把「窗写坏了」说成「没有窗」。
    """

    def test_模糊阈值不归一(self):
        for q in ("BC 区段容量 1 左右，是否超容量？",
                  "BC 区段最小间隔 3 到 5 分钟，是否满足？",
                  "BC 区段最小间隔 3 余分钟，是否满足？"):
            rd = read(q)
            assert rd.vague is True, q
            assert rd.usable is False, q

    def test_方向口径不归一(self):
        for q in ("BC 区段容量 2，按方向计，是否超容量？",
                  "BC 区段容量 2，只算上行，是否超容量？",
                  "BC 区段容量 2，不能不按方向，是否超容量？",
                  "先不管那些车，BC 区段容量 2，是否超容量？"):
            rd = read(q)
            assert rd.direction_sensitive is True, q
            assert rd.usable is False, q

    def test_带时刻不归一(self):
        rd = read("T1 占用 [0,5)，T2 占用 [5,10)，B—C 区段容量为 1，15 时是否超容量？")
        assert rd.has_time is True
        assert rd.usable is False

    def test_坏窗不归一(self):
        for q in ("T1 占用 [0,0)，T2 占用 [0,5)，B—C 区段容量为 1，是否超容量？",
                  "T1 占用 [0,5)，T2 占用 [20,10)，B—C 区段容量为 1，是否超容量？"):
            rd = read(q)
            assert rd.broken_window is True, q
            assert rd.usable is False, q

    def test_不补单位(self):
        # 单位没写就是没写：补 km/h 等于替用户认口径（N39 / D-50）
        rd = read("BC 区段，T1 速度记为 30，是否超速？")
        assert rd.speed == 30.0 and rd.speed_unit is None
        assert "km/h" not in rd.canonical()


# --------------------------------------------------------------- 行为
class TestAnswerBehaviour:
    def test_口语容量题给出结论(self):
        a = answer("上限 2 列的 B—C 段，T1 [0,8) 和 T2 [6,10) 全在，装得下吗")
        assert a.action == "explain"
        assert a.verdict == "ENTAILED"

    def test_口语间隔题给出结论(self):
        # 间隔 2（12-10）< 要求 3 → 违反；同一句话换成"起码要隔"也说得出结论
        a = answer("BC 区间两趟车起码要隔 3 分钟，T1 [0,10)，T2 [12,20)，够不够")
        assert a.action == "explain" and a.verdict == "REFUTED"
        b = answer("BC 区间两趟车起码要隔 1 分钟，T1 [0,10)，T2 [12,20)，够不够")
        assert b.action == "explain" and b.verdict == "ENTAILED"

    def test_口语超速题给出结论(self):
        a = answer("BC 段限速 80，T1 跑 90，超速了吗")
        assert a.action == "explain" and a.verdict == "REFUTED"

    def test_归一后正文念出规范句(self):
        a = answer("BC 段限速 80，T1 跑 90，超速了吗")
        assert "归一为" in a.text
        assert any(t.startswith("nlu:canonical") for t in a.trace)

    def test_缺槽位时问具体那一格(self):
        a = answer("B到C这一段最多能放几列车？现在T1、T2都在上面，会不会挤？")
        assert a.action == "clarify"
        assert {s["slot"] for s in a.slots} == {"capacity", "window_fix"}
        assert "可以照这样说" in a.text

    def test_读不出时给范围与例句(self):
        a = answer("这趟车会不会晚点")
        assert a.action == "refuse"
        assert "只判四类" in a.text
        assert "晚点" in a.text

    def test_有理由的拒答不被改写(self):
        # 「红灯，不必停车」的拒答理由是"否定会被误译"，属于**正确的**拒答，
        # 不能被归一层换成"我没读准"。
        a = answer("T1 红灯，不必停车。")
        assert a.action == "refuse"
        assert "不必停车" in a.text

    def test_契约里带出归一证据(self):
        payload = ask_json("BC 段限速 80，T1 跑 90，超速了吗")
        assert payload["check"]["nlu"]["kind"] == "speed"
        assert payload["check"]["nlu"]["canonical"].endswith("是否超速？")
        assert any("归一" in c for c in payload["caveats"])

    def test_可以关掉归一(self):
        q = "BC 段限速 80，T1 跑 90，超速了吗"
        assert answer(q, paraphrase=False) != answer(q)

    def test_规范句自身可再读(self):
        rd = read("BC 段限速 80，T1 跑 90，超速了吗")
        rd2 = read(rd.canonical())
        assert (rd2.kind, rd2.speed, rd2.limit) == (rd.kind, rd.speed, rd.limit)


# --------------------------------------------------------------- 不倒退
class TestBenchUnchanged:
    """题库 116 题：指标一项不许降。

    N73 的第一版就是把这条测出来的——初版归一让 12 道"该拒判"的题给出了结论
    （拒判正确率 1.0 → 0.6471）。归一的全部风险都集中在这。
    """

    def test_六项指标不变(self):
        from tfm.bench import verifiable

        m = verifiable.run()["metrics"]
        assert m["n_total"] == 116
        assert m["judge_accuracy"] == 1.0
        assert m["refusal_accuracy"] == 1.0
        assert m["hallucination_rate"] == 0.0
        assert m["evidence_completeness"] == 1.0
        assert m["clarify_actionable_rate"] == 1.0

    def test_已给结论的题一个字都不变(self):
        """`explain` 的题不经过归一层：正文、结论、码逐项相同。"""
        from tfm.bench import verifiable

        for row in verifiable.run()["rows"]:
            if row.get("action") != "explain":
                continue
            q = row["question"]
            a, b = answer(q), answer(q, paraphrase=False)
            if b.action != "explain":
                continue
            assert a.text == b.text, q
            assert a.verdict == b.verdict, q


# --------------------------------------------------------------- 结构
class TestShape:
    def test_reading没有结论字段(self):
        rd = read("BC 区段容量 2")
        assert not hasattr(rd, "verdict")
        assert not hasattr(rd, "status")

    def test_canonical只由槽位拼(self):
        rd = read("闭塞分区 BC 的通过能力是 2 列，够不够用")
        assert rd.canonical() == "BC 区段容量为 2。是否超容量？"

    def test_归一层不认识结论(self):
        # `tfm.nlu` 只读不判：对外只有 read / slots_of / retry，没有任何 verdict 入口
        import tfm.nlu as nlu

        assert set(nlu.__all__) == {"Reading", "read", "slots_of", "retry", "KIND_CN"}
        assert not any("verdict" in name for name in dir(nlu))
