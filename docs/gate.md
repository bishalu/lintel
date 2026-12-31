# The gate

The gate is the check that runs when you commit and again when you push. This page is the reference: what runs, how to
set it up, and what it can't stop. For the short version, see the [README](../README.md).

## What it stops
It stops the mistakes a coding agent, or a tired person, makes without meaning to: code the lint rules refuse, a secret
in a commit, a new suppression comment, a loosened lint config, or a commit that skipped the hooks. A commit made with
`--no-verify` is judged when it is pushed: the secret scan and the owner checks read each pushed commit, and the file
checks read the result of the push.

## What it does not stop
Someone who wants to get around it can. The hooks live on your machine, and the agent guard reads a command as it is
typed, so it doesn't see:

- a flag held in a variable (`f=--no-verify; git commit $f`)
- a git alias
- a command that `find -exec` runs
- a hook deleted after a `cd` into `.git`
- a commit made through GitHub's API

A test holds this list to what the guard really does (`DOCUMENTED_LIMITS` in
[`claude/test_guard_bash.py`](../claude/test_guard_bash.py)). To enforce the checks for everyone, run them in CI as well,
and protect the main branch.

A clean `git merge` runs no commit check either. Its result is checked when you push.

## Set up a project
You need Python 3.11, git 2.38 and [uv](https://docs.astral.sh/uv/). Start with your work committed and pushed, and run
these in your own terminal, from the top of the project. An agent can't do it for you: these files decide what the gate
accepts, so they need the owner.

1. Add lintel at a release. Skip this if you already did it for the lint rules.

   ```sh
   git submodule add https://github.com/bishalu/lintel .lint-config
   git -C .lint-config checkout v0.4.0
   ```

2. Add the gate's files. If you already have a `.claude/settings.json`, add the hook to it by hand instead.

   ```sh
   mkdir -p scripts .claude/hooks
   cp .lint-config/gate/stub-check scripts/check
   cp .lint-config/claude/guard_bash.py .claude/hooks/guard_bash.py

   cat > lintel.toml <<'EOF'
   [gate]
   docs = ".lint-config/docs/gate.md"   # where a refusal sends the reader
   file_baseline = {}                   # lintel's Python and shell rules
   link = ["node_modules"]              # so that the steps below find your packages

   [[gate.step]]
   name = "eslint"
   run = ["npx", "--no-install", "eslint", "src"]
   when_exists = "package.json"
   EOF

   cat > sgconfig.yml <<'EOF'
   ruleDirs:
     - .lint-config/rules
   languageGlobs:
     bash: [check]            # shell scripts whose names don't end in .sh
   EOF

   cat > .claude/settings.json <<'EOF'
   {
     "hooks": {
       "PreToolUse": [
         {
           "matcher": "Bash",
           "hooks": [
             { "type": "command", "command": "python3 -I \"$CLAUDE_PROJECT_DIR/.claude/hooks/guard_bash.py\"" }
           ]
         }
       ]
     }
   }
   EOF
   ```

3. Commit them, then turn the gate on. Everyone who clones the project runs `./scripts/check --install` once.

   ```sh
   git add .gitmodules .lint-config lintel.toml sgconfig.yml scripts/check .claude
   git commit -m "Add the lintel gate"
   ./scripts/check --install
   ```

4. Push. `LINTEL_OWNER=1` is how you, the owner, approve a change to the gate.

   ```sh
   LINTEL_OWNER=1 git push
   ```

From here every commit is checked. Add your type check and your tests as more [steps](#linteltoml). If the project
already breaks some rules, see [Baselines](../python/README.md#baselines).

## How it is built
From v0.3.0 lintel ships the whole commit and push gate, so a fix to it is written and reviewed once and reaches each
repo through an owner-approved pin bump. A repo carries only:
- `scripts/check`: the stub, byte-identical to [`gate/stub-check`](../gate/stub-check);
- `lintel.toml`: which checks run, its steps and commands, added owner paths ([below](#linteltoml));
- `.claude/hooks/guard_bash.py`: the agent guard, byte-identical to [`claude/guard_bash.py`](../claude/guard_bash.py);
- its own step scripts (by convention under `scripts/gate/`, an owner path) and any repo guard rules.

`./scripts/check` runs the commit tier on the staged snapshot; the pre-push hook runs `./scripts/check --pre-push`
with git's refs on stdin (with none, it falls back to the pre-commit framework's `PRE_COMMIT_FROM_REF` and
`PRE_COMMIT_TO_REF`). `./scripts/check --install` writes the hooks, the vendored guard and stub, fetches the pinned
tools and runs the repo's install steps; `--sync-guard` rewrites only the vendored files; `--<name>` runs a
`[gate.commands]` entry.

The gate runs on Linux and macOS, under the bash 3.2 that a Mac comes with. It needs Python 3.11, git 2.38 and
[uv](https://docs.astral.sh/uv/), and names whichever is missing or too old. `--install` downloads gitleaks and checks
it against a pinned checksum, or copies the one on PATH when that is the pinned version. A check that could not run
counts as a failure.

What runs, in order:
1. The stub finds lintel: the checkout's `.lint-config` if it is a clean checkout of the pinned commit, else, in a
   linked worktree whose own submodule is empty, the main worktree's when that is a clean checkout of the same commit.
   Anything else fails and names `git submodule update --init .lint-config`. `--install` runs that command itself when
   `.lint-config` is missing or empty and there is no such main worktree's lintel, and never touches one that holds
   files.
2. The stub runs [the judge](#the-judge) from the lintel the base commit pinned: HEAD in the commit tier, each pushed
   commit's parent in the push tier.
3. The stub hands over to the pinned lintel's engine, [`gate/check`](../gate/check), which reads `lintel.toml` from
   the judged commit (the staged snapshot, or each pushed tip), never the working tree, so an unstaged edit cannot
   turn a check off. In a temporary tree under git's common dir it runs gitleaks on what is committed or pushed, Ruff
   on changed Python files, the [file baseline](#file-baseline) if it is on, [shell
   coverage](../python/README.md#shell-scripts), the [doc check](../python/README.md#doc-check), and the repo's steps.

Two things run only when the repo asks for them:
- lintel's shell and Python rules (ast-grep) need `file_baseline` in `lintel.toml`. Without it the gate prints `not run:
  lintel's shell and Python rules (ast-grep)`.
- ESLint, with lintel's rules for TypeScript and React, runs only as a [step](#linteltoml) the repo configures. The gate
  does not know whether a repo wants it, so it says nothing when there is no such step.

The linters use the settings in the commit, never an untracked file in the checkout. When the commit has no Ruff config at
its root (`ruff.toml`, `.ruff.toml`, or a `pyproject.toml` with `[tool.ruff]`), Ruff uses lintel's base. A config in a
subdirectory still applies there. shellcheck uses the nearest `.shellcheckrc` in the commit.

The first commit of a repo or an orphan branch has no parent, so every file in it counts as new, for the secret scan, the
file checks and the steps. The owner checks run on it when it is pushed.

The push tier judges every pushed ref from its oldest new commit by ancestry, not date. A push that mixes commits from
before the gate (no `scripts/check`) with gated ones is refused, naming the two-step push; a ref with no gated commit
gets the secret scan only. A tip that pins another lintel than this checkout runs is refused with the command to push
it from its own worktree. The engine requires the installed hooks to match [`gate/hooks/`](../gate/hooks) byte for
byte, and `--install` replaces only hooks it recognizes as the gate's.

## The judge
`gate/judge --commit COMMIT` (with `LINTEL_REPO` naming a lintel checkout that holds the pinned objects) judges COMMIT
against all of its parents and exits 0, 1 (refused) or 2 (could not judge; fails closed). Later stubs depend on this
contract, so it only grows compatibly. It runs `baseline_guard.py --commit`, [the owner paths](#owner-paths), and
checks that the stub and the vendored guard equal the copies in the lintel COMMIT pins, so a pin bump that changes the
guard must re-vendor it in the same commit (`./scripts/check --sync-guard`). A pin bump must name a published lintel
release: a `vMAJOR.MINOR.PATCH` tag at the `.gitmodules` URL, read with `git ls-remote`. When that URL cannot be reached
the pin is refused (exit 2). A pin that a parent already holds is not checked again, so ordinary commits need no network.
The URL has to be a full one, or an absolute path: a relative one is refused, because it can name a clone beside the repo,
whose local tags would then count. The check trusts whatever full URL is there; changing `.gitmodules` needs the owner.
The stub extracts the judging lintel from the submodule's objects into `$GIT_COMMON_DIR/lintel-judges/`
and runs it before anything from the new pin, so a pin bump is judged by the lintel the owner already approved. A
base pin from v0.2.x has no judge; the stub runs its `baseline_guard.py`, which owner-gates the bump itself, and the
same published-release check.

## lintel.toml
Read with [`gate_config.py`](../python/gate_config.py), whose docstring is the schema. Unknown keys and wrong types fail and name
the key. Nothing in it can remove a built-in owner path or the baseline guard. With no `lintel.toml` the defaults run
and the gate says so.

```toml
[gate]
docs = "AGENTS.md#when-a-check-blocks-you"   # where messages point; the agent guard reads it too
owner_paths = ["requirements-light.txt"]      # added to the built-ins
commit_tree = "worktree"                      # or "export": the staged files only (no repo steps need the tree)
link = ["node_modules", ".venv"]              # checkout paths linked into the temporary tree
gitleaks_inline_allow = false                 # honor `gitleaks:allow` comments
doc_check = "tree"                            # "tree", "changed" or "off"
file_baseline = { shellcheck = true, skip = ["eval/fixture/"] }

[[gate.step]]
name = "eslint"
run = ["npm", "run", "-s", "lint"]
tiers = ["commit", "push"]
when_exists = "package.json"                  # run only when this path is in the tree
when_changed = ["src/"]                       # run only when one of these, or a path under it, changed

[gate.commands.heavy]                         # ./scripts/check --heavy [args]
run = ["bash", "scripts/gate/heavy.sh"]
```

Steps run in the temporary tree with `WT`, `BASE`, `HEAD`, `ROOT`, `LINTEL`, `GATE_TIER` and `CHANGED` set. A failing step
shows its last 30 lines and the command to rerun it. A step of the tier that does not run gets one line, `not run: <name>:
<reason>`.

`CHANGED` has every changed path except the `.lint-config` pin, one per line. A deleted file is listed, and so are both
names of a renamed one, so a step that opens these files has to check that they exist. A name that holds a newline takes
two lines; `git diff -z --name-only --no-renames "$BASE" "$HEAD"` gives exact names. `when_changed` compares whole names,
and `.lint-config` can be one of its entries. `CHANGED` is an environment variable, which Linux caps at 128 KB, so a step
cannot start when one change touches a few thousand files.

## Owner paths
[`owner_paths.py`](../python/owner_paths.py) owner-gates `scripts/gate/`, `.lintel-baseline.json`, `.shellcheckrc`,
`.gitleaks.toml` and `.gitleaksignore`, plus each `owner_paths` entry in `lintel.toml` (read from the commit and its
parents). `baseline_guard.py` already owner-gates lint config, `lintel.toml`, `scripts/check`, `.claude/`,
`.gitmodules` and the pin. Each commit is judged on what it changed itself ([`judged.py`](../python/judged.py)), so a clean
merge of main needs no owner, while taking back a stale copy, deleting a gate file through unrelated history, or
putting a directory where main changed a gate file does.

## File baseline
[`file_baseline.py`](../python/file_baseline.py) holds lintel's ast-grep findings (and shellcheck warnings, when
`file_baseline.shellcheck` is on) per file and rule to `.lintel-baseline.json`, and, given a commit's parents, to the
most any parent had while under the baseline, so a fixed finding cannot come back. It is off unless `lintel.toml` has
`file_baseline` (`file_baseline = {}` is enough, with an [`sgconfig.yml`](../python/README.md#ast-grep-rules)). Fewer
findings pass and print the `prune` command.

## Repo guard rules
A repo's own agent rule goes in a second PreToolUse hook, `.claude/hooks/guard_local.py`, which imports the vendored
guard for `simple_commands(command)` (every simple command of a line, including `bash -c`, `eval` and `env -S`
strings) and `deny(reason)`. Its tests run as a configured step.

## Hooks
`./scripts/check --install` writes [`gate/hooks/pre-commit`](../gate/hooks/pre-commit) and
[`gate/hooks/pre-push`](../gate/hooks/pre-push) into `.git/hooks`, which every worktree shares. A checkout whose HEAD
has no `scripts/check` commits ungated; a deleted or non-executable `scripts/check` on a gated branch blocks the
commit (`git checkout HEAD -- scripts/check`). A pushed commit that removes `scripts/check` (a revert of the adoption, say) is still
judged, and turning the gate off needs the owner. A push from an ungated checkout refuses a tip that has the gate (push it
from a worktree of that branch) and scans the rest for secrets. An older `scripts/check` that names
`PRE_COMMIT_TO_REF` runs once per pushed ref, with that ref both in `PRE_COMMIT_*` (for pre-commit-framework gates) and
on stdin (for v0.2-era gates). The gate fails until the installed hooks match the pinned lintel's and `core.hooksPath`
is unset. Every branch of a clone shares the hooks, so when a release changes them (see the changelog), branches that pin
another release are refused until they merge the bump. Do not run `--install` from such a branch: it puts the old hooks
back and blocks the others.

## Upgrading lintel
The pin is `.lint-config`, and it must be a clean checkout of the commit the index pins (`git submodule update --init
.lint-config`). To upgrade, the owner checks out a published release there, runs `./scripts/check --sync-guard`,
stages `.lint-config` with the vendored files, and commits with `LINTEL_OWNER=1`. The judge is the old pin's, so a
missing old commit in `.lint-config`'s objects fails and names `git -C .lint-config fetch origin`.

## Migrating a repo
1. First commit: characterization tests that pass on the repo's current gate.
2. Owner commit (`LINTEL_OWNER=1`): bump `.lint-config` to the release, copy `gate/stub-check` to `scripts/check`
   and `claude/guard_bash.py` to `.claude/hooks/guard_bash.py` (`./scripts/check --sync-guard` does both once the
   pin is bumped), add `lintel.toml`, and delete the helpers lintel now ships.
3. Each clone: `./scripts/check --install`. A clone on the pre-commit framework first runs `pre-commit uninstall` (the
   owner: the agent guard refuses it), then `./scripts/check --install`. Until then the framework's hook still calls
   `scripts/check`, which works.
