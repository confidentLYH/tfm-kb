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

import re
import time

from ..explain import answer as _answer
from ..llm.contract import SCHEMA_VERSION, ask_json
from ..llm.dialog import ClarifySession, SupplyRejected
from ..nlu import followup as _followup
from ..nlu import need as _need
from ..modes.lang import is_english
from ..modes.clarify_en import EnglishClarify

#: N102：会话空闲多久后过期（秒）；0 或 None 表示不过期。
DEFAULT_TTL_SECONDS = 30 * 60
#: N102：进程内最多保留的会话数；超出按最久未使用淘汰。
DEFAULT_MAX_SESSIONS = 200

#: 与 `tools/ask.py` 同一组放弃词。
_CANCEL = ("取消", "算了", "不补了", "不答了", "/cancel")
_CANCEL_EN = ("cancel", "never mind", "skip", "stop", "/cancel")


#: N108：等待补格时，辨认「这是一句新的判定/question 问法」而不是对上一格的短答。
#: 只认带自己判定词、带数字、并以问号/吗收尾的整句；窗口/是的/没有 这类补答不命中。
_NEW_Q_CUES = ("超容量", "超速", "满足最小间隔", "是否", "会不会", "够不够",
               "能到", "可达", "重叠吗", "重叠", "等于多少", "要多久", "多久", "多少")


def _is_cancel(text: str) -> bool:
    return text in _CANCEL or (is_english(text) and text.strip().lower() in _CANCEL_EN)


def _explicit_new_question(text: str) -> bool:
    t = (text or "").strip()
    if not t or not re.search(r"(?:[?？]|吗)\s*$", t):
        return False
    if not re.search(r"\d", t):
        return False
    return any(cue in t for cue in _NEW_Q_CUES)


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
    # N111：被拒的改写（如反序窗）不替换上一问，用户改对后还能接着承接。
    if turn is None and plan is not None and prev is not None \
            and getattr(ans, "action", "") != "refuse":
        turn = _followup.adopt(prev, plan, ans, q)
    return out, turn, sess


class _Session:
    """一个会话的全部状态。"""

    def __init__(self, sid: str):
        self.sid = sid
        self.turn = 0
        self.last = None            # 上一轮可承接的 Turn
        self.scene = None           # N116：最近一个完整判定场景；中间插入释义/资料时仍可定点改写
        self.clarify = None         # 待补的 ClarifySession
        self.pending = None         # 上一轮 clarify 的响应（被拒收时原样带出）
        self.last_response = None   # 上一轮的响应（「为什么」复述用）
        self.rejects = 0
        self.store = None           # 首行带了 facts 就记下来，后续行不带也沿用
        self.reset_reason = None    # N102：expired / capacity，首个信封里一次性带出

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
        env = {
            "id": req.id, "ok": True, "response": resp,
            "session": {"id": self.sid, "turn": self.turn, "waiting": waiting,
                        "followed": followed, "question": question or resp.get("question"),
                        # N87：这一轮之后还接得上「为什么 / 改成…」吗（= 会话里记下了可承接的上一问）。
                        # 给界面决定要不要提示追问用的；不是判定，也不改 response 的 15 个字段。
                        "followable": self.last is not None},
        }
        if self.reset_reason:
            env["session"]["reset"] = self.reset_reason
            self.reset_reason = None
        return env

    def _remember_turn(self, turn) -> None:
        """更新最近一轮；完整判定/计算场景另存一份，避免中间的释义请求清空改写上下文。"""
        self.last = turn
        if turn is not None and (getattr(turn, "canonical", "") or getattr(turn, "task", "")):
            self.scene = turn

    def _plan_with_scene(self, question: str):
        """先接最近一轮；若刚插入释义/资料导致 last 不可接，但本句明确在改数值/窗，
        则回退到最近完整判定场景。只在显式改写时回退，避免把闲聊误接到旧题。"""
        plan = _followup.plan(question, self.last)
        if plan is not None or self.scene is None or self.scene is self.last:
            return plan, self.last
        if not _followup.is_structured_revision(question):
            return plan, self.last
        scene_plan = _followup.plan(question, self.scene)
        return (scene_plan, self.scene) if scene_plan is not None else (plan, self.last)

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
        if _is_cancel(line):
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
        self._remember_turn(_followup.recall(merged, ans))
        return self._envelope(req, out, followed=note, question=merged)

    def _complete_new_question(self, req, store) -> bool:
        """N107/N108：等待补格时，若整句本身就是新问题，就别把它当成补格吞掉。

        - N107：能独立判出真值（ENTAILED/REFUTED/CONFLICT）的完整题直接切走；
        - N108：整句虽仍缺信息、但明显带着自己的判定问法（如删车等待 `other_trains`
          时重发「BC 区段容量 2，T1 [0,8)，超容量吗」），也切走按新问题走，
          由新问题自己的澄清接手——不把它误读成对上一格的不完整回答。
        单独补一格（"T2 占用 [6,10)"、"没有别的列车"、"取消"）自身既判不出真值、
        也没有新的判定问法，不会命中这里。
        """
        try:
            probe = ask_json(req.question, store=store, as_of=req.as_of, agent=req.agent)
        except Exception:  # noqa: BLE001 - 探针失败时按原来的补格路径走
            return False
        if probe.get("action") == "explain" and probe.get("verdict") in (
                "ENTAILED", "REFUTED", "CONFLICT"):
            return True
        # N115：安全/资料/元信息/释义是完整新请求；转交只接具体交通外部能力族，
        # 闲聊仍按“未提供当前槽位”的纠正路径处理，避免破坏 N85 等待态契约。
        if probe.get("mode") in {"integrity", "material", "meta", "definition"}:
            return True
        if probe.get("mode") == "handoff":
            from ..modes.handoff import family_of
            return family_of(req.question) in {
                "prediction", "optimization", "realtime", "data_request",
                "cost", "transfer_time", "reachability"}
        return probe.get("action") == "clarify" and _explicit_new_question(req.question)

    def step(self, req, store) -> dict:
        if store is not None:
            self.store = store
        store = store if store is not None else self.store
        kwargs = {"as_of": req.as_of, "agent": req.agent, "model": getattr(req, "model", None)}

        if self.clarify is not None:
            if self._complete_new_question(req, store):
                self.clarify = None
                self.pending = None
                self.rejects = 0
            elif self.scene is not None and _followup.is_structured_revision(req.question):
                # N116：上一次改写产生了“窗写反”等待态，但用户这句是在定点修正改写，
                # 不是回答旧 ClarifySession 的槽位；丢弃坏的待补合并句，从最近完整场景重放。
                self.clarify = None
                self.pending = None
                self.rejects = 0
            else:
                got = self._supply(req, store)
                if got is not None:
                    return got

        plan, plan_turn = self._plan_with_scene(req.question)
        # N110：非澄清态说「取消」——与终端 ask.py 的「现在没有待补的格」对齐，不丢给未识别 signature。
        if self.clarify is None and _is_cancel(req.question):
            msg = ("There is nothing pending to cancel. Ask a new question in full."
                   if is_english(req.question) else "现在没有待补的格。")
            return self._envelope(req, _notice(req.question, msg))
        # N103：上一问不可承接（例如英文题）或没有区段/占用窗可沿用，但下一句是「最小间隔改成 4 分钟呢」
        # 这种跨题型短改写：说明缺上下文，不进 clarify 等待态（否则再下一句会被当补格没收）。
        if plan is None and _followup._cross_target(req.question) is not None:
            note = ("〔承接〕这是一次跨题型改写，但上一问没有可沿用的区段/占用窗（或上一问不是可承接的判定题），"
                    "我不凭空补——请把新问题完整写出（区段、阈值与占用窗），这句不会被当成补格。")
            return self._envelope(req, _notice(req.question, note), followed=note)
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
                                            prev=plan_turn)
            # N111：改写已被拒（如反序窗）时保留上一问，用户改对后还能接着承接。
            if turn is not None:
                self._remember_turn(turn)
            self.clarify = sess
            self.pending = out if sess is not None else None
            return self._envelope(req, out, followed=plan.note, question=plan.question)

        out, turn, sess = _ask_and_turn(req.question, store, kwargs)
        self._remember_turn(turn)
        self.clarify = sess
        self.pending = out if sess is not None else None
        self.rejects = 0
        return self._envelope(req, out)


class SessionStore:
    """`session` 字段 → 会话对象。给 `handler.handle(..., sessions=…)` 用。

    N102：进程内会话有两条边界——空闲超过 `ttl_seconds`（默认 30 分钟）过期；
    总数超过 `max_sessions`（默认 200）按最久未使用淘汰。被过期/淘汰的会话下次
    再用同一 id 时从第 1 轮重新开始，并在首个 `session` 壳里一次性带 `reset`
    （`expired` / `capacity`），不会把旧状态接回来。
    """

    def __init__(self, max_sessions: int = DEFAULT_MAX_SESSIONS,
                 ttl_seconds: int | None = DEFAULT_TTL_SECONDS, clock=None):
        if max_sessions < 1:
            raise ValueError("max_sessions must be >= 1")
        if ttl_seconds is not None and ttl_seconds < 0:
            raise ValueError("ttl_seconds must be >= 0 or None")
        self._sessions: dict[str, _Session] = {}
        self._touched: dict[str, float] = {}
        self.max_sessions = int(max_sessions)
        self.ttl_seconds = ttl_seconds
        self._clock = clock or time.monotonic
        self._reset_reasons: dict[str, str] = {}
        self.expired_count = 0
        self.evicted_count = 0

    def _remember_reset(self, sid: str, reason: str) -> None:
        self._reset_reasons[sid] = reason
        # 防止长时间运行后这张「遗憾表」无限增长
        while len(self._reset_reasons) > max(1000, 4 * self.max_sessions):
            self._reset_reasons.pop(next(iter(self._reset_reasons)))

    def _prune(self) -> None:
        if not self.ttl_seconds:
            return
        now = self._clock()
        dead = [sid for sid, t in self._touched.items() if now - t >= self.ttl_seconds]
        for sid in dead:
            self._sessions.pop(sid, None)
            self._touched.pop(sid, None)
            self.expired_count += 1
            self._remember_reset(sid, "expired")

    def get(self, sid: str) -> _Session:
        sid = str(sid)
        self._prune()
        now = self._clock()
        if sid in self._sessions:
            self._touched[sid] = now
            return self._sessions[sid]
        reset = self._reset_reasons.pop(sid, None)
        if len(self._sessions) >= self.max_sessions:
            oldest = min(self._touched, key=lambda k: self._touched[k])
            self._sessions.pop(oldest, None)
            self._touched.pop(oldest, None)
            self.evicted_count += 1
            self._remember_reset(oldest, "capacity")
        sess = _Session(sid)
        sess.reset_reason = reset
        self._sessions[sid] = sess
        self._touched[sid] = now
        return sess

    def step(self, req, store) -> dict:
        return self.get(str(req.session)).step(req, store)

    def drop(self, sid: str) -> None:
        sid = str(sid)
        self._sessions.pop(sid, None)
        self._touched.pop(sid, None)
        self._reset_reasons.pop(sid, None)

    def stats(self) -> dict:
        """给 `/api/health` 与测试看的边界快照（不含任何会话内容）。"""
        self._prune()
        return {"active": len(self._sessions), "max_sessions": self.max_sessions,
                "ttl_seconds": self.ttl_seconds, "expired": self.expired_count,
                "evicted": self.evicted_count}

    def __len__(self) -> int:
        return len(self._sessions)


__all__ = ["SessionStore", "DEFAULT_TTL_SECONDS", "DEFAULT_MAX_SESSIONS"]