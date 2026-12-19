"""TSRL 词法分析器。

依据 T/ITS 0293.2-2025：
- §5.1 字符集与编码：Unicode / UTF-8；
- §5.2 标识符：字母、数字、下划线；
- §5.3 关键字：24 个（见 `tokens.STANDARD_KEYWORDS`）；
- §5.4 基本数据类型：int32、float32、bool、nil、字符串（`\\n`、`\\"`、`\\t`、`\\\\` 转义）；
- §5.6 运算符与分隔符：6 比较 + 7 算术 + 量词 + 逻辑（and/&、or/|、not、=>、<=>）；
- §5.7 注释：`#` 至行尾。

实现取舍（记入 docs/TSRL_GRAMMAR.md §7）：
1. `//` 按标准实现为"整除运算符"，**不再**当作注释（旧实现把 `//` 当注释，与 §5.6 表 3 冲突）；
2. 关键字仅在全小写时识别，避免实体名 `Class`、`Rule_A` 被误判；
3. 数字支持 int32 与 float32，超范围直接报错（不静默截断）。
"""

from __future__ import annotations

from .errors import TsrlSyntaxError
from .tokens import K, KEYWORDS, Token

_INT32_MIN = -(2**31)
_INT32_MAX = 2**31 - 1
_FLOAT32_MAX = 3.4028234663852886e38

#: 双字符/三字符运算符，长的在前（最长匹配）
_MULTI = (
    ("<=>", K.IFF),
    ("?-", K.QUERY),
    (":-", K.IMPLIES),
    ("=>", K.ARROW),
    ("**", K.POW),
    ("//", K.DSLASH),
    (">=", K.GE),
    ("<=", K.LE),
    ("==", K.EQ),
    ("!=", K.NE),
)

_SINGLE = {
    "(": K.LPAREN, ")": K.RPAREN,
    "[": K.LBRACKET, "]": K.RBRACKET,
    "{": K.LBRACE, "}": K.RBRACE,
    ",": K.COMMA, ";": K.SEMI, ":": K.COLON,
    "=": K.ASSIGN, ">": K.GT, "<": K.LT,
    "+": K.PLUS, "-": K.MINUS, "*": K.STAR, "/": K.SLASH, "%": K.PERCENT,
    "&": K.AND_OP, "|": K.OR_OP, "!": K.NOT_OP,
}

_ESCAPES = {"n": "\n", '"': '"', "\\": "\\", "t": "\t"}


class Lexer:
    """把源码切分为 Token 序列。错误一律抛 `TsrlSyntaxError`（含行列）。"""

    def __init__(self, source: str, filename: str = "<input>") -> None:
        self.src = source
        self.filename = filename
        self.i = 0
        self.line = 1
        self.line_start = 0
        self.n = len(source)

    # ------------------------------------------------------------ 内部
    def _err(self, msg: str, line: int | None = None, col: int | None = None) -> TsrlSyntaxError:
        line = self.line if line is None else line
        col = (self.i - self.line_start + 1) if col is None else col
        lines = self.src.splitlines()
        snippet = lines[line - 1] if 0 < line <= len(lines) else ""
        return TsrlSyntaxError(msg, line, col, snippet)

    def _advance_newline(self) -> None:
        self.i += 1
        self.line += 1
        self.line_start = self.i

    # ------------------------------------------------------------ 主循环
    def tokens(self) -> list[Token]:
        out: list[Token] = []
        while self.i < self.n:
            ch = self.src[self.i]

            if ch == "\n":
                self._advance_newline()
                continue
            if ch in " \t\r":
                self.i += 1
                continue

            # 注释（标准 §5.7）
            if ch == "#":
                while self.i < self.n and self.src[self.i] != "\n":
                    self.i += 1
                continue

            line, col, pos = self.line, self.i - self.line_start + 1, self.i

            # 块标签 <fact> / </fact>；不是标签时退化为小于号运算符
            if ch == "<":
                tag = self._block_tag(line, col, pos)
                if tag is not None:
                    out.append(tag)
                    continue

            # 字符串
            if ch == '"':
                out.append(self._string(line, col, pos))
                continue

            # 数字（含紧跟在运算符后的负号由语法层处理为一元负号）
            if ch.isdigit():
                out.append(self._number(line, col, pos))
                continue

            # 标识符/关键字
            if ch.isalpha() or ch == "_":
                out.append(self._ident(line, col, pos))
                continue

            # 运算符（最长匹配）
            matched = False
            for text, kind in _MULTI:
                if self.src.startswith(text, self.i):
                    out.append(Token(kind, text, line, col, pos))
                    self.i += len(text)
                    matched = True
                    break
            if matched:
                continue

            kind = _SINGLE.get(ch)
            if kind is not None:
                out.append(Token(kind, ch, line, col, pos))
                self.i += 1
                continue

            raise self._err(f"无法识别的字符 {ch!r}")

        out.append(Token(K.EOF, "", self.line, self.i - self.line_start + 1, self.i))
        return out

    # ------------------------------------------------------------ 各类词
    def _block_tag(self, line: int, col: int, pos: int) -> Token | None:
        # 规则名称 `rule R1 <状态识别规则>`：仅当 `<` 后**紧邻**非 ASCII 字符时才按 ANGLE_TEXT 切词。
        # 只要 `<` 后是空白就一定是比较运算符（`p1 < p2`），不得跨行吞到下一个 `>`。
        nxt = self.src[self.i + 1] if self.i + 1 < self.n else ""
        if nxt and ord(nxt) > 127:
            close = self.src.find(">", self.i)
            if close < 0:
                return None
            if "\n" in self.src[self.i:close]:
                return None
            raw = self.src[self.i + 1: close].strip()
            if not raw:
                return None
            self.i = close + 1
            return Token(K.ANGLE_TEXT, raw, line, col, pos, value=raw)

        close = self.src.find(">", self.i)
        if close < 0:
            return None
        inner = self.src[self.i + 1: close]
        raw = inner.strip()
        if raw.startswith("/"):
            name = raw[1:].strip().lower()
            if name not in {"fact", "rule", "ask", "tell"}:
                return None
            self.i = close + 1
            return Token(K.TAG_CLOSE, name, line, col, pos)
        name = raw.lower()
        if name in {"fact", "rule", "ask", "tell"}:
            self.i = close + 1
            return Token(K.TAG_OPEN, name, line, col, pos)
        return None

    def _string(self, line: int, col: int, pos: int) -> Token:
        self.i += 1
        buf: list[str] = []
        while True:
            if self.i >= self.n:
                raise self._err("字符串未闭合", line, col)
            ch = self.src[self.i]
            if ch == "\\":
                if self.i + 1 >= self.n:
                    raise self._err("字符串转义不完整", line, col)
                nxt = self.src[self.i + 1]
                if nxt not in _ESCAPES:
                    raise self._err(f"不支持的转义 \\{nxt}（允许 \\n \\\" \\\\ \\t）", line, col)
                buf.append(_ESCAPES[nxt])
                self.i += 2
                continue
            if ch == '"':
                self.i += 1
                break
            if ch == "\n":
                raise self._err("字符串不能跨行（请使用 \\n）", line, col)
            buf.append(ch)
            self.i += 1
        text = "".join(buf)
        return Token(K.STRING, text, line, col, pos, value=text)

    def _number(self, line: int, col: int, pos: int) -> Token:
        start = self.i
        while self.i < self.n and self.src[self.i].isdigit():
            self.i += 1
        is_float = False
        if self.i < self.n and self.src[self.i] == "." and self.i + 1 < self.n and self.src[self.i + 1].isdigit():
            is_float = True
            self.i += 1
            while self.i < self.n and self.src[self.i].isdigit():
                self.i += 1
        text = self.src[start:self.i]
        if is_float:
            value: float = float(text)
            if abs(value) > _FLOAT32_MAX:
                raise self._err(f"浮点数超出 float32 范围：{text}", line, col)
            return Token(K.NUMBER, text, line, col, pos, value=value)
        ivalue = int(text)
        if not (_INT32_MIN <= ivalue <= _INT32_MAX):
            raise self._err(f"整数超出 int32 范围：{text}", line, col)
        return Token(K.NUMBER, text, line, col, pos, value=ivalue)

    def _ident(self, line: int, col: int, pos: int) -> Token:
        start = self.i
        while self.i < self.n and (self.src[self.i].isalnum() or self.src[self.i] == "_"):
            self.i += 1
        word = self.src[start:self.i]
        if word.islower() and word in KEYWORDS:
            return Token(K.KEYWORD, word, line, col, pos)
        return Token(K.IDENT, word, line, col, pos)


def tokenize(source: str, filename: str = "<input>") -> list[Token]:
    """便捷函数：源码 → Token 列表（含结尾 EOF）。"""
    return Lexer(source, filename).tokens()
