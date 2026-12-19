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
