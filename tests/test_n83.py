"""N83（D-98）：系统追问「缺一格」，用户下一句补上——要接住，别重读成新问题。

这一条是真机试用（企-1 铁路局工程师）撞出来的：
    问：最小间隔 3 分钟，BC 段是否满足间隔
    答：该区段上还没有任何占用窗，判不了间隔（缺 window_fix）
    问：T1 占用 [0,8)，T2 占用 [3,11)      ← 用户照着问了，系统回「列车或区段指代不明」
系统自己问的、用户照答了、系统不认——这是对话断线。

这些断言走**真实入口** `tools/ask.py` 的交互循环（重定向 stdin/stdout），
不是只测底层 `ClarifySession`（那条早就有测试了，断的是 CLI 这一层）。
"""

from __future__ import annotations

import importlib.util
import pytest
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_ask():
    spec = importlib.util.spec_from_file_location("tfm_ask_cli", ROOT / "tools" / "ask.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_cli(lines: list[str]) -> str:
    """把几行喂给 `tools/ask.py` 的交互模式，返回它打印的全部文字。"""
    mod = _load_ask()
    buf = io.StringIO()
    old_in, old_out = sys.stdin, sys.stdout
    sys.stdin, sys.stdout = io.StringIO("\n".join(lines) + "\n"), buf
    try:
        mod.main([])
    finally:
        sys.stdin, sys.stdout = old_in, old_out
    return buf.getvalue()


Q_GAP = "最小间隔 3 分钟，BC 段是否满足间隔"
A_WIN = "T1 占用 [0,8)，T2 占用 [3,11)"


class Test缺一格能补上:
    def test_照问补窗就收敛(self):
        out = run_cli([Q_GAP, A_WIN, "/quit"])
        assert "〔缺一格〕window_fix" in out
        assert "T1 占用 [0,8)，T2 占用 [3,11)" in out
        assert "〔动作〕explain" in out
        assert "REFUTED" in out
        # 不能再出现「列车或区段指代不明」那种重读
        assert "指代不明" not in out

    def test_补过之后能接着问为什么(self):
        out = run_cli([Q_GAP, A_WIN, "为什么", "/quit"])
        assert "你在问上一问的依据" in out
        # 依据里引的是补完之后的规范句
        assert "是否满足最小间隔" in out

    def test_补过之后不再挂在待补状态(self):
        out = run_cli([Q_GAP, A_WIN, "红绿灯是什么", "/quit"])
        assert "本库没有收录" in out
        assert "没收" not in out


class Test退出与退路:
    def test_取消放弃这一格(self):
        out = run_cli([Q_GAP, "取消", "BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗", "/quit"])
        assert "这一格不补了" in out
        assert "未超过容量" in out

    def test_没有待补时说清没有(self):
        out = run_cli(["取消", "/quit"])
        assert "现在没有待补的格" in out

    def test_不合格式的补充先提醒一次(self):
        out = run_cli([Q_GAP, "讲个笑话", "/quit"])
        assert "〔没收〕" in out
        assert "取消" in out

    def test_连着两句都不像补充就退回新问题(self):
        # 别把人卡在补全里：第二句开始当新问题处理
        out = run_cli([Q_GAP, "讲个笑话", "红绿灯是什么", "/quit"])
        assert "本库没有收录" in out


class Test能力边界单列一族:
    """家长问「能替代调度员吗」——问的是能力边界，不是主观评价。"""

    @pytest.mark.parametrize("q", ["以后能替代调度员吗", "你会取代调度员吗", "能代替人工吗"])
    def test_替代类问题进能力边界族(self, q):
        from tfm.explain import answer
        a = answer(q)
        assert a.mode == "handoff"
        h = a.detail["handoff"]
        assert h["kind"] == "boundary"
        assert "能力边界" in h["kind_cn"]
        # 不再说成「主观评价」或「从哪来：通用对话模型」
        assert "主观评价" not in a.text
        assert "通用对话模型" not in a.text
        # 给一句真能跑的替代问法
        assert "你能干什么" in a.text

    def test_闲聊仍归闲聊(self):
        from tfm.explain import answer
        a = answer("讲个笑话")
        assert a.detail["handoff"]["kind"] == "chitchat"


class Test补格会话仍是那一句话:
    def test_状态归属(self):
        """`recall` 从补完的题面里取回规范句——不然「为什么」会答成「没有上一问」。"""
        from tfm.explain import answer
        from tfm.llm.dialog import ClarifySession
        from tfm.nlu import followup as F

        s = ClarifySession(Q_GAP)
        s.ask()
        s.supply(A_WIN)
        ans = answer(s.question)
        t = F.recall(s.question, ans)
        assert t is not None and t.kind == "gap"
        assert t.canonical == "BC 区段最小间隔为 3。T1 占用 [0,8)，T2 占用 [3,11)，是否满足最小间隔？"
        assert F.plan("为什么", t).kind == "why"