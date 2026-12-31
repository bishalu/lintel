# Changelog

## 0.5.0 - 2026-12-30

This release moves to ESLint 10, because ESLint 9 is no longer supported. The gate and lintel's own rules are the same
as in 0.4.0, so a repo that has to stay on ESLint 9 can stay on that release.

- It needs ESLint 10, `typescript-eslint` 8.61 or later, and Node 22.22.3, 24.16 or 26.3 and later in each line.
- It is tested with TypeScript 6.0. `typescript-eslint` does not support 6.1 or later yet.
- The React config needs `eslint-plugin-react-hooks` 7.1 or later.
- The Astro config needs `eslint-plugin-astro` 3 or later. That turns on `astro/no-exports-from-components` and
  `astro/no-prerender-export-outside-pages`, and turns off `astro/valid-compile`.
- CI fails if a package does not support the Node version it runs on, and a test checks that the versions under test are
  ones `package.json` allows.

To upgrade, move the pin and run `npm install -D ./.lint-config eslint@10 typescript-eslint`. Then check that your other
ESLint plugins support ESLint 10.

## 0.4.0 - 2026-12-30

**If you use the gate on a Mac, upgrade.** Under the bash 3.2 that macOS comes with, the v0.3 gate could crash after the
secret scan, skip every later check and still let the commit through. A newer bash first on `PATH`, such as Homebrew's,
avoids it.

### The gate
- It runs under bash 3.2, on Linux and macOS, Intel and Arm. `--install` downloads gitleaks for each of them against a
  pinned checksum.
- A run that ends before its last line fails, whatever its exit code was.
- A new lintel pin that cannot be confirmed as a published release is refused. Before, it only warned, and on a Mac
  without `timeout` it never checked. The old pin's judge judges the bump to this release, so this applies from the bump
  after it.
- That check now needs a full URL or an absolute path, and a `vMAJOR.MINOR.PATCH` tag.
- Files it used to pass over are now checked: a link replaced by a file, and a name with a quote, tab, backslash or
  newline in it.
- The first commit of a repo or an orphan branch is scanned for secrets, linted and run through your steps.
- Only settings in the commit count. Before, Ruff and shellcheck could pick up an untracked file in the checkout. A repo
  with no Ruff config at its root now gets lintel's base rules.
- `CHANGED` and `when_changed` include deleted files and both names of a renamed one. A step that opens these files has
  to check that they exist.
- It names each step it did not run and why, and says so when the ast-grep rules are off.
- `--install` always puts gitleaks where the pre-push hook looks for it.
- It says in one line which tool is missing or too old: Python 3.11, git 2.38 or uvx. uvx is now always needed.
- `scripts/check` changed: run `./scripts/check --sync-guard` with the bump. It copies the agent guard too,
  which had a small fix. The hooks did not change.

### Rules that may report something new
Baselines cannot grow, so fix these, or have the owner add a dated suppression.
- `validate-external-data`: `Date.parse`, `URL.parse` and the `parse` of `path`, `url`, `querystring` and `qs` no longer
  count as validation. `.then(JSON.parse)`, `window.JSON.parse` and `res['json']()` are seen. In Python, `from json import
  load` or `loads` is flagged (write `import json`), and so is a statement that validates `raw` and also uses it raw.
- `no-silent-config-fallback`: sees a default behind a cast, `?.`, a string method, `Number()` or `parseInt()`, and
  `const env = process.env`, `X ? X : d`, `??=` and `||=`. It follows a `const` one step: `const port = process.env.PORT`,
  then `port || 3000`. A new ast-grep rule flags `os.environ["X"] if "X" in os.environ else d` in Python.
- `model-id-registry`: flags `o1`, `o3`, `o4`, `chatgpt-*`, `gpt-oss-*` and IDs with a vendor or gateway in front.
- `one-logger`: flags `console` reached through `globalThis`, `window`, `self` or `global`, or behind a cast.
- `anchored-process-match`: sees `/usr/bin/pkill`, and `pkill` behind `sudo`, `nohup` and similar.
- `no-hardcoded-data-paths`: flags `/Volumes/<name>/`.
- `no-sys-path-hacks`: flags `PYTHONPATH` set through `os.environ.update` or an `env={...}` argument.

### Rules that no longer report good code
A suppression may now be unused, or a baseline count too high. Delete the comment, or prune the baseline.
- `validate-external-data`: a value typed `unknown`, a variable that only goes to a schema, a cast or `.catch()` before
  the schema, and a Python variable that the next statement validates.
- `validate-external-data`: Valibot and TypeBox, and validation in the next `.then(...)`.
- `no-silent-config-fallback`: `||` used only as a condition, and `undefined`, `null` or another variable as the other
  value. A chain is one finding.
- `no-timer-ordering`: another object's `setTimeout`, such as `server.setTimeout(120000)`.
- `no-hardcoded-data-paths`: `/home/x` with nothing after the name, which may be a web route, `/home/:id/...`,
  and strings that only look like a Windows drive, such as `x:\\d+`. A lower-case drive now needs two path parts.
- `model-id-registry`: a string that only starts like a model ID, such as `gpt-5-column`.
- `one-logger`: a `console` or `window` that the file declares itself.
- `anchored-process-match`: `-u alice` before an anchored pattern.

`deploy-bundle-contents` was a recipe and never a rule, so it moved to
[docs/recipes](docs/recipes/deploy-bundle-contents.md).

### The project
- [Setup steps](docs/gate.md#set-up-a-project) for a project that has no gate yet. A test runs them as written.
- The Astro config also refuses `any`, `x!` and bare `@ts-` comments in frontmatter. It does not read `<script>` blocks.
- CI runs every check on Linux and macOS.
- MIT license.
- The gate's reference is now [docs/gate.md](docs/gate.md), which also lists what the gate cannot stop. A test holds
  that list to what the agent guard does.
- `python/run_tests.py` runs each test in its own process and several at once (`--jobs`, `--shard I/N`), and fails when
  it finds no tests. `LINTEL_TESTS_REQUIRE_TOOLS=1` makes a missing tool a failure.

## 0.3.1 - 2026-12-23

- `./scripts/check --install` fetches lintel when `.lint-config` is empty, as it is in a fresh clone or linked
  worktree (one whose main worktree has a clean lintel at the pin still uses that). Before, git answered for the parent
  repo there, so the stub skipped the fetch and refused. It never touches a `.lint-config` that holds files.
- The pre-push hook gives an older `scripts/check` that names `PRE_COMMIT_TO_REF` each pushed ref on stdin as well as
  in `PRE_COMMIT_*`. Before, a v0.2-era gate, which reads stdin, fell back to HEAD, so pushing another branch checked
  the wrong commits. The hook body changed: rerun `./scripts/check --install` in each clone, from a branch that pins
  v0.3.1. Branches there that still pin v0.3.0 are then refused until they merge the bump; running `--install` from
  one of them puts the v0.3.0 hooks back and blocks the others.
- The agent guard reads the directory of `npm --prefix DIR` (and `npm -C DIR`), so `npm --prefix DIR run check` is
  denied while `LINTEL_OWNER` is inherited.
- A bump from a v0.2.x pin must name a published release too. v0.2.x has no judge to check it, so the stub does.
- Docs links in rules and Ruff messages point at v0.3.1.

## 0.3.0 - 2026-12-13

- **The shared gate.** lintel now ships the commit and push gate that repos carried as copies
  ([The gate](python/README.md#the-gate)): the stub every repo carries as `scripts/check` (`gate/stub-check`), the
  engine (`gate/check`), the owner-check judge (`gate/judge`), the hook bodies (`gate/hooks/`) and the agent guard
  (`claude/guard_bash.py`). A repo keeps `lintel.toml`, the vendored guard and its own steps.
- The judge runs from the lintel the base commit pinned, so a pin bump is judged by the lintel the owner already
  approved. Its command line (`gate/judge --commit COMMIT`) is a contract later stubs rely on. It checks that the stub
  and the vendored guard equal the pinned lintel's copies, and that a pin bump names a published release (a `v*` tag
  on the `.gitmodules` URL; offline it warns and does not fail).
- `python/judged.py`: one implementation of what a commit changed itself, used by `baseline_guard.py`, the owner-path
  check and the engine. A merge that puts a directory where a parent changed a file (git moves the file aside to
  `NAME~PARENT`) is now judged as the merge's own change; before, `baseline_guard.py` read it as git's clean merge.
- `baseline_guard.py --commit COMMIT` judges a commit against all of its parents. `lintel.toml` is lint config.
- `python/owner_paths.py`: `scripts/gate/`, `.lintel-baseline.json`, `.shellcheckrc`, `.gitleaks.toml` and
  `.gitleaksignore`, plus a repo's `owner_paths`, need `LINTEL_OWNER=1`, merge-aware. A repo cannot drop a built-in.
- `python/gate_config.py`: the `lintel.toml` schema, strict for the engine and tolerant (owner paths only) for the
  judge, and the step runner.
- `python/file_baseline.py`: `.lintel-baseline.json` for ast-grep findings, with shellcheck as an option, skip
  prefixes, several parents and the parent ratchet (a fixed finding may not come back). Fewer findings pass and print
  the prune command.
- `doc_check.py --rev REV FILE...` checks only the given Markdown files, read from a commit.
  `shell_coverage.py --rev REV` reads a commit.
- The agent guard reads each wrapper's own options, understands `env -S` / `--split-string` (a split string is checked
  as the command it runs, a variable it expands is refused, and a `LINTEL_OWNER` it spells across quotes is caught),
  reads `sudo -a/-c` and `xargs --process-slot-var` values, denies `npm run check` while `LINTEL_OWNER` is inherited,
  points its messages at `lintel.toml`'s `[gate] docs`, and exposes `simple_commands` and `deny` for repo guard rules.
- Tests: `python/run_tests.py` runs `python/` and `claude/`, and fails a run that leaves anything in `TMPDIR`.
- Docs links in rules and Ruff messages point at v0.3.0.

## 0.2.3 - 2026-12-10

- `baseline_guard.py` fails closed on any git error. Before, a failing git command was read as empty output, so a
  failed merge-base made a merge look like unrelated history, a failed diff or grep looked like no change, and a push
  whose remote tip was not in the clone checked no commits. Each passed. Now the guard prints the failing command and
  exits 2 ([Git errors](python/README.md#git-errors)). A push whose remote tip is missing says to run `git fetch`. A
  quiet non-zero answer (merge-base, grep, rev-parse) counts only when git printed no error with it, and an `error:`
  line fails the guard even at exit 0 (git runs under `LC_ALL=C`, so the prefix is never translated) (`git grep`
  reports a file it cannot read that way; `git diff` reports one it cannot stat as deleted, which is checked too). A
  merge with no merge base in a shallow clone fails closed and says to run `git fetch --unshallow`, instead of being
  judged as unrelated history. Judging a merge needs git 2.38 or later, and the error says so.
- The guard no longer misses a change git hides or decorates. Source files (scripts without a suffix too) are diffed
  and searched as text whatever `.gitattributes` says, so a `-diff` or `binary` attribute hides neither a new nor an
  expired suppression (other files, such as large binaries, are not read as text). Diffs ignore textconv drivers, and
  submodule settings (`diff.ignoreSubmodules`, `diff.submodule`, `ignore = all` in `.gitmodules`, `submodule.recurse`)
  neither hide a lintel pin bump (an untracked file inside the submodule is not a bump) nor make the expiry search
  read lintel's own files. git output is decoded by hand, so a lone carriage return cannot split a line and a file
  name that is not UTF-8 still names its file, and a symlink is read as its target path, as git stores it. Renaming a
  script keeps its suppressions judged as before. Paths git quotes or ends with a tab (a space, tab, quote or
  backslash in the name) are read correctly. `color.*` set to `always` and pathspec environment variables no longer
  change what git prints. The diff is read hunk by hunk, counting each side's lines (so context lines git adds are
  handled), and split only on newlines, so a line of content cannot pose as a header or split into two. Conflicted
  merge paths are read NUL-separated, so a quoted name is still judged. The empty tree comes from the repository's own
  hash, so SHA-256 repositories work. A push pre-commit runs in its all-files mode (a root commit; it sets only
  `PRE_COMMIT_LOCAL_BRANCH`) judges the pushed branch, not HEAD.
- Docs links in rules and Ruff messages point at v0.2.3.

## 0.2.2

- The baseline guard is merge-aware: a merge is judged only on its own edits and conflict resolutions.

## 0.2.1

- Neutral wording in public files.

## 0.2.0

- `/correct` backbone, Ruff and ast-grep rules, and the owner-approved gate.
