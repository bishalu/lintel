# no-silent-config-fallback (ESLint `lintel/no-silent-config-fallback`, Python `LNT001`)

**Why.** A required setting read with a default never fails. When it's missing, the program runs with the wrong
configuration and nothing says so. In one training repo, an unset `MODEL_CHECKPOINT` silently loaded the stock
model, and an omitted `continue_from` silently trained from scratch. Both looked like successful runs.

**Flags.** `process.env.X ?? d`, `process.env.X || d`, `const { X = d } = process.env`; Python `os.getenv("X", d)`,
`os.environ.get("X", d)`, `os.environ.get("X") or d`.

**Instead.** Read config once, through a schema that fails at startup:

```ts
// src/config/settings.ts (the one settingsFiles entry)
export const settings = z.object({ BACKEND_URL: z.string().url(), PORT: z.coerce.number().default(3000) }).parse(process.env);
```
```python
# src/<pkg>/settings.py
class Settings(BaseSettings):
    model_checkpoint: Path          # required: startup fails if unset
    port: int = 8000                    # a genuine default, declared once
```

A genuine default belongs in the schema, not at the call site. Option: `settingsFiles` (ESLint) /
`settings-files` (`[tool.lintel]`) exempts the settings module.
