# N85 设计：JSONL 批处理接口的会话——请求带 `session` 就接得上上一轮

- 决策：D-100
- 契约版本：1.4（`response` 内 15 字段不变；**外层**多一个 `session` 壳，仅在请求带 `session` 时出现）
- 触发：N83 汇报里的遗留短板②「单次问答/JSONL 批处理无会话，补格只在交互模式有效」

## 1 问题

N82 的追问承接、N83 的补格收敛都写在 `tools/ask.py` 的交互循环里。
`python -m tfm.serve`（一行请求一行响应）每行各自 `ask_json`，行与行之间不记事：

```
{"id":1,"question":"最小间隔 3 分钟，BC 段是否满足间隔"}     → clarify（缺 window_fix）
{"id":2,"question":"T1 占用 [0,8)，T2 占用 [3,11)"}         → 「列车或区段指代不明」
```

## 2 改法

新增 `src/tfm/serve/session.py`：

- `SessionStore` + 内部 `_Session`（`last` / `clarify` / `pending` / `last_response` / `rejects` / `store`）。
- `step(req, store)` 复刻 `ask.py` 交互循环的判断顺序：
  1. `pending`（缺格会话：`ClarifySession` 或 `MissingNeed`）在 → `supply()`：
     收敛 → `followup.recall()` 让下一句「为什么」接得上；仍 clarify → 更新 pending；
     `SupplyRejected` → 回 `〔没收〕<hint>` 并保留 pending，连拒 2 次退回新问题（不卡人）；
     `取消/算了/不补了/不答了//cancel` → 放弃这一格。
  2. `last` 在且 `followup.plan()` 给出承接：
     - `orphan / need_window / compute_need / compute_unsupported` → 说明（`mode="followup"`、`route="followup"`、`verdict=None`，不是判定结果）；
     - `why` → 上一轮响应的复述（`trace` 加 `followup:why`）；
     - `rewrite` → 交回 `ask_json` 重判，并 `remember()` 记住新的上一轮。
  3. 否则按新问题走。

请求 / 响应协议（`src/tfm/serve/request.py`、`handler.py`、`cli.py`）：

| 位置 | 变化 |
|---|---|
| 请求 `session` | 可选。非空字符串或整数（`bool` 拒），否则错误码 `bad_session` |
| 响应外层 | 请求带 `session` 且服务端有 `SessionStore` 时：`{"id","ok","response","session":{"id","turn","waiting","followed","question"}}`；`response` 原样 15 字段 |
| `session.waiting` | 正在等用户补的那一格（判定题取 `clarify[0].slot`，计算题取 `compute.inputs.missing[0]`）；没在等 = `null` |
| `session.followed` | 这一句被当成承接时的动作名（`why / add_window / …`）；新问题 = `null` |
| `session.question` | 这一轮实际判定的题面（承接后是补成的那句，可核对） |
| 无 `session` 的行 | 逐字节与 N41 一致，响应里**没有** `session` 字段 |
| `cli.main` | 建一个进程内 `SessionStore` 传给 `handle_line`；`handle(obj, sessions=None)` 不传就按无状态 |

## 3 边界

- 会话**只在进程内存里**：`python -m tfm.serve` 跑完即清；没有落盘、没有 TTL、没有并发锁（单进程逐行处理）。
- 同一 `session` id 被复用等于沿用旧上下文；不同 id 互不干扰（N85 测试里 s1/c1/x/y 四路并行验证）。
- `session` 壳只加在外层，`response` 仍是 `ask_json` 原样，老的只读 `response` 的调用方不受影响。
- 没有把 HTTP 服务（`tfm.serve` 不是 HTTP 服务，只是 JSONL 批处理）升级成网络会话。

## 4 自检

- `tests/test_n85.py`：22 项（请求解析 / `bad_session` 参数化 5 种 / 15 字段不变 / 无状态不变 /
  无 store 按无状态 / 补窗收敛 / 补完为什么 / 拒收不丢会话 / 连拒两次退回 / 取消放弃 /
  判定题加窗承接 / 计算题换数 + 换不了给说明 / 完整新问题不被当改数 / 第一句为什么 /
  计算题缺速度补数（裸数拒收→带单位收敛）/ 缺用时补数 / 补完接着换数 / `cli.main` JSONL 端到端）。
- 与 N84、N86 一起全量 `2842 passed / 0 failed`。