"""FT compiler: AST → bytecode (clean rewrite)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from . import ast as A
from . import opcodes as op


@dataclass
class Proto:
    name: str
    params: List[str]
    code: List[Tuple[str, Any]] = field(default_factory=list)
    consts: List[Any] = field(default_factory=list)
    names: List[str] = field(default_factory=list)
    lines: List[int] = field(default_factory=list)
    cols: List[int] = field(default_factory=list)

    # Execution slots stamped by the compiler/VM (not dataclass fields):
    #   _pi – index in the module proto list; _mp – that list itself, so
    #         MAKE_LAMBDA/BUILD_FN args resolve against the module the proto
    #         was compiled with even when it runs under a foreign VM (REPL).
    #   _dyn – module-wide per-call binding names (params ∪ STORE targets);
    #         the SP_CALL1 name cache must never pin them. Stamped at compile
    #         time so foreign protos keep their birth module's guard set.
    _pi = -1
    _mp = None
    _dyn = ()

    def const_idx(self, v: Any) -> int:
        for i, c in enumerate(self.consts):
            if type(c) is type(v) and c == v:
                return i
        self.consts.append(v)
        return len(self.consts) - 1

    def name_idx(self, n: str) -> int:
        for i, c in enumerate(self.names):
            if c == n:
                return i
        self.names.append(n)
        return len(self.names) - 1


@dataclass
class Module:
    protos: List[Proto] = field(default_factory=list)
    records: Dict[str, List[str]] = field(default_factory=dict)


class Compiler:
    def __init__(self) -> None:
        self.mod = Module()
        self.mod.protos.append(Proto(name="<module>", params=[]))
        self.cur_line = 0
        self.cur_col = 0
        self.guard_ok = True  # False when "Guard" is shadowed in the fn body
        self.loops: List[dict] = []  # enclosing loop contexts (break/continue)

    def compile_program(self, prog: A.Program) -> Module:
        from .optimize import fold_program
        from . import vm as _vm
        # Source-fidelity modes (ft debug / ft cover) compile the program as
        # written: no constant folding, so stepping and line coverage see
        # every source line the user wrote.
        if not (_vm._DBG or _vm._COV):
            prog = fold_program(prog)
        for d in prog.decls:
            if isinstance(d, A.RecDef):
                self.mod.records[d.name] = [f[0] for f in d.fields]
            elif isinstance(d, A.Import):
                continue
        for d in prog.decls:
            if isinstance(d, A.FnDef):
                self.add_fn(d)
        mp = self.mod.protos
        dyn: set = set()
        for p in mp:
            dyn.update(p.params)
            for o, a in p.code:
                if o == op.STORE_NAME:
                    dyn.add(p.names[a])
        for i, p in enumerate(mp):
            p._pi = i
            p._mp = mp
            p._dyn = dyn
        return self.mod

    def add_fn(self, d: A.FnDef) -> int:
        p = Proto(name=d.name, params=[x[0] for x in d.params])
        self.mod.protos.append(p)
        idx = len(self.mod.protos) - 1
        saved_guard = self.guard_ok
        self.guard_ok = not A.binds_name(d.body, [x[0] for x in d.params], "Guard")
        saved_loops = self.loops
        self.loops = []  # break/continue do not cross function boundaries
        try:
            self.emit_body(p, d.body)
        finally:
            self.guard_ok = saved_guard
            self.loops = saved_loops
        return idx

    def emit_body(self, p: Proto, body: List[A.Node]) -> None:
        if not body:
            self.emit(p, op.LOAD_CONST, p.const_idx(None))
            self.emit(p, op.RETURN, None)
            return
        for i, stmt in enumerate(body):
            last = i == len(body) - 1
            self.emit_stmt(p, stmt, last)
        # ensure a value on stack for return
        if self.is_expr(body[-1]) or isinstance(body[-1], A.IfStmt):
            self.emit(p, op.RETURN, None)
        else:
            self.emit(p, op.LOAD_CONST, p.const_idx(None))
            self.emit(p, op.RETURN, None)

    @staticmethod
    def is_expr(n: A.Node) -> bool:
        return not isinstance(n, (A.Assign, A.MultiAssign, A.Break, A.Continue,
                                  A.Return,
                                  A.While, A.ForEach, A.IfStmt, A.FnDef, A.RecDef))

    def emit(self, p: Proto, o: str, arg: Any = None) -> int:
        p.code.append((o, arg))
        p.lines.append(self.cur_line)
        p.cols.append(self.cur_col)
        return len(p.code) - 1

    def compile_expr(self, p: Proto, n: A.Node) -> None:
        save_l, save_c = self.cur_line, self.cur_col
        if getattr(n, "line", 0):
            self.cur_line, self.cur_col = n.line, n.col
        try:
            self._compile_expr(p, n)
        finally:
            self.cur_line, self.cur_col = save_l, save_c

    def _compile_expr(self, p: Proto, n: A.Node) -> None:
        if isinstance(n, (A.Num, A.Str, A.Bool)):
            self.emit(p, op.LOAD_CONST, p.const_idx(n.value))
        elif isinstance(n, A.Null):
            self.emit(p, op.LOAD_CONST, p.const_idx(None))
        elif isinstance(n, A.Name):
            self.emit(p, op.LOAD_NAME, p.name_idx(n.id))
        elif isinstance(n, A.BinOp):
            if n.op in ("&&", "||"):
                # short-circuit: a && b  /  a || b
                self.compile_expr(p, n.left)
                self.emit(p, op.DUP, None)
                jump = op.JUMP_IF_FALSE if n.op == "&&" else op.JUMP_IF_TRUE
                jf = self.emit(p, jump, None)
                self.emit(p, op.POP, None)
                self.compile_expr(p, n.right)
                p.code[jf] = (jump, len(p.code))
            else:
                self.compile_expr(p, n.left)
                self.compile_expr(p, n.right)
                self.emit(p, op.BINOP, n.op)
        elif isinstance(n, A.UnOp):
            self.compile_expr(p, n.expr)
            self.emit(p, op.UNOP, n.op)
        elif isinstance(n, A.Call):
            if (isinstance(n.fn, A.Name) and n.fn.id == "Guard" and len(n.args) == 2
                    and self.guard_ok):
                # Guard(e, f) special form: wrap e in a thunk so the builtin
                # can catch its runtime errors and return f instead. If the
                # user already wrote a zero-arg lambda, use it as the thunk.
                if isinstance(n.args[0], A.Lambda) and not n.args[0].params:
                    self.compile_expr(p, n.fn)
                    self.compile_expr(p, n.args[0])
                else:
                    lp = Proto(name="<guard>", params=[])
                    self.mod.protos.append(lp)
                    guard_idx = len(self.mod.protos) - 1
                    self.compile_expr(lp, n.args[0])
                    lp.code.append((op.RETURN, None))
                    lp.lines.append(getattr(n, "line", 0))
                    lp.cols.append(getattr(n, "col", 0))
                    self.emit(p, op.LOAD_NAME, p.name_idx("Guard"))
                    self.emit(p, op.MAKE_LAMBDA, guard_idx)
                self.compile_expr(p, n.args[1])
                self.emit(p, op.CALL, 2)
            else:
                self.compile_expr(p, n.fn)
                for a in n.args:
                    self.compile_expr(p, a)
                self.emit(p, op.CALL, len(n.args))
        elif isinstance(n, A.Index):
            self.compile_expr(p, n.obj)
            self.compile_expr(p, n.index)
            self.emit(p, op.LOAD_INDEX, None)
        elif isinstance(n, A.Field):
            self.compile_expr(p, n.obj)
            self.emit(p, op.LOAD_FIELD, p.name_idx(n.name))
        elif isinstance(n, A.ListLit):
            for it in n.items:
                self.compile_expr(p, it)
            self.emit(p, op.MAKE_LIST, len(n.items))
        elif isinstance(n, A.MapLit):
            for k, v in n.pairs:
                self.compile_expr(p, k)
                self.compile_expr(p, v)
            self.emit(p, op.MAKE_MAP, len(n.pairs))
        elif isinstance(n, A.RecLit):
            keys = [k for k, _ in n.pairs]
            for _, v in n.pairs:
                self.compile_expr(p, v)
            self.emit(p, op.MAKE_REC, (p.name_idx(n.name), len(n.pairs), keys))
        elif isinstance(n, A.Lambda):
            lp = Proto(name="<lambda>", params=[x[0] for x in n.params])
            self.mod.protos.append(lp)
            lp_idx = len(self.mod.protos) - 1
            saved_loops = self.loops
            self.loops = []  # break/continue do not cross lambda boundaries
            try:
                self.compile_expr(lp, n.body)
            finally:
                self.loops = saved_loops
            lp.code.append((op.RETURN, None))
            lp.lines.append(getattr(n, "line", 0))
            lp.cols.append(getattr(n, "col", 0))
            self.emit(p, op.MAKE_LAMBDA, lp_idx)
        elif isinstance(n, A.IfExpr):
            self.compile_expr(p, n.cond)
            jf = self.emit(p, op.JUMP_IF_FALSE, None)
            self.compile_expr(p, n.then)
            jend = self.emit(p, op.JUMP, None)
            p.code[jf] = (op.JUMP_IF_FALSE, len(p.code))
            self.compile_expr(p, n.other)
            p.code[jend] = (op.JUMP, len(p.code))
        else:
            raise RuntimeError(f"compile_expr: {type(n).__name__}")

    def emit_stmt(self, p: Proto, n: A.Node, last: bool) -> None:
        save_l, save_c = self.cur_line, self.cur_col
        if getattr(n, "line", 0):
            self.cur_line, self.cur_col = n.line, n.col
        try:
            self._emit_stmt(p, n, last)
        finally:
            self.cur_line, self.cur_col = save_l, save_c

    def _emit_stmt(self, p: Proto, n: A.Node, last: bool) -> None:
        if isinstance(n, A.Assign):
            self.compile_expr(p, n.value)
            if n.indices:
                # x[i][j]=v : value, then indices left-to-right; store at deepest
                for ix in n.indices:
                    self.compile_expr(p, ix)
                self.emit(p, op.STORE_INDEX, (p.name_idx(n.name), len(n.indices)))
            else:
                self.emit(p, op.STORE_NAME, p.name_idx(n.name))
            if last:
                self.emit(p, op.LOAD_CONST, p.const_idx(None))
        elif isinstance(n, A.Break):
            if not self.loops:
                raise RuntimeError("break outside loop")
            lp = self.loops[-1]
            if lp["kind"] == "for":
                self.emit(p, op.ITER_POP, None)  # drop the for-each iterator
            lp["breaks"].append(self.emit(p, op.JUMP, None))
            if last:
                self.emit(p, op.LOAD_CONST, p.const_idx(None))
        elif isinstance(n, A.Continue):
            if not self.loops:
                raise RuntimeError("continue outside loop")
            self.emit(p, op.JUMP, self.loops[-1]["continue"])
            if last:
                self.emit(p, op.LOAD_CONST, p.const_idx(None))
        elif isinstance(n, A.MultiAssign):
            # a, b = e   →   t=e; a=t[0]; b=t[1]; drop t
            self.compile_expr(p, n.value)
            for i, name in enumerate(n.names):
                self.emit(p, op.DUP, None)
                self.emit(p, op.LOAD_CONST, p.const_idx(i))
                self.emit(p, op.LOAD_INDEX, None)
                self.emit(p, op.STORE_NAME, p.name_idx(name))
            self.emit(p, op.POP, None)
            if last:
                self.emit(p, op.LOAD_CONST, p.const_idx(None))
        elif isinstance(n, A.While):
            start = len(p.code)
            self.compile_expr(p, n.cond)
            jf = self.emit(p, op.JUMP_IF_FALSE, None)
            ctx = {"kind": "while", "breaks": [], "continue": start}
            self.loops.append(ctx)
            for s in n.body:
                self.emit_stmt(p, s, False)
            self.loops.pop()
            self.emit(p, op.JUMP, start)
            end = len(p.code)
            p.code[jf] = (op.JUMP_IF_FALSE, end)
            for j in ctx["breaks"]:
                p.code[j] = (op.JUMP, end)
            if last:
                self.emit(p, op.LOAD_CONST, p.const_idx(None))
        elif isinstance(n, A.ForEach):
            self.compile_expr(p, n.iterable)
            self.emit(p, op.ITER_NEW, None)
            start = len(p.code)
            jdone = self.emit(p, op.ITER_NEXT, None)
            self.emit(p, op.STORE_NAME, p.name_idx(n.var))
            ctx = {"kind": "for", "breaks": [], "continue": start}
            self.loops.append(ctx)
            for s in n.body:
                self.emit_stmt(p, s, False)
            self.loops.pop()
            self.emit(p, op.JUMP, start)
            end = len(p.code)
            p.code[jdone] = (op.ITER_NEXT, end)
            for j in ctx["breaks"]:
                p.code[j] = (op.JUMP, end)
            if last:
                self.emit(p, op.LOAD_CONST, p.const_idx(None))
        elif isinstance(n, A.IfStmt):
            self.compile_expr(p, n.cond)
            jf = self.emit(p, op.JUMP_IF_FALSE, None)
            if last and not n.then:
                self.emit(p, op.LOAD_CONST, p.const_idx(None))
            for i, s in enumerate(n.then):
                self.emit_stmt(p, s, last and i == len(n.then) - 1)
            if n.other is not None:
                jend = self.emit(p, op.JUMP, None)
                p.code[jf] = (op.JUMP_IF_FALSE, len(p.code))
                if last and not n.other:
                    self.emit(p, op.LOAD_CONST, p.const_idx(None))
                for i, s in enumerate(n.other):
                    self.emit_stmt(p, s, last and i == len(n.other) - 1)
                p.code[jend] = (op.JUMP, len(p.code))
            else:
                jend = self.emit(p, op.JUMP, None)
                p.code[jf] = (op.JUMP_IF_FALSE, len(p.code))
                if last:
                    self.emit(p, op.LOAD_CONST, p.const_idx(None))
                p.code[jend] = (op.JUMP, len(p.code))
        elif isinstance(n, A.Return):
            if n.value is not None:
                self.compile_expr(p, n.value)
            else:
                self.emit(p, op.LOAD_CONST, p.const_idx(None))
            self.emit(p, op.RETURN, None)
        elif isinstance(n, A.FnDef):
            idx = self.add_fn(n)
            self.emit(p, op.BUILD_FN, idx)
            self.emit(p, op.STORE_NAME, p.name_idx(n.name))
            if last:
                self.emit(p, op.LOAD_CONST, p.const_idx(None))
        else:
            self.compile_expr(p, n)
            if not last:
                self.emit(p, op.POP, None)


def compile_program(prog: A.Program) -> Module:
    return Compiler().compile_program(prog)
