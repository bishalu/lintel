import shlex

CODE = "LNT006"
SUFFIXES = (".sh", ".bash")
MESSAGE = ("`{cmd} -f {pattern}` matches any command line containing that text, including editors, tails "
           "and this script, so it kills or counts the wrong processes. Anchor the full invocation "
           "(`{cmd} -f '^python -m pkg.train'`) or track the job with a PID file (`{cmd} -F run/job.pid`).")


def _check_line(line: str):
    try:
        tokens = shlex.split(line, comments=True)
    except ValueError:
        return
    for i, tok in enumerate(tokens):
        cmd = tok.removeprefix("$(").removeprefix("`")
        if cmd not in ("pgrep", "pkill"):
            continue
        letters = ""
        for arg in tokens[i + 1:]:
            if arg.startswith("-") and len(arg) > 1:
                letters += arg[1:]
                continue
            pattern = arg.rstrip(")`;")
            if "f" in letters and not pattern.startswith(("^", "$")):
                yield cmd, pattern
            break


def check(source: str, path: str, tree: None):
    for lineno, line in enumerate(source.splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        for cmd, pattern in _check_line(line):
            yield lineno, line.find(cmd) + 1, MESSAGE.format(cmd=cmd, pattern=pattern)
