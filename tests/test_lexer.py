"""词法分析测试：覆盖标准 §5.1–§5.7 的字符集、标识符、关键字、数值、字符串、运算符、注释。"""

from __future__ import annotations

import pytest

from tfm.tsrl.errors import TsrlSyntaxError
from tfm.tsrl.lexer import tokenize
from tfm.tsrl.tokens import K, STANDARD_KEYWORDS


def kinds(src: str) -> list[str]:
    return [t.kind for t in tokenize(src)][:-1]  # 去掉 EOF


def texts(src: str) -> list[str]:
    return [t.text for t in tokenize(src)][:-1]


def test_keyword_count_matches_standard():
    """标准表 1 的 24 个关键字一个不多一个不少。"""
    assert len(STANDARD_KEYWORDS) == 24


def test_basic_fact_tokens():
    toks = tokenize('fact HasSpeed(Car1, 12.5);')
    assert [t.kind for t in toks] == [
        K.KEYWORD, K.IDENT, K.LPAREN, K.IDENT, K.COMMA, K.NUMBER, K.RPAREN, K.SEMI, K.EOF
    ]
    assert toks[0].text == "fact"
    assert toks[5].value == 12.5


def test_keywords_are_case_sensitive_to_lowercase():
    """只有全小写才识别为关键字，避免实体名被误判。"""
    toks = tokenize("Fact Rule_A Class")
    assert [t.kind for t in toks][:-1] == [K.IDENT, K.IDENT, K.IDENT]


def test_int_and_float_values():
    toks = tokenize("1 20 -")

    assert toks[0].value == 1
    assert isinstance(toks[0].value, int)
    toks = tokenize("12.25")
    assert toks[0].value == 12.25
    assert isinstance(toks[0].value, float)


def test_int32_overflow_rejected():
    with pytest.raises(TsrlSyntaxError) as ei:
        tokenize("2147483648;")
    assert "int32" in str(ei.value)


def test_float32_overflow_rejected():
    with pytest.raises(TsrlSyntaxError):
        tokenize("1" + "0" * 40 + ".0;")


def test_string_escapes():
    toks = tokenize(r'"a\nb\"c\\d\te";')
    assert toks[0].kind == K.STRING
    assert toks[0].value == 'a\nb"c\\d\te'


def test_string_cannot_span_lines():
    with pytest.raises(TsrlSyntaxError):
        tokenize('"abc\ndef";')


def test_unterminated_string():
    with pytest.raises(TsrlSyntaxError):
        tokenize('"abc;')


def test_unsupported_escape():
    with pytest.raises(TsrlSyntaxError):
        tokenize(r'"a\qb";')


def test_hash_comment_to_eol():
    toks = tokenize("# 说明\nfact P(1);  # 行尾注释")
    assert [t.kind for t in toks][:-1] == [
        K.KEYWORD, K.IDENT, K.LPAREN, K.NUMBER, K.RPAREN, K.SEMI
    ]


def test_double_slash_is_integer_division_not_comment():
    """标准 §5.6 表 3 规定 `//` 为整除；不能当注释吞掉整行。"""
    toks = tokenize("1 // 2;")
    assert [t.kind for t in toks][:-1] == [K.NUMBER, K.DSLASH, K.NUMBER, K.SEMI]


@pytest.mark.parametrize(
    "src,kind",
    [
        ("a <=> b", K.IFF),
        ("a => b", K.ARROW),
        ("a >= b", K.GE),
        ("a <= b", K.LE),
        ("a == b", K.EQ),
        ("a != b", K.NE),
        ("a ** b", K.POW),
        ("a // b", K.DSLASH),
        ("a & b", K.AND_OP),
        ("a | b", K.OR_OP),
        ("!a", K.NOT_OP),
        ("h :- b", K.IMPLIES),
        ("?- q", K.QUERY),
        ("a % b", K.PERCENT),
    ],
)
def test_operators_longest_match(src: str, kind: str):
    assert tokenize(src)[0].kind == kind or tokenize(src)[1].kind == kind


def test_less_than_is_not_a_block_tag():
    """回归：`x < 3` 不能被当成 `<...>` 块标签吞掉。"""
    toks = tokenize("x < 3;")
    assert [t.kind for t in toks][:-1] == [K.IDENT, K.LT, K.NUMBER, K.SEMI]


def test_block_tags():
    toks = tokenize("<fact>\nP(1);\n</fact>")
    assert toks[0].kind == K.TAG_OPEN and toks[0].text == "fact"
    assert any(t.kind == K.TAG_CLOSE and t.text == "fact" for t in toks)


def test_unknown_char_reports_position():
    with pytest.raises(TsrlSyntaxError) as ei:
        tokenize("fact P(1);\nfact Q(2) $ ;")
    err = ei.value
    assert err.line == 2
    assert "$" in err.message
    assert err.snippet  # 带原始行片段


def test_line_and_col_tracking():
    toks = tokenize("\n\nfact P(1);")
    fact_tok = toks[0]
    assert fact_tok.line == 3
    assert fact_tok.col == 1


def test_less_than_with_space_is_not_angle_text():
    """回归：`p1 < p2` 里的 `<` 后面隔了空格，不能被当成 `<中文规则名>` 的开头。

    曾经的实现会从 `<` 一路扫到下一个 `>`，把中间整段源码（含下一条规则的
    `<优先级推理规则>`）全部吞成一个 ANGLE_TEXT 记号，导致规则解析在莫名其妙的位置报错。
    """
    src = (
        "rule R3 RouteConflict(t1, t2) :-\n"
        "    HasPriority(t1, p1), HasPriority(t2, p2), p1 < p2\n"
        "    priority 7 category 协同推理;\n"
        "rule R4 <优先级推理规则> TransferTo(t2) :- Over(t2);\n"
    )
    toks = tokenize(src)
    kinds = [t.kind for t in toks]
    assert K.LT in kinds
    angle = [t for t in toks if t.kind == K.ANGLE_TEXT]
    assert len(angle) == 1 and angle[0].value == "优先级推理规则"


def test_angle_text_requires_immediate_non_ascii():
    assert [t.kind for t in tokenize("a<b")] == [K.IDENT, K.LT, K.IDENT, K.EOF]
    assert tokenize("<状态识别规则>")[0].kind == K.ANGLE_TEXT
