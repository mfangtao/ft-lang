"""Constant folding + dead-code trimming (AST pass, VM semantics).

Runs inside ``compile_program`` before bytecode emission, so every VM run
(``ft run`` / ``ft test`` / REPL / ``.ftc`` cache) compiles to shorter code.
Folding is semantics-preserving by construction:

* only literal-only subexpressions are evaluated (Num/Str/Bool/Null/ListLit);
  any node that could carry a side effect (Call/Name/...) blocks the fold;
* evaluation mirrors ``ft.vm.VM.binop/unop/truthy`` for literal operands —
  on *any* error (div0, not-a-number, type compare, ...) the node is left
  unfolded so the error still fires at runtime on the original line;
* short-circuit ``&&``/``||`` folds only on a literal *left* operand and
  keeps the original result shape (falsy left yields the left value itself);
* dead statements after ``return``/``break``/``continue`` are dropped, and
  literal-condition ``if``/``while false`` are spliced/removed — but a
  trailing removal in function-tail position is replaced by a ``null``
  expression so the function's tail value stays ``null`` exactly like the
  compiler's ``last``-flag behaviour.

The JS/C backends do not run this pass (their numeric edge cases such as
integers beyond 2**53 need a separate parity audit first).
"""
from __future__ import annotations

from typing import Any, List, Optional

from . import ast as A

__all__ = ["fold_program", "fold_expr", "fold_stmts"]


class _NoFold:
    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return "<no-fold>"


_NO = _NoFold()


# ---- literal extraction / rebuild -----------------------------------------

def _lit_value(n: A.Node) -> Any:
    """Python value of a literal-only node, or _NO."""
    if isinstance(n, A.Num):
        return n.value
    if isinstance(n, A.Str):
        return n.value
    if isinstance(n, A.Bool):
        return n.value
    if isinstance(n, A.Null):
        return None
    if isinstance(n, A.ListLit):
        out: List[Any] = []
        for it in n.items:
            v = _lit_value(it)
            if v is _NO:
                return _NO
            out.append(v)
        return out
    return _NO


def _is_lit(n: A.Node) -> bool:
    return _lit_value(n) is not _NO


def _rebuild(v: Any, proto: A.Node) -> A.Node:
    """Literal node for a folded value, carrying `proto`'s line/col."""
    line, col = getattr(proto, "line", 0), getattr(proto, "col", 0)
    if isinstance(v, bool):
        return A.Bool(value=v, line=line, col=col)
    if isinstance(v, int):
        return A.Num(value=v, is_int=True, line=line, col=col)
    if isinstance(v, float):
        return A.Num(value=v, is_int=False, line=line, col=col)
    if isinstance(v, str):
        return A.Str(value=v, line=line, col=col)
    if v is None:
        return A.Null(line=line, col=col)
    if isinstance(v, list):
        return A.ListLit(items=[_rebuild(x, proto) for x in v],
                         line=line, col=col)
    return _NO  # pragma: no cover - evaluator never yields other types


# ---- VM-semantics evaluators for literal operands --------------------------

def _num(v: Any) -> Any:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise FTLocalError(f"not a number: {v!r}")
    return v


class FTLocalError(Exception):
    """Internal: fold evaluation failed → leave node unfolded."""


def _to_str(x: Any) -> str:
    # mirrors ft.vm.VM.to_str for literal operand types
    if x is None:
        return "null"
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    if isinstance(x, list):
        return "[" + ",".join(_to_str(i) for i in x) + "]"
    return str(x)


def _ft_eq(a: Any, b: Any) -> bool:
    # mirrors ft.builtins.ft_eq for literal operand types
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) or isinstance(b, str):
        return isinstance(a, str) and isinstance(b, str) and a == b
    if isinstance(a, list) or isinstance(b, list):
        return (type(a) is type(b) and len(a) == len(b)
                and all(_ft_eq(x, y) for x, y in zip(a, b)))
    return bool(a == b)


def _vm_binop(o: str, a: Any, b: Any) -> Any:
    # mirrors ft.vm.VM.binop for literal operands; raises FTLocalError on
    # anything the runtime would reject (caller then leaves the node alone).
    if o == "+":
        if isinstance(a, str) or isinstance(b, str):
            return _to_str(a) + _to_str(b)
        if isinstance(a, list) and isinstance(b, list):
            return a + b
        return _num(a) + _num(b)
    if o == "-":
        return _num(a) - _num(b)
    if o == "*":
        return _num(a) * _num(b)
    if o == "/":
        if _num(b) == 0:
            raise FTLocalError("div0")
        if (type(a) is int and type(b) is int):
            return a // b
        return _num(a) / _num(b)
    if o == "%":
        if _num(b) == 0:
            raise FTLocalError("mod0")
        return _num(a) % _num(b)
    if o == "==":
        return _ft_eq(a, b)
    if o == "!=":
        return not _ft_eq(a, b)
    if o in ("<", ">", "<=", ">="):
        try:
            if o == "<":
                return a < b
            if o == ">":
                return a > b
            if o == "<=":
                return a <= b
            return a >= b
        except TypeError:
            raise FTLocalError("cannot compare") from None
    if o == "in":
        if isinstance(b, str):
            return _to_str(a) in b
        if isinstance(b, list):
            return any(_ft_eq(a, y) for y in b)
        raise FTLocalError("in: bad right")
    raise FTLocalError(f"bad op {o}")


def _vm_unop(o: str, a: Any) -> Any:
    if o == "-":
        return -_num(a)
    if o == "!":
        return not bool(a)
    raise FTLocalError(f"bad unop {o}")


def _truthy(v: Any) -> bool:
    return bool(v)


# ---- expression folding ----------------------------------------------------

def _try_binop(n: A.BinOp) -> A.Node:
    a, b = _lit_value(n.left), _lit_value(n.right)
    if a is _NO or b is _NO:
        return n
    try:
        v = _vm_binop(n.op, a, b)
    except (FTLocalError, ZeroDivisionError, OverflowError, ValueError):
        return n
    node = _rebuild(v, n)
    return n if node is _NO else node


def _try_unop(n: A.UnOp) -> A.Node:
    a = _lit_value(n.expr)
    if a is _NO:
        return n
    try:
        v = _vm_unop(n.op, a)
    except (FTLocalError, ZeroDivisionError, OverflowError, ValueError):
        return n
    node = _rebuild(v, n)
    return n if node is _NO else node


def fold_expr(n: A.Node) -> A.Node:
    """Recursively fold literal subexpressions; returns (possibly new) node."""
    if isinstance(n, (A.Num, A.Str, A.Bool, A.Null, A.Name)):
        return n
    if isinstance(n, A.BinOp):
        n.left = fold_expr(n.left)
        n.right = fold_expr(n.right)
        if n.op in ("&&", "||"):
            # short-circuit shape: result is the deciding operand's *value*
            # (not a bool) — mirror the compiler's DUP/JUMP dance exactly.
            lv = _lit_value(n.left)
            if lv is _NO:
                return n
            left_truthy = _truthy(lv)
            if n.op == "&&":
                if not left_truthy:
                    return n.left  # right never evaluated
                return n.right     # left deciding value dropped
            if left_truthy:
                return n.left      # right never evaluated
            return n.right
        return _try_binop(n)
    if isinstance(n, A.UnOp):
        n.expr = fold_expr(n.expr)
        return _try_unop(n)
    if isinstance(n, A.Call):
        n.fn = fold_expr(n.fn)
        n.args = [fold_expr(a) for a in n.args]
        return n
    if isinstance(n, A.Index):
        n.obj = fold_expr(n.obj)
        n.index = fold_expr(n.index)
        return n
    if isinstance(n, A.Field):
        n.obj = fold_expr(n.obj)
        return n
    if isinstance(n, A.ListLit):
        n.items = [fold_expr(i) for i in n.items]
        return n
    if isinstance(n, A.MapLit):
        n.pairs = [(fold_expr(k), fold_expr(v)) for k, v in n.pairs]
        return n
    if isinstance(n, A.RecLit):
        n.pairs = [(k, fold_expr(v)) for k, v in n.pairs]
        return n
    if isinstance(n, A.Lambda):
        n.body = fold_expr(n.body)
        return n
    if isinstance(n, A.IfExpr):
        n.cond = fold_expr(n.cond)
        n.then = fold_expr(n.then)
        n.other = fold_expr(n.other)
        if _is_lit(n.cond):
            # literal cond: only the taken branch ever ran
            return n.then if _truthy(_lit_value(n.cond)) else n.other
        return n
    return n


# ---- statement-list folding ------------------------------------------------

def _null_stmt(n: A.Node) -> A.Null:
    """null expression preserving `n`'s position as a tail-value producer."""
    return A.Null(line=getattr(n, "line", 0), col=getattr(n, "col", 0))


def _is_terminator(n: A.Node) -> bool:
    return isinstance(n, (A.Return, A.Break, A.Continue))


def fold_stmts(stmts: List[A.Node], tail: bool) -> List[A.Node]:
    """Fold a statement list.

    ``tail`` marks a function-body position where the list's last statement
    decides the function's return value (compiler ``last`` flag): removals
    that would expose an earlier statement keep ``null`` as the tail.
    """
    out: List[A.Node] = []
    n_orig = len(stmts)
    for i, raw in enumerate(stmts):
        s = fold_stmt(raw)
        is_last = i == n_orig - 1
        if _is_terminator(s):
            out.append(s)
            return out  # everything after is unreachable
        if isinstance(s, A.IfStmt) and _is_lit(s.cond):
            branch = s.then if _truthy(_lit_value(s.cond)) else (s.other or [])
            branch_tail = tail and is_last
            branch = fold_stmts(branch, branch_tail)
            if branch:
                out.extend(branch)
            elif branch_tail:
                # taken branch empty in tail position → null, like the
                # compiler's `if last: LOAD_CONST None`
                out.append(_null_stmt(s))
            continue
        if isinstance(s, A.IfStmt):
            # keep the branch: its tail flag only propagates when this if
            # sits in tail position (mirrors `last and i == len(then)-1`)
            branch_tail = tail and is_last
            s.then = fold_stmts(s.then, branch_tail)
            if s.other is not None:
                s.other = fold_stmts(s.other, branch_tail)
            out.append(s)
            continue
        if isinstance(s, A.While) and _is_lit(s.cond) \
                and not _truthy(_lit_value(s.cond)):
            # never-iterates: drop, but keep a null tail producer when this
            # was the tail statement (original While-as-last yields null)
            if tail and is_last:
                out.append(_null_stmt(s))
            continue
        out.append(s)
    return out


def fold_stmt(n: A.Node) -> A.Node:
    """Fold one statement (expressions inside; no list-level splicing)."""
    if isinstance(n, A.Assign):
        n.value = fold_expr(n.value)
        n.indices = [fold_expr(ix) for ix in n.indices]
        return n
    if isinstance(n, A.MultiAssign):
        n.value = fold_expr(n.value)
        return n
    if isinstance(n, A.Return):
        if n.value is not None:
            n.value = fold_expr(n.value)
        return n
    if isinstance(n, A.While):
        n.cond = fold_expr(n.cond)
        n.body = fold_stmts(n.body, tail=False)
        return n
    if isinstance(n, A.ForEach):
        n.iterable = fold_expr(n.iterable)
        n.body = fold_stmts(n.body, tail=False)
        return n
    if isinstance(n, A.IfStmt):
        # cond folds here; branch lists are folded in fold_stmts where the
        # tail context (function-return position) is known
        n.cond = fold_expr(n.cond)
        return n
    if isinstance(n, A.FnDef):
        n.body = fold_stmts(n.body, tail=True)
        return n
    if isinstance(n, (A.Break, A.Continue, A.RecDef, A.Import)):
        return n
    # expression statement
    return fold_expr(n)


def fold_program(prog: A.Program) -> A.Program:
    """Fold every function body in place; returns the same Program."""
    for d in prog.decls:
        if isinstance(d, A.FnDef):
            d.body = fold_stmts(d.body, tail=True)
        elif isinstance(d, A.RecDef):
            continue
    return prog
