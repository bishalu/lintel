# validate-external-data (ESLint `lintel/validate-external-data`, ast-grep `validate-external-data`)

**Why.** `data = resp.json()` is typed by hope. When the API renamed a field, the error surfaced three layers away
as a `KeyError` (`undefined is not a function` in JS), far from the response that caused it.

**Flags (JS).** `JSON.parse(...)` (also as `window.JSON.parse`, or passed on: `res.text().then(JSON.parse)`) and
zero-argument `.json()` calls, unless the result is:

- the first argument of a `.parse`, `.safeParse`, `.parseAsync` or `.safeParseAsync` call. `await`, TypeScript casts,
  `?.` and `.catch(...)` in between are fine. `Date.parse`, `URL.parse` and the `parse` of `path`, `url`,
  `querystring` and `qs` do not count: they convert text and check no shape.
- the second argument, in the libraries that take the schema first: Valibot (`v.parse(Body, data)`, `v.safeParse`) and
  TypeBox (`Value.Parse(Body, data)`, `Value.Decode`). The rule goes by the import.
- validated by the next step of a promise chain: `.then(Body.parse)` or `.then((d) => Body.parse(d))`.
- typed `unknown`: `const raw: unknown = await res.json()` or `(await res.json()) as unknown`.
- held in a variable that is only ever passed to such a schema call:
  `const raw = await res.json(); return Body.parse(raw)`.

**Flags (Python).** `json.loads(...)`, `json.load(...)` and zero-argument `.json()` (awaited or not), unless the
result is:

- the first argument of `model_validate`, `model_validate_json`, `validate_python`, `validate_json`, `parse_obj`,
  `parse_raw` or `parse`.
- assigned to a variable that the next statement validates that way, and uses for nothing else. The next statement may
  be a `try` that starts with the validation, or the one after the `with` block that read the file.

`from json import load` or `loads` is flagged at the import, because the rule only follows `json.loads`.

A deep copy, `JSON.parse(JSON.stringify(x))` or `json.loads(json.dumps(x))`, is allowed in both.

**Instead.** Validate at the entry point: `const body = Body.parse(await res.json())`,
`Config.model_validate(json.loads(text))`, `TypeAdapter(list[Row]).validate_python(resp.json())`. Everything past
the adapter then works with typed data.

In Python, write `import json` and `json.loads(...)`.

**Known limits.**

- Any other object with a `.parse` method is taken for a schema, such as a YAML or date parser.
- JS: for a name imported from your own module, `x.parse(a, b)` counts as validation of both `a` and `b`, because `x`
  may be a schema or a re-exported Valibot. A validator with another method name (`ajv`, `yup`) is not recognised.
- JS: `if (!result.success) log.warn(raw)` after `const result = Body.safeParse(raw)` is flagged, because a log call
  looks like any other use. Type it, `const raw: unknown = await res.json()`, or log `result.error`.
- JS: `lines.map(JSON.parse)` and `const { parse } = JSON` are not seen.
- JS: a value typed `unknown` and later cast (`raw as Track[]`) is not followed.
- JS: a variable assigned after its declaration, a promise awaited into a second variable, and a function that returns
  `unknown` are flagged although they can be safe. Use `Body.parse(await res.json())`, or a `const` typed `unknown`.
- Python: only the next statement is read. A later use of the raw variable is not seen, and validation further down is
  not either, so that code is flagged.
- Python: `import json as j`, and other parsers such as `orjson` and `yaml`, are not checked.
