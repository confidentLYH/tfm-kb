# N99（D-114）第 9 轮试用暴露的澄清槽位与网页误操作纠正机制

## 背景

按用户要求做第 9 轮多角色试用（模拟 90 人 × 3 问 = 270 轮，角色分布 10 专业课教师 /
20 相关专业学生 / 20 不相关专业人士 / 10 企业级人士 / 30 其他）并专门跑 15 项误操作
（M01–M15）。90 人主流程用内置浏览器真实点击网页「问一句」页签完成，原始记录见
`outputs/trial_round9_raw.jsonl`；误操作修复前记录见
`outputs/trial_round9_misops_before.jsonl`，修复后复测见
`outputs/trial_round9_misops_raw.jsonl`。

误操作复测暴露出两个**真实后端纠正缺口**和五类**网页交互缺口**：

1. **`section` 澄清等待态吞掉新问题**：等待区段名时，`_sentence("section", …)` 对任何非空
   文本都拼成「… 区段。」，既不拒收也不退出；用户答「容量改成 1 呢」被当作区段名注入，
   之后发完整容量题仍回到同一个 clarify（M08，90 人里的 S17 同型）。
2. **一次补多条窗时重复已有列车**：`_merge_window` 只取第一条匹配，却把整句两条窗都粘回
   题面；`BC 区段容量 2，T1 占用 [8,0)，T2 占用 [6,10)，超容量吗` 后按提示补
   `T1 占用 [0,8)，T2 占用 [6,10)`，题面里 T2 被粘了两遍 → `same_train_overlap`（M13）。
3. 网页侧：空提交/纯空格没有任何提示（M01/M02）；发送期间按钮不禁用、没有并发防护、
   慢响应下允许再次提交导致响应乱序（M04 修复前 `U1,U2,A2,A1`）；慢响应中「新会话」后
   旧响应仍写进新会话并把新问题变成「第 2 轮」（M05）；「接着问」芯片只填输入框不发送
   （M06）；英文澄清等待态没有「接着问」示例。

## 设计（D-114）

### 后端

- **区段名只收区段短答**：新增 `_SECTION_INPUT` 整串窄正则，只接受 `BC`、`BC 区段`、
  `B—C`、`B-C`、`Section_BC` 这类短答（忽略前后空白、大小写）；`_sentence` 的 `section`
  分支遇到不合法输入抛 `SupplyRejected("bad_section", …, "这一格只要区段名：写成 BC、
  B—C 或 BC 区段（如 BC），不要写整句话")`。
- `SUPPLY_REJECTS` 闭集加入 `"bad_section"`；`_sentence` 在短答已以「区段」结尾时不再
  重复拼「区段」。
- 拒收后的会话行为沿用 `serve/session.py` 既有规则：第一次拒收回「〔没收〕…」并保持
  等待；连续两次拒收放行，把这句话当新问题处理——所以「整句新问题」最坏多付一次拒收，
  不会死循环。
- **多窗逐车替换**：重写 `_merge_window`，按车名分组：题面里已有的车各自替换该车最后一
  条窗（只记真正发生变化的窗到 `replaced`），题面里没有的车才追加到末尾；同一条补答里
  同一车出现多次时取最后一条。`supply()` 把全部 replaced 拼进 caveat 文本。
- 单窗补答、`window_fix`、库空 `occupancy` 等既有路径不变。

### 网页（`tools/web_template.html`，并重导 `web/index.html`）

- `state` 增加 `askBusy:false, askGen:0, askCtl:null`；视图增加 `#askHint` 提示行；发送
  按钮在忙碌时 `disabled` 且文案为「发送中…」。
- `askSend`：空/纯空格给出可见提示「请先输入问题（不能为空）。」并聚焦输入框；忙碌时保留
  输入并提示「上一条还在发送中，等它回来再发（你输入的内容已保留）。」；用序号 `askGen`
  + `AbortController` 标记本轮请求，响应回来时若 `gen !== state.askGen` 直接丢弃；`catch`
  忽略 `AbortError` 与旧代请求；`finally` 只在当前代恢复按钮状态；保留原有 15 字段展示。
- `#askNew`：点击时中止旧请求、`askGen += 1`、清空 busy/ctl/日志/会话后再重绘，旧响应
  不会写回新会话。
- 「接着问」芯片 `button[data-next]`：点击改为填入后自动 `askSend()`（忙碌时忽略）；新增
  `askNextFor`，除中文 `window_fix`/速度/`other_trains` 外，英文 `distance`/`speed`/`time`/
  `headway|separation|spacing`/`demand`/`capacity flow` 等待态也给下一句示例。

## 改动文件

- `src/tfm/llm/dialog.py`：`_SECTION_INPUT`、`bad_section`、section 校验、多窗 `_merge_window`。
- `tools/web_template.html`：空输入提示、busy/gen/abort、按钮禁用、芯片自动发送、
  `askNextFor`、新会话清理。
- `web/index.html`：由 `python tools/export_web.py` 重新生成。
- `tests/test_n99.py`：新增 23 项（区段短答合法/非法、等待区段拒收后连拒两次放行、多窗
  逐车替换不重复、网页模板与导出页静态护栏）。
- 试用产物：`outputs/trial9_plan.py`、`outputs/trial_round9_plan.json`、
  `outputs/trial9_collector.py`、`outputs/trial_round9_raw.jsonl`、
  `outputs/trial_round9_misops_before.jsonl`、`outputs/trial_round9_misops_raw.jsonl`。

## 误操作复测结果（修复后，真实网页 UI）

| 编号 | 场景 | 修复后观察 |
|---|---|---|
| M01/M02 | 空提交 / 纯空格 | 日志 0 条，`#askHint` 显示「请先输入问题（不能为空）。」 |
| M03 | 连点发送 | u=1 a=1 |
| M04 | 首请求延迟 800ms 时再发 | 发送中按钮禁用且显示「发送中…」，第二次输入保留在输入框；日志只有 `U,A` 且为第一问 |
| M05 | 请求延迟中新建会话 | 新会话后 1330ms 日志仍 0，旧响应被丢弃；新问题为「第 1 轮」 |
| M06 | 点击「接着问」芯片 | 自动发送，日志 `U,A,U,A`，第 2 轮 ENTAILED，承接 `Supplied distance` |
| M07 | 英文澄清连拒两次 | 第 1 次 `[Not accepted]`，第 2 次放行为拒答；完整重问后第 5 轮 ENTAILED |
| M08 | 区段等待态答整句新问题 | 第 2 轮「〔没收〕」并仍等区段；第 3 轮完整容量题 ENTAILED（不再被吞） |
| M09 | 澄清等待时取消 | 回「〔放弃〕这一格不补了」；重问第 3 轮 ENTAILED |
| M10 | 70KB 超长输入 | 服务端拒收 `too_large`；随后正常问题 ENTAILED |
| M11 | 切术语表再切回 | 日志 2→2，保留 |
| M12 | 英文缺速度先补错项 | 补 `120 km` 回 `[Not accepted]`；补 `80 km/h` 第 3 轮 ENTAILED |
| M13 | 逆序窗后一次补两车 | 首轮 clarify inverted；补 `T1 占用 [0,8)，T2 占用 [6,10)` 第 2 轮 ENTAILED，题面 T2 不重复 |
| M14 | 删除一车后误答删除指令 | 误答被「〔没收〕」，系统问「有/没有」；答「没有别的列车」第 4 轮 ENTAILED（`partial_occupancy`） |
| M15 | 行程时间后换成 2 小时 | 回 `followup` 承接说明；再换 100 km/h 第 3 轮 ENTAILED |

## 遗留（如实）

- 90 人主流程原始记录是在 N98 服务上跑完的；N99 只改了区段等待与多窗补答两类路径，
  原始记录保留未重跑，分析时需注明版本（N98/N97），受影响样例 S17/S10/S14 的修复效果
  以本文件误操作 M08/M13 为准。
- 角色试用里暴露的纯 NLU 覆盖边界未在本轮修：L12「有没有一条国标说最小间隔 2 分钟」被
  误路由到最小间隔澄清；L05/O21「有多少个术语/多少道题」、O22「有 API 吗」、O07「能返回
  JSON 吗」、O16「怎么用/有使用指南吗」落到 `signature` 拒答。它们不做错误判定，但影响
  非专业用户满意度。
- M14 这类「删除列车后再追加窗」的多轮组合仍按既有叠加层边界走，系统只按「有没有别的
  列车」这一格澄清，不会把「去掉 T2 呢」理解成第二次删除；如实拒收是预期行为。
- 网页忙碌时按钮禁用，点击不会再次进入 `askSend`，所以看不到文字提示；若在输入框按
  Enter 会显示「上一条还在发送中…」提示。两者都阻止了重复提交。
- 会话仅进程内存，无 TTL；不调用生成/翻译模型；`answer.py` 仍 800 行护栏；GitHub 远端
  DNS 仍不可达，未 push。