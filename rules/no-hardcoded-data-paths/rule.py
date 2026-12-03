import ast
import re

CODE = "LNT004"
SUFFIXES = (".py",)
EXEMPT_OPTION = "settings-files"
MACHINE_PATH = re.compile(r"^(?:/home/[^/]+|/root/|/mnt/[a-z]|/Users/[^/]+|~/|[A-Za-z]:[\\/])")
MESSAGE = ("Machine-specific path {path!r} only works on one disk layout. Join it onto a schema-validated "
           "setting such as `settings.data_root` (which may point at C:, D: or E:).")


def _short(value: str) -> str:
    return value if len(value) <= 60 else value[:57] + "..."


def check(source: str, path: str, tree: ast.Module):
    skip = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            skip.add(id(node.value))  # docstrings and bare string statements
        elif isinstance(node, ast.JoinedStr):
            skip.update(id(v) for v in node.values)
            head = node.values[0] if node.values else None
            if isinstance(head, ast.Constant) and isinstance(head.value, str) and MACHINE_PATH.match(head.value):
                yield node.lineno, node.col_offset + 1, MESSAGE.format(path=_short(head.value))
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip
                and MACHINE_PATH.match(node.value)):
            yield node.lineno, node.col_offset + 1, MESSAGE.format(path=_short(node.value))
