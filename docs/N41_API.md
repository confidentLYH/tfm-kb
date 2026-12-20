# `tfm_check` 外部调用接口（N41 / 契约 1.1）

> 面向要把本系统当成**工具**调用的程序或模型。设计取舍见 `docs/N41_DESIGN.md`。

## 1 命令

```powershell
python -m tfm.serve --in requests.jsonl --out responses.jsonl
type requests.jsonl | python -m tfm.serve          # 走管道
```

- 一行请求、一行响应，顺序严格对应；空行跳过。
- 退出码：全 `ok=true` → `0`；有 `ok=false` → `1`；参数或文件错误 → `2`。
- 统计打到 stderr（`完成：ok=3 error=2`），stdout 只有 JSONL。

## 2 请求

```json
{"id": "q-001",
 "question": "B—C 区段容量为 1，是否超容量？",
 "facts": ["Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)"],
 "as_of": 15,
 "agent": "调度员"}
```

| 字段 | 必填 | 类型 | 说明 |
|---|---|---|---|
| `id` | 否 | 任意 | 原样回填；批处理靠它对齐，不要依赖行号 |
| `question` | **是** | 非空字符串 | 中文问句 |
| `facts` | 否 | 字符串数组 | 事实原子，**不写 `fact` 前缀**；不给 = 空库 |
| `as_of` | 否 | 数值 | 判定时刻；给了就问「那一刻几列」 |
| `agent` | 否 | 字符串 | 查询主体，配合 `as_of` 裁剪可见事实 |
| `session` | 否 | 非空字符串或整数（`bool` 拒） | N85：带上它就进会话——接得住上一轮的补格、`为什么`、改数（承接 `followup` 与 `MissingNeed`）；不带则逐字节保持无状态 |

## 3 响应

成功：

```json
{"id": "q-001", "ok": true,
 "response": {"schema_version": "1.1", "action": "explain", "verdict": "CONFLICT",
              "answer": "…", "check": {…}, "codes": ["space"], "clarify": null,
              "caveats": ["…"], "route": "check", "trace": ["…"]}}
```

`response` 与直接调 `tfm.llm.contract.ask_json()` **完全一致**，没有第二套字段。

**带 `session` 的响应（N85）**：外层多一个 `session` 壳，`response` 不变：

```json
{"id": 2, "ok": true, "response": { … 同上 15 字段 … },
 "session": {"id": "s1", "turn": 2, "waiting": null,
             "followed": "add_window", "question": "…补成后的题面…"}}
```

| `session` 字段 | 含义 |
|---|---|
| `id` | 请求里的会话 id |
| `turn` | 这个会话到目前为止第几轮 |
| `waiting` | 正在等你补的那一格（判定题取 `clarify[0].slot`，计算题取 `compute.inputs.missing[0]`）；没在等 = `null` |
| `followed` | 这一句被当成承接时的动作名（`why / add_window / drop_window / set_capacity / set_gap / set_section / compute_rewrite` 等）；新问题 = `null` |
| `question` | 这一轮实际判定的题面（承接后是补成/改写后的那句，可核对） |

不带 `session` 的请求 / 响应与 N41 完全一样（响应里**没有** `session` 字段）。会话只在 `python -m tfm.serve` 进程内存里，跑完即清；没有落盘、TTL、并发锁。

失败：

```json
{"id": "q-003", "ok": false,
 "error": {"code": "bad_fact", "message": "facts[0] 无法解析：…", "index": 0}}
```

| 码 | 含义 |
|---|---|
| `bad_json` | 该行不是合法 JSON（此时 `id` 为 `null`，因为无从取值） |
| `not_object` | 是 JSON 但不是对象 |
| `missing_question` | 缺 `question` |
| `bad_question` | `question` 不是非空字符串 |
| `bad_facts` | `facts` 不是字符串数组（带 `index`） |
| `bad_fact` | 某条事实解析失败（带 `index`） |
| `bad_as_of` | `as_of` 不是数值（布尔值也算错） |
| `bad_agent` | `agent` 不是字符串 |
| `bad_session` | `session` 不是非空字符串或整数（例如 `""`、`true`、数组、对象） |
| `internal` | 本系统内部异常；批处理不因此中断 |

机器判断请用 `code`，`message` 只给人读。

## 4 边界

- 每行是一个独立世界：事实不跨行累积。
- 不做鉴权、不限流、无并发；千条以内顺序处理够用。
- 只接一条问句；`facts` 只接静态事实，不支持规则/派生。
- `verdict=NOT_APPLICABLE` **不等于通过**，`caveats` 里会明写。
