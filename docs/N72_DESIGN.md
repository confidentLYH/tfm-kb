# N72 设计：把「存的信息」摆出来，并把表搬到云上（D-87）

> 一句话：这套系统的知识不在权重里，在四张纯文本表里。既然是表，就可以整包托管；
> 终端不需要预训练，只需要一个"拉表 + 校验 + 调规则"的薄客户端。

## 1. 要解决的问题

用户提了两件事：

1. **看不见**。71 轮都在改判定行为，但"这套系统到底存了什么"只有翻 `bench/` 与 `src/tfm/knowledge/` 才知道。
2. **带不走**。原来的用法是：复制整个仓库 → 装 Python → 设 `PYTHONPATH`。用户要的是
   "云端放数据库，终端只要一个小接口联网问"，即**知识集中托管、终端零预训练**。

先把家底盘清，再定架构：

| 表 | 内容 | 规模 | 来源 |
|---|---|---|---|
| 条款库 | 从 T/ITS 0293.1 抽出的谓词定义，每条带条款号、原文、行号 | 53 条 | `bench/standards/its0293_1_rail.jsonl` |
| 对齐台账 | 本地谓词 ↔ 标准谓词，`same / rename / partial / absent` | 17 条 | `bench/standards/alignment.json` |
| 可验证题库 | 每题的题面、事实、期望判定、判据、实得结果 | 116 题 | `bench/verifiable_snapshot.json` + `src/tfm/bench/verifiable.py` |
| 冻结样本 | 90 条抽取用例 + 人工金标 | 90 条 | `bench/samples/{input,gold}.jsonl` |

合计不到 200 KB 纯文本。**这个体量直接决定了架构**：所谓"云端数据库"用 GitHub Pages 就够，
不需要数据库服务、不需要鉴权、不需要 GPU——因为这里没有权重。

## 2. 设计判断（D-87）

**D-87：知识的可移植性 = 表 + 清单 + 校验，而不是"部署一个模型"。**

拆成三层，各管一件事：

```
导出层  tools/export_web.py    表 → JSON，附 manifest（逐份 sha256）
展示层  web/index.html          单文件，数据内联，双击即开
接入层  client/tfm_client.py    拉表 → 校验 → 检索；判定交本地 tfm
```

为什么不用前后端工程：这个页面的全部内容是静态表，没有任何交互式写入。
引入框架只会让它更难放进 GitHub Pages。

为什么数据要内联进 HTML：`file://` 页面不能 `fetch` 本地 JSON（跨域限制）。
内联后双击就能看，同时 `web/data/*.json` 仍然给终端当接口用——一份数据两种用法。

为什么判定不放云端：GitHub Pages 只发文件、不执行逻辑。要"联网判定"只有两条路——
终端本地跑规则（`tfm` 是纯规则、无权重、秒级），或自己起函数服务。
把这件事写进界面和文档，而不是假装 Pages 能推理。

## 3. 具体改动

### 3.1 导出器 `tools/export_web.py`

- `standards()` / `knowledge()` / `bench()` / `samples()` / `limits()` 各自负责一张表；
- `predicates()` 把条款按谓词聚合，**再把 alignment 里 13 个标准无对应的本地扩展补进来**，
  标 `origin: local`。不补的话，`Occupancy` 这类"最该被审视的谓词"在界面上根本不出现。
- `bench()` 把 `CASES`（题面）与 snapshot（判定结果）按 `id` 合并；`by_family` 补 `n` 总数。
- `write_json()` **写字节**而不是写文本（见 §5 坑 1），返回 bytes / rows / sha256；
- `render_html()` 把五份 JSON 合成一个对象，替换 `tools/web_template.html` 里的
  `/*__TFM_DATA__*/null` 占位，并把 `</` 转义成 `<\/` 防止 `</script>` 提前闭合。

### 3.2 界面 `tools/web_template.html` → `web/index.html`

七个页签（N72 收尾时补了「使用指南」）：概览（KPI / 分族条形 / 六指标 / 冻结指纹）、条款库（可搜，展开看标准原文与行号）、
谓词与对齐（谓词视图 + 对齐台账 + verdict 筛选）、题库（按族/结论筛选，展开看事实、判据、证据键）、
样本集（金标三元组）、云端架构（四节点流程图 + 客户端用法 + 上线三步 + 44 条自曝边界）。

技术约束（沿用仓库既有风格）：原生 JS、无构建、无 CDN、无外部字体，深色单页。

### 3.3 客户端 `client/tfm_client.py`

纯标准库。`Client(base)` 提供 `manifest / verify / clauses / predicates / alignment / cases / samples / ask`。
`verify()` 逐份比对 sha256，不符即抛 `KBError`；`ask()` 才去 import `tfm`，
缺包时给两条可执行的补救路径，而不是抛栈。

### 3.4 文档

`web/DEPLOY.md`（三步托管）、README §4.2、HANDOFF §2 N72 行 + §7 第 43/44 条、ROADMAP、本文件、DEVELOPMENT_LOG。

## 4. 影响面

- 判定逻辑：**零改动**，测试数维持 2580，示例 48 个不变。
- 新增顶层目录 `web/`（产物）与 `client/`（客户端），新增 `tools/` 两个文件。
- `web/data/*.json` 是生成物，但**要提交**——它们就是"云端的数据库"。

## 5. 踩到的坑（复现级）

1. **`Path.write_text` 在 Windows 会把 `\n` 翻成 `\r\n`**。哈希算的是字符串，落盘的是另一串字节，
   于是 `verify` 五份全红。这类错误不抛异常，只让校验永远失败。改 `p.write_bytes(text.encode("utf-8"))`。
2. **`by_family` 里没有总数**，只有 `n_answerable` / `n_unanswerable`，界面条形图全显示 0。
   在导出层补 `n`，而不是在 JS 里猜字段名。
3. **谓词视图漏掉 absent 那批**（第一版只从条款库聚合），13 个本地扩展在界面上不存在。
4. 内置浏览器对 `file://` 拒开（`INVALID_ARGUMENT`），验证时起 `python -m http.server` 走 127.0.0.1。
5. 点完一次按钮后 `render()` 会重建 nav，**旧按钮节点已脱离 DOM**，循环里必须每次重新查询。

## 6. 限制（写进 HANDOFF §7 第 43/44 条）

- Pages 只托管静态文件，不做推理；"联网判定"要么本地跑，要么自建函数服务。
- 界面上的 100% 是 116 题实测值，不是能力上限；条款 53、样本 90，范围就到这里。
- 改了数据不重跑导出，终端会一直报指纹不符（设计如此）。
- 仓库公开 = 数据公开；将来加内部数据不能放公开仓库。
- 本机没有 `gh`、也没有远端地址与凭证，**上传这一步没做**，只给了命令。

## 7. 实现与自检记录（实现后回填）

### 7.1 实测规模

`python tools/export_web.py`：`web/data` 6 个文件 192 KB——

| 文件 | 行/条 | 大小 |
|---|---|---|
| `data/meta.json` | 1 | 26.1 KB |
| `data/standards.json` | 53 | 19.4 KB |
| `data/knowledge.json` | 64 谓词 / 17 对齐 | 21.8 KB |
| `data/bench.json` | 116 | 81.2 KB |
| `data/samples.json` | 90 | 42.7 KB |
| `data/manifest.json` | 5 份 | 1.6 KB |

`web/index.html` 190.9 KB，数据内联，双击即开。

### 7.2 客户端实测（`--base file:///…/web`）

- `verify`：五份 `[OK]`（改 `write_bytes` 之前是五份全红）。
- `clauses --q 乘客`：4 条命中（`IsPassenger` / `HasPassengerPosition` / `HasPassengerDeparture` / `HasPassengerDestination`）。
- `preds`：64 个，其中 13 个标「本地扩展 · 标准无对应」（含 `Occupancy` / `Compliant` / `MustStop`）。
- `align --verdict absent`：12 条。
- `ask "BC 区段容量 2，是否超容量？" --facts …`：`ENTAILED`，峰值 2、交叠 `T1∩T2=[6,8)`、余量 0，附「容量取自题面」的 caveat。

### 7.3 界面自检

- `node --check` 两个内联脚本块：exit 0。
- 浏览器内逐个切页签：概览 596 字 / 条款库 3175 / 谓词与对齐 3813 / 题库 5287 / 样本集 9460 / 云端架构 12271，`window.onerror` 零捕获。
- 交互实测：搜「容量」→ 63/116 题；点 `absent` chip → 12/17 条。
- 分族条形修正后：容量 52 / 间隔 29 / 速度口径 11 / 边界 7 / 口径 6 / 拓扑 6 / 逆序窗 5。

### 7.4 一处刻意不做的事

没有把 `tfm` 打包成 PyPI 包、也没有写服务端函数。理由：前者会引出"版本漂移"这类新问题
（终端拿到的判定器与云端表版本不匹配），后者需要用户自己的云账号。这一轮只保证
**数据可托管、终端可校验**，把"服务端推理"明确划在边界外。

### 7.5 这一轮真正的产出是什么

不是"一个好看的页面"，而是**把知识的边界变成了可清点的清单**：64 个谓词里有 13 个是本地扩展、
17 条对齐里 12 条标准无对应、116 题里 34 题该拒判、90 条样本全带人工金标。
这些数字以前散在五个文件里，现在一屏能看完——这才是"把存储的信息放出来"的意义。
