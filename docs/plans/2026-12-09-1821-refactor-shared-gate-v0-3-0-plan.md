---
title: Shared repo gate in lintel v0.3.0 - Plan
type: refactor
date: 2026-12-09
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Shared repo gate in lintel v0.3.0 - Plan

## Goal Capsule

- **Objective:** a fix to the commit and push gate is written and reviewed once, and every gated repo ends up running it. Once a repo has migrated, it never carries a divergent copy of the gate again.
- **Means:** move the shared gate (engine, merge judging, hooks, agent guard) into lintel v0.3.0, consumed through the existing `.lint-config` submodule pin. Each repo keeps a fixed `scripts/check` stub, a `lintel.toml` config and its own steps (KTD1, KTD4). A fix reaches a repo through an owner-approved pin bump (R2).
- **Authority:** the owner's approval model (R4 to R7) outranks convenience; where this plan and the owner disagree, the owner decides. Drift resolutions follow Appendix A (R11) unless the owner overrules a row.
- **Stop conditions:** stop and ask the owner in any of these cases:
  - a migration would weaken a check a repo has today without an Appendix A row saying so;
  - an agent-sandbox or milestone flow cannot run the migrated gate (System-Wide Impact and Risks);
  - Q1, Q2 or Q6 is still unanswered when its unit starts.
- **Execution profile:** one lintel release, then one PR per repo in the order shown under Sequencing. Each repo PR adds characterization tests in its first commit, before any gate code changes.
- **Who finishes:** implementation agents open each PR; the owner approves and merges, and makes every `LINTEL_OWNER=1` commit.

---

## Product Contract

### Summary

lintel v0.3.0 ships the gate that seven repos now carry as hand-copied scripts:
- the commit and push tiers;
- merge judging;
- owner-path checks;
- gitleaks staging;
- hook install and bodies;
- the linked-worktree lintel fallback;
- the agent's Bash guard.

After migration, a repo holds only these:
- a fixed stub `scripts/check`, which also runs the owner checks from the already-approved lintel;
- a `lintel.toml` naming its checks, test tiers, extra owner paths and repo steps;
- a vendored copy of the guard, which the gate proves byte-identical to the pinned one;
- its own step scripts.

Repos move over one PR at a time, each starting with characterization tests of the gate it has today.

### Problem Frame

Seven repos carry copies of the same gate code: agent-skill-stack, repo-template, skills-rnd, fingerprinting, portfolio, vibeset-video and ramio. All pin lintel v0.2.2 (`25579ce`).

Each fix is ported by hand, and the copies have drifted. On main today there are about twenty behavioral differences (Appendix A), several of them security-relevant:
- a hook that lets a deleted gate through;
- a push range picked by commit date instead of ancestry;
- three separate implementations of the merge-judging rule.

While a fix is being ported, some repos are protected and others are not, and nobody can tell which without diffing seven trees.

### Requirements

**Sharing**
- R1. Each behavior in the shared column of Appendix B has exactly one implementation, in lintel. After migration a repo holds only five gate files: the stub `scripts/check`, `lintel.toml`, the vendored guard, its own step scripts, and any repo-specific guard rules.
- R2. A gate fix reaches a repo through one owner-approved pin bump of `.lint-config`. When the guard changed, the same commit re-vendors it (KTD4). No hand edits to repo copies.
- R3. `lintel.toml` can express everything that differs per repo today:
  - which checks run;
  - test suites per tier;
  - added owner paths;
  - repo-specific steps and commands;
  - checkout paths to link into the temporary tree (dependency and build directories);
  - the docs anchor errors point at;
  - the gitleaks inline-allow policy;
  - the commit-tier tree mode.

**Owner approval**
- R4. A change to any of the following needs `LINTEL_OWNER=1`, as it does today for the files lintel already covers: `lintel.toml`, `scripts/check`, anything under `.claude/`, `.gitmodules`, the `.lint-config` pin, or any owner path.
- R5. A pin bump is judged by the lintel that the commit's parent pinned, started by code the owner already approved, never by the lintel it bumps to.
- R6. The gate runs lintel code only from a clean checkout of the pinned commit: its own `.lint-config`, or the main worktree's under R10.
- R7. `lintel.toml` can add owner paths and checks. It cannot drop lintel's built-in owner paths or the baseline guard.

**Compatibility**
- R8. The command-line contract stays the same:
  - `./scripts/check` runs the commit tier;
  - `--pre-push` takes git's refs on stdin, falls back to the pre-commit framework's `PRE_COMMIT_FROM_REF` and `PRE_COMMIT_TO_REF`, and tolerates extra arguments;
  - `--install` installs the hooks;
  - repo commands, such as an on-demand test tier, keep working.

  A hook installed before migration must reach the new stub, which then asks for a single reinstall. Hooks installed after migration must keep working on branches that still carry an old full `scripts/check`, in every repo family.
- R9. `.claude/settings.json` keeps pointing at `${CLAUDE_PROJECT_DIR}/.claude/hooks/guard_bash.py`, and that hook works in a checkout whose submodule is not initialized.
- R10. A linked worktree without its own lintel checkout runs the gate with the main worktree's lintel when that copy is a clean checkout of the commit this worktree pins.
- R11. Each drift item in Appendix A resolves to the side its row names. Every behavior change a repo sees is listed in that repo's migration PR.

**Migration**
- R12. One repo per PR. The PR's first commit adds characterization tests that pass on the repo's current gate. The migration commit keeps them passing, except tests flipped by a named Appendix A row.
- R13. The threat model is stated once, in lintel `python/README.md`, and each repo's AGENTS.md links to it instead of restating it.

### Success Criteria

- Outside lintel, no repo carries its own merge-judging code, hook writer, gitleaks wrapper, lintel resolver, push-range logic or command parser. The stub and the vendored guard remain, and the gate fails if either differs from the pinned lintel's copy.
- A fix shaped like repo-template `a6fbf8f` (guard wrapper options) or skills-rnd `e0b5bcf` (ungated pushes, edited lintel copies) becomes one lintel PR plus one pin bump per repo. Each pin-bump PR stays reviewable as a single owner commit.

### Scope Boundaries

- Not in scope: new checks. v0.3.0 moves and unifies what exists. The only new checks are those that keep the owner model whole after the move: R5, R6, and the vendored-guard, stub and hook-body identity checks.
- Not in scope: the milestone supervisor's and agent sandbox's own hooks (`ce_lifecycle_guard.py` and `sandbox_ce_gate.py` in skills-rnd). They solve a different problem and stay where they are.
- Not in scope: the two in-flight ports of skills-rnd `e0b5bcf` and repo-template `a6fbf8f`. This plan reads main. Whichever of those lands first is absorbed by that repo's migration, and v0.3.0 includes both behaviors regardless (Appendix A rows 3, 4 and 8).

#### Deferred to Follow-Up Work

- Rewriting the bash engine in Python (KTD2).
- A check that every owner path has a matching `Edit(...)` deny entry in `.claude/settings.json` (Appendix A row 19). It is cheap, but it is a new check.
- Teaching the milestone driver's `gate_content_hash` to hash gitlink commits (System-Wide Impact and Risks). It belongs in skills-rnd.
- Trimming each repo's characterization tests once lintel's own suite covers the same cases.

### Outstanding Questions

Blocking (the owner answers before the named unit starts):
- Q1 (before U2). Should the config be a standalone `lintel.toml`, or the `[tool.lintel]` table in `pyproject.toml`? baseline_guard already reserves and owner-gates `[tool.lintel]`, but several repos have no `pyproject.toml`. This plan assumes `lintel.toml`.
- Q2 (before U10). Should repo-template, ramio and portfolio leave the pre-commit framework for lintel's own hooks (KTD8)? This plan assumes yes. The owner must run `pre-commit uninstall` and `./scripts/check --install` in each clone, because the guard refuses `pre-commit uninstall` from agents. While Q2 is open, U13 and U14 can still proceed (Sequencing).
- Q6 (before U6). Must a pin name a published lintel release, or is any commit on lintel's `main` enough? A rule satisfied by a local tag only catches accidental pins, because an agent able to commit inside `.lint-config` can tag that commit in the same step. Stopping an agent-made pin requires confirming the commit against lintel's origin (`git ls-remote`). That makes pin-bump commits need network, and every gate fix then needs a release before any repo can take it.

Deferred (decided inside the named unit, with a default):
- Q3 (U6). Commit-tier tree: two repos check a full temporary worktree of the snapshot; two others export only the staged files plus empty stubs for the rest. Default: keep both as a `commit_tree` setting, with `worktree` as the default and required for repos that run JS or `uv` steps.
- Q4 (U6). gitleaks inline allows: some repos honor `gitleaks:allow` for deliberate test fixtures, others ignore it. Default: ignore unless `lintel.toml` opts in.
- Q5 (U3). File baseline shrink: most copies fail a commit until a lower count is pruned; one only prints the prune command. Default: print only. The parent ratchet (Appendix A row 12) already stops a fixed finding from coming back.
- Q7 (U9). Do agent-sandbox clones and the milestone driver's integrate-in-sandbox mode initialize submodules? The answer decides whether the push tier can run inside them (System-Wide Impact and Risks).

---

## Planning Contract

### Key Technical Decisions

- KTD1. **Interface: a config file plus a fixed stub, not a `scripts/check` that sources lintel.**
  - `scripts/check` becomes a stub that every repo carries byte for byte. It does four things: finds lintel (R6, R10), verifies that lintel is clean and at the pin, runs the base-pin judge (KTD5), and then hands off to `gate/check` in lintel.
  - Repo-specific code lives in repo-owned scripts under `scripts/gate/`, which `lintel.toml` names as commands. The engine runs them at fixed points with a fixed environment: the temporary tree, the base and head commits, and the changed files.
  - The sourcing alternative was rejected. Sourced functions reach into engine globals (`WT`, `fail`, `step`), and that coupling is what let the copies drift. With a stub, the engine can change without breaking repos.
  - lintel ships the canonical stub, and the engine fails if a repo's stub differs from the head pin's copy.
- KTD2. **The engine stays bash for v0.3.0, lifted rather than rewritten.**
  - It starts from skills-rnd main's `scripts/check`, the most-fixed copy, which includes `e0b5bcf`.
  - It adds the extras now found only in one private repo's copy: pre-gate push handling, the parent ratchet, and a gitleaks-only scan for ungated pushes.
  - Helpers are stdlib Python run with `python3 -I`, as lintel's scripts are today.
  - A lift keeps behavior traceable to the characterization tests; a rewrite would change everything at once.
- KTD3. **One merge-judging module.**
  - lintel gets one implementation with the semantics of agent-skill-stack's `scripts/gate/judged.py`:
    - a file git moved to `NAME~PARENT` is no clean change;
    - paths are NUL-separated;
    - there is one comparison copy per parent;
    - a git error fails closed.
  - baseline_guard's `Parents` class, the owner-path check and the file baseline all call it.
  - The bash `own_change` copies and the `judged.py` copies are deleted.
  - Today baseline_guard's `git()` returns an empty string on error, so a failed `merge-base` silently becomes the empty tree. That is the fail-open half of Appendix A row 1.
- KTD4. **The guard is vendored and verified, not referenced into the submodule.**
  - lintel owns `claude/guard_bash.py` and its tests. `./scripts/check --install` copies the guard to `.claude/hooks/guard_bash.py`, and so does a `--sync-guard` command for the owner.
  - Both tiers fail when the vendored file differs from `claude/guard_bash.py` at the head pin: the staged pin in the commit tier, each pushed commit's pin in the push tier. This holds whichever lintel runs the comparison, so a pin bump that re-vendors a changed guard passes (R2).
  - Repo-only rules go in a second, repo-owned PreToolUse hook that imports the vendored module's lexer. `settings.json` keeps its guard path (R9), and its tests run as a configured step.
  - Rejected: pointing `settings.json` into `.lint-config/`. The hook runs with `onFailure: block`, so every Bash command would be blocked in a linked worktree, a milestone temporary worktree or a sandbox clone without an initialized submodule.
  - Rejected: a Python shim that imports lintel. It fails the same way, and it would duplicate the lintel resolver.
- KTD5. **The base pin judges, and the stub starts it.**
  - The owner checks run from the lintel commit that the base pins: baseline_guard, the owner-path check, and the vendored-guard, stub and hook-body identity checks. The base is HEAD in the commit tier and each pushed commit's parent in the push tier.
  - Which code runs:
    - The stub, not the head pin's engine, extracts the base pin from the submodule's object store into scratch space, cached by pin. It then runs that pin's fixed entry point `gate/judge` before it execs anything from the head pin. The head pin therefore never decides whether the old judge runs.
    - File rules (the Ruff base and the ast-grep rules) run later, from the head pin's engine.
  - The judge's inputs:
    - It compares the vendored guard, the stub and the hook bodies with the head pin's copies (KTD4), extracted the same way.
    - It reads only the `owner_paths` list from `lintel.toml` and ignores every other key. A bump that adds config keys therefore never fails under the old schema; strict validation is the head engine's job.
    - Its command line (`--base`, `--head`, and `--pre-push` with refs on stdin) is a contract that later stubs depend on, so it never changes incompatibly.
  - A base pin from v0.2.x has no `gate/judge`. In that case the stub runs only that pin's `python/baseline_guard.py`, and every migration commit needs `LINTEL_OWNER=1` anyway, because it changes `scripts/check` and the pin. A base pin at v0.3.0 or later without `gate/judge` fails closed, as does a base pin whose objects are missing; the failure message names the fetch to run.
  - Net effect: a pin bump needs `LINTEL_OWNER=1` as judged by the already-approved lintel (R5).
- KTD6. **Owner paths: built-in plus additive.**
  - The built-in list is `scripts/gate/`, `.lintel-baseline.json`, `.shellcheckrc`, `.gitleaks.toml` and `.gitleaksignore`.
  - `lintel.toml` can add paths but not remove them (R7), following lintel `aeb239a` (a rule that a repo config cannot drop).
  - `lintel.toml` joins baseline_guard's `LINT_CONFIG`.
  - The check is merge-aware through KTD3. agent-skill-stack's current version compares against one base only (Appendix A row 6).
- KTD7. **lintel owns the hook bodies, and they stay small.**
  - The pre-commit hook execs `scripts/check` when the committed or staged tree has the gate. It fails when the file is present but not executable.
  - The pre-push hook execs `scripts/check --pre-push`, passing stdin and arguments through. From a checkout without the gate, it refuses a pushed tip that has one, and runs a gitleaks-only scan of the rest.
  - When the branch's `scripts/check` is an old template-family script rather than the stub, the pre-push hook sets `PRE_COMMIT_FROM_REF` and `PRE_COMMIT_TO_REF` per pushed ref.
  - The bodies contain the literal strings `scripts/check` and `pre-commit`, so every pre-migration `scripts/check` accepts them as installed.
  - The bodies embed no machine paths. They find gitleaks under the common git dir's tools directory at run time. This lets the engine require the installed bodies to match the head pin's `gate/hooks/*` byte for byte (Appendix A row 3).
  - The bodies do not depend on lintel being present, because they run before resolution. Install replaces only hooks it recognizes as the gate's.
- KTD8. **Template-family repos move to lintel's hooks.**
  - repo-template, ramio and portfolio drive the gate through the pre-commit framework. Their tier judges the working tree rather than the staged snapshot. It runs no gitleaks, has no linked-worktree fallback, and handles one pushed ref at a time.
  - After migration they get the same tiers as everyone else. Their full-tree JS and Python steps (eslint, tsc, knip, vitest, `uv run`) become config steps in `commit_tree = "worktree"` mode, with `node_modules` and `.venv` linked in (R3).
  - Their `.pre-commit-config.yaml` keeps its entries pointing at `./scripts/check` until the owner has switched every clone, so an unswitched clone still runs the gate. The engine reads `PRE_COMMIT_*` for exactly this case (R8).
  - Depends on Q2.
- KTD9. **One file-baseline tool.**
  - agent-skill-stack's `baseline.py` (ast-grep plus shellcheck, single base) and the private repos' `ast_grep_baseline.py` (ast-grep only, several bases, with a parent ratchet in one copy) merge into lintel `python/file_baseline.py`.
  - The merged tool keeps shellcheck as a config toggle, several bases through KTD3, and the parent ratchet.
  - Repo-specific skip globs move to config.
- KTD10. **The doc check absorbs `doc_refs.py`.**
  - lintel's `doc_check.py` gains a mode that checks only given Markdown files, reading them from a given commit. The two `scripts/gate/doc_refs.py` copies already wrap `doc_check.py` to do this.
  - agent-skill-stack's `check-doc-refs.py`, a broader check of paths and imports, stays repo-owned.
- KTD11. **The pin bump is the release unit.**
  - Each repo moves from v0.2.2 to v0.3.0 only in its own migration PR, and keeps its copies until then.
  - A gate fix found during migration lands in lintel first, and is hand-ported only to repos not yet migrated. Non-urgent gate fixes wait until migration is done.
- KTD12. **The engine reads configuration only from the judged tree.**
  - `lintel.toml`, `sgconfig.yml`, `ruff.toml` and `.lintel-baseline.json` come from the staged snapshot in the commit tier, and from each pushed commit's own tree in the push tier, never from the working tree.
  - An unstaged edit that turns a check off therefore cannot change the result, and every config change is the commit's own change, which the base-pin judge sees.

### High-Level Technical Design

The call path after migration is below. The stub, `lintel.toml`, the vendored guard, `guard_local.py` and the repo steps are the only gate files left in a repo.

```mermaid
flowchart TB
  H[.git/hooks pre-commit / pre-push<br/>lintel-written, byte-checked] --> S[scripts/check stub<br/>repo, byte-identical to lintel's]
  A[agent Bash call] --> G[.claude/hooks/guard_bash.py<br/>vendored, verified]
  A --> GL[.claude/hooks/guard_local.py<br/>repo rules, optional]
  GL -. imports lexer .-> G
  S --> R{resolve lintel}
  R -->|own .lint-config clean at pin| J
  R -->|linked worktree: main's copy clean at pin| J
  R -->|else| X[fail: submodule update]
  J[base pin's gate/judge<br/>baseline_guard, owner paths, identity checks] -->|pass| E
  J -->|refuse| Y[fail: needs LINTEL_OWNER=1]
  E[head pin's gate/check engine] --> C[lintel.toml<br/>from the judged tree]
  E --> F[file rules<br/>ruff, ast-grep, shellcheck, file baseline, doc check]
  E --> L[gitleaks]
  E --> P[repo steps and suites<br/>scripts/gate/*, named in lintel.toml]
```

How a pin bump is judged (KTD5):

```mermaid
sequenceDiagram
  participant Hook as pre-commit hook
  participant Stub as scripts/check stub
  participant Old as lintel @ HEAD's pin (extracted)
  participant New as lintel @ staged pin
  Hook->>Stub: commit with .lint-config gitlink changed
  Stub->>Stub: staged pin checked out and clean? (R6)
  Stub->>Old: run gate/judge (or baseline_guard if v0.2.x)
  Old->>Old: .lint-config changed: needs LINTEL_OWNER=1. Vendored guard, stub and hooks match the staged pin's copies?
  alt owner approved and identical
    Stub->>New: exec gate/check: file rules, gitleaks, repo steps
  else
    Old-->>Hook: refuse, naming the restore or sync command
  end
```

A directional sketch of `lintel.toml` follows. It is not a schema; U2 owns the real one.

```toml
[gate]
docs = "AGENTS.md#when-a-check-blocks-you"   # where error messages point; the guard reads it too
owner_paths = ["requirements-extra.txt"]        # added to lintel's built-ins
commit_tree = "worktree"                        # or "export" (Q3)
link = ["node_modules", ".venv"]                # checkout paths linked into the temporary tree
gitleaks_inline_allow = false                   # Q4
file_baseline = { shellcheck = true, skip = ["eval/fixture/"] }

[[gate.commit.step]]
name = "eslint"
run = ["npm", "run", "-s", "lint"]
when_exists = "package.json"

[[gate.push.suite]]
name = "repo tests"
run = ["bash", "scripts/gate/tests.sh"]        # gets WT, BASE, HEAD, CHANGED in env
when_changed = ["src/**", "tests/**"]

[gate.commands.slow]                            # ./scripts/check --slow
run = ["bash", "scripts/gate/slow.sh"]
```

### Output Structure

```text
lintel/
  gate/
    check              engine entry (bash), run by the stub after the judge
    judge              fixed-contract owner checks, run from the base pin
    stub-check         canonical scripts/check every repo carries
    hooks/pre-commit   hook bodies written by --install
    hooks/pre-push
  claude/
    guard_bash.py      the agent guard, vendored into repos
    test_guard_bash.py
  python/
    judged.py          merge judging (KTD3)
    owner_paths.py     built-in plus configured owner paths (KTD6)
    file_baseline.py   .lintel-baseline.json tool (KTD9)
    gate_config.py     lintel.toml loader and validator
    baseline_guard.py  now uses judged.py
    doc_check.py       gains a changed-files mode (KTD10)
    test_gate_*.py     engine tests against fixture repos
```

### Assumptions

- No owner was available while this plan was written, so the scoping call-outs are recorded as Outstanding Questions with defaults rather than confirmed.
- Repos keep pinning lintel by gitlink in `.lint-config`, and no repo vendors lintel any other way.
- `python3` 3.11 or later is on every host that runs the gate, as `tomllib` requires. baseline_guard already imports it.
- The threat model does not change: the gate stops accidental and drive-by changes, not deliberate local subversion (R13). KTD5, KTD12 and R6 close cheap paths an agent could reach. They do not try to defeat a determined local user.

### Trade-offs and when not to share

Sharing gains three things: one fix in one place, one test suite, and drift that the gate itself detects. It costs three things:
- **Blast radius.** A lintel bug reaches every repo that bumps. Mitigations: repos bump one at a time in migration order, lintel's engine suite runs in lintel's pre-push, and v0.2.x stays available.
- **Local patching.** A repo can no longer patch its gate in a hurry. Every gate change becomes a lintel release plus a pin bump, both owner-approved.
- **Indirection.** The failing code sits in `.lint-config/`, outside the repo tree. Error messages must name the lintel file and version, as baseline_guard's versioned `DOCS` links already do.

Do not share a piece when any of these holds:
- **The copies differ for a domain reason.** Examples: the private repos' test-tier pytest plugins, which differ by package list, and every repo's push suites and on-demand commands.
- **Only one repo needs it, and the need is not about the gate.** Examples: portfolio's repo-only guard rule and Stop hook, and agent-skill-stack's `check-doc-refs.py`.
- **Sharing would force one policy where repos legitimately differ.** Make it a config knob instead: gitleaks inline allows (Q4), shrink-or-warn on the file baseline (Q5), commit-tree mode (Q3).
- **It is another lifecycle owner's tool.** Examples: the milestone and sandbox hooks.

### Sequencing

```mermaid
flowchart TB
  U1[U1 merge judging] --> U2[U2 config + owner paths]
  U1 --> U3[U3 file baseline]
  U4[U4 doc check mode]
  U5[U5 guard]
  U2 --> U6[U6 judge, engine, hooks, stub]
  U3 --> U6
  U4 --> U6
  U5 --> U6
  U6 --> U7[U7 docs + v0.3.0 tag]
  U7 --> U8[U8 agent-skill-stack] --> U9[U9 skills-rnd]
  U9 --> U10[U10 repo-template] --> U11[U11 ramio] --> U12[U12 portfolio]
  U9 --> U13[U13 fingerprinting] --> U14[U14 vibeset-video]
```

Migration order, and why:
1. agent-skill-stack goes first, as the canary. Its gate is closest to the engine's source, it already has a 520-line end-to-end suite (`scripts/check_test.py`), and it is public, so problems are easy to discuss.
2. skills-rnd is second. It is the engine's source and has the largest existing suite. It also hosts the milestone and sandbox code, so the flow risks are checked here before any other repo depends on them.
3. Two branches follow, in either order; each lands one PR at a time:
   - **Template family:** repo-template, then ramio, then portfolio. repo-template sets the pattern (KTD8), and this branch waits on Q2.
   - **The other two private repos:** fingerprinting, then vibeset-video. The second is a superset of the first, so it moves last. This branch does not depend on Q2.

---

## Implementation Units

| U-ID | Title | Key files | Depends on |
|---|---|---|---|
| U1 | One merge-judging module | `python/judged.py`, `python/baseline_guard.py` | none |
| U2 | Gate config and owner paths | `python/gate_config.py`, `python/owner_paths.py` | U1 |
| U3 | File baseline tool | `python/file_baseline.py` | U1 |
| U4 | Doc check changed-files mode | `python/doc_check.py` | none |
| U5 | Agent guard in lintel | `claude/guard_bash.py` | none |
| U6 | Judge, engine, hooks and stub | `gate/judge`, `gate/check`, `gate/stub-check`, `gate/hooks/*` | U2, U3, U4, U5 |
| U7 | Docs and v0.3.0 release | `python/README.md`, `README.md`, `package.json` | U6 |
| U8 | Migrate agent-skill-stack | repo `scripts/check`, `lintel.toml` | U7 |
| U9 | Migrate skills-rnd | same, plus milestone driver defaults | U8 |
| U10 | Migrate repo-template | same, `.pre-commit-config.yaml` | U9 |
| U11 | Migrate ramio | same | U10 |
| U12 | Migrate portfolio | same, `.claude/hooks/guard_local.py` | U11 |
| U13 | Migrate fingerprinting | same | U9 |
| U14 | Migrate vibeset-video | same | U13 |

### U1. One merge-judging module

- **Goal:** one implementation of "what did this commit change itself", which baseline_guard and the new tools share (KTD3).
- **Requirements:** R1, R11 (Appendix A row 1).
- **Dependencies:** none.
- **Files:** `python/judged.py` (new), `python/baseline_guard.py`, `python/test_judged.py` (new), `python/test_baseline_guard.py`.
- **Approach:**
  1. Port agent-skill-stack `scripts/gate/judged.py` as an importable module that keeps its CLI.
  2. Replace `Parents` in baseline_guard with calls into it. Keep `allowed()` and the count rules unchanged.
  3. Make git failures in merge judging fail closed with a message instead of yielding an empty string.
- **Execution note:** add characterization coverage first. Port the merge cases from agent-skill-stack `scripts/check_test.py` to baseline_guard-level tests, and watch them pass against the current `Parents` before replacing it.
- **Patterns to follow:** `python/test_baseline_guard.py` (unittest with temp repos) and the semantics in `judged.py`'s docstring.
- **Test scenarios:**
  - A clean merge of main into a branch, where main changed `ruff.toml` with owner approval, needs no owner.
  - A merge that takes a stale parent's `ruff.toml` back over main's change needs the owner.
  - A merge that puts a directory where main changed a file (git moves the file to `NAME~main`) is judged as the merge's own change.
  - A conflict resolution in a file with a non-ASCII name is judged.
  - A merge of unrelated history that deletes `scripts/check` needs the owner.
  - An octopus merge where two parents changed the same lint-config file is judged against each parent that changed it.
  - An unknown parent commit, or a `merge-base` failure, exits non-zero with a message and never passes.
- **Verification:** lintel's Python tests pass, and every pre-existing `test_baseline_guard.py` case passes unchanged.

### U2. Gate config and owner paths

- **Goal:** `lintel.toml` is validated and counts as lint config. It drives a merge-aware owner-path check whose built-ins a repo cannot drop (KTD6).
- **Requirements:** R3, R4, R7.
- **Dependencies:** U1. Q1 must be answered first.
- **Files:** `python/gate_config.py`, `python/owner_paths.py`, `python/baseline_guard.py` (`LINT_CONFIG`), `python/test_gate_config.py`, `python/test_owner_paths.py`.
- **Approach:**
  1. The strict loader, used by the engine, rejects unknown keys and wrong types. It hands the engine plain values through one interface; JSON or shell-quoted assignments are an implementation choice.
  2. A tolerant reader, used by `gate/judge` (KTD5), extracts only `owner_paths` and ignores everything else.
  3. The owner-path check takes a commit and its parents, asks U1's module which paths the commit changed itself, and intersects them with the built-in and configured owner paths.
  4. The schema covers every R3 item, including `link`.
- **Test scenarios:**
  - A config with an unknown key fails the strict loader, naming the key.
  - The same config passes the tolerant reader, which returns its owner paths.
  - The schema has no key that removes a built-in owner path, and a test proves it.
  - Editing `lintel.toml` without the owner fails and names the restore command. With `LINTEL_OWNER=1` it passes and prints what was allowed.
  - A plain commit touching `scripts/gate/x.py` needs the owner.
  - A clean merge of main, where main's owner-approved commit touched `scripts/gate/x.py`, needs no owner.
  - A merge that restores a stale `.gitleaksignore` needs the owner.
  - A repo with no `lintel.toml` runs with defaults during migration, and the engine says so.
- **Verification:** the tests pass, and baseline_guard reports `lintel.toml: changed` under lint config.

### U3. File baseline tool

- **Goal:** one `.lintel-baseline.json` tool that covers both current variants (KTD9).
- **Requirements:** R1, R3, R11 (Appendix A row 12).
- **Dependencies:** U1. Q5 is decided here.
- **Files:** `python/file_baseline.py`, `python/test_file_baseline.py`.
- **Approach:**
  1. Start from the most complete `ast_grep_baseline.py` copy, which has several bases and the parent ratchet.
  2. Add `baseline.py`'s shellcheck scan behind a config toggle.
  3. Read skip globs from config.
  4. Pin the tool versions in one place that the engine's install shares.
- **Execution note:** port the existing helper tests for both variants before merging the code.
- **Test scenarios:**
  - A count above the baseline fails. The message names the file, rule and lines, never the matched text.
  - A fixed finding that comes back fails: the count is at or under the baseline but above the parent's.
  - With `LINTEL_OWNER=1` the ceiling is the baseline, not the parent.
  - A merge is held to the largest count any parent had.
  - With shellcheck on, a new SC warning in a changed shell script fails. With it off, shellcheck does not scan the script.
  - A path under a configured skip glob is never scanned.
  - Garbled ast-grep or shellcheck output fails and names the install command.
  - A lower count either prints the prune command or fails, as Q5 decides.
- **Verification:** both ported suites pass against the new module.

### U4. Doc check changed-files mode

- **Goal:** `doc_check.py` can check only given Markdown files, read from a given commit, which replaces `doc_refs.py` (KTD10).
- **Requirements:** R1.
- **Dependencies:** none.
- **Files:** `python/doc_check.py`, `python/test_doc_check.py`.
- **Approach:** add file and ref arguments, and leave the whole-tree mode unchanged.
- **Test scenarios:**
  - A dead relative link in a changed file fails.
  - A dead link in an unchanged file does not fail in changed-files mode.
  - Files and link targets come from the given commit, not the working tree, so a target that exists only unstaged still fails.
  - The AGENTS.md line budget and the CLAUDE.md import rule apply when those files are in the changed set.
- **Verification:** the doc_check tests pass, and the existing `doc_refs.py` cases pass against the new mode.

### U5. Agent guard in lintel

- **Goal:** lintel owns the one guard. It carries every fix now spread over the seven copies, plus a seam for repo rules (KTD4).
- **Requirements:** R1, R9, R11 (Appendix A rows 7 to 10).
- **Dependencies:** none.
- **Files:** `claude/guard_bash.py`, `claude/test_guard_bash.py`, `python/run_tests.py` (discover the new directory), `package.json` (`files`).
- **Approach:**
  1. Start from repo-template main, which has the per-wrapper option table and `npm run check` detection.
  2. Confirm the broad inherited-owner list is present: commit, push, merge, rebase, cherry-pick, revert, am, pull, `scripts/check` and pre-commit.
  3. Read the docs anchor from the `docs` key of `lintel.toml`'s `[gate]` table, defaulting to `AGENTS.md`.
  4. Expose the lexer and the "simple commands of a command line" helper as the import surface for repo hooks.
  5. Merge the seven test files, keeping every case.
- **Test scenarios:**
  - Every case in the seven current `test_guard_bash.py` files passes, deduplicated. The exception is portfolio's repo-only rule cases, which move to `guard_local.py` in U12.
  - `env -C dir git commit --no-verify` is denied, and so is `sudo -nu x git commit -n` (wrapper options and short-option clusters).
  - While `LINTEL_OWNER` is inherited, `npm run check` and `pnpm run-script check` are denied. Otherwise they are allowed.
  - `git cherry-pick` while `LINTEL_OWNER` is inherited is denied.
  - With no `lintel.toml`, the deny reason names `AGENTS.md`. With `[gate] docs` set, it names that anchor.
  - A repo hook importing the lexer can deny a command the core guard allows. With both hooks running, the command gets a single deny.
- **Verification:** the merged guard suite passes under `python3 -I` with only the standard library.

### U6. Judge, engine, hooks and stub

- **Goal:** the stub starts the base-pin judge, and `gate/check` runs both tiers for any repo from `lintel.toml`. The stub and hook bodies are canonical and checked.
- **Requirements:** R2, R4 to R12.
- **Dependencies:** U2, U3, U4, U5. Q6 must be answered first. Q3 and Q4 are decided here.
- **Files:** `gate/judge`, `gate/check`, `gate/stub-check`, `gate/hooks/pre-commit`, `gate/hooks/pre-push`, `python/test_gate_engine.py`, `python/test_gate_hooks.py`, and a fixture repo builder under `tests/gate/`.
- **Approach:**
  1. Stub (`gate/stub-check`) has four jobs, in this order:
     1. Resolve lintel. Use skills-rnd's resolver: the checkout's own copy if it is clean at the pin, otherwise the main worktree's copy if it is clean at the pin and is its own toplevel.
     2. Verify that the resolved copy is clean and at the pin.
     3. Run the base pin's `gate/judge` per KTD5, including the v0.2.x fallback.
     4. Exec the head pin's `gate/check`, passing the original arguments and stdin.
  2. Judge (`gate/judge`): baseline_guard, owner paths through U2's tolerant reader, and the identity checks against the head pin's copies of the guard, stub and hook bodies. In the push tier it judges each pushed commit with that commit's parent's pin, caching extractions by pin.
  3. Engine (`gate/check`): lift skills-rnd main's `scripts/check` (KTD2), and replace its repo-specific suites with config-driven steps and links. The engine also requires the installed hooks to match the head pin's `gate/hooks/*`.
  4. Environment hygiene, from agent-skill-stack: unset `GIT_DIR` and related variables, but keep `GIT_INDEX_FILE` for `write-tree` so `git commit -- path` works.
  5. Push range, also from agent-skill-stack:
     - start from the oldest new commit by `--topo-order`;
     - judge each plain commit against its own parent;
     - judge merges through U1;
     - read refs from stdin, or from `PRE_COMMIT_*` when stdin carries none (R8).
  6. gitleaks, using the hardened copy's behavior:
     - unset config environment variables;
     - owner-gate in-tree config;
     - ignore the tools directory;
     - take the inline-allow policy from config;
     - scan the snapshot range, so a merge's own changes are scanned.
  7. Ungated pushes: refuse a push that carries pre-gate commits, and give an ungated ref a gitleaks-only scan.
  8. Read configuration only from the judged tree (KTD12).
  9. Keep scratch space under the common git dir.
  10. Appendix A row 16 is resolved by the vendored-guard identity check against the snapshot tree. The engine runs no guard tests from the repo; a repo guard extension's test is a configured step.
- **Execution note:** build the engine suite first. Port agent-skill-stack's and skills-rnd's `scripts/check_test.py` against a small fixture repo whose `lintel.toml` points at stub suites, and see the tests fail against an empty engine before lifting any code. Use two fixture lintel releases so pin bumps can be tested between them, including one shaped like v0.2.2.
- **Test scenarios:**
  - Secrets and unstaged work:
    - A commit with a secret is refused. The output names the rule, file and line, never the secret.
    - Unstaged work is neither checked nor modified.
    - An unstaged `lintel.toml` edit that turns a check off does not change the commit-tier result.
  - Lintel resolution:
    - A commit in a linked worktree without its own lintel uses the main worktree's copy when that copy is clean at the pin.
    - The same commit is refused when the main copy is dirty, at another commit, or a plain directory.
    - When the checkout's own `.lint-config` has an edit or is at another commit, the commit is refused and the update command is named.
  - Pin bumps and the base-pin judge:
    - A pin bump without the owner is refused, even when the staged pin's `gate/check` never calls the judge.
    - A pin bump with `LINTEL_OWNER=1` that changes the guard and re-vendors it passes. The same bump without re-vendoring fails and names the sync command.
    - A bump to a release that adds a config key, made in the same commit as adding that key, passes under the old judge.
    - A commit that bumps a v0.2.2-shaped pin to v0.3.0 runs only the old baseline_guard as judge, and needs the owner.
    - A v0.3.0-or-later base pin without `gate/judge` fails closed.
    - A pin bump whose base-pin objects are missing fails and names the fetch to run.
    - When Q6 requires published releases, pinning a local lintel commit is refused, even with a local tag.
  - Hooks and the gate's presence:
    - A deleted or non-executable `scripts/check` on a gated branch blocks the commit. A branch whose HEAD never had the gate commits ungated.
    - An installed hook body that differs from the head pin's fails, naming `--install`. An old fail-open body is refused until reinstalled.
  - Pushes:
    - A push from an ungated checkout of a gated tip is refused. An ungated tip gets the gitleaks scan only.
    - A push whose commits have skewed dates is judged from the oldest commit by ancestry.
    - A push carrying pre-gate commits is refused, and the two-step push command is named.
    - A clean `git merge` of main reaches the push tier and passes. A merge that keeps a stale copy over main's change is refused at push.
  - Configured steps and commands:
    - A configured push suite gets `WT`, `BASE`, `HEAD` and the changed-file list. When it fails, the gate shows its last 30 lines and its rerun command.
    - A suite with `when_changed` runs only when a matching path changed.
    - A step needing a dependency directory finds it through `link`.
    - A repo command runs its configured script, and an unknown command fails with usage.
  - Compatibility (R8):
    - Hooks installed by each v0.2.2-era family reach the new stub: own-hook bodies, the framework's hook, and a body that passes the remote name.
    - A v0.3.0 hook on a branch with an old full `scripts/check` runs it, in both tiers, for both the own-hook family and the template family. The template-family `scripts/check` gets `PRE_COMMIT_*` set.
  - Install:
    - `--install` refuses to overwrite a hook it does not recognize.
    - It replaces a v0.2.2 gate hook, and removes a stale pre-merge-commit hook written by an earlier install.
- **Verification:** `npm run check` in lintel passes with the engine suite included, and the suite exercises both `commit_tree` modes.

### U7. Docs and v0.3.0 release

- **Goal:** one place documents the gate, the config, the owner model and the threat model. v0.3.0 is tagged.
- **Requirements:** R13, R2.
- **Dependencies:** U6.
- **Files:**
  - `python/README.md`: the gate, config, owner paths, base-pin judge and `gate/judge` contract, and threat model.
  - `README.md`: the Use section.
  - `CANDIDATES.md`.
  - `package.json`: the version, and `files` gains `gate` and `claude`.
- **Approach:** write a "migrating a repo" section for the repo PRs to follow. It covers:
  - the stub;
  - `lintel.toml`;
  - re-vendoring the guard;
  - for template-family repos, the order of the owner's per-clone switch: `pre-commit uninstall`, then `./scripts/check --install`.

  Describe drift by behavior only. lintel is public, so the guide names no private repo and no repo's current weakness. Each repo's flips go in its own PR body (R11).
- **Test expectation:** none, because this unit is documentation. `doc_check.py` covers its links.
- **Verification:** `doc_check.py` passes, and the v0.3.0 tag exists.

### U8. Migrate agent-skill-stack

- **Goal:** agent-skill-stack runs the lintel gate, with only its own config and suites left.
- **Requirements:** R1, R8, R11, R12.
- **Dependencies:** U7.
- **Files:**
  - `scripts/check` becomes the stub.
  - `lintel.toml` is new.
  - `.lint-config` gets the new pin.
  - `.claude/hooks/guard_bash.py` is re-vendored.
  - `.claude/hooks/test_guard_bash.py` is deleted; lintel owns it.
  - `scripts/gate/` is deleted except repo suites.
  - `scripts/check_test.py` and `AGENTS.md` are updated.
  - `.claude/settings.json`: the deny list matches the owner paths.
- **Approach:**
  1. First commit: extend `scripts/check_test.py` until every Appendix A row that applies to this repo has a test pinning today's behavior.
  2. Migration commit, made by the owner: move the push suites (htr, bootstrap, listing, pytest) into config. The `build/` precondition becomes a `link` entry plus a step precondition.
  3. Point AGENTS.md's threat-model and baselines sections at lintel's README.
- **Execution note:** add the characterization tests first. The PR body must name the Appendix A row for each test the migration flips.
- **Test scenarios:**
  - Every existing `scripts/check_test.py` case passes after migration.
  - Expected flip: a commit carrying a `gitleaks:allow` fixture keeps passing only if Q4 opts this repo in (row 5).
  - A push without `build/` still fails and names the build command.
- **Verification:** `./scripts/check` and `./scripts/check --pre-push` pass on a fresh clone and in a linked worktree. No file under `scripts/gate/` duplicates lintel.

### U9. Migrate skills-rnd

- **Goal:** as U8, and confirm the milestone and sandbox flows still work.
- **Requirements:** R1, R8 to R12.
- **Dependencies:** U8. Q7 is answered here.
- **Files:** as U8. Also add `.lint-config lintel.toml` to the default `GATE_DEFINITION_GLOBS` in `skills/milestone-supervisor/run-milestones.sh` and to the commented example in `skills/milestone-supervisor/templates/config`.
- **Approach:**
  1. Move the repo suites into config: `link.test.sh`, and pytest over the milestone and dispatch skills with the duckdb pin.
  2. After migration, run the milestone driver's own test (`run-milestones.test.sh`) by hand once, since no hook runs it.
  3. Check that an agent-sandbox clone gets a working Bash guard, with or without the submodule.
- **Test scenarios:**
  - Every existing `scripts/check_test.py` case passes.
  - Expected flip: with `LINTEL_OWNER` inherited, an agent's `git rebase` is now denied by the guard (row 7).
  - An integrate gate in a temporary detached worktree resolves lintel through the main worktree.
  - A milestone patch that bumps `.lint-config` is a gate-config hit that needs owner approval.
- **Verification:** the repo suite and `run-milestones.test.sh` pass. One sandboxed agent session runs Bash with the guard active.

### U10. Migrate repo-template

- **Goal:** the template ships the lintel gate, so new repos start migrated (KTD8).
- **Requirements:** R1, R8, R11, R12.
- **Dependencies:** U9. Q2 must be answered first.
- **Files:**
  - `scripts/check` becomes the stub, and `lintel.toml` is new.
  - `.pre-commit-config.yaml` keeps its check entries pointing at `./scripts/check` (KTD8).
  - `.lint-config` and `.claude/hooks/guard_bash.py` are updated.
  - `docs/rules/README.md` and `AGENTS.md` are updated.
  - `tests/gate_check_test.py` is new: a characterization suite, since the repo has none today.
- **Approach:**
  1. Write the characterization suite first. It covers what this gate does today:
     - baseline_guard on commit and push;
     - the doc check;
     - shell coverage;
     - the guard tests;
     - the JS and Python halves running when present;
     - the push refusing a dirty tree.
  2. Migration: the JS and Python halves become config steps with `when_exists`. `node_modules` and `.venv` go in `link`, and `commit_tree = "worktree"` is set.
  3. Once every clone has switched, a later owner commit may drop the framework entries.
- **Test scenarios:**
  - A new suppression without a reason fails at commit, before and after migration.
  - Expected flip: a lint-config edit left unstaged no longer affects the commit check (row 20).
  - Expected flip: a staged secret now fails (row 20).
  - Pushing two branches at once works (row 20).
  - A single-stack repo with its other half deleted still passes.
  - A clone that still has the framework hook runs the gate through it.
- **Verification:** a repo created from the template passes `./scripts/check --install` and both tiers.

### U11. Migrate ramio

- **Goal:** ramio moves as a plain template-family repo.
- **Requirements:** R1, R11, R12.
- **Dependencies:** U10.
- **Files:** as U10 for this repo, with the threat-model link added to AGENTS.md (row 11).
- **Approach:** copy U10's characterization suite in the first commit, then migrate.
- **Test scenarios:**
  - U10's scenarios, applied to this repo.
  - The guard rows this repo's tests flip, listed in the PR body.
- **Verification:** both tiers pass on a fresh clone.

### U12. Migrate portfolio

- **Goal:** portfolio moves, and its repo-only guard rule becomes a repo-owned guard extension.
- **Requirements:** R1, R9, R12.
- **Dependencies:** U11.
- **Files:**
  - Everything listed for U10, applied to this repo.
  - `.claude/hooks/guard_local.py`: the repo-only rule, importing the vendored lexer.
  - `.claude/settings.json`: a second PreToolUse entry.
  - A repo test for the extension, run as a configured step.
- **Approach:**
  1. Move the repo-only rule and its tests out of the guard and into `guard_local.py`.
  2. The repo's other hooks and check steps become repo-owned config steps.
- **Test scenarios:**
  - Every repo-only rule case from today's guard tests passes against `guard_local.py`.
  - A gate-bypass command is still denied by the vendored guard alone.
- **Verification:** both tiers pass, and an agent session shows both hooks loaded.

### U13. Migrate fingerprinting

- **Goal:** fingerprinting moves, keeping its own test tiers as repo suites.
- **Requirements:** R1, R11, R12.
- **Dependencies:** U9. The `commit_tree` mode follows Q3.
- **Files:**
  - `scripts/check` becomes the stub, and `lintel.toml` is new.
  - `scripts/gate/` keeps the repo's tier plugins and suite wrappers. The copied baseline and doc-ref helpers are deleted.
  - The repo's existing gate-helper tests are updated.
  - A new end-to-end characterization test is added. The repo tests its helpers today, not the hooks.
- **Approach:** the repo's extra venv build becomes a config install step.
- **Test scenarios:**
  - The Appendix A rows this repo's characterization tests flip are listed in the PR body, each with its test.
  - The repo's tiers run from the pushed tree in their own environment.
  - A path-conditional suite runs only when its paths change.
- **Verification:** both tiers pass on a fresh clone and in a linked worktree.

### U14. Migrate vibeset-video

- **Goal:** vibeset-video moves, keeping its on-demand command as a repo command.
- **Requirements:** R1, R8, R11, R12.
- **Dependencies:** U13.
- **Files:** as U13, plus a `[gate.commands]` entry for the on-demand command.
- **Approach:** keep the repo's offline wrappers inside its own suite scripts. Move the venv requirements stamp into the repo's install step.
- **Test scenarios:**
  - Every existing gate-helper test passes, adapted to lintel's module paths where it tests a moved helper.
  - The on-demand command and its online variant behave as before.
  - Pre-gate push refusal and the parent ratchet behave as before, now from lintel.
- **Verification:** both tiers and the on-demand command pass on a fresh clone.

---

## System-Wide Impact and Risks

| Flow or risk | What could break | Mitigation |
|---|---|---|
| Agent sandbox | The Bash guard must load in a sandbox clone that may lack the submodule. | KTD4 keeps the guard vendored in the repo, so it never depends on the submodule. The gate itself needs lintel there, as today. Q7 asks whether sandboxes init submodules; U9 checks it. |
| Milestone gate content hash | `gate_content_hash` hashes the scripts a gate step names, one level deep. Once `scripts/check` is a stub, a pin bump changes gate behavior without moving the hash. | U9 adds `.lint-config` and `lintel.toml` to the driver's default `GATE_DEFINITION_GLOBS`, so a pin bump is a gate-config hit. Hashing gitlink commits is deferred to skills-rnd. |
| Milestone integrate worktrees | Integrate gates run in `git worktree add --detach` trees, which have no submodule. | R10 falls back to the main worktree's clean pinned copy, as today. A milestone that bumps the pin fails integration until main's copy is updated; U9 checks that this is acceptable. |
| Milestone pre-commit template | The driver installs its own pre-commit hook only when none exists, and lintel's install refuses to overwrite a hook it does not recognize. | Unchanged from today. lintel's migration guide documents the order. |
| Linked worktrees sharing hooks | All worktrees share `.git/hooks`. After one install, worktrees on old branches run new hook bodies, and old hooks run the new stub. | R8, KTD7 and U6's compatibility tests cover both directions for every family. |
| Template-family hook switch | Clones not yet switched keep the framework hook, and the guard refuses `pre-commit uninstall` from agents. | KTD8 keeps the framework entries pointing at the gate until every clone is switched. The owner runs the switch, and U7's guide gives the order. |
| Large-tree repos | A full worktree per commit is slow on large trees. | `commit_tree = "export"` (Q3), for repos with no JS or `uv` steps. |
| Lintel bug everywhere | One release reaches every migrated repo. | One repo per bump, canary order, and the engine suite in lintel's pre-push. |
| Visibility | lintel is public, and four of the seven repos are private. | This plan names the private repos but describes none of their internals, and it attributes no current weakness to a named private repo. Each repo's flips and config stay in that repo's PR. |

---

## Size

| Piece | Estimate |
|---|---|
| Gate code in the seven repos today (`scripts/check`, `scripts/gate/*`, guard and guard tests) | about 8,600 lines, most of it copies |
| lintel v0.3.0 code (U1 to U6) | about 2,100 lines, mostly moved. Engine: about 400 lines of bash. Guard: about 470. Helpers: about 650. Judge, stub and hooks: about 200 |
| lintel tests | about 1,600 lines, mostly ported from existing repo suites |
| Each repo after migration | stub about 80 lines, `lintel.toml` 20 to 60 lines, plus its own suites and the vendored guard |
| Agent sessions | lintel: 5 to 6 (U1 to U7, about 3 PRs). Repos: about 1 each, 1.5 for the two largest. About 13 in all. |
| PRs | about 10: 3 lintel, 7 repos |
| Owner time | one review and one `LINTEL_OWNER=1` commit per repo PR, plus the hook switch in each template-family clone |

---

## Verification Contract

| Scope | Command or check |
|---|---|
| lintel units U1 to U6 | `npm run check` in lintel. It runs `python3 -I python/run_tests.py`, which now includes the engine, judge and guard suites. |
| Each repo PR, first commit | The repo's characterization suite passes on the old gate. agent-skill-stack and skills-rnd use `scripts/check_test.py` with pytest; the other repos use their existing gate tests plus the new end-to-end test. |
| Each repo PR, migration commit | The same suite passes, and the PR body ties every flipped test to an Appendix A row. |
| Each repo PR, end to end | `./scripts/check --install`, a commit, and a push to a scratch remote, in a fresh clone and in a linked worktree. |
| skills-rnd only | `bash skills/milestone-supervisor/run-milestones.test.sh` by hand, and one sandboxed agent session running Bash. |

## Definition of Done

- v0.3.0 is tagged in lintel, and its README documents the gate, `lintel.toml`, the owner model, the `gate/judge` contract and the threat model.
- All seven repos pin v0.3.0 or later. None carries merge-judging, hook-writing, lintel-resolving, gitleaks-wrapping or command-parsing code outside the stub and the vendored guard.
- Every Appendix A row is resolved as stated, or the owner has overruled it in writing on the relevant PR.
- No repo is left with abandoned helper scripts, dead `scripts/gate/` files or commented-out gate code.

---

## Appendix

### A. Drift found on main (20 items)

"Right side" is the behavior v0.3.0 adopts. Public repos are named, and private repos are referred to collectively. Each private repo's own rows are listed in its migration PR (R11). ASS means agent-skill-stack and RT means repo-template.

| # | Concern | How the copies differ | Right side |
|---|---|---|---|
| 1 | Merge judging | There are three implementations: lintel `Parents`, `judged.py` (ASS, skills-rnd), and a bash copy in two private repos. Only `judged.py` handles a file git moved to `NAME~PARENT`. lintel's treats a git error as an empty merge base. | `judged.py`, failing closed (KTD3) |
| 2 | Push range | ASS and skills-rnd find the oldest new commit by `--topo-order`. Some copies use date order, which picks the wrong base when commit dates are skewed. | `--topo-order` |
| 3 | Hook bodies | There are four shapes, plus the pre-commit framework. One shape exits 0 when `scripts/check` is missing or not executable. Only some refuse a gated tip pushed from an ungated checkout, or scan ungated pushes for secrets. | KTD7, with the byte-checked body |
| 4 | Lintel resolution | Only skills-rnd checks that the checkout's own `.lint-config` is clean and at the pin. Some copies accept the main worktree's copy without a dirty check. The template family has no linked-worktree fallback. | skills-rnd |
| 5 | gitleaks | ASS and skills-rnd honor `gitleaks:allow` and accept environment and in-tree config. A hardened copy ignores inline allows, unsets config environment variables, owner-gates `.gitleaks.toml` and `.gitleaksignore`, and skips the tools directory. The template family runs no gitleaks. | hardened, with inline allows as a per-repo opt-in (Q4) |
| 6 | Owner paths | ASS and skills-rnd check `scripts/gate` and `.shellcheckrc` with a plain diff. Some copies check a longer list, merge-aware. The template family checks only what baseline_guard covers. | merge-aware, built-in plus additive (KTD6) |
| 7 | Guard: inherited `LINTEL_OWNER` | skills-rnd denies only git commit, push and merge. The others also deny rebase, cherry-pick, revert, am, pull, `scripts/check` and pre-commit. | the broad list |
| 8 | Guard: wrapper options | Some copies use one flat set of option names. The rest use a per-wrapper table that understands short-option clusters (RT `a6fbf8f`). | per-wrapper table |
| 9 | Guard: `npm run check` | Only the template family detects it. | detect it everywhere |
| 10 | Guard: docs anchor | Most copies point at `AGENTS.md#when-a-check-blocks-you`; one points at another anchor. | per-repo config value |
| 11 | Threat-model wording | The same sentence appears in most repos, with one shorter variant and one repo missing it. lintel main has it in `python/README.md`, but the v0.2.2 pin predates it. | lintel's sentence, linked (R13) |
| 12 | File baseline | ASS and skills-rnd scan ast-grep plus shellcheck against one base. Other copies scan ast-grep only, against several bases. All but one fail until a lower count is pruned. One copy adds a parent ratchet and only warns on shrink. | the merged tool (KTD9), with the shrink policy per Q5 |
| 13 | Doc check | lintel `doc_check.py` checks the whole tree. A wrapper that checks only changed files exists in two copies. skills-rnd uses lintel's, and ASS also has its own `check-doc-refs.py`. | lintel with a changed-files mode (KTD10); ASS keeps its extra check |
| 14 | Commit-tier tree | Some copies check a full temporary worktree (ASS, skills-rnd); others export only the staged files. | both, as a setting (Q3) |
| 15 | Scratch location | Some copies use `mktemp` under the system temp dir (ASS, skills-rnd); others use the common git dir. | the common git dir |
| 16 | Guard tests in the commit tier | ASS runs them from the snapshot tree; some copies run the working tree's copy. | the vendored-guard identity check against the snapshot (U6) |
| 17 | Merge lintel check | Some copies refuse a merge that stages a different lintel than the checkout holds. ASS does not. | refuse (folds into R6) |
| 18 | Git environment hygiene | ASS unsets `GIT_DIR`, `GIT_WORK_TREE` and `GIT_PREFIX` up front. Other copies unset them only around lintel calls. | ASS |
| 19 | Edit deny lists | `.claude/settings.json` deny entries track each repo's owner paths by hand, and they differ across all three families. | unchanged in v0.3.0; a check is deferred |
| 20 | Template family vs the rest | RT, ramio and portfolio judge the working tree rather than the staged snapshot, run no gitleaks, have no linked-worktree fallback, and push one ref at a time. | the shared engine (KTD8, Q2) |

### B. Shared and per-repo split

| Shared in lintel | Per repo |
|---|---|
| Engine: commit and push tiers, snapshot, push range, pre-gate handling | `lintel.toml`: which checks run, docs anchor, commit-tree mode, links, gitleaks policy |
| Merge judging (`judged.py`), used by baseline_guard, owner paths and the file baseline | Added owner paths |
| Base-pin judge (`gate/judge`) and its fixed contract | Push suites and their preconditions |
| Owner-path check and its built-in list | Repo commands and install extras |
| gitleaks install, pin, checksum and wrapper | Repo test-tier plugins |
| Hook install and bodies, and the stub `scripts/check` | Repo-only guard rules (`.claude/hooks/guard_local.py`) and other Claude hooks |
| Lintel resolution and linked-worktree fallback | `.lintel-baseline.json`, `ruff.toml` per-file ignores, `sgconfig.yml` |
| File baseline tool, and the doc check with a changed-files mode | `.claude/settings.json` (path unchanged; the deny list) |
| Agent guard and its tests, vendored | AGENTS.md map entries that link to lintel |
| Threat model and owner-model docs | |
