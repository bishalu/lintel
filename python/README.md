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
How the gate works, its settings and its limits: [docs/gate.md](../docs/gate.md). The headings below stay because
released versions link to them.

### The judge
Now in [docs/gate.md](../docs/gate.md#the-judge).

### lintel.toml
Now in [docs/gate.md](../docs/gate.md#linteltoml).

### Owner paths
Now in [docs/gate.md](../docs/gate.md#owner-paths).

### File baseline
Now in [docs/gate.md](../docs/gate.md#file-baseline).

### Repo guard rules
Now in [docs/gate.md](../docs/gate.md#repo-guard-rules).

### Hooks
Now in [docs/gate.md](../docs/gate.md#hooks).

### Upgrading lintel
Now in [docs/gate.md](../docs/gate.md#upgrading-lintel).

### Migrating a repo
Now in [docs/gate.md](../docs/gate.md#migrating-a-repo).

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
