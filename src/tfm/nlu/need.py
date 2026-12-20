"""N84（D-99）：计算题缺一个数时，下一句把那个数补上就能算。

12 人试用里两条真实问法：

    距离 120 公里，要跑多久        → 缺速度（clarify，clarify 列表是空的）
    120 km 跑完，平均速度是多少？   → 缺用时

以前这种 clarify 在交互模式里挂不上 `ClarifySession`（它的槽位表里没有「速度 / 距离 / 用时」），
下一句就算用户真的答了「80 km/h」，也会被当成一句新话重读、落兜底。
这里只做一件事：认出「计算题缺的那一格」，用户下一句只给一个带单位的数，
就把它拼回题面末尾（`…要跑多久，速度 80 km/h`），交回**同一条**算术管线。

不猜：没有单位的裸数（「80」）不收——km/h 与 m/s 差 3.6 倍，猜错就是把错的数当对的算。
"""

from __future__ import annotations

import re

from ..llm.contract import ask_json
from ..llm.dialog import SupplyRejected

_N = r"\d+(?:\.\d+)?"
_UNIT = {
    "速度": re.compile(
        rf"^(?:速度\s*(?:是|为)?\s*)?({_N})\s*"
        r"(km/h|千米/时|公里/小时|千米每小时|公里每小时|千米每时|公里每时|m/s|米/秒)$"),
    "距离": re.compile(rf"^(?:距离\s*(?:是|为)?\s*)?({_N})\s*(km|千米|公里|m|米)$"),
    "用时": re.compile(
        rf"^(?:(?:用时|时间)\s*(?:是|为)?\s*)?({_N})\s*(小时|h|分钟|min|分|秒|s)$"),
}


def from_response(out: dict, store=None):
    """`ask_json` 的响应 → `MissingNeed`；不是「计算题缺一格」返回 None。"""
    if not isinstance(out, dict) or out.get("action") != "clarify":
        return None
    if out.get("mode") != "compute":
        return None
    box = out.get("compute") or {}
    missing = list((box.get("inputs") or {}).get("missing") or [])
    missing = [m for m in missing if m in _UNIT]
    if not missing:
        return None
    return MissingNeed(out.get("question") or "", missing, store=store)


class MissingNeed:
    """待补的一个计算参数。接口与 `ClarifySession` 的 `supply()` 对齐，退出码也是 `ask_json`。"""

    def __init__(self, question: str, missing: list[str], *, store=None):
        self.question = question
        self.missing = list(missing)
        self._store = store
        self._rejects = 0

    def _store_now(self):
        return self._store

    def ask(self):  # 与 ClarifySession 同形（调用方只用来「留槽位」，这里无需动作）
        return None

    def supply(self, line: str) -> dict:
        text = (line or "").strip().rstrip("。.")
        target = self.missing[0]
        m = _UNIT[target].match(text)
        if m is None:
            hint = {
                "速度": "还差「速度」：给一个带单位的数就行，例如「80 km/h」或「80 公里每小时」",
                "距离": "还差「距离」：给一个带单位的数就行，例如「120 km」",
                "用时": "还差「用时」：给一个带单位的数就行，例如「2 小时」或「90 分钟」",
            }[target]
            raise SupplyRejected("need_format", target, text, hint)
        num, unit = m.group(1), m.group(2)
        self.question = f"{self.question.rstrip('？?。 ')}，{target} {num} {unit}"
        self.missing = self.missing[1:]
        return ask_json(self.question, store=self._store)


__all__ = ["MissingNeed", "from_response"]