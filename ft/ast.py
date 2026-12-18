"""FT AST nodes (dataclass-based, from scratch)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple


@dataclass
class Node:
    line: int = 0
    col: int = 0


@dataclass
class Num(Node):
    value: float = 0.0
    is_int: bool = True


@dataclass
class Str(Node):
    value: str = ""


@dataclass
class Bool(Node):
    value: bool = False


@dataclass
class Null(Node):
    pass


@dataclass
class Name(Node):
    id: str = ""


@dataclass
class BinOp(Node):
    op: str = "+"
    left: Node = None
    right: Node = None


@dataclass
class UnOp(Node):
    op: str = "-"
    expr: Node = None


@dataclass
class Call(Node):
    fn: Node = None
    args: List[Node] = field(default_factory=list)


@dataclass
class Index(Node):
    obj: Node = None
    index: Node = None


@dataclass
class Field(Node):
    obj: Node = None
    name: str = ""


@dataclass
class ListLit(Node):
    items: List[Node] = field(default_factory=list)


@dataclass
class MapLit(Node):
    pairs: List[Tuple[Node, Node]] = field(default_factory=list)


@dataclass
class RecLit(Node):
    name: str = ""
    pairs: List[Tuple[str, Node]] = field(default_factory=list)


@dataclass
class Lambda(Node):
    params: List[Tuple[str, str]] = field(default_factory=list)
    body: Node = None


@dataclass
class IfExpr(Node):
    cond: Node = None
    then: Node = None
    other: Node = None


@dataclass
class Block(Node):
    stmts: List[Node] = field(default_factory=list)


@dataclass
class Assign(Node):
    name: str = ""
    value: Node = None
    indices: List[Node] = field(default_factory=list)  # x[i][j]=v → [i, j]


@dataclass
class Return(Node):
    value: Optional[Node] = None


@dataclass
class Break(Node):
    pass


@dataclass
class Continue(Node):
    pass


@dataclass
class MultiAssign(Node):
    names: List[str] = field(default_factory=list)
    value: Node = None


@dataclass
class While(Node):
    cond: Node = None
    body: List[Node] = field(default_factory=list)


@dataclass
class ForEach(Node):
    var: str = ""
    iterable: Node = None
    body: List[Node] = field(default_factory=list)


@dataclass
class IfStmt(Node):
    cond: Node = None
    then: List[Node] = field(default_factory=list)
    other: Optional[List[Node]] = None


@dataclass
class FnDef(Node):
    name: str = ""
    params: List[Tuple[str, str]] = field(default_factory=list)
    ret: str = ""
    body: List[Node] = field(default_factory=list)  # stmts; last expr is result
    script: bool = False  # True for the synthetic top-level F main (keep bare shape in fmt)


@dataclass
class RecDef(Node):
    name: str = ""
    fields: List[Tuple[str, str]] = field(default_factory=list)


@dataclass
class Import(Node):
    path: str = ""


@dataclass
class Program(Node):
    decls: List[Node] = field(default_factory=list)


def binds_name(nodes: List[Node], params: List[Any], name: str) -> bool:
    """True if `name` is bound by a param / assignment / loop var / nested def
    inside `nodes`. Used to disable special-form rewriting (Guard) when the
    name is shadowed by user code."""
    for p in params:
        if p == name or (isinstance(p, tuple) and p and p[0] == name):
            return True
    for n in nodes:
        if isinstance(n, (Assign, MultiAssign)):
            if isinstance(n, Assign):
                if n.name == name:
                    return True
            elif name in n.names:
                return True
            if binds_name([n.value], [], name):
                return True
        elif isinstance(n, While):
            if binds_name(n.body, [], name):
                return True
        elif isinstance(n, ForEach):
            if n.var == name or binds_name([n.iterable], [], name):
                return True
            if binds_name(n.body, [], name):
                return True
        elif isinstance(n, IfStmt):
            if binds_name(n.then, [], name) or (n.other and binds_name(n.other, [], name)):
                return True
        elif isinstance(n, FnDef):
            if n.name == name:
                return True
            if binds_name(n.body, [p[0] for p in n.params], name):
                return True
        elif isinstance(n, Lambda):
            if binds_name([n.body], [p[0] for p in n.params], name):
                return True
        elif isinstance(n, Return):
            if n.value is not None and binds_name([n.value], [], name):
                return True
        elif isinstance(n, Block):
            if binds_name(n.stmts, [], name):
                return True
    return False
