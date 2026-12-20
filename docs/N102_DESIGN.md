# N102（D-117）服务端会话 TTL/容量边界 + 网页忙碌点击可见提示

## 背景

第 9 轮试用报告（`docs/TRIAL_ROUND9_USERS.md`）§5 留了两条交互/服务端边界：

1. **会话仅进程内存、无 TTL**（§5 第 3 条）：`SessionStore` 只增不减，长期运行会一直积累会话；闲置很久后同 id 仍接旧状态；`/api/health` 也看不出会话策略。
2. **页面忙碌时点击禁用按钮不弹文字提示**（§5 第 5 条）：N99 把发送按钮设为 `disabled` 并写「发送中…」，但点击禁用按钮不会触发 `click`，只有按 Enter 才走 `askSend()` 显示「上一条还在发送中…」。

## 改动

### `src/tfm/serve/session.py`

- 新增 `DEFAULT_TTL_SECONDS = 1800`（默认闲置 30 分钟过期）与 `DEFAULT_MAX_SESSIONS = 200`。
- `SessionStore(max_sessions=..., ttl_seconds=..., clock=...)`：
  - 每次 `get()`/`stats()` 先 `_prune()`：空闲 `>= ttl_seconds` 的会话淘汰并记 `expired_count`；`ttl_seconds=0/None` 表示不过期；非法参数抛 `ValueError`。
  - 命中会话刷新最后活跃时间；新建会超过 `max_sessions` 时按最久未使用（LRU）淘汰一个并记 `evicted_count`。
  - 过期/淘汰的会话 id 记入有界遗憾表；同 id 再来时从第 1 轮重新开始，首个 `session` 壳一次性带 `reset: "expired" | "capacity"`（第二次请求不再重复带）。
  - 新增 `stats()`（只返回 `active/max_sessions/ttl_seconds/expired/evicted`，不含任何会话内容）、`__len__`；`drop()` 同时清理时间戳与遗憾表。
- 不新增任何判定/承诺：过期只是清空承接状态，响应仍是同一套 15 字段契约。

### `src/tfm/serve/http.py`

- `/api/health` 增加 `session_policy: {active, max_sessions, ttl_seconds, expired, evicted}`（在锁内取快照）。
- `python -m tfm.serve.http` 新增 `--session-ttl <秒>`（默认 1800，0=不过期）与 `--max-sessions <N>`（默认 200）；启动时构造对应 `SessionStore` 传给 `make_server`。
- 模块说明同步从「没有 TTL」改为默认 30 分钟/200 会话上限。

### `tools/web_template.html`（并重导 `web/index.html`）

- 「问一句」在保留原 `askSend` 禁用守卫（N99 静态断言仍成立）的同时，增加一个仅在忙碌时显示的可点击按钮 `#askSendWait`（文案「发送中…（点我提示）」）；`askBusyUi(busy)` 在两者间切换，`askSendWait` 绑定同一个 `askSend`，点击即走 `state.askBusy` 分支显示「上一条还在发送中，等它回来再发（你输入的内容已保留）。」。
- 收到 `session.reset` 时在答案 meta 里追加说明：`expired` →「上一会话闲置超时已过期，已自动新建会话（上一轮承接已清空）。」；`capacity` →「服务端会话数达到上限，本会话已被淘汰并重新开始（上一轮承接已清空）。」文案不写死分钟数，避免 CLI 改 `--session-ttl` 后失真。

## 测试与复核

- 新增 `tests/test_n102.py` 18 项：默认策略 1800/200；到点过期与活跃续期；过期不续接旧等待态；ttl=0/None 不过期；非法参数；多会话各自计时；LRU 淘汰与 `reset=capacity`；容量下继续运行不崩；drop；stats 不含会话内容；HTTP `/api/health` 策略字段；HTTP 过期/容量两种 reset；模板与导出页静态标记；忙碌可点按钮绑定 `askSend`；原按钮保持 `disabled`。
- 真实浏览器复核（1 秒 TTL 临时服务 `http://127.0.0.1:8767/` + `web/index.html`）：
  - 连续点击发送与忙碌按钮，`#askHint` 显示「上一条还在发送中，等它回来再发（你输入的内容已保留）。」，日志只增加一问一答（`ask-msg` 2→4），未重复提交。
  - 等 1.4 秒后再发同会话问题，应答 meta 尾句出现「· 上一会话闲置超时已过期，已自动新建会话（上一轮承接已清空）。」，轮次回到第 1 轮。
- 全量 **3236 passed / 0 failed**（3218→3236）；`check_all.ps1` 全绿；8765 默认服务 `/api/health` 已返回 `session_policy`。

## 遗留（如实）

- 会话仍只在进程内存，停进程即清；TTL/LRU 只是有界化，不是持久化或跨进程共享。
- HTTP 服务端仍不做请求取消/队列：新会话或 AbortController 只让前端丢弃旧响应，旧请求可能已在服务端算完（与 N99 记录一致）。
- TTL 采用惰性清理（请求或 health 时触发 `_prune`），没有后台定时线程；闲置期间内存占用会保持到下一次访问，但受 `max_sessions` 上限约束。
- 仍有未穷举的输入边界（如 `too_large` 之外更极端的畸形请求）；`/api/health` 是公开本机端点，未加鉴权。
- GitHub 远端 DNS 仍不可达，未 push。