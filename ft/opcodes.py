"""FT bytecode opcodes (stack machine)."""
from __future__ import annotations

# opcode tuples: (op, arg)

# stack: push/pop values
LOAD_CONST = "LOAD_CONST"    # const index
LOAD_NAME = "LOAD_NAME"      # name index
STORE_NAME = "STORE_NAME"    # name index
LOAD_GLOBAL = "LOAD_GLOBAL"
STORE_GLOBAL = "STORE_GLOBAL"
LOAD_INDEX = "LOAD_INDEX"
STORE_INDEX = "STORE_INDEX"
LOAD_FIELD = "LOAD_FIELD"    # name index
BINOP = "BINOP"              # op string
UNOP = "UNOP"
CALL = "CALL"                # argc
MAKE_LIST = "MAKE_LIST"      # n
MAKE_MAP = "MAKE_MAP"        # n pairs
MAKE_REC = "MAKE_REC"        # name_idx, n
MAKE_LAMBDA = "MAKE_LAMBDA"  # fn proto index
JUMP = "JUMP"                # abs pc
JUMP_IF_FALSE = "JUMP_IF_FALSE"
JUMP_IF_TRUE = "JUMP_IF_TRUE"
RETURN = "RETURN"
POP = "POP"
DUP = "DUP"
ITER_NEW = "ITER_NEW"
ITER_NEXT = "ITER_NEXT"      # jump if done
ITER_POP = "ITER_POP"        # drop innermost iterator (break out of for-each)
GET_ITER_TOP = "GET_ITER_TOP"  # peek iter current
BUILD_FN = "BUILD_FN"        # proto index (named function)
