"""N85（D-100）：JSONL 批处理里的多轮会话——请求里带一个 `session` 就接得上。

## 为什么

N82/N83 把「追问承接」和「补一格」做进了 `tools/ask.py` 的交互循环；
可是脚本化调用（`python -m tfm.serve`）一行一问、行与行之间不记得上一句：
上面刚问完「最小间隔 3 分钟，BC 段是否满足间隔」、系统刚回了「缺 window_fix」，
下一行写 `T1 占用 [0,8)，T2 占用 [3,11)` 却还是被当成一句新话，落回兜底。
同一套承接逻辑，凭什么是交互模式专属的。

## 协议（不改契约的 15 个字段）

请求里多一个可选字段 `"session": "s1"`（非空字符串或整数）。同一个 `session` 的
多行请求共享一份状态（上一轮 `Turn` + 待补的 `ClarifySession` + 事实库）。
响应外层多一个 `"session": {"id": ..., "turn": 3, "waiting": "window_fix"|null,
"followed": "…"|null, "question": "…"}`：

- `response` 仍是 `ask_json` 的原样输出（15 个字段一个不少）；
- `followed` 非空 = 这一句被当成上一句的承接，`question` 是补/改完的整句（可复核）；
- `waiting` 非空 = 系统还在等这一格，下一行直接补。
- 没有 `session` 字段的请求，行为与 N41 完全一致（无状态、逐字节不变）。

两类「承接说明」与 `ask.py` 同源：`orphan`（第一句就是「为什么」）、`need_window`
（说要加窗没说谁几点）、`compute_need` / `compute_unsupported`（计算题换不了那个数）。
批处理里它们没有现成契约形状，返回 `mode="followup"`、`route="followup"` 的提示卡：
`answer` 是给人看的那句话，`verdict=None`——**没有判定，就不能被读成通过**。
"""

from __future__ import annotations

from ..explain import answer as _answer
from ..llm.contract import SCHEMA_VERSION, ask_json
from ..llm.dialog import ClarifySession, SupplyRejected
from ..nlu import followup as _followup
from ..nlu import need as _need
from ..modes.lang import is_english
from ..modes.clarify_en import EnglishClarify

#: 与 `tools/ask.py` 同一组放弃词。
_CANCEL = ("取消", "算了", "不补了", "不答了", "/cancel")
_CANCEL_EN = ("cancel", "never mind", "skip", "stop", "/cancel")


def _notice(question: str, text: str, action: str = "clarify") -> dict:
    """承接提示的契约形状（没有判定）：verdict 恒为 None。"""
    return {
        "schema_version": SCHEMA_VERSION,
        "question": question,
        "action": action,
        "verdict": None,
        "answer": text,
        "check": None,
        "codes": [],
        "clarify": None,
        "caveats": ["This is a follow-up notice, not a verdict" if is_english(question)
                    else "这是承接说明，不是判定结论"],
        "route": "followup",
        "mode": "followup",
        "grade": None,
        "compute": None,
        "handoff": None,
        "trace": ["followup:notice"],
    }


def _ask_and_turn(q: str, store, kwargs: dict, plan=None, prev=None):
    """问一句 → (响应 dict, 可承接的 Turn|None, 待补会话|None)。与 `tools/ask.py:show` 同构。"""
    out = ask_json(q, store=store, **kwargs)
    sess = None
    if out.get("action") == "clarify":
        need = _need.from_response(out, store=store)
        if need is not None:
            sess = need
        elif out.get("clarify"):
            if is_english(q):
                sess = EnglishClarify(q, out, store=store)
            else:
                sess = ClarifySession(q, store=store)
            sess.ask()
    ans = _answer(q, store=store, **kwargs)
    turn = _followup.remember(ans, q)
    if turn is None and plan is not None and prev is not None:
        turn = _followup.adopt(prev, plan, ans, q)
    return out, turn, sess


class _Session:
    """一个会话的全部状态。"""

    def __init__(self, sid: str):
        self.sid = sid
        self.turn = 0
        self.last = None            # 上一轮可承接的 Turn
        self.clarify = None         # 待补的 ClarifySession
        self.pending = None         # 上一轮 clarify 的响应（被拒收时原样带出）
        self.last_response = None   # 上一轮的响应（「为什么」复述用）
        self.rejects = 0
        self.store = None           # 首行带了 facts 就记下来，后续行不带也沿用

    # -- 各步 ----------------------------------------------------------
    def _envelope(self, req, resp, followed=None, question=None) -> dict:
        self.turn += 1
        self.last_response = resp
        waiting = None
        for s in (resp.get("clarify") or []):
            waiting = s.get("slot")
            break
        if waiting is None and resp.get("action") == "clarify":
            # 计算题缺参数时 clarify 列表是空的，缺哪一项写在 compute.inputs.missing 里
            box = resp.get("compute") or {}
            missing = list((box.get("inputs") or {}).get("missing") or [])
            if missing:
                waiting = str(missing[0])
        return {
            "id": req.id, "ok": True, "response": resp,
            "session": {"id": self.sid, "turn": self.turn, "waiting": waiting,
                        "followed": followed, "question": question or resp.get("question"),
                        # N87：这一轮之后还接得上「为什么 / 改成…」吗（= 会话里记下了可承接的上一问）。
                        # 给界面决定要不要提示追问用的；不是判定，也不改 response 的 15 个字段。
                        "followable": self.last is not None},
        }

    def _supply(self, req, store) -> dict | None:
        """上一轮在等补一格：先当补充喂进去。返回 None 表示改走新问题。"""
        line = req.question
        csess = self.clarify
        # N90：补格等待态收到「为什么」——不要当槽位没收。用户在问「为什么还没判」，
        # 把待补说明原样复述一遍、保持等待态，不消耗拒绝次数，也不覆盖上一问。
        if _followup._is_why(line):
            prev = dict(self.pending or self.last_response or {})
            base = str(prev.get("answer") or "")
            lead = ("You are asking why no verdict has been given yet—the system is still waiting "
                    "for one missing item; the original message follows:\n") if is_english(line) else \
                   "你在问为什么还没给出结论——系统还在等上一格，原话如下：\n"
            prev.update({
                "question": line,
                "verdict": None,
                "answer": lead + base,
            })
            followed = "repeat the pending-clarify message; no re-judging" if is_english(line) \
                else "复述待补说明，不重判"
            return self._envelope(req, prev, followed=followed)
        if line in _CANCEL or (is_english(line) and line.strip().lower() in _CANCEL_EN):
            self.clarify = None
            self.pending = None
            self.rejects = 0
            prev = dict(self.last_response or {})
            msg = ("[Cancelled] This item will not be supplied. Write the next question in full.")
            if not is_english(line):
                msg = "〔放弃〕这一格不补了。下一个问题请完整写出。"
            prev.update({"question": line, "action": "clarify", "clarify": [], "verdict": None,
                         "answer": msg})
            return self._envelope(req, prev)
        try:
            out = csess.supply(line)
        except SupplyRejected as exc:
            self.rejects += 1
            if self.rejects >= 2:
                self.clarify = None
                self.pending = None
                self.rejects = 0
                return None          # 连拒两次：别把人卡在补全里，这句当新问题
            prev = dict(self.pending or self.last_response or {})
            en = getattr(csess, "lang", "") == "en"
            if en:
                prev.update({"question": line,
                             "answer": f"[Not accepted] {exc.hint}\nThis item is still missing—say it "
                                       "again, or write a new question in full (two rejections in a row "
                                       "will treat the next sentence as a new question)."})
            else:
                prev.update({"question": line,
                             "answer": f"〔没收〕{exc.hint}\n这一格还没补上——可以再说一次，"
                                       "或者把新问题完整写出来（连拒两次会自动当新问题处理）。"})
            return self._envelope(req, prev)
        self.rejects = 0
        note = getattr(csess, "last_note", "") or None
        if out.get("action") == "clarify":
            self.pending = out
            self.clarify = _need.from_response(out, store=csess._store_now()) or csess
            return self._envelope(req, out, followed=note, question=csess.question)
        merged = csess.question
        self.clarify = None
        self.pending = None
        ans = _answer(merged, store=csess._store_now())
        self.last = _followup.recall(merged, ans)
        return self._envelope(req, out, followed=note, question=merged)

    def step(self, req, store) -> dict:
        if store is not None:
            self.store = store
        store = store if store is not None else self.store
        kwargs = {"as_of": req.as_of, "agent": req.agent}

        if self.clarify is not None:
            got = self._supply(req, store)
            if got is not None:
                return got

        plan = _followup.plan(req.question, self.last)
        if plan is not None and plan.kind == "orphan":
            return self._envelope(req, _notice(req.question, plan.note), followed=plan.note)
        if plan is not None and plan.kind == "need_window":
            return self._envelope(req, _notice(req.question, f"〔承接〕{plan.note}"),
                                  followed=plan.note)
        if plan is not None and plan.kind == "why" and self.last is not None:
            prev = dict(self.last_response or {})
            english = is_english(req.question)
            prev.update({"question": req.question,
                         "answer": _followup.why_text(self.last, english=english),
                         "route": "followup",
                         "trace": list(prev.get("trace") or []) + ["followup:why"]})
            return self._envelope(req, prev,
                                  followed="repeat the previous answer; no re-judging" if english
                                  else "复述上一问，不重判")

        if plan is not None and plan.kind != "why":
            if plan.question is None:
                return self._envelope(req, _notice(req.question, f"〔承接〕{plan.note}"),
                                      followed=plan.note)
            out, turn, sess = _ask_and_turn(plan.question, store, kwargs, plan=plan,
                                            prev=self.last)
            self.last = turn
            self.clarify = sess
            self.pending = out if sess is not None else None
            return self._envelope(req, out, followed=plan.note, question=plan.question)

        out, turn, sess = _ask_and_turn(req.question, store, kwargs)
        self.last = turn
        self.clarify = sess
        self.pending = out if sess is not None else None
        self.rejects = 0
        return self._envelope(req, out)


class SessionStore:
    """`session` 字段 → 会话对象。给 `handler.handle(..., sessions=…)` 用。"""

    def __init__(self):
        self._sessions: dict[str, _Session] = {}

    def get(self, sid: str) -> _Session:
        if sid not in self._sessions:
            self._sessions[sid] = _Session(sid)
        return self._sessions[sid]

    def step(self, req, store) -> dict:
        return self.get(str(req.session)).step(req, store)

    def drop(self, sid: str) -> None:
        self._sessions.pop(str(sid), None)


__all__ = ["SessionStore"]