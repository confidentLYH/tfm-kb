# 知识库已经上线了（也是下次怎么改）

## 现在在哪

- 界面：https://confidentLYH.github.io/tfm-kb/
- 数据接口：https://confidentLYH.github.io/tfm-kb/data/manifest.json
- 仓库：https://github.com/confidentLYH/tfm-kb （`main` 放代码与源数据，`gh-pages` 放发布出去的站点）

实测（2026-12-19）：页面 200 / 191.9 KB；`manifest.json` 200；`client/tfm_client.py verify` 五份全 `[OK]`；
`ask` 走云端取表 + 本地判定，返回 `ENTAILED`（峰值 2、交叠 `T1∩T2=[6,8)`、余量 0）。

## 目录怎么分的

| 分支 / 目录 | 内容 | 谁在用 |
|---|---|---|
| `main` 根 | 全部代码、`bench/`、`docs/`、`web/` 源 | 有人要接手、复现、改判定 |
| `main:web/` | 可发布产物（`index.html` + `data/*.json`） | 导出器写、发布脚本读 |
| `gh-pages` 根 | `web/` 的副本（`index.html` 在根、`data/` 在根） | **GitHub Pages 从这里发** |

为什么绕一层：Pages 的「分支」源只允许 `/` 或 `/docs`，不允许 `/web`。
所以把 `web/` 整个顶到 `gh-pages` 的根，站点地址才是 `…/tfm-kb/` 而不是 `…/tfm-kb/web/index.html`。

## 改了数据怎么重新发布

```powershell
# 一步到位：重新导出 + 推到 gh-pages（会触发 Pages 重建，约 1 分钟）
.\tools\publish_pages.ps1
```

只想发布、不重新导出：

```powershell
.\tools\publish_pages.ps1 -SkipExport
```

换了仓库：

```powershell
.\tools\publish_pages.ps1 -Remote https://github.com/<你>/<仓库>.git
```

## 终端怎么接

```powershell
$env:TFM_KB_BASE = "https://confidentLYH.github.io/tfm-kb"
$env:PYTHONPATH  = "src;."

python client\tfm_client.py manifest     # 云端有哪些表、指纹
python client\tfm_client.py verify       # 逐份校验 sha256
python client\tfm_client.py clauses --q 乘客
python client\tfm_client.py ask "BC 区段容量 2，是否超容量？" --facts "Occupancy(T1, Section_BC, 0, 8)"
```

国内网络直连 github.io 不稳时，给命令加代理环境变量即可（脚本走系统代理设置）：

```powershell
$env:HTTPS_PROXY = "http://127.0.0.1:7897"
```

## 必须知道的边界

1. **Pages 只托管静态文件，不做推理。** 判定要么在终端本地跑（`tfm` 纯规则、无权重，推荐），要么你自己起函数服务。
2. **界面上的 100% 是 116 题上的实测值**，不是能力上限；条款 53 条、样本 90 条，范围就到这里。
3. **仓库公开 = 数据公开。** 条款库来自公开标准文本，题库/样本是自建的；将来加内部数据别放这个公开仓库。
4. 改了 `web/` 下的东西（或重新导出）必须再跑一次 `publish_pages.ps1`，否则线上还是旧的。
5. 仓库里不要放 `.env`、token、私钥——Pages 是公网可达的。

## N120：线上接口有哪些（GitHub Pages）

- 接口契约：https://confidentLYH.github.io/tfm-kb/api.json （与 `python -m tfm.serve.http` 的 `GET /api/contract` 同一份）
- 数据清单：https://confidentLYH.github.io/tfm-kb/data/manifest.json （`api` / `kb` 字段带 sha256）
- 语料词条索引：https://confidentLYH.github.io/tfm-kb/data/kb_terms.json （421 条，原文定义 + 出处）
- 向量文件：https://confidentLYH.github.io/tfm-kb/data/kb_embeddings.json （N119，422 词向量 + 1888 片段向量，128 维）

Pages 仍然只托管静态文件、不执行推理。推理与登录都在本机：

```powershell
# 1) 启动本机接口（默认开启登录；首次打开页面点「注册并登录」）
python -m tfm.serve.http            # http://127.0.0.1:8765/
# 2) 终端也可以先登录再问（密码交互输入，不写进命令行历史）
python client\tfm_client.py ask "BC 区段容量 2，是否超容量？" --server http://127.0.0.1:8765 --user 你的账号
# 3) 读线上接口契约 / 词条（不需要登录，静态只读）
$env:TFM_KB_BASE = "https://confidentLYH.github.io/tfm-kb"
python client\tfm_client.py contract
python client\tfm_client.py kb --q 前向链接
```

### 本机账号与 GitHub 连接的安全边界

1. 账号只存在本机 `data/auth/users.json`（已 gitignore），密码只存 PBKDF2-HMAC-SHA256 哈希；令牌只在进程内存，重启服务需重新登录。
2. 登录失败默认 5 次锁 60 秒；`/api/ask`、`/api/materials`、`/api/cloud/*` 未带 `Authorization: Bearer <token>` 一律 401。
3. 页面「GitHub 云端接口连接」要填的是 **GitHub 用户名 + Personal Access Token（只读即可）**，不是 GitHub 登录密码；令牌只用于本次校验请求，不写盘、不回显、不进状态。
4. 不想登录时只建议临时用 `python -m tfm.serve.http --no-auth`（只绑 127.0.0.1，用完关掉）。

### 发布前若 git 提示凭据无效（N120）

```powershell
.\tools\github_login.ps1      # 设备授权：打开 https://github.com/login/device 输入一次性代码
git push origin main           # 如提示代理/DNS，先设 $env:HTTPS_PROXY="http://127.0.0.1:7897"
.\tools\publish_pages.ps1      # 自动沿用系统代理导出并推 gh-pages
```

## N121：语料知识库检索接口（本机，需登录）

主页新增「语料知识库」页签：混合检索（BM25F + 向量 RRF）、每条的排名/分数/sha256 与 6 步检索追溯、词条查表（原文定义 + 出处 + 义项）与词向量近邻可点继续查。

```text
GET /api/kb/search?q=前向链接和反向链接&top=5&mode=hybrid&source=
GET /api/kb/term?term=TSRL
GET /api/kb/neighbors?term=前向链接&top=8
Authorization: Bearer <本机登录令牌>
```

- `mode`：`hybrid`（默认）/ `bm25` / `vector`；`source` 省略或留空时按问句字面提示词自动识别来源，也可填 `book_tsrl`、`std_0293_1..5`、`thesis_oufan`、`thesis_wangjiajia`、`report_tech`（逗号分隔可多选）。
- 返回：`hits[]`（`chunk`/`seq`/`source`/`section`/`text`/`chars`/`text_sha256`/`matched`/`bm25_rank`/`bm25_score`/`vector_rank`/`vector_score`/`rrf`）+ `trace`（`tokens`/`canonical`/`vector_terms`/`source_filter`/`candidate_pool`/`steps`）。
- 所有片段都是原文逐字搬运，不调用任何生成式大模型；找不到返回空 `hits`，不编造。
- 命令行复跑：`python -m tfm.knowledge.kb_service "前向链接和反向链接" --mode hybrid --top 3`（加 `--json` 输出机器可读结果）。
- 线上 `api.json` 契约升为 `N121`（14 个端点），`data/kb_terms.json`、`data/kb_embeddings.json` 继续由 GitHub Pages 静态托管。
