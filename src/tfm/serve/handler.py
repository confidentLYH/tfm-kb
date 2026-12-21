"""执行一条请求（N41 / D-53）。

`handle` 的契约只有一条：**永远返回一个 dict，不抛异常**。
内部异常也变成 `{"code": "internal", ...}`——批处理里一条坏数据不能让整批中断，
而调用方至少要能从响应里知道是第几条出的问题。
"""

from __future__ import annotations

import json
from typing import Any

from ..llm.contract import ask_json
from .request import RequestError, parse_request


def _store_of(facts: tuple[str, ...]):
    """把 `facts` 里的事实原子建成本次请求专用的库。

    失败必须指出是第几条：只说「facts 有错」，调用方得自己二分。
    """
    from ..knowledge.facts import Fact, FactStore
    from ..tsrl import parse

    store = FactStore()
    for i, text in enumerate(facts):
        try:
            got = parse(f"fact {text};")
        except Exception as exc:  # 语法/词法错误都归到这里
            raise RequestError("bad_fact", f"facts[{i}] 无法解析：{exc}", index=i) from None
        if not got:
            raise RequestError("bad_fact", f"facts[{i}] 解析结果为空", index=i)
        try:
            store.add(Fact.from_ast(got[0].atom))
        except Exception as exc:
            raise RequestError("bad_fact", f"facts[{i}] 不是合法事实：{exc}", index=i) from None
    return store


def _peek_id(obj: Any):
    """尽量把 `id` 拿出来——请求校验失败时也要能回填，否则调用方无法对齐。

    坏 JSON 拿不到 `id`（那一行本身不可解析），回 `None` 是唯一诚实的选择。
    """
    if isinstance(obj, dict):
        return obj.get("id")
    if isinstance(obj, str):
        try:
            got = json.loads(obj)
        except Exception:
            return None
        return got.get("id") if isinstance(got, dict) else None
    return None


def handle(obj: Any, sessions=None) -> dict:
    """一条请求 → 一条响应。`obj` 可以是 JSON 字符串，也可以是已解析的 dict。

    N85：`sessions` 是 `SessionStore`；请求带 `session` 字段时走会话（承接 / 补格），
    不带或没传 `sessions` 时与 N41 完全一致（无状态）。
    """
    rid = _peek_id(obj)
    try:
        req = parse_request(obj)
    except RequestError as exc:
        return {"id": rid, "ok": False, "error": exc.as_dict()}
    rid = req.id

    try:
        store = _store_of(req.facts) if req.facts else None
    except RequestError as exc:
        return {"id": rid, "ok": False, "error": exc.as_dict()}

    if req.session is not None and sessions is not None:
        try:
            return sessions.step(req, store)
        except Exception as exc:  # 会话里出错也只坏这一行，不中断整批
            return {"id": rid, "ok": False,
                    "error": {"code": "internal", "message": f"{type(exc).__name__}: {exc}"}}

    try:
        resp = ask_json(req.question, store=store, as_of=req.as_of, agent=req.agent,
                        model=req.model)
    except Exception as exc:  # 内部错误也要变成一行，不能 traceback 出去
        return {"id": rid, "ok": False,
                "error": {"code": "internal", "message": f"{type(exc).__name__}: {exc}"}}
    return {"id": rid, "ok": True, "response": resp}


def handle_line(raw: str, sessions=None) -> dict:
    """一行原始文本 → 一条响应。空行不在这里处理（由 CLI 跳过）。"""
    return handle(raw, sessions=sessions)


__all__ = ["handle", "handle_line"]
