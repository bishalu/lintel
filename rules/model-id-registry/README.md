# model-id-registry (ESLint `lintel/model-id-registry`, Python `LNT003`). Report-only (warn) in v0.1.x

**Why.** Model IDs scattered across call sites (401 literals in the audited repos) turn "use Haiku 5.5 for the
bakeoff instead of Gemini" into a hunt, and the same role ends up on different models in different files.

**Flags.** String literals shaped like provider model IDs (`claude-*<digit>`, `us.anthropic.claude-*`, `gemini-<digit>`,
`gpt-<digit>`, `o<digit>-mini|pro`) outside the registry module(s). Tests are exempt in the ESLint config.

**Instead.** One registry keyed by *role*, where every backend, including the Claude CLI, is just an entry:

```python
MODELS = {
    "judge":   Model(backend="api",        id="claude-haiku-5-5"),
    "planner": Model(backend="claude-cli", id="claude-opus-5-5"),
}
```

Call sites ask for `MODELS["judge"]`. Option: `registryFiles` / `registry-files`. Becomes `error` once the audit
says the baseline is manageable.
