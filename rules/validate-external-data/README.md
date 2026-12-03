# validate-external-data (ESLint `lintel/validate-external-data`, Python `LNT005`)

**Why.** Data from HTTP, files and queues is typed by hope. A bare `await res.json()` (228 in the audited repos)
or `JSON.parse` (70) lets a shape change surface three layers away as `undefined is not a function`.

**Flags.** `JSON.parse(...)` and zero-arg `.json()` calls whose result is not passed straight into
`.parse/.safeParse/.parseAsync/.safeParseAsync`; Python `json.loads/json.load(...)` and `.json()` not passed straight
into `model_validate`, `validate_python`, `validate_json`, `parse_obj`, `parse_raw` or `parse`.

**Instead.** Validate at the entry point: `const body = Body.parse(await res.json())`,
`Config.model_validate(json.loads(text))`. Everything past the adapter then works with typed data.
