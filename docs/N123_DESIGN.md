# N123 设计：云端文件浏览、管理员通知中心与申请留言（承接 N122）

## 1. 背景（来自 N122 交付后的体验缺口）

N122 已把登录门改成“登录 GitHub 云端账号”，但上一版仍有三处不顺：

1. **云端只能读一个写死的 `data/meta.json`**：线上清单登记了 9 份数据 + `api.json`，用户无法在页面里选其它文件，也看不到每份文件大小/行数。
2. **管理员“通知”只有流水，没有面板**：Webhook 只能在服务器环境变量里配；`admin_inbox.jsonl` 的投递结果（成功/失败/HTTP 状态码）看不到；申请注册时也没有地方写留言（姓名/单位/用途）。
3. **`http.py` 逼近 800 行架构红线**：新增 N122 端点后达到 812 行，`tests/test_architecture.py::test_no_god_module` 拦截。需要把云端/管理员只读路由拆出，而不是继续堆在一个文件里。

## 2. 后端改动

### 2.1 `src/tfm/serve/cloud.py`

- 连接成功时从 `manifest.files` 与 `manifest.api` 构建 `_file_index`：每条 `{key, kind("data"/"api"), path, bytes, rows, sha256}`，排序规则 `data/meta.json` 固定第一，其余按 `path` 字典序。连接状态 `status()["manifest"]["files_index"]` 同步暴露，页面刷新后也能直接还原下拉选项。
- 新增 `files()`：未连接抛 `CloudError("cloud_not_connected")`；返回逐项 `dict` 副本，调用方改不坏内部索引。
- `disconnect()` 清空 `_file_index`。
- `contract()` 版本升 `N123`，新增 `GET /api/cloud/files` 端点说明，并更新 `/api/admin/registrations`、`/api/admin/registration-policy` 的说明（含 `webhook_url`、通知队列）。

### 2.2 `src/tfm/serve/admin_view.py`（新文件）

把 N122/N123 的只读云端/管理员 GET 路由从 `http.py` 拆出：

- `CLOUD_HTTP_STATUS`：云端错误码 → HTTP 状态码映射（`http.py` 保留 `_CLOUD_HTTP_STATUS` 别名）。
- `cloud_files_payload(cloud)`：`{ok, repo, user, count, files}`。
- `admin_registrations_payload(auth, status_f)`：申请列表 + 最近 20 条通知 + `webhook_url` + `webhook_env`（是否设置了 `TFM_ADMIN_WEBHOOK`）。
- `admin_policy_payload(auth, st)`：策略快照 + `webhook_env`。
- `handle_cloud_admin_get(h, path, parts, cloud, auth, lock)`：处理 `/api/cloud/file`、`/api/cloud/files`、`/api/admin/registrations`、`/api/admin/registration-policy`、`/api/admin/notifications` 五个 GET；鉴权失败由传入的 handler 写 401/403 并返回 `True`。

拆分后 `http.py` 从 812 行降到 736 行，通过 god-module 守卫（≤800 行）。

### 2.3 `src/tfm/serve/auth.py`

- `set_policy(webhook_url=...)`：非空必须以 `http://` 或 `https://` 开头且 ≤300 字符，否则 `AuthError("bad_webhook", ...)`；空串表示清除。
- Webhook 默认发送器区分 `urllib.error.HTTPError`：返回 `{"ok": False, "status": <HTTP 码>, "error": "HTTPError"}`，写入通知记录的 `delivery.webhook_status`。N123 测试发现旧实现对 HTTP 500 只记 `failed` 不记状态码，已修复。
- CLI 新增 `set-webhook <url|->`（`-`/`clear`/空 清除）与 `inbox --limit N`（默认 20，clamp 1..200）。

### 2.4 `src/tfm/serve/http.py`

- 新增需登录的 `GET /api/cloud/files`；`_AUTH_HTTP_STATUS` 加 `bad_webhook → 400`；服务版本串 `tfm-local/4`；文件头 docstring 补新端点。
- `/api/admin/registrations` 与 `/api/admin/registration-policy` 响应增加 `webhook_url`、`webhook_env`。
- 对应测试断言版本改为 `N123`：`tests/test_n120_auth_cloud.py`、`tests/test_n121_kb_api.py`、`tests/test_n122_github_account.py`。

## 3. 前端改动（`tools/web_template.html`，导出到 `web/index.html`）

- **登录门申请留言**：`#authGate` 在 `#authPass` 后新增 `#authNote`（maxlength 200，仅注册提交）。公开注册关闭时隐藏；管理员开放后由 `authApplyPolicy` 显示；`authSubmit` 注册时把 trim 后 ≤200 字的 `note` 作为 `payload.note` 提交；登录/注册成功后清空。
- **云端卡片**：
  - 操作区改为下拉 `#cloudFileSel` + 按钮 `#cloudFileBtn`（“读取所选云端文件并对账”）+ `#cloudDisconnect`（断开）。
  - `cloudFilesPopulate(st)` 从 `st.manifest.files_index` 填下拉选项（label 含 KB/行数，默认选中 `data/meta.json`）。
  - `cloudFilePreview(res)`：`sha256 对账通过/失败`、来源、字节数、sha 前缀；JSON（≤256KB）用 `JSON.stringify(res.json, null, 1)` 展示前 4000 字符并注明完整字节数，超长或非 JSON 只提示不展示正文。
- **管理员面板**：
  - `#adminRegs` 后新增 `.adm-web` 行：`#adminWebhook` 输入、`#adminWebhookSave` 保存按钮、`#adminWebhookState` 状态（红字报错/成功提示）。
  - 新增“管理员通知队列（最近）” `#adminInbox`，`adminNotifyRender(data)` 渲染最近 8 条倒序：类型标签、`message`、时间、投递状态（`Webhook 已送达` / `失败（HTTP x）` / `仅本机队列`）；同时回填 Webhook 输入框与“通知方式：Webhook 已配置 / 仅本机通知队列”。
  - 开放/关闭公开注册按钮沿用 N122；本轮走查确认切换后状态与按钮文案一致。
- 模板仍不含 `localStorage`（令牌只在 `sessionStorage`）；改完用 `python tools/export_web.py` 重新导出。

## 4. 验证

- 新增 `tests/test_n123_cloud_polish.py` 19 项：文件索引排序与副本、`/api/cloud/files` 登录/未连接/成功、Webhook URL 校验与本地真实 HTTP 接收器（提交/重复幂等/通过通知/HTTP 500 失败/连接拒绝/注入 sender）、管理员通知接口字段、CLI `set-webhook`/`inbox --limit`、模板与导出页新控件/接线断言。
- 全量 `pytest`：**3619 passed / 0 failed / 0 errors**（`check_all.ps1` 输出 `TOTAL=3619 FAIL=0 ERR=0`，9 个 bench runner 与 54 个示例全过）。
- 真实联调 `outputs/n123_live_check.py`（`outputs/n123_live_check.txt`）**17/17**：未登录 `/api/cloud/files` 401；别名 + 本机密码登录 owner 并自动连接真实 GitHub 云端；`/api/cloud/files` 返回 10 个可读文件（`data/meta.json` 第一）；读 `data/meta.json`（65183 字节）与 `data/bench.json`（83149 字节）`sha256_ok=true`；`../secret.txt` 400 `file_not_allowed`；管理员响应含 `webhook_url/webhook_env/notifications`；`ftp://` 得 400 `bad_webhook`；保存 `http://127.0.0.1:9/n123-hook` 成功并可清空；`notifications?limit=abc/0/5000` 边界正常；注销成功。
- PIP Chrome 虚拟桌面走查：关闭注册时登录门无留言框 → 别名 + 密码登录显示“confidentLYH（管理员）” → 展开云端卡片显示“已连接 · 9 份数据 · 10 份可做 sha256 对账”，下拉选 `api.json` 读取显示“sha256 对账通过”及 JSON 预览 → 管理员面板显示 Webhook 输入与通知队列；保存 `ftp://` 显示中文报错“保存失败〔bad_webhook〕通知 Webhook 必须以 http:// 或 https:// 开头…”；保存合法 URL 后“通知方式：Webhook 已配置”，清空后回“仅本机通知队列”；开放公开注册后按钮变“关闭公开注册”、登录门出现留言框与“申请注册（提交审核）”；模拟新用户填本机密码注册被拒并提示 `〔github_token_required〕注册必须填写 GitHub Personal Access Token…`；重新登录关闭注册、退出后登录门回到“申请注册（未开放）”。

## 5. 边界与未完成

- 受只有一个 GitHub 账号限制，**真实网络**下无法完成“另一个 GitHub 用户提交申请 → 管理员审核 → Webhook 真实外发”的端到端流程；该路径由单元测试（假 GitHub + 本地真实 HTTP 接收器）覆盖。真实联调已覆盖关闭注册时拒绝、开放状态下非 PAT 注册被拒、策略保存/清空与通知队列读取。
- Webhook 外发是“尽力而为”：失败不会阻断申请/审核主流程，只把 `ok/status/error` 记入通知记录；未做重试与签名。
- 云端文件读取仍限清单登记路径，单文件 ≤512KB，JSON 解析 ≤256KB；不提供任意仓库路径读取。
- 管理员通知队列目前只展示最近 8 条（接口默认 20，最多 200）；历史查询走 CLI `inbox --limit`。
- 管理员本机初始密码已在交付对话告知，建议用 `python -m tfm.serve.auth passwd confidentLYH` 修改；`data/auth/*` 为每台机器运行态，不随仓库分发。

## 6. 涉及文件

- 新增：`src/tfm/serve/admin_view.py`、`tests/test_n123_cloud_polish.py`、`docs/N123_DESIGN.md`、`outputs/n123_live_check.py`（运行态记录 `outputs/n123_live_check.txt`）。
- 修改：`src/tfm/serve/auth.py`、`cloud.py`、`http.py`、`tools/web_template.html`、`web/index.html`、`web/api.json`、`web/data/manifest.json`、`web/data/meta.json`、三个版本断言测试、`HANDOFF.md`、`docs/DEVELOPMENT_LOG.md`、`docs/MODULE_ROADMAP.md`、`README.md`。