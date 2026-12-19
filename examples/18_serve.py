"""N41 示例：把 `tfm_check` 当外部工具调用。

    $env:PYTHONPATH="src;."; python examples/18_serve.py

批处理用法（一行请求、一行响应）：

    python -m tfm.serve --in requests.jsonl --out responses.jsonl

这里演示三条请求，覆盖三种结局：

1. 事实齐全 → `ok=true`，`response.verdict` 有结论；
2. 信息不足 → 仍然 `ok=true`（请求没坏），但 `action=clarify`、`clarify` 列出缺哪格；
3. 事实写坏 → `ok=false`、`error.code=bad_fact` 并指出第几条。

第三种是这一层存在的理由：坏输入变成**错误码**，不是 traceback。
"""

from __future__ import annotations

import json

from tfm.llm.contract import dumps
from tfm.serve import handle

CAP = ["Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)"]

REQUESTS = [
    {"id": "q-001",
     "question": "BC 区段容量为 1，是否超容量？",
     "facts": CAP},
    {"id": "q-002",
     "question": "T1 速度记为 30，限速 80，是否超速？",
     "facts": ["HasTrainSpeed(T1, 30)", "SectionSpeedLimit(Section_BC, 80)"]},
    {"id": "q-003",
     "question": "BC 区段容量为 1，是否超容量？",
     "facts": ["Occupancy(T1, Section_BC"]},
]


def main() -> int:
    for req in REQUESTS:
        got = handle(req)
        line = dumps(got)
        print(f"请求 {req['id']}：{req['question']}")
        print(f"  → {line[:160]}{'…' if len(line) > 160 else ''}")
        if got["ok"]:
            resp = got["response"]
            print(f"  结论 {resp['verdict']} / 动作 {resp['action']}")
            if resp.get("clarify"):
                print(f"  要问：{[s['slot'] for s in resp['clarify']]}")
            for c in resp.get("caveats") or []:
                print(f"  注意：{c}")
        else:
            print(f"  错误码 {got['error']['code']}：{got['error']['message']}")
        print()
    print("任一条 ok=false 时，CLI 退出码为 1；全部 ok 为 0。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
