# N107 设计说明（D-122）：计算题「为什么」补全与等待态完整新问题切换

## 背景

第 11 轮 90 人真实网页试用（[TRIAL_ROUND11_USERS.md](TRIAL_ROUND11_USERS.md)）暴露两处承接缺口：

1. **T08-3**：单线延误题算完后用户问「为什么」，系统答成「没有上一问」。原因是
   `nlu/followup.py:_compute_turn` 只把 `_TASK_PARAMS` 里的五类计算任务记成可承接
   `Turn`；`speed_convert`、`unit_convert`、`sum`、`milp_order` 四类虽能算、能复算，
   却未被记住，导致随后的「为什么」落到 `followup:orphan`。
2. **M08**：系统在等补一格（如 `window_fix` / `other_trains`）时，用户直接发一整句
   可独立判定的新问题（如完整的容量题），原实现先把它交给 `ClarifySession.supply()`，
   被当作补格数据吞掉（或拒收），不能立刻按新问题作答。

## 改动

### 1. 四类计算题也可承接「为什么」

`src/tfm/nlu/followup.py`：

- `_TASK_CN` 补充四类任务的中文名：`speed_convert`（速度单位换算）、
  `unit_convert`（时间单位换算核对）、`sum`（同单位求和）、`milp_order`
  （单线区段顺序占用最小总延误）。
- 新增 `_REMEMBER_COMPUTE_TASKS = frozenset(_TASK_CN)`；`_compute_turn` 改用该集合
  判断是否记住，而不再只看 `_TASK_PARAMS`。
- 这四类任务**仍不支持只改一个数重算**：`_unsupported()` 在 `turn.labels` 为空时
  给出明确说明「这道算式暂不支持只改一个数重算，请把新条件完整写一句」并提示
  「为什么」仍可直接问。
- 英文 `Why?` 复用同一个 `Turn` 与 `modes/followup_en.py:why_text`，无需改英文词表。

### 2. 等待补格时，完整新问题不再被吞

`src/tfm/serve/session.py`：

- `_Session._complete_new_question(req, store)` 用 `ask_json()` 做只读探针；
  仅当该句自身已经能判出真值结论（`action == "explain"` 且 `verdict` 属于
  `ENTAILED / REFUTED / CONFLICT`）时返回 True。
- `step()` 在 `self.clarify is not None` 时先跑探针：若为完整新问题，清空
  `clarify/pending/rejects` 并按新问题走原管线；否则仍走 `_supply()`。
- 单独补一格（`T2 占用 [6,10)`、`80 km/h`、「没有别的列车」、「取消」、「我不知道」）
  自身判不出真值结论，仍按原补格 / 拒收 / 取消失败语义处理，不改变旧契约。

## 行为示例

- `单线延误怎么算` → 单线延误算例（ENTAILED）→ `为什么`：
  返回 `explain / ENTAILED`，`trace` 保留 `numeric:task=milp_order` 并追加
  `followup:why`，正文复述上一问与原答复，不重判。
- 等待 `window_fix` 时发送 `BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗`：
  直接返回 `explain / ENTAILED`（容量），`waiting=null`，`turn=2`。
- 等待 `speed` 时发送 `120 km at 80 km/h, how long?`：
  直接返回英文 `compute / ENTAILED`（90 min），不再先被拒收一次。
- 等待 `window_fix` 时发送 `T1 占用 [0,3)，T2 占用 [7,8)`：
  仍走补格收敛，返回 `explain / ENTAILED`。

## 边界

- 探针只认已登记问法的确定性判定/计算；不认识的说法不会因为「看起来像新问题」被放行。
- 四类新增可承接的计算题不支持单参数改写；用户改条件需重写整句（系统会明确说明）。
- 等待态收到「完整但自身缺参」的新问题（如只给一列窗的容量题）仍可能被当作补格处理，
  这是 `M15` 的现有边界；用户可回答当前缺项、说「取消」或发完整问句。
- 仍是进程内会话状态；TTL / LRU 仍沿用 N102 默认（1800 秒 / 200 个）。

## 测试

`tests/test_n107.py` 19 项：

- 四类计算题（含英文单位换算）后「为什么」能复述上一问；额外计算题改数如实说明；
  改数说明后完整重写仍可算；跨题型短句不吞下一句。
- 等待 `window_fix` 时完整容量/间隔/超速新问题直接判；正常补窗、乱答被没收、
  取消、`other_trains` 补答与整句切题、英文等待速度的整句与补答均保持原语义。
- 全量测试由 3327 → 3346 passed / 0 failed。