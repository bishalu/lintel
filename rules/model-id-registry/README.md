# model-id-registry (ESLint `lintel/model-id-registry`, ast-grep `model-id-registry`)

**Why.** A script names `"claude-haiku-5-5"` in one call and a helper names `"gemini-3.8-flash"` for the same job.
Switching the model for that job then means hunting string literals across the repo, and the same role ends up on
different models in different files.

**Flags.** String literals shaped like provider model IDs (`claude-*<digit>`, `us.anthropic.claude-*`,
`gemini-<digit>`, `gpt-<digit>`, `o<digit>-mini|pro`) outside the registry module. Tests are exempt in the ESLint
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
