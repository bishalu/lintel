# one-logger (ESLint `lintel/one-logger`; Python uses Ruff `T20`)

**Why.** `console.*` and `print()` bypass levels, structure and redaction, and they're how debug output gets shipped.

**Instead.** Import the project logger (`src/lib/log.ts` / `logging.getLogger(__name__)`). Option: `loggerFiles`
exempts the logger module itself. CLIs whose job is printing to stdout put that output behind one `output.ts` /
`console.py` module listed in `loggerFiles` / per-file-ignores.
