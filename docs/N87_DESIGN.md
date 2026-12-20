# N87 设计：本机小接口 + 网页「问一句」带多轮

- 决策：D-102
- 契约版本：1.4（`response` 15 字段不变；会话壳多一个 `followable`）
- 触发：N83/N84/N85/N86 汇报里最后一条短板「网页端无多轮」

## 1 先看清网页现在到底是什么

翻 `tools/web_template.html` 才发现：**网页从来没有过交互问答**——它是一个数据浏览器
（概览 / 术语表 / 条款库 / 谓词与对齐 / 题库 / 转交 / 样本集 / 云端架构 / 使用指南），
「问一句」原本的路径是终端里跑 `python client\tfm_client.py ask …`（拉云表 + 本地规则）。

所以「给网页加多轮」有两条路：

| 方案 | 做法 | 结论 |
|---|---|---|
| A. 在 JS 里再写一套判定 | 网页自己读 `__TFM_DATA__` 判容量/间隔/计算 | **不做**：两份判定逻辑必然分叉；题库 116 题、六项指标都只对 Python 管线负责 |
| B. 页面只做前端，判定交给本机小接口 | 起一个只绑 `127.0.0.1` 的 HTTP 接口，把 N85 的会话版 `handle(…, sessions=SessionStore())` 暴露出来 | **采用**：同一套规则、同一套会话，网页零判定逻辑 |

## 2 改法

### 2.1 `src/tfm/serve/http.py`（新，纯标准库）

| 路由 | 行为 |
|---|---|
| `GET /`、`/index.html` | 同源托管 `web/index.html`（`--no-page` 时回 404 `no_page`） |
| `GET /api/health` | `{"ok": true, "service": "tfm-local", "sessions": true, "ask": "/api/ask"}` |
| `POST /api/ask` | 请求体 = `python -m tfm.serve` 的一行 JSON（可带 `session` / `facts`）；交给 `handle(text, sessions=store)`；响应外层与 JSONL 批处理一致 |
| `OPTIONS *` | 204 + CORS 头（`Access-Control-Allow-Origin: *`、`Access-Control-Allow-Private-Network: true`），供 https 页访问本机 |

- 只绑 `127.0.0.1:8765`（可用 `--host/--port` 改）；无鉴权（本机单用户）；`SessionStore` 非线程安全 → 用一把锁串行进会话。
- 请求体上限 64 KB：超了先把（至多 4×上限的）body 读掉再回 **413 + `too_large`**（直接关连接会让客户端只看到「连接断了」）；客户端中途断开（`ConnectionError`）不刷栈。
- `make_server(host, port=0, page=True)` 给测试起临时端口；`python -m tfm.serve.http` 是入口。
- 根目录 `web_ask.cmd` + 桌面快捷方式「基于TSRL大模型-网页问答」：拉起接口（最小化窗口）→ 等 2 秒 → 浏览器开 `http://127.0.0.1:8765/`。

### 2.2 网页模板 `tools/web_template.html`

- 新页签 **「问一句」**（`["ask","问一句"]`，排在概览后）：聊天式日志 + 输入框 + 事实库折叠框 + 例句按钮 + 「新会话」。
- 判定逻辑一行都不写：`askSend()` 只 `fetch(<base> + "/api/ask")`；`base` 在 `127.0.0.1/localhost` 打开时取同源，否则指向 `http://127.0.0.1:8765`。
- 每轮显示：答复正文、`动作 / 结论 / 模式 / 码 / 第 N 轮 / 承接 …`、`caveats`、`〔等你补〕<slot>`。
- 「接着问」小按钮（点一下填进输入框，不自动发送）：
  - `waiting == "window_fix"` → `T1 占用 [0,8)，T2 占用 [3,11)`
  - `waiting == "速度"` → `80 km/h`
  - 有结论且 `session.followable`（或 `trace` 有 `nlu:canonical=` / `numeric:`）→ `为什么`
- 接口不在线：状态条显示「接口未启动」+ 启动命令；发送失败在日志里给同样提示。**不假装网页能判**。
- 使用指南：「三条上手路径」→「四条上手路径」（加 ④ 在网页里多轮问）；页签表加「问一句」一行。
- 会话壳字段（`session.py` 的 `_envelope`）加 `"followable": self.last is not None`——只给界面决定要不要提示追问用，不是判定。

## 3 真机验证（内置浏览器打开 http://127.0.0.1:8765/）

- 点「间隔题少一格」例句 → 发送：`动作 clarify 结论 NOT_APPLICABLE 码 unbound 第 1 轮`，显示「〔等你补〕window_fix」与「接着问：T1 占用 [0,8)，T2 占用 [3,11)」。
- 点「接着问」→ 发送：`动作 explain 结论 REFUTED 码 space 第 2 轮`，新出现「接着问：为什么」→ 点它发送：「你在问上一问的依据。上一问是：最小间隔 3 分钟，BC 段是否满足间隔…」。
- 「新会话」→ 点「算行程时间」例句 → `数值 90`；输入 `换成 100 km/h 呢` → `数值 72`、`承接 把「速度」换成 100 km/h，其余不动，再算一遍`。
- 「新会话」→ 点「容量题（带事实库）」→ `结论 ENTAILED 第 1 轮`，**没有**「为什么」按钮（事实库题没有规范句，见 §4）。

## 4 边界（写进 HANDOFF §7 第 60/61 条）

- 网页多轮只在**本机接口在线**时可用：GitHub Pages 上的静态页只能看不能问（数据托管 ≠ 推理）。从 `https://…github.io` 页访问 `http://127.0.0.1:8765` 可能被浏览器按混合内容/私有网络拦——用接口同源地址 `http://127.0.0.1:8765/` 最稳。
- 会话只在接口进程内存：停进程即清、无落盘、无 TTL、无鉴权；单人本机用。
- 带 `facts`（事实库）答出来的题没有规范句（`trace` 无 `nlu:canonical=`），`followable=false`，界面不提示「为什么」；硬问只会如实说「没有上一问」（`mode=followup`、`verdict=None`），这是 N82 起就有的行为，本轮只是让界面不再乱提示。
- 网页不重复实现判定：`tests/test_n87.py` 钉死「问一句」那段脚本里不出现 `ENTAILED / REFUTED / CONFLICT / peak_trains` 等判定常量。

## 5 自检

- `tests/test_n87.py`：19 项（接口面：健康检查 / 同源托管网页 / 数据内联 / 404 / OPTIONS CORS+私有网络头 / `--no-page`；无状态：一问 15 字段 / 坏 JSON / 坏 session / 413；会话：补格 / 补完为什么 / 计算换数 / 双会话隔离 / 例句四条全 ok / 事实库题不假装有上一问；模板与导出页：页签 / 不重复判定 / 导出页含问一句）。
- 与全量一起 `check_all.ps1` 自报 `TOTAL=2861 FAIL=0 ERR=0`（本轮新增 19 项：2842→2861），54 个示例全部通过，文档一致性通过。