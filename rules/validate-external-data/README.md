# validate-external-data (ESLint `lintel/validate-external-data`, ast-grep `validate-external-data`)

**Why.** `data = resp.json()` is typed by hope. When the API renamed a field, the error surfaced three layers away
as a `KeyError` (`undefined is not a function` in JS), far from the response that caused it.

**Flags.** `JSON.parse(...)` and zero-arg `.json()` calls whose result is not passed straight into
`.parse/.safeParse/.parseAsync/.safeParseAsync`. Python: `json.loads(...)`, `json.load(...)` and zero-arg `.json()`
(awaited or not) that are not the first argument of `model_validate`, `model_validate_json`, `validate_python`,
`validate_json`, `parse_obj`, `parse_raw` or `parse`. `json.loads(json.dumps(x))` (a deep copy) is allowed.

**Instead.** Validate at the entry point: `const body = Body.parse(await res.json())`,
`Config.model_validate(json.loads(text))`, `TypeAdapter(list[Row]).validate_python(resp.json())`. Everything past
the adapter then works with typed data.
