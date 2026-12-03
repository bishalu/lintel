# parse-error (LNT000)

**Why:** lintel-check parses each Python file once and runs every rule on that tree. A file Python 3 can't parse
(Python 2 syntax, a NUL byte, a half-finished edit) gets no checking at all, so lintel fails closed instead of skipping it.

**Flags:** any `.py` file that `ast.parse` rejects. A UTF-8 BOM or a `# coding:` line is fine; the file is read as bytes.

**Instead:** fix the syntax. If the file is not Python 3 source on purpose (a vendored Py2 script, a template),
add it to `[tool.lintel] exclude`. It is never baselined: a file nothing can check would hide every other rule.

**Options:** none. It always reports at error level.
