import ast
import re

CODE = "LNT002"
SUFFIXES = (".py", ".sh", ".bash")
MESSAGE = ("Import path patched by hand, so the script only runs from one directory or launcher. "
           "Make the code an installed package (`uv pip install -e .` or `uv run`) and run it as `python -m pkg.module`.")
SHELL_PYTHONPATH = re.compile(r"(?:^|[\s;&|(])(?:export\s+)?PYTHONPATH=")


def _python(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and ast.unparse(node.func) in {"sys.path.insert", "sys.path.append", "sys.path.extend"}:
            yield node.lineno, node.col_offset + 1, MESSAGE
        elif isinstance(node, ast.AugAssign) and ast.unparse(node.target) == "sys.path":
            yield node.lineno, node.col_offset + 1, MESSAGE
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if (isinstance(t, ast.Subscript) and ast.unparse(t.value) in {"os.environ", "environ"}
                        and isinstance(t.slice, ast.Constant) and t.slice.value == "PYTHONPATH"):
                    yield node.lineno, node.col_offset + 1, MESSAGE


def _shell(source):
    for lineno, line in enumerate(source.splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        match = SHELL_PYTHONPATH.search(line)
        if match:
            yield lineno, match.start() + 1, MESSAGE


def check(source: str, path: str, tree: ast.Module | None):
    return _python(tree) if tree is not None else _shell(source)
