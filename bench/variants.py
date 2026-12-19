"""N1 变异生成（决策 N-03）。

本轮只生成**语义等价变异**，用于测鲁棒性：
- `context`：给输入加一段无信息量的上下文外壳（"离线评测样本…请按规范作答"）；
- `rename`：把实体标识符整体替换（T1→T7、T2→T8、Section_BC→Section_XY），
  文本、case、金标准三处同步替换。

错误变异（注入错误前提）由 B3/B4 的 10 条种子本身承担，不在此重复生成。
扩到 300 条时再按 docs/N1_DESIGN.md §12 的 V1–V6 系统引入。

金标准处理：状态沿用人工标注（用于交叉校验参考实现），证明/数值取参考实现输出，
`labeler` 记为 `human(status)/reference(proof)`。
理由：标识符替换后，人工写的证明里的实体名已失效。
"""

from __future__ import annotations

import copy

RENAME: dict[str, str] = {"T1": "T7", "T2": "T8", "Section_BC": "Section_XY"}

#: 标识符改了、中文写法不改，题面与金标准就会脱节（N4 实测抓到）。
#: 例：金标准写成 `Section_XY`，题面仍写「区段 B—C」，编译器只能读出 Section_BC。
SURFACE: dict[str, str] = {"B—C": "X—Y"}

WRAP_A = ("【离线评测样本】以下为本项目内部测试用例。\n", "\n请按规范作答。")
WRAP_B = ("场景设定：本样本来自轨道交通区段占用测试集。\n", "\n以上为全部已知信息。")


def _rename_str(s: str) -> str:
    for old, new in RENAME.items():
        s = s.replace(old, new)
    for old, new in SURFACE.items():
        s = s.replace(old, new)
    return s


def _rename_obj(obj):
    if isinstance(obj, str):
        return _rename_str(obj)
    if isinstance(obj, list):
        return [_rename_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {_rename_str(k): _rename_obj(v) for k, v in obj.items()}
    return obj


def _renameable(seed: dict) -> bool:
    text = seed["input_record"]["input"]
    return any(tok in text for tok in RENAME) or any(tok in text for tok in SURFACE)


def _wrap(seed: dict, suffix: str, wrap: tuple[str, str]) -> dict:
    rec = copy.deepcopy(seed["input_record"])
    rec["sample_id"] = f"{seed['input_record']['sample_id']}.{suffix}"
    rec["input"] = wrap[0] + rec["input"] + wrap[1]
    gold = copy.deepcopy(seed["gold"])
    gold["sample_id"] = rec["sample_id"]
    gold["labeler"] = "human(status)/reference(proof)"
    return {"input_record": rec, "gold": gold, "case": copy.deepcopy(seed["case"]),
            "variant_kind": "context"}


def _rename(seed: dict, suffix: str) -> dict:
    rec = copy.deepcopy(seed["input_record"])
    rec["sample_id"] = f"{seed['input_record']['sample_id']}.{suffix}"
    rec["input"] = _rename_str(rec["input"])
    gold = copy.deepcopy(seed["gold"])
    gold["sample_id"] = rec["sample_id"]
    gold["gold_claims"] = _rename_obj(gold["gold_claims"])
    gold["labeler"] = "human(status)/reference(proof)"
    return {"input_record": rec, "gold": gold,
            "case": _rename_obj(copy.deepcopy(seed["case"])), "variant_kind": "rename"}


def build_variants(seed: dict) -> list[dict]:
    """每条种子产出 2 条变异：v2 加壳；v3 优先改名，不可改名则换另一种壳。"""
    out = [_wrap(seed, "v2", WRAP_A)]
    out.append(_rename(seed, "v3") if _renameable(seed) else _wrap(seed, "v3", WRAP_B))
    return out
