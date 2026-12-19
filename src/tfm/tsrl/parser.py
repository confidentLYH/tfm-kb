"""TSRL 语法分析器（递归下降 + 表达式优先级爬升）。

覆盖范围（T/ITS 0293.2-2025）：
- §6.1.1 事实（`fact` 单句 / `<fact>` 块）、§6.1.1 关系（`relation`）；
- §6.1.2 规则（`头 :- 体`，`if` 同义；`{}` 表示零次或多次，`,` 表示 and）；
- §6.1.3/§6.1.4 询问与告知（`ask`/`tell`，单句与块）；
- §6.1.5 操作：`let`、`select/asserta/assertz/retract`、赋值 `=`/`is`、`print`；
- §6.2 类构造 `class C(S){ … };`、模块与类别；
- §5.5 复合数据类型：表 `[…]`、字典 `{k: v}`、索引 `a[i]`；
- §5.6 运算符与优先级：`not` > `and/&` > `or/|` > `=>` > `<=>`；算术 `**` > `* / // %` > `+ -`；比较在逻辑之下。

解析器只产出 AST，不做类型检查（那是 `semantics` 的职责），
也不执行任何语句（那是后续 P2 的职责）。
"""

from __future__ import annotations

from . import ast as A
from .errors import TsrlSyntaxError
from .lexer import tokenize
from .tokens import K, Token

#: 中缀运算符绑定力：op → (左绑定力, 右绑定力)。
#: 右结合用 (n, n)，左结合用 (n, n+1)。
_BP: dict[str, tuple[int, int]] = {
    "<=>": (1, 2),
    "=>": (2, 2),          # 蕴含右结合：P => Q => R 等价于 P => (Q => R)
    "or": (3, 4),
    "|": (3, 4),
    "and": (4, 5),
    "&": (4, 5),
    ">": (5, 6),
    "<": (5, 6),
    ">=": (5, 6),
    "<=": (5, 6),
    "==": (5, 6),
    "!=": (5, 6),
    "+": (6, 7),
    "-": (6, 7),
    "*": (7, 8),
    "/": (7, 8),
    "//": (7, 8),
    "%": (7, 8),
    "**": (8, 8),
}

_OP_BY_KIND: dict[str, str] = {
    K.IFF: "<=>",
    K.ARROW: "=>",
    K.AND_OP: "&",
    K.OR_OP: "|",
    K.GT: ">",
    K.LT: "<",
    K.GE: ">=",
    K.LE: "<=",
    K.EQ: "==",
    K.NE: "!=",
    K.PLUS: "+",
    K.MINUS: "-",
    K.STAR: "*",
    K.SLASH: "/",
    K.DSLASH: "//",
    K.PERCENT: "%",
    K.POW: "**",
}

_COMPARE_OPS = frozenset({">", "<", ">=", "<=", "==", "!="})
_ARITH_OPS = frozenset({"+", "-", "*", "/", "//", "%", "**"})


class Parser:
    """把 Token 流解析为语句列表。"""

    def __init__(self, tokens: list[Token], source: str = "") -> None:
        self.toks = tokens
        self.i = 0
        self.source = source
        self.lines = source.splitlines()

    # ------------------------------------------------------------ 基础操作
    def peek(self, k: int = 0) -> Token:
        j = min(self.i + k, len(self.toks) - 1)
        return self.toks[j]

    def advance(self) -> Token:
        tok = self.toks[self.i]
        if tok.kind != K.EOF:
            self.i += 1
        return tok

    def at(self, kind: str) -> bool:
        return self.peek().kind == kind

    def at_kw(self, word: str) -> bool:
        tok = self.peek()
        return tok.kind == K.KEYWORD and tok.text == word

    def error(self, msg: str, tok: Token | None = None) -> TsrlSyntaxError:
        tok = tok or self.peek()
        snippet = self.lines[tok.line - 1] if 0 < tok.line <= len(self.lines) else ""
        return TsrlSyntaxError(msg, tok.line, tok.col, snippet)

    @staticmethod
    def describe(tok: Token) -> str:
        if tok.kind == K.EOF:
            return "文件结束"
        return repr(tok.text)

    def expect(self, kind: str, what: str) -> Token:
        if not self.at(kind):
            raise self.error(f"期望 {what}，实际为 {self.describe(self.peek())}")
        return self.advance()

    def expect_kw(self, word: str) -> Token:
        if not self.at_kw(word):
            raise self.error(f"期望关键字 {word}，实际为 {self.describe(self.peek())}")
        return self.advance()

    # ------------------------------------------------------------ 程序
    def parse_program(self) -> list[A.Statement]:
        out: list[A.Statement] = []
        while not self.at(K.EOF):
            if self.at(K.SEMI):      # 容忍多余分号
                self.advance()
                continue
            out.extend(self.parse_statement())
        return out

    def parse_statement(self, allow_bare: bool = False) -> list[A.Statement]:
        tok = self.peek()

        if tok.kind == K.TAG_OPEN:
            return self._parse_block(tok.text)
        if tok.kind == K.TAG_CLOSE:
            raise self.error(f"块标签 </{tok.text}> 没有对应的开始标签")

        if tok.kind == K.KEYWORD:
            kw = tok.text
            if kw in ("fact", "relation"):
                return [self._parse_fact(kw)]
            if kw == "action":
                return [self._parse_action()]
            if kw == "rule":
                return [self._parse_rule()]
            if kw in ("ask", "tell"):
                return [self._parse_ask_tell(kw)]
            if kw == "let":
                return [self._parse_let()]
            if kw in ("select", "asserta", "assertz", "retract"):
                return [self._parse_kbop(kw)]
            if kw == "print":
                return [self._parse_print()]
            if kw == "class":
                return [self._parse_class()]
            if kw in ("module", "category"):
                return [self._parse_module(kw)]
            if kw == "fun":
                return [self._parse_fun()]
            if kw in ("if", "is"):
                raise self.error(f"关键字 {kw} 不能作为语句开头")

        # functional 是软关键字：仅当后面紧跟 `Name(` 时按属性标记解析，
        # 否则仍可作普通实体名（保持大小写约定与兼容性）
        if tok.kind == K.IDENT and tok.text == "functional" and self.peek(1).kind == K.IDENT:
            return [self._parse_fact("functional")]

        return [self._parse_bare_tail(tok, allow_bare)]

    # ------------------------------------------------------------ 具体语句
    def _parse_fact(self, kind: str) -> A.Statement:
        tok = self.advance()
        atom = self._parse_call(f"{kind} 语句需要谓词表达式")
        self.expect(K.SEMI, "';'")
        return A.Fact(atom=atom, kind=kind, line=tok.line, col=tok.col)

    def _parse_action(self) -> A.Statement:
        tok = self.advance()
        atom = self._parse_call("action 语句需要动作谓词")
        self.expect(K.SEMI, "';'")
        return A.ActionDecl(atom=atom, line=tok.line, col=tok.col)

    def _parse_rule(self) -> A.Statement:
        tok = self.advance()
        rule_id = ""
        rule_name = ""
        # 可选前缀：rule R1 <名称> Head :- Body 或 rule R1 Head :- Body（0293.4 §7.2）
        if self.at(K.IDENT) and self.peek(1).kind == K.ANGLE_TEXT:
            rule_id = self.advance().text
            rule_name = self.advance().text
        elif self.at(K.IDENT) and self.peek(1).kind == K.IDENT:
            # `rule R1 P(x)`：第一个标识符是 RuleID，第二个才是结论谓词
            rule_id = self.advance().text
        return self._parse_rule_tail(tok.line, tok.col, rule_id, rule_name)

    def _parse_rule_tail(self, line: int, col: int, rule_id: str = "",
                         rule_name: str = "") -> A.Statement:
        head = self._parse_call("规则头必须是谓词表达式")
        if self.at_kw("if"):
            self.advance()
        else:
            self.expect(K.IMPLIES, "':-' 或 'if'")
        body = self._parse_body()
        priority = 0
        category = ""
        # 可选尾段：priority N / category xxx，可任意顺序、可省略
        # 注意 category 本身是 24 个关键字之一，因此这里同时接受 KEYWORD 与 IDENT
        while (self.peek().kind in (K.IDENT, K.KEYWORD)
               and self.peek().text in ("priority", "category")):
            word = self.advance().text
            if word == "priority":
                sign = -1 if self.at(K.MINUS) else 1
                if sign < 0:
                    self.advance()
                num = self.expect(K.NUMBER, "优先级整数")
                priority = sign * int(num.value)
            else:
                category = self.expect(K.IDENT, "规则分类标识").text
        self.expect(K.SEMI, "';'")
        return A.Rule(head=head, body=body, rule_id=rule_id, rule_name=rule_name,
                      priority=priority, category=category, line=line, col=col)

    def _parse_ask_tell(self, kind: str) -> A.Statement:
        tok = self.advance()
        goals = self._parse_goal_list()
        self.expect(K.SEMI, "';'")
        cls = A.Ask if kind == "ask" else A.Tell
        return cls(goals=tuple(goals), line=tok.line, col=tok.col)

    def _parse_let(self) -> A.Statement:
        tok = self.advance()
        calls = [self._parse_call("let 语句需要动作谓词")]
        while self.at(K.COMMA):
            self.advance()
            calls.append(self._parse_call("let 语句需要动作谓词"))
        self.expect(K.SEMI, "';'")
        return A.Let(calls=tuple(calls), line=tok.line, col=tok.col)

    def _parse_kbop(self, mode: str) -> A.Statement:
        tok = self.advance()
        if mode == "select":
            self.expect(K.LPAREN, "'('")
            name = self.expect(K.IDENT, "谓词名")
            self.expect(K.RPAREN, "')'")
            self.expect(K.SEMI, "';'")
            return A.Select(pred=name.text, line=tok.line, col=tok.col)

        wrapped = self.at(K.LPAREN)
        if wrapped:
            self.advance()
        atom = self._parse_call(f"{mode} 需要一条事实表达式")
        if wrapped:
            self.expect(K.RPAREN, "')'")
        self.expect(K.SEMI, "';'")
        return A.KbOp(mode=mode, atom=atom, line=tok.line, col=tok.col)

    def _parse_print(self) -> A.Statement:
        tok = self.advance()
        if self.at(K.LPAREN):
            self.advance()
            expr = self.parse_expr(0)
            self.expect(K.RPAREN, "')'")
        else:
            expr = self.parse_expr(0)
        self.expect(K.SEMI, "';'")
        return A.Print(expr=expr, line=tok.line, col=tok.col)

    def _parse_class(self) -> A.Statement:
        tok = self.advance()
        name = self.expect(K.IDENT, "类名")
        super_name: str | None = None
        if self.at(K.LPAREN):
            self.advance()
            sup = self.expect(K.IDENT, "父类名")
            super_name = sup.text
            self.expect(K.RPAREN, "')'")
        self.expect(K.LBRACE, "'{'")
        members: list[A.Statement] = []
        while not self.at(K.RBRACE):
            if self.at(K.EOF):
                raise self.error("类定义缺少 '}'")
            if self.at(K.SEMI):
                self.advance()
                continue
            members.extend(self.parse_statement(allow_bare=True))
        self.expect(K.RBRACE, "'}'")
        if self.at(K.SEMI):
            self.advance()
        return A.ClassDecl(name=name.text, super_name=super_name, members=tuple(members),
                           line=tok.line, col=tok.col)

    def _parse_module(self, kind: str) -> A.Statement:
        tok = self.advance()
        name = self.expect(K.IDENT, "模块/类别名")
        self.expect(K.LBRACE, "'{'")
        body: list[A.Statement] = []
        while not self.at(K.RBRACE):
            if self.at(K.EOF):
                raise self.error("模块/类别定义缺少 '}'")
            if self.at(K.SEMI):
                self.advance()
                continue
            body.extend(self.parse_statement())
        self.expect(K.RBRACE, "'}'")
        if self.at(K.SEMI):
            self.advance()
        cls = A.ModuleDecl if kind == "module" else A.CategoryDecl
        return cls(name=name.text, body=tuple(body), line=tok.line, col=tok.col)

    def _parse_fun(self) -> A.Statement:
        tok = self.advance()
        name = self.expect(K.IDENT, "函数名")
        self.expect(K.LPAREN, "'('")
        params: list[str] = []
        if not self.at(K.RPAREN):
            while True:
                p = self.expect(K.IDENT, "形参名")
                params.append(p.text)
                if self.at(K.COMMA):
                    self.advance()
                    continue
                break
        self.expect(K.RPAREN, "')'")
        self.expect(K.ASSIGN, "'='")
        expr = self.parse_expr(0)
        self.expect(K.SEMI, "';'")
        return A.FunDecl(name=name.text, params=tuple(params), expr=expr,
                         line=tok.line, col=tok.col)

    def _parse_block(self, tag: str) -> list[A.Statement]:
        open_tok = self.advance()
        if tag in ("fact", "rule"):
            out: list[A.Statement] = []
            while not self.at(K.TAG_CLOSE):
                if self.at(K.EOF):
                    raise self.error(f"块 <{tag}> 未闭合")
                if self.at(K.SEMI):
                    self.advance()
                    continue
                out.extend(self.parse_statement(allow_bare=True))
            self.advance()
            return out
        goals: list[A.Term] = []
        while not self.at(K.TAG_CLOSE):
            if self.at(K.EOF):
                raise self.error(f"块 <{tag}> 未闭合")
            goals.append(self.parse_expr(0))
            if self.at(K.COMMA):
                self.advance()
                continue
            if self.at(K.SEMI):
                self.advance()
                continue
            if not self.at(K.TAG_CLOSE):
                raise self.error(f"块 <{tag}> 中期望 ',' 或 ';'")
        self.advance()
        if self.at(K.SEMI):
            self.advance()
        cls = A.Ask if tag == "ask" else A.Tell
        return [cls(goals=tuple(goals), line=open_tok.line, col=open_tok.col)]

    def _parse_bare_tail(self, tok: Token, allow_bare: bool) -> A.Statement:
        expr = self.parse_expr(0)

        if self.at(K.IMPLIES) or self.at_kw("if"):
            if not isinstance(expr, A.Func):
                raise self.error("规则头必须是谓词表达式")
            if self.at_kw("if"):
                self.advance()
            else:
                self.advance()
            body = self._parse_body()
            self.expect(K.SEMI, "';'")
            return A.Rule(head=expr, body=body, line=tok.line, col=tok.col)

        if self.at(K.ASSIGN) or self.at_kw("is"):
            mode = "=" if self.at(K.ASSIGN) else "is"
            self.advance()
            rhs = self.parse_expr(0)
            self.expect(K.SEMI, "';'")
            return A.Assign(target=expr, expr=rhs, mode=mode, line=tok.line, col=tok.col)

        if self.at(K.SEMI):
            if allow_bare and isinstance(expr, A.Func):
                self.advance()
                return A.Fact(atom=expr, kind="fact", line=tok.line, col=tok.col)
            raise self.error("语句不完整：裸表达式只能出现在类体或 <fact>/<rule> 块中")

        raise self.error(
            f"语句不完整：期望 ':-'、'='、'is'、';'，实际为 {self.describe(self.peek())}"
        )

    # ------------------------------------------------------------ 公式与项
    def _parse_body(self) -> A.Term:
        items = [self.parse_expr(0)]
        while self.at(K.COMMA):
            self.advance()
            items.append(self.parse_expr(0))
        return items[0] if len(items) == 1 else A.Logical("and", tuple(items))

    def _parse_goal_list(self) -> list[A.Term]:
        goals = [self.parse_expr(0)]
        while self.at(K.COMMA):
            self.advance()
            goals.append(self.parse_expr(0))
        return goals

    def _parse_call(self, what: str) -> A.Func:
        tok = self.peek()
        if tok.kind != K.IDENT:
            raise self.error(f"{what}，实际为 {self.describe(tok)}")
        self.advance()
        args: tuple[A.Term, ...] = ()
        if self.at(K.LPAREN):
            args = self._parse_args()
        return A.Func(tok.text, args)

    def _parse_args(self) -> tuple[A.Term, ...]:
        self.expect(K.LPAREN, "'('")
        args: list[A.Term] = []
        if not self.at(K.RPAREN):
            while True:
                args.append(self.parse_expr(0))
                if self.at(K.COMMA):
                    self.advance()
                    continue
                break
        self.expect(K.RPAREN, "')'")
        return tuple(args)

    def parse_expr(self, min_bp: int = 0) -> A.Term:
        left = self._parse_prefix()
        while True:
            op = self._peek_binop()
            if op is None:
                break
            lbp, rbp = _BP[op]
            if lbp < min_bp:
                break
            self.advance()
            right = self.parse_expr(rbp)
            left = self._make_binary(op, left, right)
        return left

    def _peek_binop(self) -> str | None:
        tok = self.peek()
        if tok.kind in _OP_BY_KIND:
            op = _OP_BY_KIND[tok.kind]
            return op if op in _BP else None
        if tok.kind == K.KEYWORD and tok.text in ("and", "or"):
            return tok.text
        return None

    @staticmethod
    def _make_binary(op: str, left: A.Term, right: A.Term) -> A.Term:
        if op in ("and", "&"):
            items: list[A.Term] = []
            for side in (left, right):
                if isinstance(side, A.Logical) and side.op == "and":
                    items.extend(side.items)
                else:
                    items.append(side)
            return A.Logical("and", tuple(items))
        if op in ("or", "|"):
            items = []
            for side in (left, right):
                if isinstance(side, A.Logical) and side.op == "or":
                    items.extend(side.items)
                else:
                    items.append(side)
            return A.Logical("or", tuple(items))
        return A.Binary(op, left, right)

    def _parse_prefix(self) -> A.Term:
        tok = self.peek()

        if tok.kind == K.NUMBER:
            self.advance()
            return A.Num(tok.value, is_int=isinstance(tok.value, int))
        if tok.kind == K.STRING:
            self.advance()
            return A.Str(str(tok.value))

        if tok.kind == K.MINUS:
            self.advance()
            operand = self.parse_expr(8)
            if isinstance(operand, A.Num):
                return A.Num(-operand.value, is_int=operand.is_int)
            return A.Unary("-", operand)
        if tok.kind == K.PLUS:
            self.advance()
            return self.parse_expr(8)
        if tok.kind == K.NOT_OP:
            self.advance()
            return A.Not(self.parse_expr(5))

        if tok.kind == K.LPAREN:
            self.advance()
            inner = self.parse_expr(0)
            self.expect(K.RPAREN, "')'")
            return inner

        if tok.kind == K.LBRACKET:
            return self._parse_list()
        if tok.kind == K.LBRACE:
            return self._parse_dict()

        if tok.kind == K.KEYWORD:
            kw = tok.text
            if kw == "true":
                self.advance()
                return A.Bool(True)
            if kw == "false":
                self.advance()
                return A.Bool(False)
            if kw == "nil":
                self.advance()
                return A.Nil()
            if kw == "not":
                self.advance()
                return A.Not(self.parse_expr(5))
            if kw in ("forall", "exists"):
                self.advance()
                var = self.expect(K.IDENT, "量词绑定变量")
                body = self.parse_expr(0)
                return A.Quant(kw, var.text, body)
            raise self.error(f"关键字 {kw} 不能出现在表达式位置")

        if tok.kind == K.IDENT:
            self.advance()
            node: A.Term
            if self.at(K.LPAREN):
                node = A.Func(tok.text, self._parse_args())
            elif tok.text == "_" or tok.text[0].islower():
                node = A.Var(tok.text)
            else:
                node = A.Const(tok.text)
            while self.at(K.LBRACKET):
                self.advance()
                key = self.parse_expr(0)
                self.expect(K.RBRACKET, "']'")
                node = A.Index(node, key)
            return node

        raise self.error(f"期望一个项（变量/常量/数值/字符串/函词/括号表达式），实际为 {self.describe(tok)}")

    def _parse_list(self) -> A.Term:
        self.expect(K.LBRACKET, "'['")
        items: list[A.Term] = []
        if not self.at(K.RBRACKET):
            while True:
                items.append(self.parse_expr(0))
                if self.at(K.COMMA):
                    self.advance()
                    continue
                break
        self.expect(K.RBRACKET, "']'")
        return A.ListLit(tuple(items))

    def _parse_dict(self) -> A.Term:
        self.expect(K.LBRACE, "'{'")
        pairs: list[tuple[A.Term, A.Term]] = []
        if not self.at(K.RBRACE):
            while True:
                key = self.parse_expr(0)
                self.expect(K.COLON, "':'（字典键值分隔符）")
                val = self.parse_expr(0)
                pairs.append((key, val))
                if self.at(K.COMMA):
                    self.advance()
                    continue
                break
        self.expect(K.RBRACE, "'}'")
        return A.DictLit(tuple(pairs))


def parse(source: str, filename: str = "<input>") -> list[A.Statement]:
    """源码 → 语句列表。"""
    tokens = tokenize(source, filename)
    return Parser(tokens, source).parse_program()
