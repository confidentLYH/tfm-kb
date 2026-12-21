# N122 设计与验收：GitHub 云端账号登录、预置管理员、关闭式注册与审核后台

## 1. 本轮要解决的问题

N120 的本机账密登录（`data/auth/users.json` + 自由注册）在走查中暴露了三个不符合用户预期的问题：

1. **不是“云端账号”**：任何人打开页面都能用邮箱/用户名 + 本地密码“注册并登录”，账号只存在本机 JSON 里，与 `confidentLYH/tfm-kb` 的 GitHub 云端内容没有绑定关系。
2. **截图中的真实故障**：用户用 `1436779982@qq.com` 登录报 `[invalid_credentials] 用户名或密码不正确`——旧模型没有预置任何账号，也没把 GitHub 身份（`confidentLYH`）和用户邮箱别名关联起来。
3. **缺“先给本人一个账号、后期再开放注册”的演进路径**：需要管理员在系统后台能看到注册申请记录并收到通知，审核通过后新用户才能使用。

本轮把登录模型改成 **GitHub 云端账号**：

- 登录 = GitHub 用户名（或管理员别名）+ GitHub Personal Access Token（PAT）→ 向 GitHub `/user` 校验 → 自动连接该账号名下的 `confidentLYH/tfm-kb` 云端清单/数据；
- 账号数据仍存本机 `data/auth/accounts.json`（gitignored，不入库），但每个账号绑定一个 GitHub 登录名，并保留 PBKDF2 哈希的本机密码只给预置管理员兜底（本机无 PAT 时用 `gh auth token` 自动连云端）；
- 公开注册默认 **关闭**；管理员可在网页“管理员 · 注册审核”面板或 CLI 开启，开启后新用户凭 GitHub 用户名 + PAT 提交申请 → 记录到 `accounts.json` 的 `registrations` 与 `data/auth/admin_inbox.jsonl` 通知队列（可配 Webhook 外发）→ 管理员通过/拒绝 → 通过后旧令牌立即可用。

## 2. 实现

### 2.1 账号存储：`src/tfm/serve/auth.py`

`AuthStore` 重写为 `AccountStore`（保留 `AuthStore = AccountStore` 兼容别名）：

- 账号字段：`username`（GitHub 登录名）、`github`、`aliases`、`role`（`owner`/`user`）、`status`（`approved`/`pending`/`rejected`）、`password`（PBKDF2-HMAC-SHA256，26 万次，随机盐）、`token_version`、`created_at`。
- `OWNER_GITHUB = "confidentLYH"`、`OWNER_ALIASES = ("1436779982@qq.com",)`。
- `preset-owner`：写入/更新预置管理员（`role=owner`、`status=approved`、绑定 GitHub `confidentLYH`、别名 `1436779982@qq.com`、本机密码只存哈希）。
- `is_github_token(value)`：识别 `ghp_` / `github_pat_` / `gho_` / `ghu_` / `ghs_` / `ghr_` 且长度 ≥20 的 PAT。
- `validate_github_login(username, token)`：只请求 `GET https://api.github.com/user`（Bearer，不写盘），返回 GitHub 登录名；失败区分 `github_unauthorized` / `github_unreachable` / `github_timeout`。
- `login_github(username_or_alias, token)`：账号必须已存在且 `approved`，GitHub 校验后的登录名必须与账号绑定 `github` 一致（403 `github_user_mismatch`）；普通本机密码只对既有账号有效，**不能**创建新账号。
- 注册流程：`registration_mode` 默认 `closed`；`register_pending(username, token, note)` 要求 GitHub PAT（普通密码 400 `github_token_required`）、GitHub 登录名格式合法、账号不存在或为 `rejected` 才允许；重复申请幂等不重复通知；`decide(reg_id, "approve"|"reject", actor)` 更新状态并向 `admin_inbox.jsonl` 追加 `registration_approved` / `registration_rejected` 通知；`registration_submitted` 通知写入同一队列，并在配置 `webhook_url` 或环境变量 `TFM_ADMIN_WEBHOOK` 时尽力外发（失败不影响申请落库）。
- 状态门：待审核账号的令牌只能访问 `/api/auth/status`；业务接口返回 403 `pending_approval`；被拒绝返回 403 `registration_rejected`。
- CLI（`python -m tfm.serve.auth`）：`preset-owner`、`list`、`passwd`、`open-registration`、`close-registration`、`registrations`、`approve`、`reject`、`inbox`。

### 2.2 云端文件读取：`src/tfm/serve/cloud.py`

- `connect()` 在成功连接时从线上 `data/manifest.json` 提取“文件路径 → sha256”白名单（含 `data/manifest.json` 自身），只保存哈希、不保存令牌；状态增加 `files_verifiable`。
- 新增 `fetch_file(rel_path)`：只允许清单登记路径、拒绝 `..`、从 GitHub Pages 读取（不带 Authorization）、≤512KB；返回 `{path, bytes, sha256, expected_sha256, sha256_ok, source, fetched_at, json?}`；JSON ≤256KB 解析进 `json`。错误码：`cloud_not_connected`、`file_not_allowed`、`file_unavailable`、`file_too_large`。
- `contract()` 升级到 `N122`，新增 `/api/cloud/file?path=`、`/api/admin/registrations`、审批/拒绝、`/api/admin/registration-policy`、`/api/admin/notifications` 端点说明；`auth.note` 明示 GitHub 云端账号、公开注册默认关闭、管理员审核、令牌只在内存。

### 2.3 本机接口：`src/tfm/serve/http.py`

- 服务版本串 `tfm-local/3`；`make_server` 新增 `server_token_provider`、`inbox_path`，默认账号文件改为 `DEFAULT_ACCOUNTS_PATH`。
- `resolve_local_github_token()`：`TFM_GITHUB_TOKEN` → `gh auth token`（4s 超时）；登录成功但未携带 PAT 时（管理员别名/本机密码登录）用它自动连接 GitHub 云端；连接失败只返回 `{connected:false, reason, message}`，不阻断登录。
- `POST /api/auth/login`：账号已存在 → 校验（PAT 走 GitHub `/user`；本机密码走 PBKDF2）→ 自动连云端；未知身份 → 注册关闭时 403 `registration_closed`，开启时按待审核注册处理并通知管理员。
- `POST /api/auth/register`：只接受 GitHub PAT，不提供本地密码注册。
- 新增接口：`GET /api/cloud/file?path=`；`GET /api/admin/registrations?status=`；`POST /api/admin/registrations/{id}/approve|reject`；`GET/POST /api/admin/registration-policy`；`GET /api/admin/notifications?limit=`；`/api/admin/*` 只允许 `owner`（否则 403 `forbidden`，未登录 401）。
- `/api/auth/status` 增加 `role`、`account_status`、`registration_mode`、`owner`（GitHub 登录名与别名）、`pending_registrations`（仅 owner）、`cloud`。
- 错误码映射：401 `invalid_credentials`/`github_unauthorized`/`github_user_mismatch`/`unauthorized`；403 `registration_closed`/`pending_approval`/`registration_rejected`/`forbidden`；409 `account_exists`/`cloud_not_connected`；429 `locked`+`retry_after`；400 `github_token_required`/`bad_github_login`/`bad_mode`/`bad_action`/`file_not_allowed`；413 `file_too_large`；502 `github_unreachable`/`github_error`/`github_timeout`/`file_unavailable`。
- 令牌/密码不落盘日志、不回显（`outputs/n122_live_check.txt` 仅保存结论行）。

### 2.4 前端：`tools/web_template.html`（唯一源，改后 `python tools/export_web.py` 重新导出）

- 登录门改为“登录 GitHub 云端账号”：用户名框预填 `confidentLYH`（也接受别名 `1436779982@qq.com`），密码框为 GitHub PAT 或管理员本机密码；主按钮“登录并连接 GitHub 云端”；“申请注册（未开放）”默认禁用，开放后变“申请注册（提交审核）”；`#authPolicy` 动态展示注册开关、预置管理员和离线时的用法说明。
- 云端卡片：登录后自动连接状态、线上清单信息、“读取云端文件 data/meta.json 并对账”按钮（显示 sha256 对账是否一致与 meta counts）、手动重连输入仍保留且令牌不落 localStorage（仅 sessionStorage 存本机本机短期令牌）。
- 管理员面板 `#adminBox`（仅 `owner` 可见，置于“问一句”页底部）：显示公开注册状态、待审核条数、开放/关闭按钮、刷新按钮、申请列表（GitHub 用户名、留言、时间、审核人、通过/拒绝按钮）。
- 走查修复：初版只在“问一句”页初始化时调用一次 `adminLoad()`，但此时 `authRefresh` 尚未把 `role=owner` 写回状态，导致管理员登录后 `#adminBox` 一直隐藏。已改为在 `authRefresh` 的已登录分支和 `authSubmit` 的登录成功分支按 `state.authRole === "owner"` 调用 `adminLoad()`，并在退出登录时 `adminRender(null)` 隐藏面板；新增回归断言 `test_template_wires_admin_panel_after_login_and_hides_on_logout`。

## 3. 测试与真实联调

- 单元/接口测试（假 GitHub）：
  - `tests/test_n122_github_account.py` 18 项：PAT 前缀识别；owner 用 GitHub PAT / 邮箱别名登录并自动连云端；PAT 与绑定 GitHub 不一致拒绝；旧本机未知账号不能再用密码登录；注册关闭拒绝且不建账号；开放注册 → 待审核记录 + 管理员通知队列 → 通过 → 旧令牌可用 / 拒绝 → 403 `registration_rejected`；注册必须 PAT 且 GitHub 登录名合法；policy 校验与再次关闭；owner 读清单登记文件并 sha256 对账；白名单与 `..` 穿越拦截；未登录/未连云端读文件被拒；篡改云端文件 sha256 失败；CLI `preset-owner/open-registration/approve/list`；契约版本 N122；模板接线回归。
  - `tests/test_n120_auth_cloud.py`、`tests/test_n121_kb_api.py` 同步到 N122 语义。
- 本机真实联调（`outputs/n122_live_check.txt`，11/11）：
  1. 未登录 `/api/auth/status`：`registration_mode=closed`、owner 提示含 `confidentLYH` 与别名 `1436779982@qq.com`；
  2. 预置管理员用别名 `1436779982@qq.com` + 本机密码登录：200、`role=owner`、自动经本机 `gh auth token` 连上真实 GitHub 云端（`cloud.user=confidentLYH`、9 份数据）；
  3. 响应未回显密码或令牌；
  4. 带令牌 `/api/ask` 容量题：`ENTAILED`；
  5. `/api/cloud/file?path=data/meta.json`：从真实 GitHub Pages 读取 63995 字节、sha256 与线上清单一致；
  6. GitHub 用户名 `confidentLYH` + 真实 PAT 登录：200、自动连云端；
  7. 未知身份 + 真实 PAT：403 `registration_closed`（公开注册关闭时不创建账号）；
  8. 本地密码注册：400 `github_token_required`（不允许本地随便注册）；
  9. owner 读 `/api/admin/registrations`：200、待审核 0；
  10. 未登录读管理员接口：401；
  11. 登录态 `/api/auth/status` 返回 owner 与 `pending_registrations`。
- 虚拟桌面（PIP Chrome 真实操作 `http://127.0.0.1:8765/`）：
  - 首屏登录门标题“登录 GitHub 云端账号”、注册按钮禁用、策略说明显示“公开注册未开放”；
  - 误操作：输入错密码 → 红字 `〔invalid_credentials〕账号或密码不正确（新用户请用 GitHub 账号 + 访问令牌登录）`；
  - 用别名 + 预置密码登录 → 顶栏“confidentLYH（管理员）”，云端卡片自动显示“已连接 GitHub”与线上清单（9 份数据、10 份可对账）；
  - 点击“读取云端文件 data/meta.json 并对账”→ “sha256 对账通过”及云端 counts；
  - 管理员面板出现：点“开放公开注册”→ “开放申请（需审核）”、按钮变“关闭公开注册”；再点一次恢复“未开放”；
  - 点“退出”→ 回到登录门、顶栏“未登录”、管理员面板隐藏。
- 全量 pytest 通过；静态页导出后 `node` 校验两段 `<script>` 语法 OK。
- 预置管理员运行态（仅本机、gitignored）：`data/auth/accounts.json` 含 `confidentLYH`（owner/approved，别名 `1436779982@qq.com`，PBKDF2 哈希，无明文）。初始本机密码由交付对话告知，未写入仓库。

## 4. 仍未解决的边界与注意

- 真实 GitHub 账号校验需要外网可达 `api.github.com`；离线时只能用预置管理员的本机密码 + 本机 `gh` 登录兜底，或直接连本机已缓存云端。
- 未配置 `TFM_ADMIN_WEBHOOK`/`webhook_url` 时，“通知管理员”是写入本机通知队列 `data/auth/admin_inbox.jsonl`，并不会主动推送到微信/邮件；本轮只在单元测试里验证了外发 sender 注入。
- `data/auth/*` 是每台机器各自的本机运行态数据，不随仓库分发；换机或重新克隆需要重新 `preset-owner`。开放注册前请确认 GitHub 仓库/Pages 中 `data/` 的公开范围（含 `materials.json` 的论文原文，见 HANDOFF 第 100 条）。
- 管理员的 GitHub PAT 权限只读即可，不要勾选写仓库；PAT 输入框始终为 `type=password`，不回显、不写进 URL。
- 公开注册的“待审核”只是本机账号状态，不是 GitHub 组织成员资格；不会也不能修改用户 GitHub 账号本身。

## 5. 运行方式

```powershell
cd D:\豆包\基于TSRL的交通领域大模型
$env:PYTHONUTF8="1"; $env:PYTHONPATH="src;."
# 1) 预置管理员（已执行；重设密码再跑一次即可）
python -m tfm.serve.auth preset-owner --password "<你的管理员本机密码>"
# 2) 启动本机接口
python -m tfm.serve.http
# 3) 打开 http://127.0.0.1:8765/ ：
#    用户名填 confidentLYH（或别名 1436779982@qq.com）
#    密码填 GitHub PAT（推荐）或管理员本机密码（本机已有 gh 登录时自动连云端）
# 4) 开放/关闭公开注册与审核：
python -m tfm.serve.auth open-registration
python -m tfm.serve.auth registrations
python -m tfm.serve.auth approve <reg-id>
python -m tfm.serve.auth reject <reg-id>
python -m tfm.serve.auth inbox
# 或在网页管理员面板点击按钮操作
# 5) 回归
python -m pytest tests -q
pwsh -File .\check_all.ps1
python tools/export_web.py
pwsh -File .\tools\publish_pages.ps1
```

桌面静态页可双击 `web/index.html` 打开，但登录校验/云端读取/注册审核必须通过本机接口 `python -m tfm.serve.http` 才可用。