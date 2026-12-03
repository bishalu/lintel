import ast
import re

CODE = "LNT003"
SUFFIXES = (".py",)
SEVERITY = "warn"
EXEMPT_OPTION = "registry-files"
MODEL_ID = re.compile(r"^(?:(?:us|eu|apac|global)\.)?(?:anthropic\.)?claude-[a-z0-9.-]*\d|^gemini-\d|^gpt-\d|^o\d-(?:mini|pro)")
MESSAGE = ("Model ID {id!r} is hardcoded at a call site, so switching models means hunting literals. "
           "Add it to the models registry (API and Claude CLI backends both live there) and import it by role.")


def check(source: str, path: str, tree: ast.Module):
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and MODEL_ID.match(node.value):
            yield node.lineno, node.col_offset + 1, MESSAGE.format(id=node.value)
