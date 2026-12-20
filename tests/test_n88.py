"""N88（D-103）：第 5 轮 16 人真机试用撞出的四处修补。

试用方式：虚拟桌面（内置浏览器打开 http://127.0.0.1:8765/ 的「问一句」页签）+ Windows 终端
（`.\run.cmd` 交互模式）+ 真实 JSONL 批处理（`python -m tfm.serve --in`）。
每条断言对应一位模拟用户的原话，防止以后改词表又退回去。

试用明细：docs/TRIAL_12_USERS.md §11。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestRunCmdEncoding:
    """真机终端：`.\run.cmd` 报「'細Windows' 不是内部或外部命令」——UTF-8 中文注释 + LF 被 cmd 读坏。"""

    def test_run_cmd_是纯_ascii_且_crlf(self):
        b = (ROOT / "run.cmd").read_bytes()
        assert all(x < 128 for x in b), "run.cmd 不能含非 ASCII 字节（cmd 按 ANSI 读批处理）"
        assert b"\r\n" in b, "run.cmd 必须是 CRLF 换行"
        assert b.replace(b"\r\n", b"").count(b"\n") == 0, "不能混入单独的 LF"

    def test_run_cmd_仍然走_Bypass_拉起_run_ps1(self):
        s = (ROOT / "run.cmd").read_text(encoding="ascii")
        assert "-ExecutionPolicy Bypass" in s
        assert "run.ps1" in s and "%~dp0" in s

    def test_web_ask_cmd_也是_ascii(self):
        b = (ROOT / "web_ask.cmd").read_bytes()
        assert all(x < 128 for x in b)


class TestMetaApiAndLicense:
    """企-3 / 其-1：问 HTTP、批量、开源、许可证，原来全掉「这句我没读准」。"""

    def test_怎么调用接口_给出三条入口且不再提_deliverable(self):
        from tfm.explain import answer  # noqa: PLC0415

        a = answer("怎么调用你的接口")
        assert a.mode == "meta" and a.detail["meta"]["kind"] == "api"
        assert "tfm.serve.http" in a.text
        assert "session" in a.text
        assert "deliverable/" not in a.text

    def test_有_HTTP_服务吗_进_api(self):
        from tfm.explain import answer  # noqa: PLC0415

        a = answer("有 HTTP 服务吗")
        assert a.mode == "meta" and a.detail["meta"]["kind"] == "api"
        assert "/api/ask" in a.text

    def test_能批量处理吗_进_api(self):
        from tfm.explain import answer  # noqa: PLC0415

        a = answer("能批量处理吗")
        assert a.mode == "meta" and a.detail["meta"]["kind"] == "api"
        assert "tfm.serve --in" in a.text

    def test_开源与许可证按仓库根目录现场回答(self):
        from tfm.explain import answer  # noqa: PLC0415

        for q in ("这个项目开源吗", "这个项目用什么许可证"):
            a = answer(q)
            assert a.mode == "meta" and a.detail["meta"]["kind"] == "license", q
            assert "LICENSE" in a.text
            # 仓库根目前没有 LICENSE：不许替作者说「已开源（MIT）」
            assert "没有声明开源许可证" in a.text or "以该文件原文为准" in a.text


class TestHandoffCuesN88:
    """师-3 信号配时 / 其-4 写科普文案：原来落签名拒答，现在是带交接单的转交。"""

    def test_信号配时进优化转交(self):
        from tfm.explain import answer  # noqa: PLC0415

        a = answer("能帮我做信号配时吗")
        assert a.mode == "handoff" and a.detail["handoff"]["kind"] == "optimization"

    def test_写科普文案进_handoff(self):
        from tfm.explain import answer  # noqa: PLC0415

        a = answer("帮我写一段关于拥堵的科普文案")
        assert a.mode == "handoff" and a.detail["handoff"]["kind"] == "chitchat"


class TestIntervalWindowRewriteN88:
    """师-2 真机原话：`把 T2 改成 [8,9) 呢`——原来只因多了一个“把”就拒答；`T2 改成…` 本来就能接。"""

    def test_带把字的区间换窗追问也接得住(self):
        from tfm.serve.handler import handle  # noqa: PLC0415
        from tfm.serve.session import SessionStore  # noqa: PLC0415

        s = SessionStore()
        r1 = handle({"id": "1", "question": "T1 [0,8) 和 T2 [8,10) 会不会被判成重叠",
                     "session": "t88"}, sessions=s)
        assert r1["response"]["verdict"] == "REFUTED"
        r2 = handle({"id": "2", "question": "把 T2 改成 [8,9) 呢", "session": "t88"}, sessions=s)
        resp = r2["response"]
        assert resp["mode"] == "compute"
        assert resp["verdict"] == "REFUTED"
        assert "b2=9.0" in resp["answer"]
        assert r2["session"]["followed"]
        assert "把 T2 的占用窗换成 [8,9)" in r2["session"]["followed"]

    def test_没说改哪段窗时仍要问清车次(self):
        from tfm.serve.handler import handle  # noqa: PLC0415
        from tfm.serve.session import SessionStore  # noqa: PLC0415

        s = SessionStore()
        handle({"id": "1", "question": "T1 [0,8) 和 T2 [8,10) 会不会被判成重叠",
                "session": "t88b"}, sessions=s)
        r = handle({"id": "2", "question": "改成 [8,9) 呢", "session": "t88b"}, sessions=s)
        assert r["response"]["mode"] == "followup"
        assert "带上车次" in r["response"]["answer"]


class TestEnglishDefinition:
    """其-3 留学生：`What is capacity?` 原来被容量判定接走，反问区段/占用窗。"""

    def test_what_is_capacity_走释义并答容量(self):
        from tfm.explain import answer  # noqa: PLC0415

        a = answer("What is capacity?")
        assert a.mode == "definition"
        assert "容量" in a.text
        assert a.verdict is None

    def test_英文定义句不抢判定题(self):
        from tfm.explain import answer  # noqa: PLC0415

        a = answer("What is capacity when BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
        # 带数字/窗的句子仍归判定（这里原句会被容量判定接走，绝不能变释义）
        assert a.mode != "definition"

    def test_别名表能查到_capacity(self):
        from tfm.modes import terms  # noqa: PLC0415

        t = terms.lookup("capacity")
        assert t is not None and t.term == "容量"