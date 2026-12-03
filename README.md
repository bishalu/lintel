# lintel

Shared lint rules for every repo: the beam that holds the doorway up. ESLint flat configs, a Ruff base, strict
Pyright, and custom checks that turn recurring review corrections into errors. Every message says what to do
instead and links to the rule's README.

## Use

```js
// eslint.config.js   (package.json: "lintel": "git+https://github.com/bishalu/lintel.git#v0.1.0")
import next from 'lintel/next';           // or lintel/base, lintel/node, lintel/react, lintel/astro
export default [...next, ...repoRules];
```
Python: add as a submodule at `.lint-config/` and see [python/README.md](python/README.md).
Start a new repo from `bishalu/repo-template`, which wires both.

| Export | Adds |
|---|---|
| `base` | type escape hatches, swallowed errors, size caps, workaround comments, lintel rules |
| `node` | base + Node globals |
| `react` | base + react-hooks (incl. compiler rules) + [timer-ordering ban](react/README.md) |
| `next` | react + `@next/next` core-web-vitals |
| `astro` | base + eslint-plugin-astro, lintel rules in `.astro` frontmatter |

Rules: see [`rules/`](rules). Each folder holds `rule.js` (ESLint) and/or `rule.py` (Python/shell), tests built
from real bad code, and a README. Ideas not yet built: [CANDIDATES.md](CANDIDATES.md).

## Develop
`npm install && npm run setup-hooks && npm test`. The pre-push hook runs the same `npm run check` (tests + dogfood lint). There's no hosted
CI, by choice. Adding a rule: write `rule.test.js`/`test_rule.py` from a real bad example first, watch it fail, then
the rule, then its README. A size-cap or severity change is a version bump; repos pin tags.
