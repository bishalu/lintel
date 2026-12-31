# no-silent-config-fallback (ESLint `lintel/no-silent-config-fallback`, Ruff `TID251`)

**Why.** `CHECKPOINT = os.getenv("CHECKPOINT_PATH", "experiments/run_x/checkpoints/best.pt")` never fails. With the
variable unset, a benchmark quietly ran on an old run's checkpoint and the results looked fine.

**Flags (JS).** A default for an environment variable, outside `settingsFiles`:

- `process.env.X ?? d`, `process.env.X || d`, `process.env.X ??= d`, `process.env.X ||= d`
- `process.env.X ? process.env.X : d`
- `const { X = d } = process.env`

It sees through TypeScript casts, `?.`, string methods (`process.env.X?.trim() || d`), `Number(...)`, `parseInt(...)`,
`parseFloat(...)` and `String(...)`, and through another name for the object: `const env = process.env`,
`const { env } = process`, `import { env } from 'node:process'`.

Not flagged: a plain read (`process.env.X`), a condition (`process.env.CI ? 'a' : 'b'`, `if (process.env.CI || local)`),
and `undefined` or `null` as the other value, because the missing value stays missing.

**Flags (Python).** Any `os.getenv`, `os.environ.get` or `os.environ.setdefault` (also `from os import getenv`) outside
`settings.py`, via Ruff's banned-api list in `python/ruff-base.toml`. `os.environ["X"]` (fails when unset) is allowed.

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
`[lint.per-file-ignores] "src/pkg/config.py" = ["TID251"]`. ESLint option: `settingsFiles`.

**Stricter.** This rule allows a plain read anywhere. To ban every `process.env` outside the settings module, add
`n/no-process-env` from [eslint-plugin-n](https://github.com/eslint-community/eslint-plugin-n).

**Known limits.**

- Not seen: `import.meta.env`, a parameter default (`function f({ X = d } = process.env)`), a `let` alias, and
  comparisons such as `process.env.X !== undefined ? process.env.X : d`.
- `process.env.X ?? fail('X is not set')` is flagged although it is loud: the rule cannot know that the call throws.
