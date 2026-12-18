"""Mint AST node definitions."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class Node:
    line: int = 0
    col: int = 0


@dataclass
class Lit(Node):
    kind: str = "i"  # i f s b u
    value: Any = None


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
    args: list = field(default_factory=list)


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
    items: list = field(default_factory=list)


@dataclass
class MapLit(Node):
    pairs: list = field(default_factory=list)  # list[(key_expr, val_expr)]


@dataclass
class If(Node):
    cond: Node = None
    then: Node = None
    orelse: Node = None


@dataclass
class Case(Node):
    scrutinee: Node = None
    arms: list = field(default_factory=list)  # list[(pattern, body)]


@dataclass
class Wildcard(Node):
    pass


@dataclass
class BindPat(Node):
    id: str = ""


@dataclass
class Let(Node):
    name: str = ""
    typ: Optional[str] = None
    value: Node = None


@dataclass
class Assign(Node):
    name: str = ""
    value: Node = None
    index: Optional[Node] = None  # if set: name[index] = value


@dataclass
class While(Node):
    cond: Node = None
    body: list = field(default_factory=list)


@dataclass
class For(Node):
    name: str = ""
    iterable: Node = None
    body: list = field(default_factory=list)


@dataclass
class Block(Node):
    stmts: list = field(default_factory=list)


@dataclass
class FnDef(Node):
    name: str = ""
    params: list = field(default_factory=list)  # list[(name, type)]
    ret: str = "u"
    effects: list = field(default_factory=list)
    body: list = field(default_factory=list)


@dataclass
class Lambda(Node):
    params: list = field(default_factory=list)
    ret: str = "u"
    effects: list = field(default_factory=list)
    body: list = field(default_factory=list)


@dataclass
class RecDef(Node):
    name: str = ""
    fields: list = field(default_factory=list)  # list[(name, type)]


@dataclass
class ModuleDecl(Node):
    name: str = ""


@dataclass
class ExportDecl(Node):
    names: list = field(default_factory=list)


@dataclass
class RecordLit(Node):
    name: str = ""
    fields: list = field(default_factory=list)  # list[(str, expr)]


@dataclass
class Program(Node):
    module: Optional[str] = None
    exports: list = field(default_factory=list)
    decls: list = field(default_factory=list)
