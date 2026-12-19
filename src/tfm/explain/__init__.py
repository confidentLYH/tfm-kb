"""N6：解释、澄清、一次有界修复、拒答（K6）。

设计要点：**先定"能不能答"，再定"怎么答"**。诊断码决定动作，动作决定措辞；
顺序不能颠倒，否则会写出"看起来很有道理、其实不该说"的话。
"""

from __future__ import annotations

from .answer import Answer, answer
from .policy import ACTIONS, CODE_POLICY, action_for
from .render import render_decision, render_numeric, render_questions

__all__ = [
    "answer", "Answer", "action_for", "CODE_POLICY", "ACTIONS",
    "render_decision", "render_numeric", "render_questions",
]
