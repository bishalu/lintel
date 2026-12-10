# Changelog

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
