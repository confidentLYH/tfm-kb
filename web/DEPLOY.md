# 把这套知识库托管到 GitHub（三步）

产物就是本目录：`index.html`（单文件界面）+ `data/*.json`（四张表 + 清单）。
`data/manifest.json` 里逐份记了 sha256，终端拉下来能自校验，防止"看到的是旧表"。

## 一、传到仓库

```powershell
# 在项目根（不是 web/ 里面）
git init
git add web client tools\export_web.py tools\web_template.html
git commit -m "feat(N72): 知识库可视化 + 云端数据包"

# 先在 GitHub 网页上建一个空仓库，例如 tfm-kb（公开）
git remote add origin https://github.com/<你的账号>/tfm-kb.git
git branch -M main
git push -u origin main
```

只想传数据、不传代码也行：把 `web/` 整个目录拖进网页端仓库即可。

## 二、开 Pages

仓库 → Settings → Pages：

- Source：`Deploy from a branch`
- Branch：`main`
- Folder：`/ (root)`（如果 `web/` 在仓库根下，就选 `/web`）

保存后等 1 分钟左右，访问：

```
https://<你的账号>.github.io/tfm-kb/          # 界面
https://<你的账号>.github.io/tfm-kb/data/manifest.json   # 数据接口
```

`raw.githubusercontent.com/<账号>/tfm-kb/main/web` 也可以直接当数据根地址用，
两者都支持跨域读取（CORS），终端脚本不需要额外配置。

## 三、终端接上

```powershell
$env:TFM_KB_BASE = "https://raw.githubusercontent.com/<你的账号>/tfm-kb/main/web"
$env:PYTHONPATH  = "src;."

python client\tfm_client.py manifest      # 看云端有哪些表、指纹
python client\tfm_client.py verify        # 逐份校验 sha256
python client\tfm_client.py clauses --q 乘客
python client\tfm_client.py ask "BC 区段容量 2，是否超容量？" --facts "Occupancy(T1, Section_BC, 0, 8)"
```

## 数据更新后

改了条款库 / 题库 / 样本，界面不会自己变，必须重新导出再推：

```powershell
python tools\export_web.py        # 重算 sha256、重生成 index.html
git add web && git commit -m "data: 重新导出" && git push
```

## 必须知道的边界

1. **Pages 只托管静态文件，不做推理。** 想"联网判定"，判定动作要么在终端本地跑（`tfm` 是纯规则、无权重，推荐），要么你自己起一个函数服务（Cloudflare Worker / 云函数）把问题转发过去。
2. **界面上的"100%"是 116 道题上的实测值**，不是能力上限；样本只有 90 条、条款只有 53 条。
3. **仓库公开 = 数据公开。** 条款库来自公开标准文本，题库与样本是自建的；如果将来加入内部数据，别放到公开仓库。
4. 仓库里不要放 `.env`、token、私钥——Pages 是公网可达的。
