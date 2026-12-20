# -*- coding: utf-8 -*-
"""N99（D-114）：第 9 轮多角色 + 误操作试用暴露的纠正机制修补。

覆盖两类真实缺口：
1. `section` 槽位原来对任何非空文本都拼「… 区段。」，等待区段时收到一整句新问题
   也会被当区段注入，会话永远绕回同一个 clarify；现在只收区段名短答，拒收后
   连拒两次放行新问题。
2. 一次补多条窗时 `_merge_window` 原来只认第一条却把整句粘回题面，题面里已有的
   T2 窗被重复粘一遍 → `same_train_overlap`；现在逐车各自替换/追加。
3. 网页「问一句」：空提交提示、发送中禁用与并发保护、新会话作废旧响应（gen +
   AbortController）、「接着问」按钮直接发送、英文澄清等待态也给「接着问」示例。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tfm.llm.dialog import (
    SUPPLY_REJECTS,
    ClarifySession,
    SupplyRejected,
    _merge_window,
    _sentence,
)
from tfm.serve.handler import handle
from tfm.serve.session import SessionStore

ROOT = Path(__file__).resolve().parents[1]


def _session_ask(questions: list[str], sid: str = "n99"):
    st = SessionStore()
    outs = []
    for i, q in enumerate(questions, 1):
        outs.append(handle({"id": i, "question": q, "session": sid}, sessions=st))
    return outs


# ======================================================== 1. section 槽位校验
class TestSectionSupply:
    @pytest.mark.parametrize("raw", ["BC", "BC 区段", "B—C", "B-C", "Section_BC", " BC "])
    def test_valid_section_forms_are_accepted(self, raw):
        got = _sentence("section", None, raw)
        assert "区段" in got
        assert any(x in got for x in ("BC", "B—C", "B-C"))

    @pytest.mark.parametrize("raw", [
        "容量改成 1 呢",
        "不是区段",
        "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗",
        "随便写点",
    ])
    def test_full_sentences_are_rejected_not_injected(self, raw):
        with pytest.raises(SupplyRejected) as ei:
            _sentence("section", None, raw)
        assert ei.value.reason == "bad_section"
        assert ei.value.slot == "section"
        assert "区段名" in ei.value.hint

    def test_bad_section_reason_is_in_closed_set(self):
        assert "bad_section" in SUPPLY_REJECTS

    def test_waiting_section_rejects_junk_then_accepts_new_full_question(self):
        outs = _session_ask([
            "最小间隔改成 4 分钟呢",
            "容量改成 1 呢",
            "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗",
        ])
        first, second, third = [x["response"] for x in outs]
        assert first["action"] == "clarify"
        assert outs[0]["session"]["waiting"] == "section"
        assert second["action"] == "clarify"
        assert "〔没收〕" in second["answer"] and "区段名" in second["answer"]
        assert outs[1]["session"]["waiting"] == "section"
        # 第二次拒收触发「当新问题处理」，完整容量题不再被吞成区段
        assert third["action"] == "explain"
        assert third["verdict"] == "ENTAILED"
        assert outs[2]["session"]["waiting"] is None

    def test_waiting_section_accepts_short_answer_and_advances(self):
        outs = _session_ask([
            "最小间隔改成 4 分钟呢",
            "BC",
        ])
        first, second = [x["response"] for x in outs]
        assert outs[0]["session"]["waiting"] == "section"
        assert second["action"] == "clarify"
        assert outs[1]["session"]["waiting"] != "section"
        assert "BC 区段" in second["answer"] or "BC" in second.get("question", "")

    def test_two_junk_replies_release_the_wait(self):
        outs = _session_ask([
            "最小间隔改成 4 分钟呢",
            "不是区段",
            "还是不是区段",
        ])
        assert outs[0]["session"]["waiting"] == "section"
        assert "〔没收〕" in outs[1]["response"]["answer"]
        assert outs[2]["session"]["waiting"] != "section"


# ======================================================== 2. 多窗补答不重复
class TestMultiWindowMerge:
    def test_each_train_replaced_without_duplicating_the_other(self):
        q = "BC 区段容量 2，T1 占用 [8,0)，T2 占用 [6,10)，超容量吗"
        s = ClarifySession(q)
        assert s.ask()["action"] == "clarify"
        out = s.supply("T1 占用 [0,8)，T2 占用 [6,10)")
        assert out["action"] == "explain"
        assert out["verdict"] == "ENTAILED"
        assert s.question.count("T2 占用 [6,10)") == 1
        assert "T1 占用 [0,8)" in s.question
        assert "T1 占用 [8,0)" not in s.question
        assert "same_train_overlap" not in (out.get("codes") or [])
        caveat = " ".join(out.get("caveats") or ())
        assert "T1 的占用窗" in caveat and "T2 的占用窗" not in caveat

    def test_existing_and_new_train_in_one_supply(self):
        q = "BC 区段容量 2，T1 占用 [8,0)，超容量吗"
        merged, replaced = _merge_window(q, "T1 占用 [0,8)，T2 占用 [6,10)")
        assert "T1 占用 [0,8)" in merged and "T1 占用 [8,0)" not in merged
        assert merged.count("T2 占用 [6,10)") == 1
        assert [t for t, _o, _n in replaced] == ["T1"]

    def test_duplicate_train_in_reply_uses_last_window(self):
        merged, replaced = _merge_window(
            "BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗",
            "T1 占用 [1,3)，T1 占用 [2,4)")
        assert merged.count("T1 占用") == 1
        assert "T1 占用 [2,4)" in merged and "T1 占用 [1,3)" not in merged
        assert [t for t, _o, _n in replaced] == ["T1"]


# ======================================================== 3. 网页纠正机制
class TestWebCorrectionGuards:
    def setup_method(self):
        self.t = (ROOT / "tools" / "web_template.html").read_text(encoding="utf-8")
        self.html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    def test_template_and_exported_page_share_the_guards(self):
        for marker in (
            'id="askHint"',
            "askBusy",
            "askGen",
            "AbortController",
            "发送中…",
            "请先输入问题（不能为空）",
            "上一条还在发送中",
            "askNextFor",
        ):
            assert marker in self.t, f"模板缺 {marker}"
            assert marker in self.html, f"导出页缺 {marker}（跑 tools/export_web.py）"

    def test_empty_submit_has_a_visible_hint(self):
        assert "请先输入问题（不能为空）" in self.t
        assert '.style.display = "block"' in self.t

    def test_busy_guard_and_disabled_send_button(self):
        assert "if(state.askBusy)" in self.t
        assert "b.disabled = !!busy" in self.t
        assert "发送中…" in self.t
        assert "state.askBusy = false" in self.t

    def test_new_session_aborts_and_generation_drops_stale_response(self):
        assert "state.askGen += 1" in self.t
        assert "state.askCtl.abort()" in self.t
        assert self.t.count("gen !== state.askGen") >= 2

    def test_chip_click_actually_sends(self):
        m = re.search(
            r'q\.value\s*=\s*b\.getAttribute\("data-next"\);[\s\S]{0,220}askSend\(\);',
            self.t)
        assert m

    def test_english_clarify_has_next_examples(self):
        for pat in (r'/\^distance\\b/i', r'/\^speed\\b/i', r'/\^time\\b/i',
                    r'headway\|separation\|spacing', r'/\^demand\\b/i'):
            assert re.search(pat, self.t), f"缺英文澄清下一句示例映射：{pat}"