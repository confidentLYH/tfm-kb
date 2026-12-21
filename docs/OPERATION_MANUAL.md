# 基于 TSRL 的交通领域大模型 · 指导操作手册（N123，2026-12-21）

> 本手册面向使用者与接手者：从启动本机服务、登录、问答，到云端内容对账、管理员审核、常见报错处理与重新发布。命令默认在项目根 `D:\豆包\基于TSRL的交通领域大模型` 下、PowerShell 7 中执行。

## 1. 两套入口：线上静态页 vs 本机服务

| 入口 | 地址 | 能做什么 | 不能做什么 |
|---|---|---|---|
| GitHub Pages 静态站 | https://confidentLYH.github.io/tfm-kb/ | 浏览知识库、条款、术语、题库、使用指南；只读查看静态数据 | 不推理、不登录、不调本机问答 |
| 本机服务（推荐） | http://127.0.0.1:8765/ | 登录后使用「问一句」四段追溯问答、资料库、语料知识库、云端文件对账（sha256）、管理员注册审核 | 只绑 127.0.0.1，不对公网开放 |

## 2. 启动与停止本机服务

项目使用 conda 环境 `sim`（`D:\dev\miniforge3\envs\sim\python.exe`，Python 3.11 + SUMO 1.29）。

```powershell
cd 'D:\豆包\基于TSRL的交通领域大模型'
$env:PYTHONPATH='src;.'; $env:PYTHONIOENCODING='utf-8'
D:\dev\miniforge3\envs\sim\python.exe -m tfm.serve.http --port 8765
```

- 浏览器打开 `http://127.0.0.1:8765/`，看到「登录 GitHub 云端账号」登录门即启动成功。
- 也可双击项目根的 `web_ask.cmd` 或 `run.ps1` 辅助入口。
- 停止：在运行窗口按 `Ctrl+C`；后台启动时用 `Get-NetTCPConnection -LocalPort 8765 -State Listen` 找到 PID 后 `Stop-Process -Id <PID> -Force`。
- 健康检查：`Invoke-RestMethod http://127.0.0.1:8765/api/health`，应返回 `ok=true`、`auth_required=true`。
- 临时关闭登录（仅本机调试）：`python -m tfm.serve.http --no-auth`。

## 3. 登录（GitHub 云端账号）

登录门字段：**GitHub 用户名**（或管理员别名）+ **密码/令牌**。

| 身份 | 用户名 | 凭据 | 结果 |
|---|---|---|---|
| 预置管理员（推荐） | `confidentLYH` 或别名 `1436779982@qq.com` | GitHub Personal Access Token（只读即可） | 校验 `api.github.com/user` 后自动连接 `confidentLYH/tfm-kb` 云端 |
| 预置管理员兜底 | 同上 | 管理员本机密码（已随交接包根 `00_先读我_交接凭据.md` 交付，不写入仓库） | 本机 `gh auth token` 可用时自动以本机 GitHub 身份连云端 |
| 审核通过的成员 | 自己的 GitHub 登录名 | 自己的 GitHub PAT | 连接该账号的云端清单；业务接口可用 |
| 待审核 / 被拒申请人 | 申请时的 GitHub 用户名 | 申请时用的 PAT | 只能看 `/api/auth/status`，业务接口 403 并说明原因 |

- 令牌只在进程内存，服务重启后需重新登录；页面不保存令牌到 `localStorage`。
- 管理员忘记本机密码时重置（交互输入新密码）：

```powershell
$env:PYTHONPATH='src;.'; $env:PYTHONIOENCODING='utf-8'
D:\dev\miniforge3\envs\sim\python.exe -m tfm.serve.auth passwd confidentLYH
```

- 查看本机账号与注册申请：`python -m tfm.serve.auth list`、`registrations`、`inbox --limit 20`。

## 4. 页面各页签怎么用

顶部页签：**问一句 / 概览 / 资料库 / 语料知识库 / 术语表 / 条款库 / 谓词与对齐 / 题库 / 转交 / 样本集 / 云端架构 / 使用指南**。

### 4.1 问一句（核心问答）

1. 在搜索框输入一句交通问题，或在下方选「分支小模型」（自动路由 / 判定 / 计算 / 术语·资料 / 元信息 / 双语）。
2. 判定题返回四段流程：自然语言 → TSRL 逻辑表示 → 规则推理 → 自然语言；计算题给出公式、输入与独立复算；资料题逐字摘录原文并给来源；不会答的给出转交单而不是编造。
3. 多轮：同一会话可持续说「为什么」「换成 100 km/h 呢」「T2 改成 [2,8) 呢」；点「新会话」清空。
4. 可选「事实库」：一行一条，如 `Occupancy(T1, Section_BC, 0, 8)`，用于补充题面没给全的占用事实。
5. 常用示例按钮：容量判定、行程时间、专著原文、科技报告创新点、硕士论文研究内容、规则说明、术语释义、English 判定/释义。

### 4.2 云端内容卡片（位于「问一句」页下方）

- 登录成功后自动连接 `confidentLYH/tfm-kb`，显示：已连接、GitHub 用户、仓库、接口契约 URL、线上清单生成时间、数据份数、可做 sha256 对账的份数、校验时间。
- **下拉框**列出线上清单登记的 10 个文件（`data/meta.json` 固定第一，其后 `api.json`、`data/bench.json`、`data/standards.json` …，标注 KB 与行数）。
- 选好文件点 **「读取所选云端文件并对账」**：成功显示「sha256 对账通过」、字节数、sha256 前缀，JSON 文件给出缩进预览（前 4000 字符，超出注明完整字节数；>256KB 的 JSON 只提示不展开）。
- **「断开」**清除连接记录；下方可填 GitHub 用户名 + PAT 点「手动重连 GitHub」。

### 4.3 管理员 · 注册审核面板（仅 owner 登录后可见）

- **公开注册开关**：按钮在「开放公开注册」/「关闭公开注册」间切换，状态显示「未开放」或「开放申请（需审核）· 待审核 N 条」。默认关闭。
- **申请列表**：显示申请人 GitHub 用户名、留言、提交时间、状态，并可「通过」「拒绝」；通过后对方旧令牌立即可用。
- **Webhook 配置**：填 `http://` 或 `https://` 开头的 URL 点「保存 Webhook」；非法地址页面红字提示 `保存失败〔bad_webhook〕通知 Webhook 必须以 http:// 或 https:// 开头，且不超过 300 字符（留空表示清除）`；留空保存即清除。右侧显示「通知方式：Webhook 已配置 / 仅本机通知队列」。
- **管理员通知队列（最近）**：倒序显示最近 8 条通知（类型 `registration_submitted/approved/rejected`、留言、时间、投递状态：`Webhook 已送达` / `失败（HTTP x）` / `仅本机队列`）。
- 通知同时写入本机 `data/auth/admin_inbox.jsonl`；配置了 Webhook 或环境变量 `TFM_ADMIN_WEBHOOK` 会尽力外发，失败不阻断业务。

### 4.4 新用户申请注册流程

1. 管理员在面板点「开放公开注册」。
2. 新用户在登录门填：GitHub 用户名 → 自己的 GitHub Personal Access Token（`ghp_` 或 `github_pat_` 开头）→ 可选留言（姓名/单位/用途，≤200 字，仅开放注册时出现）→ 点「申请注册（提交审核）」。
3. 系统记录到 `data/auth/accounts.json` 的 `registrations` 并通知管理员；新用户此时只能查看状态。
4. 管理员审核通过后，新用户用原 GitHub 用户名 + PAT 重新登录即可使用；被拒则提示 `registration_rejected`。
5. 注意：本机密码不能注册新账号，用本机密码点申请会收到 `〔github_token_required〕注册必须填写 GitHub Personal Access Token（以 ghp_ / github_pat_ 开头）来验证 GitHub 账号；本机不再提供账号密码自由注册。`

### 4.5 其他页签

- **概览**：条款/谓词/术语/题库规模与来源统计。
- **资料库**：9 份底层资料（专著手册、T/ITS 0293.1–0293.5 五标准、两篇硕士论文、科技报告）检索原文片段。
- **语料知识库**：BM25F / 向量 / RRF 混合检索，展示切分词、规范词、两路排名与 6 步流程；支持词条查表和近邻词。
- **术语表 / 条款库 / 谓词与对齐**：查术语原文定义、条款全文、谓词对齐台账。
- **题库 / 样本集**：116 题七族可验证题库与样本金标准。
- **转交**：预测/优化/实时/闲聊四类做不了的事给交接单与可答的一小块。
- **云端架构 / 使用指南**：静态托管说明、部署与快速上手。

## 5. 常见报错与处理

| 现象 / 错误码 | 含义 | 处理 |
|---|---|---|
| 401 `unauthorized` | 未登录或令牌失效/服务重启 | 回登录门重新登录 |
| 401 `invalid_credentials` | 用户名或密码/PAT 不对 | 检查用户名（可用别名）与凭据；连续 5 次失败会锁 60 秒（429 `locked`） |
| 401 `github_unauthorized` | PAT 无效或过期 | 重新生成只读 PAT |
| 401 `github_user_mismatch` | PAT 对应的 GitHub 登录名与填写的用户名/账号绑定不一致 | 用户名改填 PAT 所属 GitHub 登录名 |
| 403 `registration_closed` | 公开注册未开放 | 请管理员在面板开启 |
| 403 `pending_approval` / `registration_rejected` | 申请待审核 / 被拒 | 等待或联系管理员；被拒可重新申请 |
| 400 `github_token_required` | 注册时填了本机密码而非 PAT | 改用 GitHub Personal Access Token |
| 400 `bad_webhook` | Webhook 不是 http(s) 或超 300 字符 | 改为合法 URL 或留空清除 |
| 409 `cloud_not_connected` | 未连接云端就读文件/列文件 | 先登录或手动重连 GitHub |
| 400 `file_not_allowed` | 读取路径不在线上清单、含 `..` 或非登记文件 | 只用下拉里列出的路径 |
| 413 `file_too_large` / 502 `file_unavailable` | 云端文件超 512KB 或读取失败 | 换文件或稍后重试 |
| 404 `not_found` | 接口路径不存在 | 核对 `/api/...` 路径；`GET /api/contract` 看全部端点 |
| 页面显示「正在探测本机接口…」不消失 | 本机服务未启动或端口被占 | 启动服务并确认 `http://127.0.0.1:8765/api/health` |
| `git push` 报 `Could not resolve host: github.com` | 直连不通 | 使用系统代理：`git -c http.proxy=http://127.0.0.1:7897 -c https.proxy=http://127.0.0.1:7897 push origin main` |

## 6. 命令行客户端与接口

- 终端问答客户端：`python client\tfm_client.py ask "BC 区段容量 2，是否超容量？" --facts "Occupancy(T1, Section_BC, 0, 8)" --server http://127.0.0.1:8765 --user <账号>`，首次会提示登录换令牌。
- 校验线上数据：`python client\tfm_client.py verify`。
- 接口契约：`GET /api/contract`（当前 `version=N123`，22 个端点）；线上副本 https://confidentLYH.github.io/tfm-kb/api.json 。
- 管理员 CLI（均需 `PYTHONPATH=src;.`）：

```powershell
python -m tfm.serve.auth list
python -m tfm.serve.auth registrations --status pending
python -m tfm.serve.auth approve <reg-id>
python -m tfm.serve.auth reject <reg-id>
python -m tfm.serve.auth open-registration
python -m tfm.serve.auth close-registration
python -m tfm.serve.auth set-webhook https://example.com/hook
python -m tfm.serve.auth set-webhook -
python -m tfm.serve.auth inbox --limit 20
```

## 7. 改了代码/数据后如何发布

```powershell
cd 'D:\豆包\基于TSRL的交通领域大模型'
$env:PYTHONPATH='src;.'; $env:PYTHONIOENCODING='utf-8'
# 1) 重新导出静态页（web/index.html、api.json、data/*，HANDOFF 会内联进 index.html）
python tools\export_web.py
# 2) 全量自检（pytest + bench runner + 示例）
.\check_all.ps1
# 3) 覆盖发布 gh-pages（脚本会自行读取系统代理）
.\tools\publish_pages.ps1 -SkipExport
# 4) 同步主分支（直连不通时带代理）
git add -A; git commit -m "…"
git -c http.proxy=http://127.0.0.1:7897 -c https.proxy=http://127.0.0.1:7897 push origin main
```

- Pages 重建约 25–65 秒；核对线上：`Invoke-RestMethod 'https://confidentLYH.github.io/tfm-kb/api.json?cb=<随机>' -Proxy 'http://127.0.0.1:7897'`，`version` 应为最新（当前 `N123`）。
- 每次发布自检通过后，按既有约定清理桌面上一版助手生成的快捷方式/旧交接 ZIP（优先回收站）；项目内 `docs/`、`tests/`、`outputs/` 历史记录默认保留。

## 8. 运行态与本机敏感文件

- `data/auth/accounts.json`、`data/auth/admin_inbox.jsonl`、`data/auth/policy.json`（若存在）：仅本机运行态，已 gitignore，不入库；内含 PBKDF2 密码哈希、注册申请与通知记录。**用户指定的桌面交接包已附带 `data/auth/` 与包根 `00_先读我_交接凭据.md`（含管理员明文密码），解压即用；该压缩包请勿公开外发。**
- `TFM_GITHUB_TOKEN` / `TFM_ADMIN_WEBHOOK`：可选环境变量，分别用于本机 `gh` 不可用时取令牌、外发管理员通知。
- `data/raw/`、`data/derived/` 原始/派生大文件不入 git，但工作区完整包会带上。

## 9. 自检基线（N123，2026-12-21）

- 全量 `pytest`：**3619 passed / 0 failed / 0 errors**；`check_all.ps1` TOTAL=3619，9 个 bench runner 与 54 个示例全部通过。
- 真实联调 `outputs/n123_live_check.txt`：**17/17**（真实 GitHub 云端读取 `data/meta.json` 65183 字节、`data/bench.json` 83149 字节 sha256 通过；Webhook 非法 URL 400、合法保存/清空；通知接口边界）。
- 线上 `api.json` 已为 `N123`（22 端点）；线上 `manifest.json` 生成于 `2026-12-21T14:20:29+08:00`。
- 已知限制见 `HANDOFF.md` 第 103、104 条与 `docs/N123_DESIGN.md` 第 5 节。