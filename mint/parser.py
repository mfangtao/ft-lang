"""Mint recursive-descent parser."""
from __future__ import annotations

from . import ast as A
from .lexer import Tok, tokenize


class ParseError(SyntaxError):
    pass


class Parser:
    def __init__(self, toks: list[Tok]):
        self.toks = toks
        self.i = 0
        self.no_record = 0

    def peek(self) -> Tok:
        return self.toks[self.i]

    def next(self) -> Tok:
        t = self.toks[self.i]
        self.i += 1
        return t

    def check(self, kind: str, value: str | None = None) -> bool:
        t = self.peek()
        if t.kind != kind:
            return False
        return value is None or t.value == value

    def accept(self, kind: str, value: str | None = None) -> Tok | None:
        if self.check(kind, value):
            return self.next()
        return None

    def expect(self, kind: str, value: str | None = None) -> Tok:
        t = self.peek()
        if t.kind == kind and (value is None or t.value == value):
            return self.next()
        got = t.value if t.kind != "eof" else "<eof>"
        want = value or kind
        raise ParseError(f"expected {want!r}, got {got!r} at {t.line}:{t.col}")

    def parse_program(self) -> A.Program:
        module = None
        exports: list[str] = []
        decls: list = []
        while self.peek().kind != "eof":
            t = self.peek()
            if self.check("kw", "m"):
                if decls:
                    raise ParseError(f"module header must be first at {t.line}:{t.col}")
                self.next()
                module = self.expect("id").value
            elif self.check("kw", "e"):
                self.next()
                while self.check("id"):
                    exports.append(self.next().value)
            elif self.check("kw", "p"):
                decls.append(self.parse_rec())
            elif self.check("kw", "f"):
                decls.append(self.parse_fn())
            else:
                raise ParseError(f"unexpected {t.value!r} at {t.line}:{t.col}")
        return A.Program(module=module, exports=exports, decls=decls)

    def parse_type(self) -> str:
        # type := id type_args? | fn(args) ret !eff
        if self.check("kw", "fn"):
            self.next()
            self.expect("op", "(")
            args = []
            if not self.check("op", ")"):
                args.append(self.parse_type())
                while self.accept("op", ","):
                    args.append(self.parse_type())
            self.expect("op", ")")
            ret = self.parse_type()
            effects = self.parse_effects()
            parts = ",".join(args)
            eff = ("!" + ",".join(effects)) if effects else ""
            return f"fn({parts}){ret}{eff}"
        t = self.expect("id")
        base = t.value
        if self.accept("op", "<"):
            args = [self.parse_type()]
            while self.accept("op", ","):
                args.append(self.parse_type())
            self.expect("op", ">")
            return f"{base}<{','.join(args)}>"
        return base

    def parse_effects(self) -> list[str]:
        effects = []
        while self.accept("op", "!"):
            effects.append(self.expect("id").value)
        return effects

    def parse_params(self) -> list[tuple[str, str]]:
        self.expect("op", "(")
        params: list[tuple[str, str]] = []
        if not self.check("op", ")"):
            name = self.expect("id").value
            typ = "any"
            if self.accept("op", ":"):
                typ = self.parse_type()
            params.append((name, typ))
            while self.accept("op", ","):
                name = self.expect("id").value
                typ = "any"
                if self.accept("op", ":"):
                    typ = self.parse_type()
                params.append((name, typ))
        self.expect("op", ")")
        return params

    def parse_fn(self) -> A.FnDef:
        t = self.expect("kw", "f")
        name = self.expect("id").value
        params = self.parse_params()
        # optional return type: ident or ident<...> before { or :{
        ret = "u"
        if self.peek().kind == "id":
            ret = self.parse_type()
        if self.accept("op", ":"):
            pass  # sugar :{
        effects = self.parse_effects()
        body = self.parse_block()
        return A.FnDef(name=name, params=params, ret=ret, effects=effects, body=body, line=t.line, col=t.col)

    def parse_rec(self) -> A.RecDef:
        t = self.expect("kw", "p")
        name = self.expect("id").value
        self.expect("op", "{")
        fields: list[tuple[str, str]] = []
        if not self.check("op", "}"):
            fname = self.expect("id").value
            ftyp = "any"
            if self.accept("op", ":"):
                ftyp = self.parse_type()
            fields.append((fname, ftyp))
            while self.accept("op", ","):
                fname = self.expect("id").value
                ftyp = "any"
                if self.accept("op", ":"):
                    ftyp = self.parse_type()
                fields.append((fname, ftyp))
        self.expect("op", "}")
        return A.RecDef(name=name, fields=fields, line=t.line, col=t.col)

    def parse_block(self) -> list:
        self.expect("op", "{")
        stmts = []
        while not self.check("op", "}"):
            if self.peek().kind == "eof":
                raise ParseError("unclosed block")
            stmts.append(self.parse_stmt())
        self.expect("op", "}")
        return stmts

    def parse_stmt(self):
        t = self.peek()
        if self.check("kw", "let"):
            self.next()
            name = self.expect("id").value
            typ = None
            if self.accept("op", ":"):
                typ = self.parse_type()
            self.expect("op", "=")
            value = self.parse_expr()
            return A.Let(name=name, typ=typ, value=value, line=t.line, col=t.col)
        if self.check("kw", "while"):
            self.next()
            self.no_record += 1
            try:
                cond = self.parse_expr()
            finally:
                self.no_record -= 1
            self.accept("op", ":")
            body = self.parse_block()
            return A.While(cond=cond, body=body, line=t.line, col=t.col)
        if self.check("kw", "for"):
            self.next()
            name = self.expect("id").value
            self.expect("kw", "in")
            self.no_record += 1
            try:
                it = self.parse_expr()
            finally:
                self.no_record -= 1
            self.accept("op", ":")
            body = self.parse_block()
            return A.For(name=name, iterable=it, body=body, line=t.line, col=t.col)
        # assign or expr
        if self.check("id") and self.i + 1 < len(self.toks) and self.toks[self.i + 1].kind == "op" and self.toks[self.i + 1].value == "=":
            name = self.next().value
            self.next()
            value = self.parse_expr()
            return A.Assign(name=name, value=value, line=t.line, col=t.col)
        # index assign: name[idx]=value
        if (
            self.check("id")
            and self.i + 2 < len(self.toks)
            and self.toks[self.i + 1].kind == "op" and self.toks[self.i + 1].value == "["
        ):
            save = self.i
            name_tok = self.next()
            self.expect("op", "[")
            idx = self.parse_expr()
            self.expect("op", "]")
            if self.check("op", "="):
                self.next()
                value = self.parse_expr()
                return A.Assign(name=name_tok.value, value=value, index=idx, line=t.line, col=t.col)
            self.i = save
        expr = self.parse_expr()
        return expr

    def parse_expr(self):
        return self.parse_ternary()

    def parse_ternary(self):
        cond = self.parse_or()
        if self.check("op", "?"):
            self.next()
            then = self.parse_ternary()
            self.expect("op", ":")
            other = self.parse_ternary()
            return A.If(cond=cond, then=A.Block(stmts=[then]), orelse=other, line=cond.line, col=cond.col)
        return cond

    def parse_or(self):
        left = self.parse_and()
        while self.check("op", "||"):
            self.next()
            right = self.parse_and()
            left = A.BinOp(op="||", left=left, right=right)
        return left

    def parse_and(self):
        left = self.parse_cmp()
        while self.check("op", "&&"):
            self.next()
            right = self.parse_cmp()
            left = A.BinOp(op="&&", left=left, right=right)
        return left

    def parse_cmp(self):
        left = self.parse_add()
        while self.check("op") and self.peek().value in ("==", "!=", "<", ">", "<=", ">="):
            op = self.next().value
            right = self.parse_add()
            left = A.BinOp(op=op, left=left, right=right)
        return left

    def parse_add(self):
        left = self.parse_mul()
        while self.check("op") and self.peek().value in ("+", "-"):
            op = self.next().value
            right = self.parse_mul()
            left = A.BinOp(op=op, left=left, right=right)
        return left

    def parse_mul(self):
        left = self.parse_unary()
        while self.check("op") and self.peek().value in ("*", "/", "%"):
            op = self.next().value
            right = self.parse_unary()
            left = A.BinOp(op=op, left=left, right=right)
        return left

    def parse_unary(self):
        if self.check("op") and self.peek().value in ("-", "!", "+"):
            op = self.next().value
            if op == "+":
                return self.parse_unary()
            return A.UnOp(op=op, expr=self.parse_unary())
        return self.parse_postfix()

    def parse_postfix(self):
        node = self.parse_primary()
        while True:
            if self.accept("op", "("):
                args = []
                if not self.check("op", ")"):
                    args.append(self.parse_expr())
                    while self.accept("op", ","):
                        args.append(self.parse_expr())
                self.expect("op", ")")
                node = A.Call(fn=node, args=args)
            elif self.accept("op", "["):
                idx = self.parse_expr()
                self.expect("op", "]")
                node = A.Index(obj=node, index=idx)
            elif self.accept("op", "."):
                name = self.expect("id").value
                node = A.Field(obj=node, name=name)
            else:
                break
        return node

    def parse_primary(self):
        t = self.peek()
        if t.kind == "num":
            self.next()
            raw = t.value
            if raw.startswith("0x") or raw.startswith("0X"):
                return A.Lit(kind="i", value=int(raw, 16), line=t.line, col=t.col)
            if "." in raw:
                return A.Lit(kind="f", value=float(raw), line=t.line, col=t.col)
            return A.Lit(kind="i", value=int(raw), line=t.line, col=t.col)
        if t.kind == "str":
            self.next()
            return A.Lit(kind="s", value=t.value, line=t.line, col=t.col)
        if t.kind == "kw":
            if t.value == "true":
                self.next()
                return A.Lit(kind="b", value=True, line=t.line, col=t.col)
            if t.value == "false":
                self.next()
                return A.Lit(kind="b", value=False, line=t.line, col=t.col)
            if t.value == "null":
                self.next()
                return A.Lit(kind="u", value=None, line=t.line, col=t.col)
            if t.value == "if":
                return self.parse_if()
            if t.value == "case":
                return self.parse_case()
            if t.value == "fn":
                return self.parse_lambda()
            raise ParseError(f"unexpected keyword {t.value!r} at {t.line}:{t.col}")
        if t.kind == "id":
            self.next()
            name_node = A.Name(id=t.value, line=t.line, col=t.col)
            # record construction: Pt{x:1,y:2} (disabled in if/while/for headers)
            if self.check("op", "{") and self.no_record == 0:
                self.next()
                pairs: list = []
                if not self.check("op", "}"):
                    k = self.expect("id").value
                    self.expect("op", ":")
                    v = self.parse_expr()
                    pairs.append((k, v))
                    while self.accept("op", ","):
                        k = self.expect("id").value
                        self.expect("op", ":")
                        v = self.parse_expr()
                        pairs.append((k, v))
                self.expect("op", "}")
                return A.RecordLit(name=t.value, fields=pairs, line=t.line, col=t.col)
            return name_node
        if self.accept("op", "("):
            # unit () | grouped expr | lambda (a,b)=>expr
            if self.accept("op", ")"):
                # () or ()=> ...
                if self.check("op", "=>"):
                    self.next()
                    body = self.parse_ternary()
                    return A.Lambda(params=[], ret="any", body=[body], line=t.line, col=t.col)
                return A.Lit(kind="u", value=None, line=t.line, col=t.col)
            # lookahead: id (, id)* ) =>  OR  type-less params
            save = self.i
            try:
                params: list[tuple[str, str]] = []
                if self.check("id"):
                    name = self.expect("id").value
                    typ = "any"
                    if self.accept("op", ":"):
                        typ = self.parse_type()
                    params.append((name, typ))
                    while self.accept("op", ","):
                        name = self.expect("id").value
                        typ = "any"
                        if self.accept("op", ":"):
                            typ = self.parse_type()
                        params.append((name, typ))
                self.expect("op", ")")
                if self.check("op", "=>"):
                    self.next()
                    body = self.parse_ternary()
                    return A.Lambda(params=params, ret="any", body=[body], line=t.line, col=t.col)
            except ParseError:
                pass
            self.i = save
            e = self.parse_expr()
            self.expect("op", ")")
            return e
        if self.accept("op", "["):
            items = []
            if not self.check("op", "]"):
                items.append(self.parse_expr())
                while self.accept("op", ","):
                    items.append(self.parse_expr())
            self.expect("op", "]")
            return A.ListLit(items=items, line=t.line, col=t.col)
        if self.accept("op", "{"):
            pairs = []
            if not self.check("op", "}"):
                k = self.parse_expr()
                self.expect("op", ":")
                v = self.parse_expr()
                pairs.append((k, v))
                while self.accept("op", ","):
                    k = self.parse_expr()
                    self.expect("op", ":")
                    v = self.parse_expr()
                    pairs.append((k, v))
            self.expect("op", "}")
            return A.MapLit(pairs=pairs, line=t.line, col=t.col)
        raise ParseError(f"unexpected token {t.value!r} at {t.line}:{t.col}")

    def parse_if(self):
        t = self.expect("kw", "if")
        self.no_record += 1
        try:
            cond = self.parse_expr()
        finally:
            self.no_record -= 1
        self.accept("op", ":")
        then = self.parse_block()
        orelse = None
        if self.accept("kw", "else"):
            if self.check("kw", "if"):
                orelse = self.parse_if()
            else:
                self.accept("op", ":")
                orelse = A.Block(stmts=self.parse_block(), line=t.line, col=t.col)
        return A.If(cond=cond, then=A.Block(stmts=then, line=t.line, col=t.col),
                    orelse=orelse, line=t.line, col=t.col)

    def parse_case(self):
        t = self.expect("kw", "case")
        self.no_record += 1
        try:
            scrut = self.parse_expr()
        finally:
            self.no_record -= 1
        self.accept("op", ":")
        self.expect("op", "{")
        arms = []
        if not self.check("op", "}"):
            arms.append(self.parse_arm())
            while self.accept("op", ","):
                if self.check("op", "}"):
                    break
                arms.append(self.parse_arm())
        self.expect("op", "}")
        return A.Case(scrutinee=scrut, arms=arms, line=t.line, col=t.col)

    def parse_arm(self):
        pat = self.parse_pattern()
        self.expect("op", "=>")
        body = self.parse_expr()
        return (pat, body)

    def parse_pattern(self):
        t = self.peek()
        if t.kind == "op" and t.value == "_":
            self.next()
            return A.Wildcard(line=t.line, col=t.col)
        if t.kind == "id" and t.value == "_":
            self.next()
            return A.Wildcard(line=t.line, col=t.col)
        if t.kind == "kw" and t.value == "let":
            self.next()
            name = self.expect("id").value
            return A.BindPat(id=name, line=t.line, col=t.col)
        if t.kind in ("num", "str") or (t.kind == "kw" and t.value in ("true", "false", "null")):
            return self.parse_primary()
        if t.kind == "id":
            self.next()
            return A.Name(id=t.value, line=t.line, col=t.col)
        raise ParseError(f"bad pattern at {t.line}:{t.col}")

    def parse_lambda(self):
        t = self.expect("kw", "fn")
        params = self.parse_params()
        ret = self.parse_type() if self.peek().kind == "id" else "u"
        effects = self.parse_effects()
        body = self.parse_block()
        return A.Lambda(params=params, ret=ret, effects=effects, body=body, line=t.line, col=t.col)


def _fix_arrow_parse(src: str) -> str:
    """Allow => as a single operator by splitting before tokenize is messy;
    instead patch lexer usage: replace => with = > is wrong. We handle in parse_arm
    after fixing tokenizer. This helper is used if needed.
    """
    return src


def parse(src: str) -> A.Program:
    from .lexer import tokenize
    return Parser(tokenize(src)).parse_program()
