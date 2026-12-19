"""架构约束测试：分层依赖规则 R1–R6（见 docs/MODULE_DEPENDENCIES.md §3）。

语言层（tfm.tsrl）必须自底向上，不允许反向依赖上层的推理、世界模型、大模型、
优化、仿真与界面模块——否则模块化与可测试性都会被破坏。
"""

from __future__ import annotations

import ast as pyast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "tfm"


def _modules() -> list[Path]:
    return sorted(p for p in SRC.rglob("*.py") if "__pycache__" not in p.parts)


def _imports(path: Path) -> set[str]:
    tree = pyast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in pyast.walk(tree):
        if isinstance(node, pyast.Import):
            for a in node.names:
                out.add(a.name)
        elif isinstance(node, pyast.ImportFrom):
            if node.level == 0 and node.module:
                out.add(node.module)
    return out


def _package_of(path: Path) -> str:
    rel = path.relative_to(SRC).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(["tfm", *parts])


#: 语言层禁止依赖的上层包（P1 阶段它们尚不存在，因此规则首先体现为"不得提前引入"）
FORBIDDEN_FROM_TSRL = (
    "tfm.knowledge",
    "tfm.reasoning",
    "tfm.tswm",
    "tfm.llm",
    "tfm.multimodal",
    "tfm.optimization",
    "tfm.simulation",
    "tfm.validation",
    "tfm.visualization",
)


def test_tsrl_does_not_import_upper_layers():
    offenders = []
    for path in _modules():
        pkg = _package_of(path)
        if not pkg.startswith("tfm.tsrl"):
            continue
        for mod in _imports(path):
            if any(mod == f or mod.startswith(f + ".") for f in FORBIDDEN_FROM_TSRL):
                offenders.append(f"{path.name}: {mod}")
    assert offenders == []


def test_no_third_party_dependency_in_language_layer():
    """语言层只用标准库：保证"零依赖可复现"。"""
    allowed_roots = {"tfm", "__future__", "dataclasses", "typing", "re", "json", "math",
                     "collections", "enum", "pathlib", "itertools", "textwrap", "sys", "os"}
    bad = []
    for path in _modules():
        if not _package_of(path).startswith("tfm.tsrl"):
            continue
        for mod in _imports(path):
            root = mod.split(".")[0]
            if root not in allowed_roots:
                bad.append(f"{path.name}: {mod}")
    assert bad == []


def test_every_module_has_docstring():
    missing = [p.name for p in _modules() if not pyast.get_docstring(pyast.parse(p.read_text(encoding="utf-8")))]
    assert missing == []


def test_no_star_imports():
    bad = []
    for path in _modules():
        for node in pyast.walk(pyast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, pyast.ImportFrom) and any(a.name == "*" for a in node.names):
                bad.append(path.name)
    assert bad == []


def test_public_api_exported():
    import tfm.tsrl as tsrl

    for name in ("parse", "tokenize", "check", "Ontology", "compile_source",
                 "program_to_text", "statement_to_text", "term_to_text"):
        assert hasattr(tsrl, name), f"公共 API 缺少 {name}"


#: P2 新增：知识/推理/校验三层只允许依赖语言层与彼此的下层（docs/MODULE_DEPENDENCIES.md §3）
FORBIDDEN_FROM_P2 = (
    "tfm.llm",
    "tfm.multimodal",
    "tfm.optimization",
    "tfm.simulation",
    "tfm.visualization",
    "tfm.tswm",
)


def test_knowledge_reasoning_validation_stay_below_upper_layers():
    offenders = []
    for path in _modules():
        pkg = _package_of(path)
        if not pkg.startswith(("tfm.knowledge", "tfm.reasoning", "tfm.validation")):
            continue
        for mod in _imports(path):
            if any(mod == f or mod.startswith(f + ".") for f in FORBIDDEN_FROM_P2):
                offenders.append(f"{path.name}: {mod}")
    assert offenders == []


def test_no_god_module():
    """单文件不得超过 800 行：防止退回 alpha77 的 1017 行 god class 形态。"""
    big = [(p.name, len(p.read_text(encoding="utf-8").splitlines()))
           for p in _modules() if len(p.read_text(encoding="utf-8").splitlines()) > 800]
    assert big == []

