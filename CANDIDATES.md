# Candidate rules

Rule ideas from six read-only codebase audits and their cross-repo patterns. Ideas only: no private code, names,
paths or counts. "Repos" is how many of the six audited repos showed the pattern. Tools: ESLint, Ruff banned-api
(TID251), ast-grep, test (a test or check script in the gate), architecture (a structural fix the check backs up).

A candidate becomes a rule through `/correct`: a real mistake, the cheapest enforcer that catches it, tests from the
real bad code, and a README that says what to do instead.

## Already covered in v0.2.0

- **Env fallbacks** (part of env-read-outside-settings): Ruff `TID251` and `lintel/no-silent-config-fallback`. Reading
  env outside one settings module is still a candidate.
- **agent-doc-import**: `python/doc_check.py` (CLAUDE.md is `@AGENTS.md`, AGENTS.md at most 100 lines).
- **dead-doc-paths**, for Markdown links: `python/doc_check.py`. Bare path citations are still a candidate.
- **Shell scripts no rule scans**: `python/shell_coverage.py`.
- **Suppressions with no reason or expiry**: `python/baseline_guard.py`.

## Already covered in v0.3.0

- **Gate code copied per repo**: the commit and push gate and the agent guard ship from lintel (`gate/`, `claude/`); a
  repo keeps a stub, `lintel.toml` and its own steps.
- **one-check-entry**, for hooks: the hooks are lintel's and run only `scripts/check`, and the engine refuses a
  checkout whose hooks differ. CI calling a different script is still a candidate.

## Config and startup

| Rule | Flags | Instead | Why | Tool | Repos |
|---|---|---|---|---|---|
| env-read-outside-settings | Reads of the process environment outside the one settings module, including module-level debug flags derived from env, one variable read in several modules, and chains that try two env sources | Read each variable once in a schema-validated settings module and import the value | Per-site defaults drift apart, and one copy ends up inverted | ESLint `no-restricted-properties`, Ruff banned-api with a per-file allow, architecture | 6 |
| config-getattr-default | `getattr(<settings object>, "<field>", <default>)` | Declare the field on the settings schema | A silent fallback that the env-default rule cannot see | ast-grep | 1 |
| empty-credential-default | `\|\| ''`, `?? ''` or `or ""` on a key or credential passed to an SDK client | Fail at startup when it is missing | A config error turns into a confusing auth error at request time | ESLint, ast-grep | 2 |
| unknown-value-default | A dispatcher whose default branch hands unknown events to a concrete handler; an unknown enum or config value mapped to a default; a CLI whose unknown command exits 0 | Route known values explicitly; raise or exit non-zero on unknown | A typo or a new source silently selects other behaviour, or reads as a pass | ast-grep, test | 3 |
| missing-artifact-fallback | An optional weights override that returns early when unset; "not found, starting from scratch" around resume or transfer arguments; non-strict state loading whose missing keys are not checked against a named allowlist | Make weights a required setting with "stock" as an explicit value; raise on a missing path; load strictly with an allowlist | A typo serves the base model or trains from zero, and the run looks successful | ast-grep | 1 |
| shell-probe-chain | Shell `if -f a; elif -f b` or loop-and-break chains that pick a config or asset | Take one path from settings and exit if it is absent | The run's inputs depend on what happens to be on disk | ast-grep (bash) | 1 |
| env-mutation-as-config | Assigning into the process environment to pass config to library code | Pass explicit parameters | Hidden global config that survives the call | ast-grep | 1 |

## Errors

| Rule | Flags | Instead | Why | Tool | Repos |
|---|---|---|---|---|---|
| swallowed-startup-import | `try/except Exception` around an import, router include or app mount at module scope that only logs | Let startup fail, or catch the import error for one named optional dependency | A bug in the module silently removes a whole API surface while deploys stay green | ast-grep | 2 |
| default-on-parse-error | A JSON, state or HTTP helper that returns `None`, a default or an untyped value on a decode or IO error | Raise, return a validated model, or return an explicit "unreadable" state the caller must handle | Corrupt input reads as "nothing happened" and the run completes | ast-grep | 2 |
| broad-except-outside-helper | `except Exception` whose body only passes, returns a constant or logs, outside one named best-effort helper | Narrow it, or route it through the helper | Stops the broad-except count from growing one call site at a time | Ruff (BLE001/S110) + ast-grep for the helper exemption | 4 |
| build-logger-silencer | A blanket no-op warning handler in build-tool config | Filter the one deprecation by its code | It hides the next breaking-change warning | ESLint `no-restricted-syntax` | 1 |
| unvalidated-error-envelope | Reading an error message from an unvalidated response body with a fallback string | Parse the error envelope with a schema | A wrong field name collapses every failure into one generic sentence | ESLint | 1 |

## Registries, paths, packaging, processes

| Rule | Flags | Instead | Why | Tool | Repos |
|---|---|---|---|---|---|
| model-id-registry (extend) | Gateway- or provider-qualified model IDs (`<vendor>.<model>-<version>:<n>`), IDs inside default values, and model flags in shell that bypass the registry's allowed set | Keep every ID and any tier cap in the registry; launchers validate through it | First-party-only patterns miss gateway IDs, and a cap enforced in one launcher is not a cap | ESLint, ast-grep | 3 |
| artifact-path-registry | The same experiment or checkpoint artifact path repeated across files | Name artifacts by role in one registry | Switching the champion becomes a many-file hunt | ast-grep | 1 |
| no-hardcoded-data-paths (extend) | Temp and agent-scratchpad paths; machine paths inside shell scripts, JSON data manifests and editor/agent tool config files | Data roots in settings; manifests store paths relative to a root; tool config at user level | Scratch paths vanish on reboot, and manifests carry one machine's layout | ast-grep, ESLint | 5 |
| anchored-process-match (extend) | `pgrep`/`pkill -f` with a pattern from a variable or an alternation of bare words; killing by port in launch scripts | PID files written at launch | Word lists match editors, log tails and the script itself; port kills hit unrelated processes | ast-grep (bash) | 1 |
| no-sys-path-hacks (extend) | Search-path variables and app-dir flags set in justfiles and Makefiles | Installed package plus `python -m` | Task runners are where the hack moved | ast-grep | 1 |
| import-via-source-root | Imports that go through the source-root directory name (`from src.<pkg> ...`) | Import the installed package | One module loads under two names and needs a path hack to run | Ruff banned-api | 1 |
| package-imports-scripts | A library package importing an unpackaged scripts directory | Move the shared code into the package | It works in the checkout and fails in the built image | architecture (import contract) | 2 |
| hyphenated-module | Python files with hyphens that another module loads through an importlib spec loader | snake_case names and plain imports | Hyphens force a third import mechanism | ast-grep | 1 |
| shipped-import-closure | Build artifacts (wheel, image, function zip, framework manifest) with no test that each entry point's import closure and framework special files are inside; a framework special file placed beside the project root when the app directory lives under `src/` | A test that asks the build tool what ships and compares it with the source tree | A new import, an ignore pattern or a misplaced file ships a broken or silently partial build | test | 4 |
| adapter-owned-endpoint | Fetches to third-party endpoints (mail, chat webhooks), internal backend URL literals, and SDK client constructors outside their one adapter or settings module | Import the adapter | Inline copies diverge on errors, timeouts and escaping, and dead endpoints survive in forgotten call sites | ESLint `no-restricted-syntax`, ast-grep | 3 |
| paid-route-guard | Exported route handlers not created by the project's auth wrapper, or handlers that import a paid model SDK without calling the limiter, unless the route is on an explicit public allowlist | Build every handler through the wrapper | An unauthenticated paid endpoint costs money and leaks data, and no type check sees it | ESLint (custom) | 2 |
| server-client-markers | Server-path modules without a server-only marker, and browser-only modules without a client-only marker | Add the marker | It turns a runtime crash into a build error, whatever the import style | ESLint, architecture | 2 |

## Tests and verification

| Rule | Flags | Instead | Why | Tool | Repos |
|---|---|---|---|---|---|
| masked-exit-code | A test or lint run counted as passing when its exit code is masked (piped to `tail`, `; echo`, `\|\| true`, backgrounded, a subset flag), or a check that exits 0 after finding a problem | Use the suite's own foreground exit code; findings exit non-zero | Masked runs report green on a red suite | test, ast-grep (shell) | 2 |
| new-skip-in-diff | A newly added skip/xfail marker or snapshot update in a diff | Fix the code, or list the change with a reason the owner approves | A skip reads as a pass | test (diff guard, like the suppression guard) | 2 |
| fake-parity | A test double with no test that runs the same assertions against a recorded real response | Add the parity test | A fake that cannot fail approves the bug it fakes | test | 1 |
| harness-preconditions | Verification probes that default to a hard-coded server URL or never assert their own preconditions (right build, emulation on) | One module resolves the base URL and checks readiness and build identity | A probe against the wrong server reports green | test | 1 |
| network-in-tests | Test modules that open sockets with no network marker | An autouse socket guard; record and replay | The gate must not depend on credentials or spend money | test | 1 |
| sys-modules-in-tests | Writes to the module cache in tests other than through the monkeypatch fixture | Use the fixture | Stubs leak across the process and make results depend on order | ast-grep | 1 |
| fixed-waits | Fixed sleeps in tests beyond a small number, and awaited sleeps in server handlers or server actions | Poll a condition, or wait on the real signal | Guessed waits are the load flakes reviews keep re-running | ast-grep, ESLint | 2 |
| one-check-entry | Build or CI steps that call a different check script from the hook; CI that installs only runtime dependencies and then runs a suite needing dev ones | One check entry point and one declared test extra | Agents verify with the smaller gate, and the suite dies at collection unnoticed | test | 2 |
| dependency-lock | Duplicate lines in a requirements file, unpinned "latest" binary downloads in images, no lockfile check, no package-manager pin | One lock with hashes, checked in the hook | The image drifts between builds | test | 4 |

## Docs and repo hygiene

| Rule | Flags | Instead | Why | Tool | Repos |
|---|---|---|---|---|---|
| agent-doc-import | A CLAUDE.md that is not exactly an import of AGENTS.md, or an AGENTS.md over its line budget | CLAUDE.md = `@AGENTS.md`; AGENTS.md is a short map | One agent never reads the other file, and prose grows where checks belong | test | 6 |
| line-citations-in-agent-docs | `file.ext:NNN` citations in agent instruction files | Cite a symbol name | Line numbers drift silently and agents act on the wrong code | test | 2 |
| hand-written-counts | Counts, case totals or pass rates in docs that a script could render from stored data | Render them, or check them against the data | They drift within weeks | test | 4 |
| dead-doc-paths | Repo paths cited in Markdown, or in data files that feed generated docs, that do not exist and are not ignored | Fix or delete the reference | Docs keep describing removed or never-committed code | test | 5 |
| generated-file-fresh | Tracked generated files with no `--check` mode in the gate; build scripts that write environment values into tracked source | Diff the regenerated output in the hook; write env-derived output to an ignored file | Stale generated files ship, and one local build puts secrets in the working tree | test | 3 |
| suppression-without-checker | `noqa`, `type: ignore` or disable comments for a tool the repo does not configure | Configure the tool, or delete the comments | Suppressions nothing reads are noise that agents copy | test (in the baseline guard) | 3 |
| ignore-file-hygiene | Unanchored ignore patterns that match a directory name under a source root; ignore entries that match tracked files or nothing | Anchor patterns; test that no file under a source root is ignored | New source files vanish without warning, and the ignore file contradicts the repo | test | 3 |
| dead-lint-override | Lint override globs that match no tracked file | Fix the path | The guard looks present and protects nothing | test | 1 |
| duplicate-tools | Formatter-as-lint-rule plugins, ordering rules a formatter plugin already applies, two linters over the same files | One tool per job; the formatter runs `--check` | Duplicate tools fight and run slower | test (config check) | 3 |
| typed-lint-coverage | Source files outside every tsconfig, so typed rules cannot parse them | Include them; never baseline the parse error | Files no checker can read hide every other rule | ESLint | 3 |
| tracked-secrets | Tracked dotenv files and credential-shaped literals | Secret scanning in the pre-commit hook; a test that no dotenv file is tracked | Secrets travel with every clone | test (secret scanner) | 2 |
| infra-ids-in-templates | Literal cloud account IDs and resource ARNs in shared template folders | Placeholders filled at render time | Shared templates carry one project's infrastructure to every user | ast-grep | 1 |
| mirrored-constant | The same named constant defined as a literal in two languages of one codebase | Generate one copy from the other | The copies drift | test | 2 |
| cache-version-by-hand | A hand-maintained version constant inside a cache key | Derive keys from a component version registry, and test that every key builder includes it | Forgotten bumps serve stale results | test | 1 |

## Stack-specific

| Rule | Flags | Instead | Why | Tool | Repos |
|---|---|---|---|---|---|
| prefer-nullish (numbers, booleans) | `a \|\| <literal>` where `a` is typed number or boolean | `??` | `\|\|` replaces a deliberate 0 or false with the default | ESLint (typed) | 1 |
| async-ref-lock | A ref flag set before and reset after an awaited call in a hook, and returned as state | The data library's mutation primitive | Refs do not re-render and hide double submits | ESLint, ast-grep | 1 |
| abort-timeout | A new abort controller paired with a timer that aborts it | `AbortSignal.timeout(n)` | The pair leaks timers and gets copied to every call site | ESLint | 1 |
| nested-raf | A frame callback scheduled inside a frame callback to sequence state or focus | Derive in render, or an effect on the awaited state | The timer-ordering workaround in another form | ESLint | 1 |
| commented-out-code (JS) | Two or more consecutive comment lines that parse as code | Delete them; git keeps history | Agents copy commented alternatives as live options | ESLint | 1 |
| duplicate-path-aliases | Sub-path aliases that duplicate a parent alias | One alias per layer | Two spellings per module defeat path-based boundary rules | test | 1 |
| hand-rolled-frontmatter | Regex front-matter or YAML-subset parsers when the framework provides a schema-validated content layer | Read through the content layer | Two parsers of one source disagree on types | ESLint | 1 |
| token-only-colours | Hex or rgb colour literals in stylesheets outside the token file | A custom property | Hardcoded colours ignore theming and drift | Stylelint | 1 |
| no-warning-comments (tune) | `xxx` matched inside placeholder IDs | Match only as a standalone marker | False positives teach people to ignore the rule | ESLint | 1 |
| shell-use-before-define | A shell function called at top level before its definition | Define helpers first; shellcheck at warning level | The call fails with "command not found" and the intended exit code is lost | shellcheck | 1 |
| shell-function-length | Shell functions over a line cap | Extract helpers, or move logic to a tested module | No other tool caps shell size | test (script) | 1 |
| regex-shell-split | Regex splitting of shell command strings on separators | A real shell lexer, with heredoc bodies stripped explicitly | Quotes, heredocs and backgrounding each produced a separate bug | ast-grep | 1 |
| portable-hook-flags | Platform-specific flags in hook scripts (BSD-only `stat`, `sed -i ''`, `date -j`) without a fallback | POSIX forms, or a platform test | A hook that silently misbehaves on one OS is worse than none | ast-grep (bash) | 1 |
| test-seams-in-prod | Environment switches for fakes or test modes read in non-test code | Put fakes on PATH, or inject the dependency | Production grows branches only tests take | ast-grep | 1 |
| ui-gate-predicate | UI capability checks that use a role or staff identity where the server uses account entitlement | Import the shared server predicate | Users see refused controls, or are denied paid ones | architecture | 1 |

## Parked
- **Background job launches (`nohup`, `&`, detached `Popen`)**: duplicate jobs have happened when two
  backgrounding layers stack. Not enforced: a rule here must not restrict legitimate background work. Needs
  research into a launcher pattern (PID file + log path) before any check exists.
