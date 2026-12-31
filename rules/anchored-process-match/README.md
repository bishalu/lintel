# anchored-process-match (ast-grep `anchored-process-match`, shell)

**Why.** A launcher checked `pgrep -f worker` before starting its worker. The pattern also matched an editor open
on `worker.sh` and a `tail -f` of its log, so the check reported the worker running when it was not, and
`pkill -f train` in the same script killed unrelated processes.

**Flags.** `pgrep`/`pkill` with `-f` (including clusters like `-af`, `-fc`, and `--full`) whose first pattern
argument is a literal that does not start with `^`. The value of an option (`alice` in `-u alice`) is not taken for the
pattern. Patterns held in variables (`"$PATTERN"`) and comments are not checked.

**Instead.** Anchor the full invocation, `pgrep -f '^python -m app.train'`, or better, write a PID file at launch
and use `pkill -F run/train.pid` or `kill "$(cat run/train.pid)"`.
