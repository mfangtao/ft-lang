"""FT bytecode opcodes (stack machine). Integer codes for fast dispatch."""

# stack: push/pop values
LOAD_CONST = 1
LOAD_NAME = 2
STORE_NAME = 3
LOAD_INDEX = 4
STORE_INDEX = 5
LOAD_FIELD = 6
BINOP = 7
UNOP = 8
CALL = 9
MAKE_LIST = 10
MAKE_MAP = 11
MAKE_REC = 12
MAKE_LAMBDA = 13
JUMP = 14
JUMP_IF_FALSE = 15
JUMP_IF_TRUE = 16
RETURN = 17
POP = 18
DUP = 19
ITER_NEW = 20
ITER_NEXT = 21
ITER_POP = 22
BUILD_FN = 23
