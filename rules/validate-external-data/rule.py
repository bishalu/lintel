import ast

CODE = "LNT005"
SUFFIXES = (".py",)
VALIDATORS = {"model_validate", "model_validate_json", "validate_python", "validate_json", "parse_obj", "parse_raw", "parse"}
MESSAGE = ("External data is used without validation, so a shape change fails far from its cause. "
           "Pass it straight into a schema at the entry point: `Config.model_validate(json.loads(text))` "
           "or `TypeAdapter(list[Row]).validate_python(resp.json())`.")


def _is_external_read(node: ast.Call) -> bool:
    if ast.unparse(node.func) in {"json.loads", "json.load"}:
        # json.loads(json.dumps(x)) deep-copies internal data; it is not external input.
        is_clone = bool(node.args) and isinstance(node.args[0], ast.Call) and ast.unparse(node.args[0].func) == "json.dumps"
        return not is_clone
    return isinstance(node.func, ast.Attribute) and node.func.attr == "json" and not node.args and not node.keywords


def check(source: str, path: str, tree: ast.Module):
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and _is_external_read(node)):
            continue
        child, parent = node, parents.get(id(node))
        while isinstance(parent, ast.Await):
            child, parent = parent, parents.get(id(parent))
        validated = (isinstance(parent, ast.Call) and parent.args and parent.args[0] is child
                     and isinstance(parent.func, ast.Attribute) and parent.func.attr in VALIDATORS)
        if not validated:
            yield node.lineno, node.col_offset + 1, MESSAGE
