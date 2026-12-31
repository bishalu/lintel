# no-silent-config-fallback (ESLint `lintel/no-silent-config-fallback`, Ruff `TID251`, ast-grep `no-silent-config-fallback`)

**Why.** `CHECKPOINT = os.getenv("CHECKPOINT_PATH", "experiments/run_x/checkpoints/best.pt")` never fails. With the
variable unset, a benchmark quietly ran on an old run's checkpoint and the results looked fine.

**Flags (JS).** A default for an environment variable, outside `settingsFiles`:

- `process.env.X ?? d`, `process.env.X || d`, `process.env.X ??= d`, `process.env.X ||= d`
- `process.env.X ? process.env.X : d`, `!process.env.X ? d : process.env.X`
- `const { X = d } = process.env`
- the same on a `const` that holds the variable: `const port = process.env.PORT; listen(port || 3000)`, or
  `const { PORT } = process.env; listen(PORT || 3000)`

It sees through TypeScript casts, `?.`, string methods (`process.env.X?.trim() || d`), `Number(...)`, `parseInt(...)`,
`parseFloat(...)`, `String(...)` and unary `+`, and through another name for the object: `globalThis.process.env`,
`const env = process.env`, `const { env } = process`, `import { env } from 'node:process'`. A chain such as
`process.env.A ?? process.env.B ?? d` is one finding.

Not flagged, because no default gets in:

- a plain read: `process.env.X`
- another variable, `undefined` or `null` as the other value: `process.env.A ?? process.env.B`
- a condition: `process.env.CI ? 'a' : 'b'`, `if (process.env.CI || local)`, `Boolean(process.env.CI || local)`,
  `(process.env.CI || local) && go()`
- a statement whose value nobody uses: `process.env.X || fail('X is not set')`

**Flags (Python).** Outside `settings.py`:

- Ruff's banned-api list in `python/ruff-base.toml`: any `os.getenv`, `os.environ.get` or `os.environ.setdefault` (also
  `from os import getenv`).
- ast-grep: the same default written as a conditional, `os.environ["X"] if "X" in os.environ else d`, also with
  `not in`, and with a conversion such as `int(os.environ["X"])`.

`os.environ["X"]` (fails when unset) is allowed, and so is `None` or another `os.environ["Y"]` after the `else`.

**Instead.** Read config once, through a schema that fails at startup:

```ts
// src/config/settings.ts (the one settingsFiles entry)
export const settings = z.object({ BACKEND_URL: z.string().url(), PORT: z.coerce.number().default(3000) }).parse(process.env);
```
```python
# src/<pkg>/settings.py
class Settings(BaseSettings):
    checkpoint_path: Path   # required: startup fails if unset
    port: int = 8000        # a genuine default, declared once
```

A repo whose settings module is not named `settings.py` adds its own Ruff line,
`[lint.per-file-ignores] "src/pkg/config.py" = ["TID251"]`, and puts a file-level
`ast-grep-ignore: no-silent-config-fallback` with a `reason=` in that file. ESLint option: `settingsFiles`.

**Stricter.** This rule allows a plain read anywhere. To ban every `process.env` outside the settings module, add
`n/no-process-env` from [eslint-plugin-n](https://github.com/eslint-community/eslint-plugin-n).

**Known limits.**

- JS, not seen: `import.meta.env`, a parameter default (`function f({ X = d } = process.env)`), a `let`, a second step
  (`const a = process.env.X; const b = a; b || d`), and comparisons such as
  `process.env.X !== undefined ? process.env.X : d`.
- JS: `const env = import.meta.env; process.env.A ?? env.B` is flagged, although `import.meta.env.B` is not.
- JS: `const x = process.env.X ?? fail('X is not set')` is flagged although it is loud: the rule cannot know that the
  call throws. Write `if (!process.env.X) fail(...)`.
- Python, not seen: `try: x = os.environ["X"]` with `except KeyError: x = d`, an `if` statement that does the same,
  `{**defaults, **os.environ}`, a comparison such as `os.environ["X"] == "1" if "X" in os.environ else False`, and
  `os.environ` under another name.
