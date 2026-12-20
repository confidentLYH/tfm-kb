"""N84（D-99）：计算题也要能接追问——`120 km 跑 80 km/h 要多久` → `换成 100 km/h 呢`。

12 人真机复跑（N83）留下的第一条短板就写着「计算题不接追问」：
上一问是 `travel_time`（没有规范句），第二句「换成 100 km/h 呢」落兜底。
现在计算题上一轮记成 `Turn(task=...)`，追问时按任务把上一问原话里的那个数换掉，
再交给**同一条**算术管线（`solve` → `verify` → `answer_numeric`）。

顺带钉住一个真机上撞出来的算术复算 bug：`最小间隔 4 分钟，一小时能开几列`
原先复算不过（proof 里 headway_h 四舍五入到 6 位，15×0.066667=1.000005 被 1e-9 卡掉），
退成澄清。现在 1–60 分钟的间隔都要能算出来。
"""

from __future__ import annotations

import importlib.util
import io
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_ask():
    spec = importlib.util.spec_from_file_location("tfm_ask_cli_n84", ROOT / "tools" / "ask.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_cli(lines: list[str]) -> str:
    mod = _load_ask()
    buf = io.StringIO()
    old_in, old_out = sys.stdin, sys.stdout
    sys.stdin, sys.stdout = io.StringIO("\n".join(lines) + "\n"), buf
    try:
        mod.main([])
    finally:
        sys.stdin, sys.stdout = old_in, old_out
    return buf.getvalue()


class Test行程时间接追问:
    def test_换速度(self):
        out = run_cli(["120 km 跑 80 km/h 要多久", "换成 100 km/h 呢", "/quit"])
        assert "数值 90" in out
        assert "按上一问补成：120 km 跑 100 km/h 要多久" in out
        assert "数值 72" in out

    def test_换距离(self):
        out = run_cli(["120 km 跑 80 km/h 要多久", "距离改成 240 km 呢", "/quit"])
        assert "按上一问补成：240 km 跑 80 km/h 要多久" in out
        assert "数值 180" in out

    def test_算不出来的量要直说而不是落兜底(self):
        """「如果 2 小时跑完呢」：用时是算出来的结果，不能当条件改——要明说，不是『我没读准』。"""
        out = run_cli(["120 km 跑 80 km/h 要多久", "如果 2 小时跑完呢", "/quit"])
        assert "能换的数只有：距离、速度" in out
        assert "没读准" not in out

    def test_承接后仍可问为什么(self):
        out = run_cli(["120 km 跑 80 km/h 要多久", "换成 100 km/h 呢", "为什么", "/quit"])
        assert "你在问上一问的依据" in out
        assert "72" in out


class Test其它计算题:
    def test_平均速度换用时(self):
        out = run_cli(["120 km 用 2 小时跑完，平均速度是多少？", "改成 3 小时呢", "/quit"])
        assert "按上一问补成：120 km 用 3 小时跑完，平均速度是多少？" in out
        assert "数值 40" in out

    def test_间隔算能力换间隔(self):
        out = run_cli(["最小间隔 3 分钟，一小时能开几列？", "改成 4 分钟呢", "/quit"])
        assert "按上一问补成：最小间隔 4 分钟，一小时能开几列？" in out
        assert "数值 15" in out
        assert "〔缺一格〕" not in out

    def test_通行能力换需求(self):
        out = run_cli(["BC 段通行能力 1800 veh/h，需求 1950 veh/h。超出多少？",
                       "需求改成 2000 呢", "/quit"])
        assert "按上一问补成：BC 段通行能力 1800 veh/h，需求 2000 veh/h。超出多少？" in out
        assert "数值 200" in out

    def test_通行能力换能力(self):
        out = run_cli(["BC 段通行能力 1800 veh/h，需求 1950 veh/h。超出多少？",
                       "通行能力改成 2100 呢", "/quit"])
        assert "需求 1950" in out
        assert "结论：可证成立" in out

    def test_重叠换一段窗(self):
        out = run_cli(["T1 [0,8) 和 T2 [8,10) 会不会被判成重叠", "T2 换成 [7,10) 呢", "/quit"])
        assert "按上一问补成：T1 [0,8) 和 T2 [7,10) 会不会被判成重叠" in out
        assert "重叠 1 个单位" in out

    def test_重叠没说换哪段就问(self):
        out = run_cli(["T1 [0,8) 和 T2 [8,10) 会不会被判成重叠", "换成 [9,12) 呢", "/quit"])
        assert "带上车次号" in out
        assert "没读准" not in out


class Test间隔复算回归:
    @pytest.mark.parametrize("k", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 20, 30, 45, 60])
    def test_各种间隔都能算出来(self, k):
        from tfm.llm.contract import ask_json
        o = ask_json(f"最小间隔 {k} 分钟，一小时能开几列？")
        assert o["mode"] == "compute" and o["action"] == "explain"
        assert o["compute"]["task"] == "headway_capacity" and o["compute"]["all_passed"]
        if 60 % k == 0:  # 整除时应当是 ⌊60/k⌋ 列
            assert o["compute"]["value"] == float(60 // k)

    def test_四分钟恰好是十五列(self):
        from tfm.llm.contract import ask_json
        o = ask_json("最小间隔 4 分钟，一小时能开几列？")
        assert o["verdict"] == "ENTAILED" and o["compute"]["value"] == 15.0
        assert o["compute"]["passed"] == o["compute"]["n_checks"] == 2


class Test算题Turn本身:
    def test_remember_给出任务名(self):
        from tfm.explain import answer
        from tfm.nlu import followup as F
        q = "120 km 跑 80 km/h 要多久"
        t = F.remember(answer(q), q)
        assert t is not None and t.is_compute and t.task == "travel_time"
        assert t.canonical == "" and t.labels == "距离、速度"

    def test_判定题不走计算分支(self):
        from tfm.explain import answer
        from tfm.nlu import followup as F
        q = "BC 区段容量 2，T1 [0,8)，T2 [6,10)，是否超容量？"
        t = F.remember(answer(q), q)
        assert t is not None and not t.is_compute and t.canonical

    def test_释义题仍然不接(self):
        from tfm.explain import answer
        from tfm.nlu import followup as F
        assert F.remember(answer("进路是什么"), "进路是什么") is None

class Test中文单位与缺参数补数:
    def test_公里每小时也认(self):
        out = run_cli(["120 km 跑 80 公里每小时要多久", "换成 100 公里每小时呢", "/quit"])
        assert "数值 90" in out and "数值 72" in out
        assert "按上一问补成：120 km 跑 100 公里每小时要多久" in out

    def test_只给距离问多久要澄清缺速度(self):
        out = run_cli(["距离 120 公里，要跑多久", "80 km/h", "/quit"])
        assert "还差速度" in out
        assert "按上一问" not in out
        assert "数值 90" in out

    def test_裸数不猜单位(self):
        out = run_cli(["距离 120 公里，要跑多久", "80", "80 km/h", "/quit"])
        assert "〔没收〕" in out and "带单位" in out
        assert "数值 90" in out

    def test_缺用时补上(self):
        out = run_cli(["120 km 跑完，平均速度是多少？", "2 小时", "/quit"])
        assert "还差「用时」" in out or "缺用时" in out
        assert "数值 60" in out
