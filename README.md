# lintel

**Lint rules and a commit check for code that AI agents write.** When an agent makes one of the usual mistakes, the
commit is refused, and the message tells the agent what to write instead.

Say you ask an agent for a function that loads an order. What comes back looks fine and works on your laptop. Then
someone deploys it without setting `API_HOST`, and production quietly asks `localhost` for every order.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/commit-dark.svg">
  <img alt="A commit is refused because one line falls back to localhost and another returns unchecked data. Both lines are corrected, and the commit goes through." src="docs/images/commit-light.svg">
</picture>

You could correct the agent yourself, and you'd do it again next week in another project. lintel makes the correction
once, as a rule, and every project that uses it gets the same answer.

## What it catches

| The agent writes | lintel asks for | Checked in |
|---|---|---|
| `process.env.PORT ?? 3000` | [Settings that fail when a value is missing](rules/no-silent-config-fallback/README.md) | JS, TS, Python |
| `const order = await res.json()` | [A schema check where the data comes in](rules/validate-external-data/README.md) | JS, TS, Python |
| `"/Users/alice/data/orders.csv"` | [A path that works on other machines](rules/no-hardcoded-data-paths/README.md) | JS, TS, Python |
| `setTimeout(render, 0)` | [Code that doesn't depend on lucky timing](rules/no-timer-ordering/README.md) | React |
| `pkill -f worker` | [A pattern that can't match your editor too](rules/anchored-process-match/README.md) | Shell |
| `sys.path.insert(0, "..")` | [A package you install](rules/no-sys-path-hacks/README.md) | Python, shell |
| `console.log(order)` | [The project's own logger](rules/one-logger/README.md) | JS, TS, Python |
| `"claude-haiku-5-5"` in five files | [One list of the models you use](rules/model-id-registry/README.md) (a warning) | JS, TS, Python |

It also covers `any`, empty `catch` blocks, leftover `TODO` comments, and files or functions that have grown too long.

## What happens when you commit

When a check fails, the quickest way out is to switch the check off, and agents do take it. So lintel watches for that
too.

1. **It looks for secrets**, such as an API key in the files you're committing.
2. **It runs the lint rules and your project's own steps**, on exactly what you staged.
3. **It refuses new exceptions.** An added `eslint-disable` or `noqa`, or an edit to the lint settings, needs the
   project owner's approval. An exception also needs a reason and an end date.
4. **It checks again when you push**, so a commit made with `--no-verify` is still caught.

[How the gate works](docs/gate.md) has the settings, and says what the gate can't stop.

## Try the lint rules

In a TypeScript project, add lintel as a submodule and install it from there:

```sh
git submodule add https://github.com/bishalu/lintel .lint-config
git -C .lint-config checkout v0.4.0
npm install -D ./.lint-config eslint@9 typescript@5 typescript-eslint
```

```js
// eslint.config.js
import node from 'lintel/node';   // or lintel/base, lintel/react, lintel/next, lintel/astro

export default [...node];
```

Then run `npx eslint .`. For Python and shell, see [the Python guide](python/README.md). To add the commit check as
well, start from [repo-template](https://github.com/bishalu/repo-template), which has everything connected, or
[add it to a project you already have](docs/gate.md#migrating-a-repo).

## How a mistake becomes a rule

Every rule starts with code that really went wrong. That code becomes a test that has to fail, then comes the rule that
makes it pass, and then a short page on why the rule exists and what to do instead. The
[list of ideas](CANDIDATES.md) shows what may come next.

To work on lintel itself, run `npm ci && npm run setup-hooks`, and `npm run check` before you push. The same checks run
on Linux and macOS for every pull request.

[MIT license](LICENSE) · [Changelog](CHANGELOG.md)
