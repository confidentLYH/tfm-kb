"""N75（D-90）可复算卡 + N76（D-91）能力自述。

两条都不能抢判定：带数字的句子仍是判定题，"什么是列车"仍是释义。
"""

from __future__ import annotations

import json

from tfm.explain import answer
from tfm.llm.contract import SCHEMA_VERSION, ask_json
from tfm.modes import capability
from tfm.numeric.card import TASK_CN, card

Q_CAP = "某区段通行能力 1800 veh/h，需求 1950 veh/h。超出多少？"
Q_OK = "某区段通行能力 2000 veh/h，需求 1950 veh/h。超出多少？"


class TestComputeCard:
    def test_卡有输入公式与逐项校验(self):
        box = card(Q_CAP)
        assert box["task"] == "capacity_demand"
        assert box["task_cn"] == TASK_CN["capacity_demand"]
        assert box["inputs"]["capacity"] == 1800
        assert box["inputs"]["demand"] == 1950
        assert box["formula"]
        assert box["checks"] and all("name" in c and "ok" in c for c in box["checks"])

    def test_复跑命令能指回原题(self):
        box = card(Q_CAP)
        assert box["reproduce"].startswith("python -m tfm.numeric.card ")
        assert "1800" in box["reproduce"]

    def test_全部通过才给_B_级(self):
        assert card(Q_CAP)["grade"] == "B"
        assert card(Q_CAP)["all_passed"] is True

    def test_非数值任务给_D_级而不是编一个数(self):
        box = card("交通是什么")
        assert box["task"] == "none"
        assert box["grade"] == "D"
        assert box["value"] is None

    def test_数值答案带_mode_compute_与卡(self):
        a = answer(Q_CAP)
        assert a.mode == "compute" and a.grade == "B"
        assert a.detail["compute"]["inputs"]["capacity"] == 1800

    def test_契约_1_3_带_compute_字段(self):
        p = ask_json(Q_CAP)
        assert p["schema_version"] == SCHEMA_VERSION == "1.3"
        assert "compute" in p
        assert p["compute"]["task"] == "capacity_demand"
        assert p["mode"] == "compute" and p["grade"] == "B"
        assert any("复算" in c for c in p["caveats"])

    def test_非计算题的_compute_为_None(self):
        p = ask_json("什么是列车")
        assert p["compute"] is None
        assert p["mode"] == "definition"

    def test_澄清时不会把_D_说成_B(self):
        # 只给能力不给需求：缺参数。若走数值层澄清，等级必须是 D；
        # 若被结构层接手，则不得带 compute 卡（两者都不能假装算过）。
        p = ask_json("某区段通行能力 1800 veh/h，超出多少？")
        if p["action"] == "clarify" and p["mode"] == "compute":
            assert p["grade"] == "D"
            assert p["compute"]["grade"] == "D"
        else:
            assert p["compute"] is None


class TestCapability:
    def test_问能力有结构化清单(self):
        a = answer("你能干什么")
        assert a.mode == "capability" and a.grade == "P"
        for key in ("① 判定", "② 计算", "③ 释义", "我不会的"):
            assert key in a.text

    def test_清单里的数字来自当前代码(self):
        from tfm.bench.verifiable import CASES
        from tfm.modes.terms import load

        text = capability.render()
        assert str(len(CASES)) in text
        assert str(len(load())) in text

    def test_带数字的句子不被自述抢走(self):
        assert capability.looks_capability("BC 段容量 2，能不能放 3 列车") is False
        a = answer("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        assert a.mode is None

    def test_释义优先于自述(self):
        a = answer("什么是列车")
        assert a.mode == "definition"

    def test_能力自述带_P_级_caveat(self):
        p = ask_json("你能做什么")
        assert p["mode"] == "capability"
        assert any("能力自述" in c for c in p["caveats"])
        assert p["compute"] is None

    def test_未知问法不受影响(self):
        a = answer("列车晚点")
        assert a.mode is None

    def test_契约可序列化(self):
        json.dumps(ask_json("你能干什么"), ensure_ascii=False, allow_nan=False)
