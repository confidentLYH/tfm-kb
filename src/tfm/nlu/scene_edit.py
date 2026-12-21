"""N116：完整判定场景的结构化局部改写识别与窗口替换。

本模块只做确定性字符串改写，不做交通判定；反序窗、端点矛盾和容量/间隔结论仍由
原检查器给出。把这部分从较大的 ``followup.py`` 拆出，也避免单文件继续膨胀。
"""

from __future__ import annotations

import re

#: “T2 改成 [2,8)” / “如果 T2 是 [2,8) 呢”。
WIN_CHANGE_RE = re.compile(
    r"([A-Za-z][A-Za-z0-9_]*)\s*(?:占用)?\s*"
    r"(改成|改为|变成|换成|调整为|调成|设为|设置为|是|为)\s*"
    r"([\[(])\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*([\])])"
)

_REWRITE_CUE_WORDS = (
    "如果", "若是", "假如", "假设", "要是", "的话",
    "改成", "改为", "变成", "换成", "调整", "设为",
)

_EXPLICIT_EDIT_RE = re.compile(
    r"改成|改为|变成|换成|调整为|调成|设为|设置为|"
    r"再加|加上|去掉|删掉|移除"
)

_EN_EDIT_RE = re.compile(
    r"\b(?:what\s+if|suppose|assume|change|replace|set|update|"
    r"remove|delete|drop|add)\b",
    re.I,
)
_EN_SCENE_VALUE_RE = re.compile(
    r"[\[(]\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*[\])]|"
    r"\b(?:capacity|cap|gap|headway|separation|speed|limit)\b",
    re.I,
)


def format_window(name: str, a: str, b: str, left: str = "[", right: str = ")") -> str:
    """格式化为规范句中的占用窗，保留用户显式写出的区间开闭。"""
    return f"{name} 占用 {left}{float(a):g},{float(b):g}{right}"


def apply_window_changes(
    segments: list[str], text: str
) -> tuple[list[str], list[str], list[str]] | None:
    """在已有规范窗段中按车次定点替换。

    返回 ``(新窗段, 说明, 原场景缺失的车次)``；没有识别到“改窗”时返回 ``None``。
    缺失车次不直接追加：上层应询问用户是车次写错，还是确实要新增。
    """
    changes = []
    for m in WIN_CHANGE_RE.finditer(text or ""):
        name, verb, left, a, b, right = m.groups()
        if verb in ("是", "为") and not any(cue in text for cue in _REWRITE_CUE_WORDS):
            continue
        changes.append((name, format_window(name, a, b, left, right)))
    if not changes:
        return None

    next_segments = list(segments)
    notes: list[str] = []
    missing: list[str] = []
    for name, new_seg in changes:
        pat = re.compile(rf"^{re.escape(name)}\s+占用\s*[\[(].*?[\])]\s*$")
        for i, old_seg in enumerate(next_segments):
            if pat.match(old_seg):
                next_segments[i] = new_seg
                interval = new_seg.split("占用", 1)[1].strip()
                notes.append(f"{name} 占用窗改为 {interval}")
                break
        else:
            missing.append(name)
    return next_segments, notes, missing


def is_structured_revision(text: str) -> bool:
    """判断一句话是否是显式场景改写。

    纯代码/窗碎片（如等待补格时的 ``T2 [5,8)``）不算“修改已有场景”，避免打断
    正常补格；必须带改写动词、假设口气或英文 edit cue。
    """
    t = (text or "").strip()
    if not t:
        return False

    has_cjk = bool(re.search(r"[\u4e00-\u9fff]", t))
    if not has_cjk and re.search(r"[A-Za-z]", t):
        return bool(_EN_EDIT_RE.search(t) and _EN_SCENE_VALUE_RE.search(t))

    if WIN_CHANGE_RE.search(t):
        # “T2 是 [2,8)”中的“是”需要假设/改写口气；“T2 改成 …”已由动词本身明确。
        m = WIN_CHANGE_RE.search(t)
        verb = m.group(2) if m else ""
        if verb not in ("是", "为") or any(cue in t for cue in _REWRITE_CUE_WORDS):
            return True

    if _EXPLICIT_EDIT_RE.search(t):
        return bool(re.search(r"\d|[A-Za-z]\w*", t))
    return False
