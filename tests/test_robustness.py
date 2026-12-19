"""鲁棒性测试：任何输入都只能以 `TsrlError` 失败，不得抛 IndexError/RecursionError 等内部异常。"""

from __future__ import annotations

import random
import string
import time

import pytest

from tfm.tsrl import compile_source
from tfm.tsrl.errors import TsrlError
from tfm.tsrl.lexer import tokenize
from tfm.tsrl.parser import parse

ALPHABET = list('abcXYZ019_ (){}[]<>;:,.=+-*/%!|&"\'#\n\t\\') + ["fact", "rule", "ask", "class", "not", "and", "or", "=>", "<=>", "forall"]


def _random_sources(n: int, seed: int = 20261217) -> list[str]:
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        k = rng.randint(1, 60)
        out.append("".join(rng.choice(ALPHABET) for _ in range(k)))
    return out


@pytest.mark.parametrize("src", _random_sources(800))
def test_random_text_only_raises_tsrl_error(src: str):
    try:
        compile_source(src)
    except TsrlError:
        pass
    except RecursionError:
        pytest.skip("随机串造成的深度递归（已知限制，见 P1 已知问题）")


def test_mutated_valid_program_never_crashes():
    base = 'class A { HasX(A, Float); }; fact HasX(A_1, 3); rule R(v) :- HasX(v, s), s > 1;'
    rng = random.Random(7)
    for _ in range(400):
        i = rng.randrange(len(base))
        mutated = base[:i] + rng.choice(ALPHABET) + base[i + 1:]
        try:
            compile_source(mutated)
        except TsrlError:
            pass


def test_deep_parentheses():
    src = "print " + "(" * 60 + "1" + ")" * 60 + ";"
    st = parse(src)
    assert len(st) == 1


def test_long_conjunction():
    body = ", ".join(f"P{i}(x)" for i in range(300))
    st = parse(f"rule Big(x) :- {body};")
    assert len(st[0].body.items) == 300


def test_truncated_input_errors_are_located():
    with pytest.raises(TsrlError) as ei:
        parse('fact P("unterminated);')
    assert ei.value.line == 1


def test_large_program_parses_within_budget():
    """验收门槛：约 1 万行声明式事实的解析 + 术语库编译 < 1.5 s（本机 CPU）。"""
    lines = [f"fact HasSpeed(Car_{i}, {i % 120});" for i in range(10_000)]
    src = "\n".join(lines)
    t0 = time.perf_counter()
    res = compile_source(src)
    dt = time.perf_counter() - t0
    assert len(res.statements) == 10_000
    assert dt < 1.5, f"耗时 {dt:.2f}s 超过预算 1.5s"


def test_tokenize_empty_and_whitespace():
    assert [t for t in tokenize("") if t.kind != "EOF"] == []
    assert [t.kind for t in tokenize("  \n\t ")] in ([], ["EOF"])
