# lintel

Shared lint rules for every repo: the beam that holds the doorway up. ESLint flat configs, a Ruff base, strict
Pyright, ast-grep rules for Python and shell, and a guard that keeps baselines shrinking. Every message says what to
do instead and links to the rule's README. A recurring correction becomes a rule here through
[`/correct`](https://github.com/bishalu/repo-template/tree/main/.claude/skills/correct): fixed at the highest level
that works, proved on a real past mistake, and dropped once its mistake can no longer happen.

## Use

```js
// eslint.config.js   (package.json: "lintel": "file:.lint-config", the submodule is the one pin)
import next from 'lintel/next';           // or lintel/base, lintel/node, lintel/react, lintel/astro
export default [...next, ...repoRules];
```
Add lintel as a submodule at `.lint-config/`; Python, shell, the guard and the doc check:
[python/README.md](python/README.md). The commit and push gate (`gate/`, the agent guard in `claude/`) is shared
too: a repo carries the stub `scripts/check`, a `lintel.toml` and its own steps ([The gate](python/README.md#the-gate)).
Start a new repo from `bishalu/repo-template`, which wires both.

| Export | Adds |
|---|---|
| `base` | type escape hatches, swallowed errors, size caps, workaround comments, lintel rules |
| `node` | base + Node globals |
| `react` | base + react-hooks (incl. compiler rules) + [`no-timer-ordering`](rules/no-timer-ordering/README.md) |
| `next` | react + `@next/next` core-web-vitals |
| `astro` | base + eslint-plugin-astro, lintel rules in `.astro` frontmatter |

Rules: see [`rules/`](rules). Each folder holds `rule.js` (ESLint) and/or `<rule>.yml` (ast-grep, Python/shell), and
a README (Why, Flags, Instead). Tests are built from real bad code: `rule.test.js` beside the rule,
`tests/ast-grep/` for ast-grep. Python env and `sys.path` bans are Ruff `banned-api` entries in
`python/ruff-base.toml`. Ideas not yet built: [CANDIDATES.md](CANDIDATES.md).

## Develop
`npm install && npm run setup-hooks && npm test`. The pre-push hook runs the same `npm run check` (tests + dogfood lint). There's no hosted
CI, by choice. Adding a rule: write its test from a real bad example first (`rule.test.js`, or a
`tests/ast-grep/<rule>-test.yml` case), watch it fail, then the rule, then its README. A size-cap or severity change is a version bump; repos pin tags.
