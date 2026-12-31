# anchored-process-match (ast-grep `anchored-process-match`, shell)

**Why.** A launcher checked `pgrep -f worker` before starting its worker. The pattern also matched an editor open
on `worker.sh` and a `tail -f` of its log, so the check reported the worker running when it was not, and
`pkill -f train` in the same script killed unrelated processes.

**Flags.** `pgrep`/`pkill` with `-f` (including clusters like `-af`, `-fc`, and `--full`) whose first pattern argument
is a literal that does not start with `^`. A full path (`/usr/bin/pkill`) counts, and so does running it through
`sudo`, `doas`, `nohup`, `exec`, `command`, `env`, `nice`, `setsid`, `time` or `timeout`. The value of an option
(`alice` in `-u alice`) is not taken for the pattern. Patterns held in variables (`"$PATTERN"`) and comments are not
checked.

**Instead.** Anchor the full invocation, `pgrep -f '^python -m app.train'`, or better, write a PID file at launch
and use `pkill -F run/train.pid` or `kill "$(cat run/train.pid)"`.

`pkill -f "[w]orker"` is flagged too. The brackets stop it from matching its own shell, but it still matches an editor
open on `worker.sh`.

**Known limits.** Not seen: a call behind any other command (`ssh host pkill -f x`, `xargs`), and one inside a string
(`bash -c "pkill -f x"`). A pattern that starts with `^` counts as anchored, even one that then matches anything
(`^.*worker`). `sudo grep pkill -f patterns.txt` is flagged although it only searches for the word.
