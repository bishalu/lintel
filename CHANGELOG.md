# Changelog

## 0.2.3 - 2026-12-10

- `baseline_guard.py` fails closed on any git error. Before, a failing git command was read as empty output, so a
  failed merge-base made a merge look like unrelated history, a failed diff or grep looked like no change, and a
  push whose remote tip was not in the clone checked no commits. Each passed. Now the guard prints the failing
  command and exits 2 ([Git errors](python/README.md#git-errors)). A push whose remote tip is missing says to run
  `git fetch`.
- The guard reads files from a ref's tree listing, so a submodule (such as the `.lint-config` pin) is never read
  as a file.
- Docs links in rules and Ruff messages point at v0.2.3.

## 0.2.2

- The baseline guard is merge-aware: a merge is judged only on its own edits and conflict resolutions.

## 0.2.1

- Neutral wording in public files.

## 0.2.0

- `/correct` backbone, Ruff and ast-grep rules, and the owner-approved gate.
