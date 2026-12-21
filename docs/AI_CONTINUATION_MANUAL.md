# AI 推进手册 · 基于 TSRL 的交通领域大模型（TFM 知识库平台）

> 版本：**N123** ｜ 打包日期：2026-12-21 ｜ 仓库：https://github.com/confidentLYH/tfm-kb ｜ 线上：https://confidentLYH.github.io/tfm-kb/
> 读者：接手继续推进的下一个 AI。先读本文件，再读 `HANDOFF.md`（唯一事实台账）与 `docs/DEVELOPMENT_LOG.md` 末尾两节。

## 0. 一分钟了解项目

- **是什么**：交通语义表示语言（TSRL）知识库 + 确定性推理问答平台。把自然语言问题编译成 TSRL 逻辑式（如 `Occupancy(T1, Section_BC, 0, 8)`），用纯规则内核判定/计算/检索原文，再把结论变回人话，不调用外部大模型做判定。
- **三类核心能力**：K 知识表达（条款/术语/谓词/本体）、I 信息交互（消息与通信）、R 认知推理（规则与可追溯推理）。
- **形态**：`src/tfm/` 纯标准库 Python 包 + `web/` 单文件静态页（数据内联）+ `tools/` 导出/发布脚本 + `tests/` 3600+ 项 pytest + `docs/` 版本设计文档。
- **用户**：李宇航（北京交通大学直博生，研究方向 TSRL）。中文沟通；要求自检真实、不虚构；生成文件必须用 `present_files` 交付；每次自检通过后覆盖推送 GitHub（main + gh-pages），不在线上留旧版；讲解含修改日志、交付回复自包含。

## 1. 当前状态（N123，2026-12-21）

| 项 | 值 |
|---|---|
| 最新提交 | 以 `git log -3` 为准（近期：`f4dc883` 凭据随包 + `--include-auth`；`14ba7de` 手册与打包脚本；N123 功能提交 `e52c71a`；上一版 `bc61ae1` N122；main 均已推送） |
| gh-pages | `9bef028`（已覆盖推送）；线上 `api.json` 实测 `version=N123`，22 端点；线上 `manifest.json` generated_at `2026-12-21T14:20:29+08:00` |
| 测试 | 全量 pytest **3619 passed / 0 failed / 0 errors**；`check_all.ps1` TOTAL=3619，9 bench runner + 54 示例全过 |
| 契约/服务串 | `contract()` 版本 `N123`；本机服务版本 `tfm-local/4` |
| 本机服务 | `http://127.0.0.1:8765`（sim 环境启动，日志 `outputs/n123_server.log`） |
| 预置管理员 | GitHub `confidentLYH`，别名 `1436779982@qq.com`，role=owner；本机密码**已写入交接包根 `00_先读我_交接凭据.md`**（仓库/手册不写明文）；若已改或遗忘用 CLI `passwd confidentLYH` 重置 |
| 真实联调 | `outputs/n123_live_check.txt` 17/17；N122 为 11/11 |

### N123 做了什么（详见 `docs/N123_DESIGN.md`）

1. `serve/cloud.py`：连接时构建 `_file_index`（`{key,kind,path,bytes,rows,sha256}`，`data/meta.json` 第一，其余按 path 排序，`status()["manifest"]["files_index"]` 暴露），新增 `files()` 副本接口、`disconnect()` 清空，契约升 N123 加 `GET /api/cloud/files`。
2. `serve/auth.py`：`set_policy(webhook_url)` 校验 http(s) 且 ≤300 字符（`AuthError("bad_webhook")`→400）；Webhook 发送器对 HTTP 4xx/5xx 记录 `status`（修了 HTTP 500 丢状态码）；CLI 加 `set-webhook <url|->`、`inbox --limit N`。
3. `serve/admin_view.py`（新）：云端/管理员只读 GET 路由与载荷装配拆出（`CLOUD_HTTP_STATUS`、`cloud_files_payload`、`admin_registrations_payload`、`admin_policy_payload`、`handle_cloud_admin_get`），`http.py` 812→736 行，守住 ≤800 行 god-module 红线。
4. `serve/http.py`：加 `/api/cloud/files`、`bad_webhook`→400、响应加 `webhook_url/webhook_env`、服务串 `tfm-local/4`。
5. `tools/web_template.html`：登录门 `#authNote` 申请留言（仅开放注册显示，随注册提交 `note` ≤200 字）；云端卡片改 `#cloudFileSel` 下拉 + `#cloudFileBtn` + `#cloudFileOut` JSON 预览（前 4000 字符）；管理员面板加 `#adminWebhook/#adminWebhookSave/#adminWebhookState` 与 `#adminInbox` 最近 8 条通知（`adminNotifyRender`）。
6. `tests/test_n123_cloud_polish.py`（19 项）+ 三个旧测试版本断言改 N123；文档/README/HANDOFF/DEVLOG/ROADMAP 已更新并重新导出 `web/`。

### 已知限制（不要当成已完成，详见 HANDOFF §7 第 103/104 条）

- “GitHub 云端账号”是本地账号绑定 GitHub 身份（用户名 + PAT 校验 `api.github.com/user`），**不是 OAuth 应用**；PAT 只在内存，重启要重登。
- 公开注册默认 `closed`；本机密码不能注册新账号；未配 Webhook 时通知只写本机 `data/auth/admin_inbox.jsonl`；Webhook 失败不重试不签名。
- 真实网络下只有一个 GitHub 账号，无法在浏览器完整演练“另一个 GitHub 用户申请→审核→Webhook 外发”，该路径由单元测试（假 GitHub + 本地真实 HTTP 接收器）覆盖。
- 云端读文件只限清单登记路径、≤512KB、JSON 解析 ≤256KB；页面预览截断 4000 字符；通知队列网页只显示最近 8 条。

## 2. 环境与路径（本机 Windows）

| 项 | 值 |
|---|---|
| 项目根 | `D:\豆包\基于TSRL的交通领域大模型` |
| 桌面真实目录 | `D:\360MoveData\Users\李宇航\Desktop`（`$env:USERPROFILE\Desktop` 已重定向；`C:\Users\李宇航\Desktop` 也可用） |
| 跑服务/导出/联调 | `D:\dev\miniforge3\envs\sim\python.exe`（Python 3.11 + SUMO 1.29，无 pytest） |
| 跑 pytest | `C:\Users\李宇航\AppData\Local\Doubao\User Data\sandbox_runtime\bases\443d029cf52a32ab98529bf54f395ce1\python\python.exe`（pytest 9.2.0） |
| 通用环境变量 | `$env:PYTHONPATH='src;.'`、`$env:PYTHONIOENCODING='utf-8'` |
| 网络 | 直连 github.com 常失败；系统代理 `127.0.0.1:7897`（注册表 ProxyEnable=1）。`Invoke-RestMethod` 需显式 `-Proxy 'http://127.0.0.1:7897'`；`git push` 用 `git -c http.proxy=http://127.0.0.1:7897 -c https.proxy=http://127.0.0.1:7897 push origin main`；`tools\publish_pages.ps1` 自行读系统代理 |
| 虚拟桌面走查 | `omni_device_use` + PIP Chrome（先重读 `computer-operator/SKILL.md`）。PIP 与主桌面不共享窗口/会话；坐标点击前必须当前截图；REPL 顶层禁止 `let/const/var` |

## 3. 接手后第一件事：恢复与自检

解压 `基于TSRL的交通领域大模型_源码交接_N123_20261221.zip` 到项目路径（或直接用现有工作区），然后：

```powershell
cd 'D:\豆包\基于TSRL的交通领域大模型'
$env:PYTHONPATH='src;.'; $env:PYTHONIOENCODING='utf-8'
# 全量自检（约 60–90s）
.\check_all.ps1
# 可选：确认导出页与模板/契约一致
D:\dev\miniforge3\envs\sim\python.exe tools\export_web.py
```

`check_all.ps1` 输出应含 `TOTAL=3619 FAIL=0 ERR=0` 与 `全部通过。`。

启动/重启本机服务（先停占用 8765 的进程）：

```powershell
$c = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
if ($c) { $c | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force } }
D:\dev\miniforge3\envs\sim\python.exe -m tfm.serve.http --port 8765
# 然后跑真实联调（需本机 gh 已登录；脚本不打印令牌）
D:\dev\miniforge3\envs\sim\python.exe outputs\n123_live_check.py
```

`outputs/n123_live_check.py` 里登录代码为 `{"username": "1436779982@qq.com", "password": "<管理员密码>"}`——**脚本不写明文密码**，从环境变量 `TFM_ADMIN_PASSWORD` 读取；密码在本交接包根 `00_先读我_交接凭据.md`（登录别名、重置命令、4 步上手都在那里，直接照做即可，无需向用户再确认）；也可直接用 GitHub PAT 登录（`username`=GitHub 用户名，`password`=PAT）。

## 4. 开发规程（每次推进都照此执行）

1. **先读**：`HANDOFF.md` §2 最新一行 + §7 限制清单尾部、`docs/DEVELOPMENT_LOG.md` 最后一节、`docs/MODULE_ROADMAP.md` 尾部、对应 `tests/test_doc_counts.py` 约束。
2. **改代码/模板**：
   - `tools/web_template.html` 是唯一前端源，**不得含 `localStorage`**；改完执行 `python tools/export_web.py` 生成 `web/index.html`、`web/api.json`、`web/data/*`。
   - 单文件不得超过 **800 行**（`test_architecture.py::test_no_god_module`）；`http.py` 现 736 行，别再往里堆路由，只读装配放 `admin_view.py` 或新模块。
   - 任何 `contract()` 版本号改动会触发旧测试断言，需全局搜 `N123` 并同步测试。
3. **测试**：新增 `tests/test_n<版本>_*.py`；跑目标测试 → 全量 pytest（pytest 解释器见 §2）→ `check_all.ps1`。
4. **真实联调 + 走查**：重启 8765 → 写/更新 `outputs/n<版本>_live_check.py` 并跑出 `outputs/n<版本>_live_check.txt` → PIP Chrome 走查新 UI（登录门/云端卡片/管理员面板/误操作提示/退出后状态复原）。
5. **文档（`tests/test_doc_counts.py` 强制）**：
   - 新增 `docs/N##_DESIGN.md`；
   - `HANDOFF.md` §2 加 `| N## | … | 完成 |` 行（n≥37 的行必须三处齐全：设计文档、DEVLOG `## N##` 段、ROADMAP `| N## |` 行）；
   - `HANDOFF.md` §7 限制清单编号从 1 连续追加（当前到 **104**），不得出现“其实认”字样；更新 §2 “真实测试数：N collected”；
   - `docs/DEVELOPMENT_LOG.md` 末尾加 `## N## …（D-1xx）` 段；`docs/MODULE_ROADMAP.md` 加 `| N## | … | 已完成 |` 行；
   - `README.md` 顶部 blockquote 加一段；`通过 (\d+) 项测试（收集数 \d+` 不得大于实际收集数，改测试数时两处一起改。
6. **导出**：文档改完必须再跑一次 `python tools/export_web.py`（HANDOFF 会内联进 `web/index.html`）。
7. **发布（用户长期要求：自检通过就覆盖推送，线上不留旧版）**：
   ```powershell
   git add -A; git commit -m "N##: 摘要"
   git -c http.proxy=http://127.0.0.1:7897 -c https.proxy=http://127.0.0.1:7897 push origin main
   .\tools\publish_pages.ps1 -SkipExport
   # 等 25–65s 后核对线上：
   Invoke-RestMethod ('https://confidentLYH.github.io/tfm-kb/api.json?cb=' + [guid]::NewGuid().ToString('N')) -Proxy 'http://127.0.0.1:7897'
   ```
   线上 `version` 应等于新版本、`endpoints` 数正确；可用 `outputs/n<版本>_live_check.py` 再跑一遍确认新 manifest 的 sha256 对账通过。
8. **交付**：用 `present_files` 交付 `docs/N##_DESIGN.md` 与线上链接；回复用中文、自包含（讲清改了什么、验证数字、限制、怎么用）。
9. **清理**：新版自检通过后，桌面上一版助手生成的快捷方式/旧交接 ZIP 送回收站；项目内 `docs/`、`tests/`、`outputs/` 审计记录与源码默认保留（不要删 `data/auth/` 以外的运行态；`data/auth/` 与凭据默认不入库，仅在本机用 `pack_handoff.py --include-auth` 打交接包时附带，且此包不可公开外发）。

## 5. 关键文件地图

| 路径 | 作用 |
|---|---|
| `HANDOFF.md` | 唯一事实台账：§2 版本行、§7 限制清单、§8 一键自检 |
| `docs/DEVELOPMENT_LOG.md` | 每个版本的 D-编号修改日志（N123 在末尾 D-133） |
| `docs/OPERATION_MANUAL.md` | 面向使用者的指导操作手册（启动/登录/页签/云端/管理员/报错/发布） |
| `docs/N123_DESIGN.md`、`docs/N122_DESIGN.md` | 最近两版设计细节 |
| `docs/MODULE_ROADMAP.md`、`docs/PROJECT_ARCHITECTURE.md`、`docs/MODULE_DEPENDENCIES.md` | 路线图与架构约束 |
| `src/tfm/serve/{http,auth,cloud,admin_view,pipeline,session}.py` | 本机服务（路由/账号/云端/只读装配/管线/会话） |
| `src/tfm/{tsrl,nlu,compile,check,numeric,reasoning,knowledge,modes,explain,validation}/` | 语言层到应用层内核 |
| `tools/export_web.py`、`tools/publish_pages.ps1`、`tools/web_template.html` | 导出、发布、前端唯一源 |
| `check_all.ps1` | 全量测试 + bench runner + 示例一键自检 |
| `web/` | 导出产物（index.html、api.json、data/*），gh-pages 来源 |
| `outputs/` | 历史报告、联调记录、pytest junit、试测原始 jsonl、`n123_live_check.txt`（完整包内保留；`*.log` 以 `.txt` 归档） |
| `data/` | 知识库数据（materials/kb/terms/standards 等）；**`data/auth/` 为运行态，默认不入库；用户指定交接包（`--include-auth`）已附带** |

## 6. 真实联调脚本的字段备忘

- `POST /api/auth/login` 请求体是 `{"username": ..., "password": ...}`（**不是** `identifier`）；`password` 可放 GitHub PAT 或管理员本机密码。
- `GET /api/cloud/status` 返回 `{"ok":true,"cloud":{...}}`（连接态在 `cloud.connected`）。
- `GET /api/cloud/file?path=...` 返回 `{"ok":true,"cloud_file":{path,bytes,sha256,expected_sha256,sha256_ok,source,fetched_at,json?}}`——对账字段是 `sha256_ok`。
- `GET /api/cloud/files` 返回 `{ok, repo, user, count, files:[{key,kind,path,bytes,rows,sha256}]}`。
- `GET /api/admin/registrations` 返回 `{ok, registration_mode, pending, registrations, notifications, webhook_url, webhook_env}`。
- `POST /api/admin/registration-policy` 接受 `{registration?: "open"|"closed", webhook_url?: "..."}`；非法 webhook 返回 400 `{"error":{"code":"bad_webhook", ...}}`。

## 7. 下一版（N124）建议推进方向（按优先级，可再与用户确认）

1. **真实端到端注册演练**：增加可注入的 GitHub 客户端配置/测试账号（或临时 stub 环境变量），在离线/本地完整演练“新用户提交申请→管理员通过/拒绝→旧令牌生效/失效→Webhook 收到”链路，补齐限制 #104 的第一条。
2. **Webhook 健壮性**：失败重试（指数退避，最多 N 次）、可选 `X-TFM-Signature` HMAC 签名、通知队列分页/筛选与“清空已读”；`set_policy` 增加对 `localhost` 内网地址的显式说明（当前允许本机 http）。
3. **注册审核体验**：申请列表分页/搜索、审核备注、拒绝原因展示给申请人、重复申请提示更明确；管理员面板增加“通知测试”按钮（发一条测试通知验证 Webhook 可达）。
4. **云端文件浏览**：在 `files_index` 基础上支持搜索/按类型筛选与“一键校验全部 10 个文件”，并显示与本地 `web/data/*` 的差异（校验线上发布是否与本地一致）。
5. **会话与安全**：`sessionStorage` 令牌过期自动回登录门提示、登录门记住上次用户名（仅 `sessionStorage`）；管理员密码强度提示。
6. **手册/文档**：`docs/OPERATION_MANUAL.md` 随版本升级同步（截图或步骤变更时）。

## 8. 常见坑（前人踩过）

- 跑 pytest 必须用 §2 的 sandbox_runtime 解释器（sim 环境没装 pytest），否则报 `No module named pytest`。
- 改完 `HANDOFF.md`/`README.md` 不重新 `export_web.py`，`test_exported_page_contains_new_widgets` 或契约哈希测试会红（导出页内联了 HANDOFF/契约哈希）。
- `web/index.html` 体积随 HANDOFF 增长；`test_doc_counts` 校验 README 中测试数不得大于实际收集数（两处 `3600` 之类要同步改）。
- `http.py` 加路由很容易破 800 行；先拆到 `admin_view.py` 之类新模块并保持 `_CLOUD_HTTP_STATUS` 兼容别名。
- Chrome/PIP 打开本机页面后，折叠 `<details>` 下的节点可能不在首次 AX 树里；先点摘要展开（或滚到页底 `ctrl+End`）再取 AX；长 JSON 预览会让 AX 截断，用截图坐标或先滚页底。
- `omni_device_use` REPL 顶层不要写 `let/const/var`（会 `Identifier has already been declared`），直接赋值。
- 发布后 Pages 有 25–65 秒延迟，核对线上一定带随机 `?cb=` 防缓存；`Invoke-RestMethod` 必须带 `-Proxy`。
- 不要把 GitHub 令牌/管理员明文密码提交进仓库或推到 GitHub、不要贴进公开文档；`data/auth/` 不入库。明文凭据只随用户指定的本机交接包（`00_先读我_交接凭据.md`）分发，此包勿公开外发。

## 9. 交接包说明

- 完整包：桌面 `基于TSRL的交通领域大模型_源码交接_N123_20261221.zip`（`.git/`、`__pycache__/`、`.pytest_cache/` 除外；含 `data/auth/` 本机运行态与包根 `00_先读我_交接凭据.md` 明文凭据，**仅本机交接用、勿外发**；`outputs/` 内 `*.log` 归档为同目录 `*.log.txt`；含 `src/ tests/ docs/ tools/ web/ data(/含 auth) outputs/ bench/ client/ configs/ examples/ notebooks/ third_party/` 与根脚本、本推进手册、操作手册、修改日志）。
- 本手册副本同时放在桌面 `基于TSRL的交通领域大模型_AI推进手册_N123.md` 与项目 `docs/AI_CONTINUATION_MANUAL.md`。
- 需要 GitHub 写入权限时，使用用户本机 `gh` 登录态与系统代理；不要把凭据写进任何文件。