"""TSRL 诊断与异常。

设计要点：
- 异常只用于"无法继续"的硬错误（词法/语法）；
- 语义问题用 `Diagnostic` 收集，允许一次报告多条，便于界面逐条定位；
- 所有信息都保留行列与原始片段，禁止只说"解析失败"。
"""

from __future__ import annotations

from dataclasses import dataclass, field


class TsrlError(Exception):
    """TSRL 基础异常。"""

    def __init__(
        self,
        message: str,
        line: int = 0,
        col: int = 0,
        snippet: str = "",
        stage: str = "parse",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.line = line
        self.col = col
        self.snippet = snippet
        self.stage = stage

    def __str__(self) -> str:
        where = f"{self.line}:{self.col}" if self.line else "未知位置"
        tail = f"\n    {self.snippet.strip()}" if self.snippet.strip() else ""
        return f"[{self.stage}] {self.message}（{where}）{tail}"


class TsrlSyntaxError(TsrlError):
    """词法/语法错误。"""

    def __init__(self, message: str, line: int = 0, col: int = 0, snippet: str = "") -> None:
        super().__init__(message, line, col, snippet, stage="parse")


class TsrlTypeError(TsrlError):
    """类型/签名/值域错误。"""

    def __init__(self, message: str, line: int = 0, col: int = 0, snippet: str = "") -> None:
        super().__init__(message, line, col, snippet, stage="type")


class TsrlUnknownPredicate(TsrlTypeError):
    """谓词未在本体登记。"""


@dataclass
class Diagnostic:
    """一条可展示、可定位的诊断。"""

    level: str            # error / warning / info
    message: str
    line: int = 0
    col: int = 0
    snippet: str = ""
    stage: str = "type"   # lex / parse / type
    code: str = ""        # 诊断码，例如 T1101，供测试断言

    def to_dict(self) -> dict:
        return {
            "level": self.level,
            "message": self.message,
            "line": self.line,
            "col": self.col,
            "snippet": self.snippet,
            "stage": self.stage,
            "code": self.code,
        }

    def __str__(self) -> str:
        where = f"{self.line}:{self.col}" if self.line else "-"
        return f"[{self.level}/{self.code}] {self.message}（{where}）"


@dataclass
class CheckResult:
    """语义检查结果。"""

    statements: list = field(default_factory=list)
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.level == "error"]

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.level == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors
