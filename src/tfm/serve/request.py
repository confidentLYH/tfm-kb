"""请求解析（N41 / D-53）：坏输入必须变成错误码，不能变成 traceback。

批处理接口的底线是「一条坏数据不能让整批中断」。所以这里的每个检查都是
先判后抛：`RequestError` 携带 `code`，由 `handler` 转成一行错误响应。
"""

from __future__ import annotations

import json
from dataclasses import dataclass

#: 错误码闭集。新增必须同时改 `docs/N41_API.md` 的码表。
ERROR_CODES = (
    "bad_json",        # 这一行不是合法 JSON
    "not_object",      # 是 JSON，但不是对象
    "missing_question",
    "bad_question",    # 不是非空字符串
    "bad_facts",       # 不是字符串数组
    "bad_fact",        # 某条事实解析失败（带 index）
    "bad_as_of",       # 不是数值
    "bad_agent",       # 不是字符串
    "bad_session",     # N85：不是非空字符串或整数
    "internal",        # 本系统内部异常
)


class RequestError(Exception):
    """请求不合法。`index` 只在 `bad_fact` 里用，指出第几条事实坏了。"""

    def __init__(self, code: str, message: str, *, index: int | None = None):
        assert code in ERROR_CODES, code
        super().__init__(message)
        self.code = code
        self.message = message
        self.index = index

    def as_dict(self) -> dict:
        out = {"code": self.code, "message": self.message}
        if self.index is not None:
            out["index"] = self.index
        return out


@dataclass(frozen=True)
class Request:
    """一条已校验的请求。`facts` 是**不带 `fact` 前缀**的原子串。"""

    question: str
    facts: tuple[str, ...] = ()
    as_of: float | None = None
    agent: str | None = None
    id: str | int | None = None
    #: N85：同一个 `session` 的多行请求共享上下文（承接上一轮 / 补一格）；不给 = 无状态
    session: str | int | None = None
    #: N114：可选分支小模型 id（auto / judge / calc / info / meta / en）；非法值按 auto。
    model: str | None = None


def _loads(raw: str):
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RequestError("bad_json", f"不是合法 JSON：{exc}") from None


def parse_request(obj) -> Request:
    """JSON 对象 → `Request`。字符串输入会先按 JSON 解析。"""
    if isinstance(obj, str):
        obj = _loads(obj)
    if not isinstance(obj, dict):
        raise RequestError("not_object", "请求必须是 JSON 对象")

    if "question" not in obj:
        raise RequestError("missing_question", "缺 question 字段")
    question = obj["question"]
    if not isinstance(question, str) or not question.strip():
        raise RequestError("bad_question", "question 必须是非空字符串")

    facts = obj.get("facts", ())
    if facts is None:
        facts = ()
    if not isinstance(facts, (list, tuple)):
        raise RequestError("bad_facts", "facts 必须是字符串数组")
    for i, f in enumerate(facts):
        if not isinstance(f, str) or not f.strip():
            raise RequestError("bad_facts", f"facts[{i}] 不是非空字符串", index=i)

    as_of = obj.get("as_of")
    if as_of is not None:
        if isinstance(as_of, bool) or not isinstance(as_of, (int, float)):
            raise RequestError("bad_as_of", "as_of 必须是数值")

    agent = obj.get("agent")
    if agent is not None and not isinstance(agent, str):
        raise RequestError("bad_agent", "agent 必须是字符串")

    session = obj.get("session")
    if session is not None:
        if isinstance(session, bool) or not isinstance(session, (str, int)):
            raise RequestError("bad_session", "session 必须是非空字符串或整数")
        if isinstance(session, str) and not session.strip():
            raise RequestError("bad_session", "session 不能是空字符串")

    return Request(question=question.strip(),
                   facts=tuple(f.strip() for f in facts),
                   as_of=float(as_of) if as_of is not None else None,
                   agent=agent,
                   id=obj.get("id"),
                   session=session.strip() if isinstance(session, str) else session,
                   model=(obj.get("model").strip() if isinstance(obj.get("model"), str)
                          and obj.get("model").strip() else None))


__all__ = ["ERROR_CODES", "Request", "RequestError", "parse_request"]
