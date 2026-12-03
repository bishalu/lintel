# no-silent-config-fallback (ESLint `lintel/no-silent-config-fallback`, Ruff `TID251`)

**Why.** `CHECKPOINT = os.getenv("CHECKPOINT_PATH", "experiments/run_x/checkpoints/best.pt")` never fails. With the
variable unset, a benchmark quietly ran on an old run's checkpoint and the results looked fine.

**Flags.** `process.env.X ?? d`, `process.env.X || d`, `const { X = d } = process.env`. Python: any
`os.getenv`, `os.environ.get` or `os.environ.setdefault` (also `from os import getenv`) outside `settings.py`, via
Ruff's banned-api list in `python/ruff-base.toml`. `os.environ["X"]` (fails when unset) is allowed.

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
