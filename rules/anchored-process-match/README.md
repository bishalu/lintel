# anchored-process-match (shell `LNT006`)

**Why.** `pgrep -f mem_watchdog` / `pkill -f train` match *any* command line containing the word: your editor,
a `tail -f` of the log, the checking script itself. Liveness checks report false positives, and `pkill` kills
the wrong process.

**Flags.** `pgrep`/`pkill` with `-f` (including clusters like `-af`, `-fc`) whose literal pattern doesn't start
with `^`. Patterns held in variables (`"$PATTERN"`) and comment lines are not checked.

**Instead.** Anchor the full invocation, `pgrep -f '^python -m app.train'`, or better, write a PID file at
launch and use `pkill -F run/train.pid` / `kill "$(cat run/train.pid)"`.

This rule doesn't restrict backgrounding jobs (`nohup`, `&`): that's still an open question (see CANDIDATES.md).
