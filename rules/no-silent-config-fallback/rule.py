import ast

CODE = "LNT001"
SUFFIXES = (".py",)
EXEMPT_OPTION = "settings-files"
ENV_GETTERS = {"os.getenv", "getenv", "os.environ.get", "environ.get"}
ENVIRON = {"os.environ", "environ"}
MESSAGE = ("Env var read with a silent fallback: a missing value quietly runs with the wrong config "
           "(e.g. a stock checkpoint instead of yours). Read it through the Settings schema "
           "(pydantic-settings), and put any genuine default there.")


def _is_env_read(node: ast.AST) -> bool:
    if isinstance(node, ast.Call):
        return ast.unparse(node.func) in ENV_GETTERS
    return isinstance(node, ast.Subscript) and ast.unparse(node.value) in ENVIRON


def check(source: str, path: str, tree: ast.Module):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _is_env_read(node):
            if len(node.args) >= 2 or any(k.arg == "default" for k in node.keywords):
                yield node.lineno, node.col_offset + 1, MESSAGE
        elif isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or) and _is_env_read(node.values[0]):
            yield node.lineno, node.col_offset + 1, MESSAGE
