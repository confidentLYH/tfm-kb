"""TSRL 语言层（M01–M04）。

对外只暴露"编译链路"需要的少量入口，内部实现随 P1 演进但接口保持稳定：

    from tfm.tsrl import compile_source
    result = compile_source(source)      # 解析 + 编译术语库 + 语义检查
    result.statements, result.ontology, result.report

单独使用各阶段（测试或工具）：

    from tfm.tsrl import tokenize, parse, Ontology, check, program_to_text
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import ast
from .errors import CheckResult, Diagnostic, TsrlError, TsrlSyntaxError, TsrlTypeError
from .lexer import Lexer, tokenize
from .ontology import CompileReport, Ontology, Signature, TypeDef, from_source
from .parser import Parser, parse
from .printer import program_to_text, statement_to_text, term_to_text
from .semantics import Checker, check

__all__ = [
    "ast", "tokenize", "parse", "check", "Ontology", "Signature", "TypeDef",
    "CheckResult", "Diagnostic", "TsrlError", "TsrlSyntaxError", "TsrlTypeError",
    "Lexer", "Parser", "Checker", "CompileReport", "from_source",
    "compile_source", "CompileResult",
    "program_to_text", "statement_to_text", "term_to_text",
]


@dataclass
class CompileResult:
    """一次完整编译的产物：AST + 术语库 + 诊断。"""

    statements: list = field(default_factory=list)
    ontology: Ontology | None = None
    report: CompileReport | None = None
    check: CheckResult | None = None
    source: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.check) and self.check.ok

    @property
    def diagnostics(self) -> list[Diagnostic]:
        return self.check.diagnostics if self.check else []

    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.level == "error"]


def compile_source(source: str, *, ontology: Ontology | None = None,
                   filename: str = "<input>") -> CompileResult:
    """解析 → 编译术语库 → 语义检查。语法错误会抛出 `TsrlSyntaxError`。"""
    statements = parse(source, filename)
    onto = ontology.clone() if ontology else Ontology()
    report = onto.compile(statements)
    result = check(statements, onto)
    return CompileResult(statements=statements, ontology=onto, report=report,
                         check=result, source=source)
