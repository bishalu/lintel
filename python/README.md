# lintel/python

| File | Use from a repo |
|---|---|
| `ruff-base.toml` | `ruff.toml`: `extend = ".lint-config/python/ruff-base.toml"` |
| `pyrightconfig.base.json` | `pyrightconfig.json`: `{ "extends": ".lint-config/python/pyrightconfig.base.json" }` (strict) |
| `lintel_check.py` | `python3 .lint-config/python/lintel_check.py` (custom rules LNT001–LNT006, shrink-only baseline) |
| `baseline_guard.py` | `python3 .lint-config/python/baseline_guard.py`: fails if any baseline grew vs `HEAD` (any stack) |

lintel is added as a git submodule at `.lint-config/`, pinned to a tag.

## Baselines
- Repos made from repo-template start with empty baselines, so there is nothing to adopt.
- Adopting lintel in an existing repo is one commit, made by the repo owner with `LINTEL_ADOPT=1`:
  `npx eslint . --suppress-all`, `ruff check --add-noqa`, `lintel_check.py --write-baseline`, then
  `LINTEL_ADOPT=1 git commit`. `RUF100` then fails on any `noqa` that is no longer needed.
- After fixes: `lintel_check.py --prune-baseline` and `npx eslint . --prune-suppressions` (neither raises counts).
- `baseline_guard.py` makes "only shrinks" hold against `HEAD`: `eslint-suppressions.json` and `lintel-baseline.json`
  counts may not rise, neither file may be deleted or created (except with `LINTEL_ADOPT=1`), and changed source
  files may not gain suppression comments (`noqa`, `type: ignore`, `pyright: ignore`, `eslint-disable`, `@ts-*`).
  Agents never set `LINTEL_ADOPT`; a new violation is fixed, not baselined.

## Config loosening
`baseline_guard.py` also fails when a commit loosens lint config, because that silences checks with no suppression
comment to review. It compares against `HEAD`:
- `[tool.lintel]` / `lintel.toml`: new `exclude`, `settings-files` or `registry-files` entries; a lower severity.
- Ruff (`ruff.toml`, `[tool.ruff]`): new `ignore` / `exclude` / `per-file-ignores` entries, dropped `select`
  entries, raised caps (`max-complexity`, `max-statements`, ...).
- Pyright: leaving `strict`, or a `report*` level lowered. `tsconfig.json`: a strict flag turned off.
- import-linter: a contract dropped or `ignore_imports` grown. knip: new `ignore*` entries.
- `eslint.config.*`, `.dependency-cruiser.*`: an added line with `'off'`, `'warn'`, `ignores:` or `pathNot:`.

Tightening always passes. Instead of loosening, fix the code, or fix the rule in lintel if it is wrong. A deliberate
loosening is the repo owner's call: `LINTEL_LOOSEN=1 git commit`. Agents never set it.

## Dead code
`uvx vulture src tests --min-confidence 80` (JS repos: `npx knip`).

## Banned APIs
- `google.generativeai`: deprecated Gemini SDK. Use `from google import genai` (google-genai).
- `asyncio.get_event_loop`: deprecated outside a running loop. Use `asyncio.run(...)` / `asyncio.get_running_loop()`.

## Size caps
`C901` max-complexity 25 and `PLR0915` max-statements 100 are **placeholders** in v0.1.x. v0.2.0 sets them just
above the worst function measured in the audit.
