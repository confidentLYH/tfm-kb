"""外部调用层：把 `tfm_check` 变成「一行请求、一行响应」（N41 / 决策 D-53）。

这一层不推理、不渲染、不改契约——它只做三件事：

1. **解析**请求（`request.py`）：把 JSON 对象变成 `Request`，坏输入给错误码而不是异常；
2. **执行**（`handler.py`）：调 `contract.ask_json`，把结果包成 `{id, ok, response}`；
3. **批处理**（`cli.py`）：逐行读 JSONL、逐行写 JSONL，顺序一一对应。

为什么不上 HTTP：本项目没有端口、并发、鉴权的需求，加了就是负债。
JSONL 批处理能直接喂评测脚本，也能用管道串起来。

为什么不在这里另造一套输出：`response` 就是 `ask_json` 的原样输出。
另造一套等于有两个契约，迟早会不一致。
"""

from __future__ import annotations

__all__ = ["ERROR_CODES", "Request", "RequestError", "handle", "handle_line",
           "parse_request", "SessionStore"]

from .handler import handle, handle_line
from .request import ERROR_CODES, Request, RequestError, parse_request
from .session import SessionStore
