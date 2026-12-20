"""N95（D-110）：语言判定——只分「纯英文」与「含中文（其余走原管线）」。

为什么只有两种：
- 本系统的判定、数值、会话管线都是按中文规范句写的；纯英文问句先翻译成规范句，
  再交给同一条管线，结论才与中文问法一致。
- 中英混写（如 `What is capacity when BC 段容量 2…`）或中文夹英文术语（如
  `capacity 是什么`）里已经有中文，原管线本来就认别名与术语，保持原行为，不抢。
"""

from __future__ import annotations

import re

_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_LATIN = re.compile(r"[A-Za-z]")


def has_cjk(text: str) -> bool:
    return bool(_CJK.search(text or ""))


def is_english(text: str) -> bool:
    """纯英文（有拉丁字母、无 CJK 字符）。空串与纯符号返回 False。"""
    t = text or ""
    return bool(t.strip()) and bool(_LATIN.search(t)) and not has_cjk(t)