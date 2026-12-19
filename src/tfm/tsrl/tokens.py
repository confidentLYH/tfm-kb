"""TSRL 词法单元的公共定义。

依据：T/ITS 0293.2-2025 §5.3（表 1 关键字）与 §5.6（表 6 分隔符）。
本模块只放常量与数据结构，不含逻辑。
"""

from __future__ import annotations

from dataclasses import dataclass

# ---------------------------------------------------------------- 关键字

# 标准 §5.3 表 1 的 24 个关键字
STANDARD_KEYWORDS: tuple[str, ...] = (
    "module", "category", "class", "fact", "relation", "action", "rule",
    "let", "select", "asserta", "assertz", "retract", "ask", "tell",
    "print", "fun", "false", "true", "nil", "and", "or", "not",
    "forall", "exists",
)

# 项目补充（用于补齐标准空白，见 docs/TSRL_GRAMMAR.md §7）
EXTRA_KEYWORDS: tuple[str, ...] = ("if", "is")

KEYWORDS: frozenset[str] = frozenset(STANDARD_KEYWORDS) | frozenset(EXTRA_KEYWORDS)

#: 块标签允许的名字（`<fact> … </fact>`）
TAG_NAMES: frozenset[str] = frozenset({"fact", "rule", "ask", "tell"})


class K:
    """词法单元类型常量（用字符串而非 Enum，便于诊断信息直接可读）。"""

    IDENT = "IDENT"
    NUMBER = "NUMBER"
    STRING = "STRING"
    KEYWORD = "KEYWORD"

    LPAREN = "LPAREN"
    RPAREN = "RPAREN"
    LBRACKET = "LBRACKET"
    RBRACKET = "RBRACKET"
    LBRACE = "LBRACE"
    RBRACE = "RBRACE"
    COMMA = "COMMA"
    SEMI = "SEMI"
    COLON = "COLON"

    IMPLIES = "IMPLIES"      # :-
    QUERY = "QUERY"          # ?-
    ASSIGN = "ASSIGN"        # =
    EQ = "EQ"                # ==
    NE = "NE"                # !=
    GT = "GT"
    LT = "LT"
    GE = "GE"
    LE = "LE"
    PLUS = "PLUS"
    MINUS = "MINUS"
    STAR = "STAR"
    SLASH = "SLASH"
    DSLASH = "DSLASH"        # // 整除（标准 §5.6 表 3）
    PERCENT = "PERCENT"
    POW = "POW"              # **
    AND_OP = "AND_OP"        # &  等价 and
    OR_OP = "OR_OP"          # |  等价 or
    NOT_OP = "NOT_OP"        # !  等价 not
    ARROW = "ARROW"          # =>
    IFF = "IFF"              # <=>

    TAG_OPEN = "TAG_OPEN"    # <fact>
    TAG_CLOSE = "TAG_CLOSE"  # </fact>
    ANGLE_TEXT = "ANGLE_TEXT"  # <规则名称>（0293.4 §7.2 的 RuleName，允许中文）

    EOF = "EOF"


@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    line: int
    col: int
    pos: int
    value: object | None = None  # NUMBER/STRING 的已解析值

    def __str__(self) -> str:  # pragma: no cover - 调试用
        return f"{self.kind}:{self.text}"
