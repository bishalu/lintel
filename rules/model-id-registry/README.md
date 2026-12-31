# model-id-registry (ESLint `lintel/model-id-registry`, ast-grep `model-id-registry`)

**Why.** A script names `"claude-haiku-5-5"` in one call and a helper names `"gemini-3.8-flash"` for the same job.
Switching the model for that job then means hunting string literals across the repo, and the same role ends up on
different models in different files.

**Flags.** Strings that are, as a whole, a provider model ID, outside the registry module:

- `claude-*<digit>`, `gemini-<digit>`, `gpt-<digit>`, `chatgpt-<digit>`, `gpt-oss-<size>`, `o1`, `o3`, `o4`, `o<digit>-mini|pro`
- the same with a region, vendor or gateway in front: `us.anthropic.claude-*`, `openai/gpt-5`, `openai:gpt-5`,
  `openrouter/anthropic/claude-*`

After the version, only suffixes that model names use may follow (`-mini`, `-pro`, `-preview`, dates and so on), so
`gpt-5-column`, `gpt-4.png` and a sentence that starts with a model ID are not flagged.

Tests are exempt in the ESLint
config. A warning by default; a repo that has a registry makes it an error (`ast-grep scan --error=model-id-registry`,
ESLint `'error'`). Calling the Claude CLI is never flagged: only the model ID literal is.

**Instead.** One registry keyed by *role*, where every backend, including the Claude CLI, is an entry:

```python
# ast-grep-ignore: model-id-registry  reason=models registry; until=2027-06-30

MODELS = {
    "judge":   Model(backend="api",        id="claude-haiku-5-5"),
    "planner": Model(backend="claude-cli", id="claude-opus-5-5"),
}
```

Call sites ask for `MODELS["judge"]`. The registry's first line is a file-level `ast-grep-ignore` (a blank line must
follow it). ESLint option: `registryFiles`.

**Known limits.**

- `o1`, `o3` and `o4` are also plausible names for something else, such as an element ID. That is one reason the rule
  is a warning by default.
- `claude-<word>-<digit>` is flagged whatever the word is, so the CSS class `claude-panel-2` is too.
- A new suffix, vendor prefix or model family is missed until it is added to the pattern, in both `rule.js` and the
  `.yml` (a test keeps them equal).
- IDs without a version digit, and IDs built from parts (`` `gpt-${version}` ``), are missed.
