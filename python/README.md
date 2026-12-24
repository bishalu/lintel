# lintel/python

lintel is a git submodule at `.lint-config/`, pinned to a tag. Python and shell rules run on Ruff and ast-grep; the
scripts here are stdlib-only and run with `python3 -I`.

| File | Use from a repo |
|---|---|
| `ruff-base.toml` | `ruff.toml`: `extend = ".lint-config/python/ruff-base.toml"` |
| `pyrightconfig.base.json` | `pyrightconfig.json`: `{ "extends": ".lint-config/python/pyrightconfig.base.json" }` (strict) |
| `../rules/*/*.yml` (ast-grep) | `sgconfig.yml` (below), then `ast-grep scan --error=unused-suppression` |
| `baseline_guard.py` | `python3 -I .lint-config/python/baseline_guard.py` (commit) and `... --pre-push` (push): fails when a change grows a baseline, adds a suppression, or edits lint config without the owner |
| `doc_check.py` | `python3 -I .lint-config/python/doc_check.py`: dead links and anchors, CLAUDE.md, AGENTS.md budget |
| `shell_coverage.py` | `python3 -I .lint-config/python/shell_coverage.py`: every shell script is one ast-grep scans |
| `../gate/`, `../claude/` | the shared gate: `scripts/check` is `gate/stub-check`, and `lintel.toml` configures it ([The gate](#the-gate)) |

## The gate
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
   on changed Python files, the [file baseline](#file-baseline), [shell coverage](#shell-scripts), the
   [doc check](#doc-check), and the repo's steps.

The push tier judges every pushed ref from its oldest new commit by ancestry, not date. A push that mixes commits from
before the gate (no `scripts/check`) with gated ones is refused, naming the two-step push; a ref with no gated commit
gets the secret scan only. A tip that pins another lintel than this checkout runs is refused with the command to push
it from its own worktree. The engine requires the installed hooks to match [`gate/hooks/`](../gate/hooks) byte for
byte, and `--install` replaces only hooks it recognizes as the gate's.

### The judge
`gate/judge --commit COMMIT` (with `LINTEL_REPO` naming a lintel checkout that holds the pinned objects) judges COMMIT
against all of its parents and exits 0, 1 (refused) or 2 (could not judge; fails closed). Later stubs depend on this
contract, so it only grows compatibly. It runs `baseline_guard.py --commit`, [the owner paths](#owner-paths), and
checks that the stub and the vendored guard equal the copies in the lintel COMMIT pins, so a pin bump that changes the
guard must re-vendor it in the same commit (`./scripts/check --sync-guard`). A pin bump must name a published lintel
release (a `v*` tag on the `.gitmodules` URL, read with `git ls-remote`); when that URL cannot be reached it warns and
does not fail. The stub extracts the judging lintel from the submodule's objects into `$GIT_COMMON_DIR/lintel-judges/`
and runs it before anything from the new pin, so a pin bump is judged by the lintel the owner already approved. A
base pin from v0.2.x has no judge; the stub runs its `baseline_guard.py`, which owner-gates the bump itself, and the
same published-release check.

### lintel.toml
Read with [`gate_config.py`](gate_config.py), whose docstring is the schema. Unknown keys and wrong types fail and name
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
when_exists = "package.json"

[gate.commands.heavy]                         # ./scripts/check --heavy [args]
run = ["bash", "scripts/gate/heavy.sh"]
```

Steps run in the temporary tree with `WT`, `BASE`, `HEAD`, `ROOT`, `LINTEL`, `GATE_TIER` and `CHANGED` (the changed
paths, one per line) set. A failing step shows its last 30 lines and the command to rerun it.

### Owner paths
[`owner_paths.py`](owner_paths.py) owner-gates `scripts/gate/`, `.lintel-baseline.json`, `.shellcheckrc`,
`.gitleaks.toml` and `.gitleaksignore`, plus each `owner_paths` entry in `lintel.toml` (read from the commit and its
parents). `baseline_guard.py` already owner-gates lint config, `lintel.toml`, `scripts/check`, `.claude/`,
`.gitmodules` and the pin. Each commit is judged on what it changed itself ([`judged.py`](judged.py)), so a clean
merge of main needs no owner, while taking back a stale copy, deleting a gate file through unrelated history, or
putting a directory where main changed a gate file does.

### File baseline
[`file_baseline.py`](file_baseline.py) holds lintel's ast-grep findings (and shellcheck warnings, when
`file_baseline.shellcheck` is on) per file and rule to `.lintel-baseline.json`, and, given a commit's parents, to the
most any parent had while under the baseline, so a fixed finding cannot come back. Fewer findings pass and print the
`prune` command.

### Repo guard rules
A repo's own agent rule goes in a second PreToolUse hook, `.claude/hooks/guard_local.py`, which imports the vendored
guard for `simple_commands(command)` (every simple command of a line, including `bash -c`, `eval` and `env -S`
strings) and `deny(reason)`. Its tests run as a configured step.

### Hooks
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

### Upgrading lintel
The pin is `.lint-config`, and it must be a clean checkout of the commit the index pins (`git submodule update --init
.lint-config`). To upgrade, the owner checks out a published release there, runs `./scripts/check --sync-guard`,
stages `.lint-config` with the vendored files, and commits with `LINTEL_OWNER=1`. The judge is the old pin's, so a
missing old commit in `.lint-config`'s objects fails and names `git -C .lint-config fetch origin`.

### Migrating a repo
1. First commit: characterization tests that pass on the repo's current gate.
2. Owner commit (`LINTEL_OWNER=1`): bump `.lint-config` to the release, copy `gate/stub-check` to `scripts/check`
   and `claude/guard_bash.py` to `.claude/hooks/guard_bash.py` (`./scripts/check --sync-guard` does both once the
   pin is bumped), add `lintel.toml`, and delete the helpers lintel now ships.
3. Each clone: `./scripts/check --install`. A clone on the pre-commit framework first runs `pre-commit uninstall` (the
   owner: the agent guard refuses it), then `./scripts/check --install`. Until then the framework's hook still calls
   `scripts/check`, which works.

## ast-grep rules
A repo keeps its own `sgconfig.yml`:

```yaml
ruleDirs:
  - .lint-config/rules
languageGlobs:
  bash: [check]      # basenames of extensionless shell scripts, see #shell-scripts
```

Get ast-grep from the lockfile (`@ast-grep/cli` 0.51.3 as an npm devDependency) or, in a Python-only repo, with
`uvx --from ast-grep-cli==0.51.3 ast-grep`. `--error=unused-suppression` fails any `ast-grep-ignore` that no longer
suppresses anything, so the baseline only shrinks.

`model-id-registry` is a warning until the repo has a models registry. Then the repo runs
`ast-grep scan --error=model-id-registry`, and the registry file's first line is
`# ast-grep-ignore: model-id-registry  reason=models registry; until=YYYY-MM-DD` followed by a blank line. Calling
the `claude` CLI is never flagged; only model-ID literals are.

## Shell scripts
ast-grep picks a file's language by name, not by shebang. A script without a `.sh` suffix is scanned only when its
file name is listed under `languageGlobs.bash`. `shell_coverage.py` fails on any tracked extensionless file with a
shell shebang that the list misses: rename it to `<name>.sh`, or have the owner add the name (it is lint config).

## Baselines
- Repos made from repo-template start with no baselines, so there is nothing to adopt.
- Adopting lintel in an existing repo is one commit by the repo owner: `npx eslint . --suppress-all`,
  `ruff check --add-noqa=reason=baseline`, `# ast-grep-ignore: <id>  reason=baseline` on each existing ast-grep
  finding, then `LINTEL_OWNER=1 git commit`. `RUF100`, ESLint's `reportUnusedDisableDirectives` and
  `ast-grep scan --error=unused-suppression` then fail on any suppression that is no longer needed.
- After fixes: `npx eslint . --prune-suppressions`; delete the comments the tools report as unused.
- `baseline_guard.py` keeps `eslint-suppressions.json` shrinking: per file and rule counts may not rise, deleting it
  fails (restore it with `git checkout HEAD -- <path>`), and creating one needs `LINTEL_OWNER=1`.
  A new violation is fixed, not baselined.

## Suppressions
Every new or edited suppression comment (`noqa` in any case, `ruff: ignore`, `type: ignore`, `pyright: ignore` or a
`pyright: report...=` override, `eslint-disable*`,
`@ts-ignore`, `@ts-expect-error`, `@ts-nocheck`, `ast-grep-ignore`) in a source file, including extensionless shell
scripts, needs the repo owner's approval (`LINTEL_OWNER=1`) and a reason and a last valid day:
- Ruff: `# noqa: E501  reason=generated table; until=2027-01-01`
- Pyright: `# pyright: ignore[reportReturnType]  reason=...; until=...` (prefer it to a blanket `type: ignore`)
- ESLint: `// eslint-disable-next-line no-console -- CLI output; until=2027-01-01` (ESLint needs the `--`)
- TypeScript: `// @ts-expect-error -- upstream type is wrong; until=2027-01-01`
- ast-grep: `# ast-grep-ignore: anchored-process-match  reason=...; until=...`

Comments are compared per file by their text, so moving one within a file is fine; changing its rule, reason or date
is a new comment. A comment without a reason and a date fails even with approval,
except `reason=baseline` from the adoption commit. Once `until=` has passed the commit fails, wherever the comment is:
fix the code and delete the suppression, or the owner extends the date. Instead of suppressing, fix the code; if the
rule is wrong, fix it in lintel.

## Lint config
A change to `ruff.toml`, `.ruff.toml`, `eslint.config.*`, `pyrightconfig.json`, `.dependency-cruiser.*`,
`.importlinter`, `knip.json`, `sgconfig.yml`, `vite.config.*`, `vitest.config.*`, `.pre-commit-config.yaml`,
`.gitmodules`, the `.lint-config` pin (upgrading lintel), `scripts/check` (the gate) or anything under `.claude/`
needs `LINTEL_OWNER=1`, tightening included. `tsconfig*.json` needs it when a strict flag is turned off or
`include`, `exclude`, `files` or `extends` changes; `pyproject.toml` when `[tool.ruff]`, `[tool.pyright]`,
`[tool.importlinter]`, `[tool.lintel]`, `[tool.vulture]` or `[tool.pytest]` changes; `package.json` when a `scripts`
entry changes, since those are the gate's steps (dependency edits stay open). Instead, fix the code, or fix the rule
in lintel.

## Owner approval
`LINTEL_OWNER=1` is the repo owner's switch, set by hand in their own terminal; agents never set it (repo-template's
Claude Code hook refuses any command that names it). It allows a baseline creation (adoption), a new suppression in
the required format, and a lint-config change, and the guard prints each thing it allowed. The pre-push stage
re-checks each pushed commit that no remote has yet, against its parent (`baseline_guard.py --pre-push`), so a
commit made with `--no-verify` is caught, and an owner-approved commit is pushed with `LINTEL_OWNER=1 git push`.
A merge is judged only on its own edits and conflict resolutions, while it is committed (`MERGE_HEAD`) and when
pushed. A parent brought in a change to a file when its copy differs from the merge base's. A file is not the
merge's change when it equals the copy of every parent that brought in a change to it, or git's own clean merge of
the two parents. Suppression comments and baseline counts may reach what git's merge keeps: per comment or entry,
the count of a parent that changed it, else the merge base's. So merging the owner's approved changes from main
needs nothing, and a suppression, baseline growth or lint-config edit made in the merge itself still does. So does
taking back a stale parent's copy over the owner's change, or deleting the gate in a merge of unrelated history. A
parent that no remote has yet is checked as a pushed commit of its own. The gate's pre-push hook passes every pushed
ref, and each is judged.
The guard stops accidental and drive-by changes, not deliberate local subversion: crafted refs, merge drivers or
hand-written merge state can get past it, as can anyone who skips hooks, so those are not treated as guard bugs.

## Git errors
The guard judges only what git shows it, so any git failure stops it with exit 2 and the failing command, instead of
being read as "no change". A quiet "no match" or "no such ref" counts as an answer only when git printed no error with
it, and an `error:` line git prints fails the guard even when git exits 0 (as `git grep` does for a file it cannot
read). Fix what git reports and rerun. For a push, the usual cause is a remote tip this clone does not have: run `git
fetch`, then push again. A merge in a shallow clone with no merge base needs `git fetch --unshallow`, and judging a
merge needs git 2.38 or later (`git merge-tree --write-tree`). Source files are read as text whatever `.gitattributes`
says, so a `-diff` attribute cannot hide a suppression.

## Doc check
`doc_check.py` fails on a relative Markdown link or `#anchor` that points nowhere, a CLAUDE.md that is not exactly
`@AGENTS.md` (Claude Code reads only CLAUDE.md), and an AGENTS.md over 100 lines (it is a map; rules live in checks).

## Dead code
`uvx vulture src tests --min-confidence 80` (JS repos: `npx knip`).

## Banned APIs
- `os.getenv`, `os.environ.get`, `os.environ.setdefault`: read settings through the one settings module
  (pydantic-settings), which is exempt as `**/settings.py`. A repo whose settings live elsewhere adds its own
  `per-file-ignores` line. See [no-silent-config-fallback](../rules/no-silent-config-fallback/README.md).
- `sys.path`: run as an installed package (`uv run`, `python -m`). See
  [no-sys-path-hacks](../rules/no-sys-path-hacks/README.md).
- `google.generativeai`: deprecated Gemini SDK. Use `from google import genai` (google-genai).
- `asyncio.get_event_loop`: deprecated outside a running loop. Use `asyncio.run(...)` / `asyncio.get_running_loop()`.

## Size caps
Caps sit near the p99 of ordinary code across six audited repos; existing outliers are baselined rather than setting
the cap just above them. JS/TS: 1000 lines per file, 150 lines per function, complexity 25 (`base/index.js`).
Python: `C901` max-complexity 25, `PLR0915` max-statements 80 (Ruff does not count the final `return`). Changing a cap
is a version bump.
