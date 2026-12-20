"""FT recursive-descent parser → AST."""
from __future__ import annotations

from typing import List, Optional, Tuple

from . import ast as A
from .errors import FTParseError
from .lexer import Tok, lex


class Parser:
    def __init__(self, toks: List[Tok]):
        self.toks = toks
        self.i = 0
        self.no_record = 0  # disallow rec-literal in loop headers
        self.loop_depth = 0  # >0 while parsing loop bodies (break/continue ok)

    def peek(self) -> Tok:
        return self.toks[self.i]

    def next(self) -> Tok:
        t = self.toks[self.i]
        self.i += 1
        return t

    def check(self, kind: str, val: Optional[str] = None) -> bool:
        t = self.peek()
        if t.kind != kind:
            return False
        return val is None or t.val == val

    def accept(self, kind: str, val: Optional[str] = None) -> Optional[Tok]:
        if self.check(kind, val):
            return self.next()
        return None

    def expect(self, kind: str, val: Optional[str] = None) -> Tok:
        t = self.peek()
        if t.kind == kind and (val is None or t.val == val):
            return self.next()
        got = t.val if t.kind != "eof" else "<eof>"
        raise FTParseError(f"expected {val or kind}, got {got!r}", line=t.line, col=t.col)

    # ---- program ----
    def parse_program(self) -> A.Program:
        decls: List[A.Node] = []
        stmts: List[A.Node] = []  # top-level script statements
        while self.peek().kind != "eof":
            t = self.peek()
            if self.check("kw", "F"):
                decls.append(self.parse_fn())
            elif self.check("kw", "R"):
                decls.append(self.parse_rec())
            elif self.check("kw", "I"):
                # I "path.ft"  — import another FT module
                self.next()
                path = self.expect("str").val
                decls.append(A.Import(path=path, line=t.line, col=t.col))
            else:
                # top-level script statement (implicit main body)
                stmts.append(self.parse_stmt())
        if stmts:
            if any(isinstance(d, A.FnDef) and d.name == "main" for d in decls):
                t0 = stmts[0]
                raise FTParseError(
                    "top-level statements cannot be mixed with F main",
                    line=t0.line, col=t0.col)
            decls.append(A.FnDef(name="main", params=[], ret="", body=stmts,
                                 line=stmts[0].line, col=stmts[0].col, script=True))
        return A.Program(decls=decls)

    def parse_type(self) -> str:
        t = self.expect("id")
        base = t.val
        if self.accept("op", "<"):
            args = [self.parse_type()]
            while self.accept("op", ","):
                args.append(self.parse_type())
            self.expect("op", ">")
            return f"{base}<{','.join(args)}>"
        return base

    def parse_params(self) -> List[Tuple[str, str]]:
        self.expect("op", "(")
        params: List[Tuple[str, str]] = []
        if not self.check("op", ")"):
            params.append(self.parse_param())
            while self.accept("op", ","):
                params.append(self.parse_param())
        self.expect("op", ")")
        return params

    def parse_param(self) -> Tuple[str, str]:
        name = self.expect("id").val
        typ = ""
        if self.accept("op", ":"):
            typ = self.parse_type()
        return (name, typ)

    def parse_fn(self) -> A.FnDef:
        t = self.expect("kw", "F")
        name = self.expect("id").val
        params = self.parse_params()
        ret = ""
        if self.check("id"):
            ret = self.parse_type()
        # body: = expr   or   { stmts }
        if self.accept("op", "="):
            expr = self.parse_expr()
            return A.FnDef(name=name, params=params, ret=ret, body=[expr], line=t.line, col=t.col)
        if self.accept("op", "->"):
            # sugar: -> type { } already handled ret above if id; allow ->expr? skip
            expr = self.parse_expr()
            return A.FnDef(name=name, params=params, ret=ret, body=[expr], line=t.line, col=t.col)
        saved_loop = self.loop_depth
        self.loop_depth = 0  # break/continue do not cross function boundaries
        try:
            body = self.parse_block()
        finally:
            self.loop_depth = saved_loop
        return A.FnDef(name=name, params=params, ret=ret, body=body, line=t.line, col=t.col)

    def parse_rec(self) -> A.RecDef:
        t = self.expect("kw", "R")
        name = self.expect("id").val
        self.expect("op", "{")
        fields: List[Tuple[str, str]] = []
        if not self.check("op", "}"):
            fields.append(self.parse_field())
            while self.accept("op", ","):
                fields.append(self.parse_field())
        self.expect("op", "}")
        return A.RecDef(name=name, fields=fields, line=t.line, col=t.col)

    def parse_field(self) -> Tuple[str, str]:
        name = self.expect("id").val
        typ = ""
        if self.accept("op", ":"):
            typ = self.parse_type()
        return (name, typ)

    def parse_block(self) -> List[A.Node]:
        self.expect("op", "{")
        stmts: List[A.Node] = []
        while not self.check("op", "}"):
            if self.peek().kind == "eof":
                t = self.peek()
                raise FTParseError("unclosed block", line=t.line, col=t.col)
            stmts.append(self.parse_stmt())
        self.expect("op", "}")
        return stmts

    # ---- statements ----
    def parse_stmt(self):
        t = self.peek()
        # break / continue
        if self.check("kw", "BREAK") or self.check("kw", "CONTINUE"):
            kw = self.next()
            if self.loop_depth == 0:
                raise FTParseError(f"{kw.val.lower()} outside loop", line=kw.line, col=kw.col)
            if kw.val == "BREAK":
                return A.Break(line=kw.line, col=kw.col)
            return A.Continue(line=kw.line, col=kw.col)
        # return [expr]   early exit from the enclosing function
        if self.check("kw", "RETURN"):
            kw = self.next()
            val = None
            t2 = self.peek()
            if t2.line == kw.line and self._starts_expr(t2):
                val = self.parse_expr()
            return A.Return(value=val, line=kw.line, col=kw.col)
        # ~ cond { body }   while
        if self.check("op", "~"):
            self.next()
            self.no_record += 1
            try:
                cond = self.parse_expr()
            finally:
                self.no_record -= 1
            self.accept("op", ":")
            self.loop_depth += 1
            try:
                body = self.parse_block()
            finally:
                self.loop_depth -= 1
            return A.While(cond=cond, body=body, line=t.line, col=t.col)
        # V var iterable { body }
        if self.check("kw", "V"):
            self.next()
            var = self.expect("id").val
            # iterable: expr  (no rec)
            self.no_record += 1
            try:
                it = self.parse_expr()
            finally:
                self.no_record -= 1
            self.accept("op", ":")
            self.loop_depth += 1
            try:
                body = self.parse_block()
            finally:
                self.loop_depth -= 1
            return A.ForEach(var=var, iterable=it, body=body, line=t.line, col=t.col)
        # T cond { then } ( : else )?   if-statement (glyph T; ? is ternary)
        if self.check("op", "T") or self.check("id", "T") or self.check("kw", "T"):
            self.next()
            self.no_record += 1
            try:
                cond = self.parse_expr()
            finally:
                self.no_record -= 1
            self.accept("op", ":")
            then = self.parse_block()
            other = None
            if self.accept("op", ":"):
                if self.check("op", "{"):
                    other = self.parse_block()
                else:
                    e = self.parse_stmt()
                    other = [e]
            return A.IfStmt(cond=cond, then=then, other=other, line=t.line, col=t.col)
        # for name in expr { body }  /  for name in a..b { body }
        # sugar: for-in → V name expr; a..b → Rg(a,b) (0..n → Rg(n))
        if self._peek_for_in():
            self.next()  # for
            var = self.next().val
            self.next()  # in
            self.no_record += 1
            try:
                start = self.parse_expr()
                if self.check("op", ".."):
                    self.next()
                    end = self.parse_expr()
                    rg = A.Name(id="Rg", line=t.line, col=t.col)
                    if isinstance(start, A.Num) and start.is_int and start.value == 0:
                        it = A.Call(fn=rg, args=[end], line=t.line, col=t.col)
                    else:
                        it = A.Call(fn=rg, args=[start, end], line=t.line, col=t.col)
                else:
                    it = start
            finally:
                self.no_record -= 1
            self.accept("op", ":")
            self.loop_depth += 1
            try:
                body = self.parse_block()
            finally:
                self.loop_depth -= 1
            return A.ForEach(var=var, iterable=it, body=body, line=t.line, col=t.col)
        # assign name = expr | name[i][j] = expr (postfix lvalue chain)
        # compound forms: name += e  /  name[i] += e  (also -= *= /=)
        if self.check("id"):
            save = self.i
            name = self.next().val
            # name[i][j]…=
            if self.check("op", "["):
                indices: List[A.Node] = []
                while self.check("op", "["):
                    self.next()
                    indices.append(self.parse_expr())
                    self.expect("op", "]")
                aop = self._peek_assign_op()
                if aop is not None:
                    self.next()
                    val = self.parse_expr()
                    return self._make_assign(name, indices, aop, val, t)
                self.i = save
            else:
                aop = self._peek_assign_op()
                if aop is not None:
                    self.next()
                    val = self.parse_expr()
                    return self._make_assign(name, [], aop, val, t)
                if self.check("op", ","):
                    # destructuring: a, b = expr  or  a, b = v1, v2
                    names = [name]
                    while self.accept("op", ","):
                        names.append(self.expect("id").val)
                    if self.accept("op", "="):
                        vals = [self.parse_expr()]
                        while self.accept("op", ","):
                            vals.append(self.parse_expr())
                        val = vals[0] if len(vals) == 1 else A.ListLit(
                            items=vals, line=t.line, col=t.col)
                        return A.MultiAssign(names=names, value=val, line=t.line, col=t.col)
                self.i = save
        # expression statement
        return self.parse_expr()

    @staticmethod
    def _starts_expr(t: Tok) -> bool:
        """True when token `t` can begin an expression (for `return e`)."""
        if t.kind in ("num", "str", "id"):
            return True
        if t.kind == "kw" and t.val in ("TRUE", "FALSE", "NULL"):
            return True
        return t.kind == "op" and t.val in ("(", "[", "{", "-", "!", "+")

    def _peek_for_in(self) -> bool:
        """True at `for NAME in` (statement-start sugar; `for` stays a normal id otherwise)."""
        t = self.peek()
        if t.kind != "id" or t.val != "for":
            return False
        if self.i + 2 >= len(self.toks):
            return False
        name, kw = self.toks[self.i + 1], self.toks[self.i + 2]
        return name.kind == "id" and kw.kind == "id" and kw.val == "in"

    def _peek_assign_op(self) -> Optional[str]:
        """`=`, `+=`, `-=`, `*=`, `/=` at the current token, else None."""
        t = self.peek()
        if t.kind == "op" and t.val in ("=", "+=", "-=", "*=", "/="):
            return t.val
        return None

    def _make_assign(self, name: str, indices: List[A.Node], aop: str,
                     val: A.Node, t: Tok) -> A.Assign:
        if aop == "=":
            return A.Assign(name=name, value=val, indices=indices, line=t.line, col=t.col)
        # x[i] op= e  →  x[i] = x[i] op e   (indices re-evaluated; read before write)
        target: A.Node = A.Name(id=name, line=t.line, col=t.col)
        for ix in indices:
            target = A.Index(obj=target, index=ix, line=t.line, col=t.col)
        rhs = A.BinOp(op=aop[0], left=target, right=val, line=t.line, col=t.col)
        return A.Assign(name=name, value=rhs, indices=indices, line=t.line, col=t.col)

    # ---- expressions ----
    def parse_expr(self):
        return self.parse_ternary()

    def parse_ternary(self):
        cond = self.parse_or()
        if self.check("op", "?"):
            self.next()
            then = self.parse_ternary()
            self.expect("op", ":")
            other = self.parse_ternary()
            return A.IfExpr(cond=cond, then=then, other=other, line=cond.line, col=cond.col)
        return cond

    def parse_or(self):
        left = self.parse_and()
        while self.check("op") and self.peek().val in ("|", "||"):
            self.next()
            right = self.parse_and()
            left = A.BinOp(op="||", left=left, right=right, line=left.line, col=left.col)
        return left

    def parse_and(self):
        left = self.parse_cmp()
        while self.check("op") and self.peek().val in ("&", "&&"):
            self.next()
            right = self.parse_cmp()
            left = A.BinOp(op="&&", left=left, right=right, line=left.line, col=left.col)
        return left

    def parse_cmp(self):
        left = self.parse_add()
        while ((self.check("op") and self.peek().val in ("==", "!=", "<", ">", "<=", ">="))
               or self.check("id", "in")):
            # `in` is a contextual operator (list/string/map membership)
            op = "in" if self.check("id", "in") else self.next().val
            if op == "in":
                self.next()
            right = self.parse_add()
            left = A.BinOp(op=op, left=left, right=right, line=left.line, col=left.col)
        return left

    def parse_add(self):
        left = self.parse_mul()
        while self.check("op") and self.peek().val in ("+", "-"):
            op = self.next().val
            right = self.parse_mul()
            left = A.BinOp(op=op, left=left, right=right, line=left.line, col=left.col)
        return left

    def parse_mul(self):
        left = self.parse_unary()
        while self.check("op") and self.peek().val in ("*", "/", "%"):
            op = self.next().val
            right = self.parse_unary()
            left = A.BinOp(op=op, left=left, right=right, line=left.line, col=left.col)
        return left

    def parse_unary(self):
        if self.check("op") and self.peek().val in ("-", "!", "+"):
            t = self.peek()
            op = t.val
            if op == "+":
                self.next()
                return self.parse_unary()
            self.next()
            return A.UnOp(op=op, expr=self.parse_unary(), line=t.line, col=t.col)
        return self.parse_postfix()

    def parse_postfix(self):
        node = self.parse_primary()
        while True:
            if self.check("op", "("):
                # Item 181: a `(` preceded by whitespace/newline starts a NEW
                # statement (break juxtaposition glue); `)(` with no gap still chains.
                if self.peek().ws:
                    break
                self.next()
                args: List[A.Node] = []
                if not self.check("op", ")"):
                    args.append(self.parse_expr())
                    while self.accept("op", ","):
                        args.append(self.parse_expr())
                self.expect("op", ")")
                node = A.Call(fn=node, args=args, line=node.line, col=node.col)
            elif self.check("op", "["):
                # Item 181/181b: whitespace before `[` starts a NEW statement
                # (bare list literal), it does not index. Tight `x[i]` still indexes.
                if self.peek().ws:
                    break
                self.next()
                idx = self.parse_expr()
                self.expect("op", "]")
                node = A.Index(obj=node, index=idx, line=node.line, col=node.col)
            elif self.check("op", "."):
                self.next()
                name = self.expect("id").val
                node = A.Field(obj=node, name=name, line=node.line, col=node.col)
            else:
                break
        return node

    def parse_primary(self):
        t = self.peek()
        if t.kind == "num":
            self.next()
            raw = t.val
            if raw.startswith("0x") or raw.startswith("0X"):
                return A.Num(value=int(raw, 16), is_int=True, line=t.line, col=t.col)
            if "." in raw or "e" in raw or "E" in raw:
                return A.Num(value=float(raw), is_int=False, line=t.line, col=t.col)
            return A.Num(value=int(raw), is_int=True, line=t.line, col=t.col)
        if t.kind == "str":
            self.next()
            return A.Str(value=t.val, line=t.line, col=t.col)
        if t.kind == "kw":
            self.next()
            if t.val == "TRUE":
                return A.Bool(value=True, line=t.line, col=t.col)
            if t.val == "FALSE":
                return A.Bool(value=False, line=t.line, col=t.col)
            if t.val == "NULL":
                return A.Null(line=t.line, col=t.col)
            raise FTParseError(f"unexpected keyword {t.val}", line=t.line, col=t.col)
        if t.kind == "id":
            self.next()
            name_node = A.Name(id=t.val, line=t.line, col=t.col)
            # record literal Name{...} when allowed
            if self.check("op", "{") and self.no_record == 0:
                self.next()
                pairs: List[Tuple[str, A.Node]] = []
                if not self.check("op", "}"):
                    pairs.append(self.parse_pair_shorthand())
                    while self.accept("op", ","):
                        pairs.append(self.parse_pair_shorthand())
                self.expect("op", "}")
                return A.RecLit(name=t.val, pairs=pairs, line=t.line, col=t.col)
            return name_node
        if self.check("op", "("):
            return self.parse_paren_or_lambda()
        if self.accept("op", "["):
            items: List[A.Node] = []
            if not self.check("op", "]"):
                items.append(self.parse_expr())
                while self.accept("op", ","):
                    items.append(self.parse_expr())
            self.expect("op", "]")
            return A.ListLit(items=items, line=t.line, col=t.col)
        # map literal {k:v,...}. `{` in expression-start position is ALWAYS a
        # map: a block can never begin an expression, and map braces are
        # self-delimiting (they stop at their own `}`), so a map literal never
        # swallows a following `{ body }` (L8). `no_record` gates only the
        # `Name{...}` record literal above — in T/V/~/F headers `Name{` must
        # stay "name + block", while bare `{k:v}` is unambiguous.
        if self.check("op", "{"):
            self.next()
            pairs2 = []
            if not self.check("op", "}"):
                k = self.parse_expr()
                self.expect("op", ":")
                v = self.parse_expr()
                pairs2.append((k, v))
                while self.accept("op", ","):
                    k = self.parse_expr()
                    self.expect("op", ":")
                    v = self.parse_expr()
                    pairs2.append((k, v))
            self.expect("op", "}")
            return A.MapLit(pairs=pairs2, line=t.line, col=t.col)
        raise FTParseError(f"unexpected token {t.val!r}", line=t.line, col=t.col)

    def parse_pair_shorthand(self) -> Tuple[str, A.Node]:
        # x   or   x:expr
        name = self.expect("id").val
        if self.accept("op", ":"):
            return (name, self.parse_expr())
        return (name, A.Name(id=name))

    def parse_paren_or_lambda(self):
        t = self.expect("op", "(")
        if self.accept("op", ")"):
            if self.check("op", "=>"):
                self.next()
                body = self.parse_ternary()
                return A.Lambda(params=[], body=body, line=t.line, col=t.col)
            return A.Null(line=t.line, col=t.col)
        save = self.i
        # try lambda (a,b)=> or (a:int,b)=> or (a b)=>
        try:
            params: List[Tuple[str, str]] = []
            if self.check("id"):
                params.append(self.parse_param())
                while self.accept("op", ","):
                    params.append(self.parse_param())
            self.expect("op", ")")
            if self.check("op", "=>"):
                self.next()
                body = self.parse_ternary()
                return A.Lambda(params=params, body=body, line=t.line, col=t.col)
        except FTParseError:
            pass
        self.i = save
        e = self.parse_expr()
        self.expect("op", ")")
        return e


def parse(src: str) -> A.Program:
    return Parser(lex(src)).parse_program()
