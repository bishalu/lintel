# one-logger (ESLint `lintel/one-logger`; Python uses Ruff `T20`)

**Why.** `console.*` and `print()` bypass levels, structure and redaction, and they're how debug output gets shipped.

**Flags.** `console.<anything>`, and `console` put in a variable or destructured (`const { warn } = console`). The same
for `console` reached through `globalThis`, `window`, `self` or `global`, and behind a TypeScript cast. A `console` or
`window` that the file declares or imports itself is not flagged.

**Why not `no-console`.** ESLint's own rule sees `console.log(...)` only. This rule also catches
`const { warn } = console` and `globalThis.console.log(...)`, its message names the fix (the project logger), and a repo
that sets its own `no-console` options, such as `allow: ['error']`, does not loosen it.

**Instead.** Import the project logger (`src/lib/log.ts` / `logging.getLogger(__name__)`). Option: `loggerFiles`
exempts the logger module itself. CLIs whose job is printing to stdout put that output behind one `output.ts` /
`console.py` module listed in `loggerFiles` / per-file-ignores.

**Known limits.** `console` passed as an argument, assigned to an existing variable or used as a parameter default
(`(log = console) => ...`) is not flagged, and neither is `const { console: c } = window`.
