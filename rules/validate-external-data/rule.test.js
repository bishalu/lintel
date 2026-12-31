import { ruleTester } from '../../tests/rule-tester.js';
import rule from './rule.js';

ruleTester.run('validate-external-data', rule, {
  valid: [
    "const body = Body.parse(await res.json());",
    "const result = Body.safeParse(JSON.parse(text));",
    "const body = await Body.parseAsync(await req.json());",
    "const x = JSON.stringify(obj);",
    "const v = schema.parse(JSON.parse(raw));",
    // Deep clone of internal data, not external input.
    "const copy = JSON.parse(JSON.stringify(state));",
    // Known false positive: `unknown` cannot be used until something narrows it.
    "async function f(r) { const raw: unknown = await r.json(); return raw; }",
    "const raw = (await r.json()) as unknown;",
    // Known false positive: held in a variable whose every use is a schema call.
    "async function f(r) { const raw = await r.json(); return S.parse(raw); }",
    "const raw = await r.json(); const a = A.safeParse(raw); const b = B.safeParse(raw);",
    "const raw = JSON.parse(text); const load = () => S.parse(raw as object);",
    // Known false positive: TypeScript casts, optional chaining and .catch() on the way to the schema.
    "const body = Body.parse((await r.json()) as object);",
    "const body = Body?.parse(await r?.json());",
    "const body = Body.safeParse(await req.json().catch(() => null));",
    "const raw: unknown = await req.json().catch(() => null);",
    // Known false positive: JSON inside JSON. The outer JSON.parse is the one that is checked.
    "const body = Body.parse(JSON.parse(await r.json()));",
    "const body = Body.parse(JSON.parse(JSON.parse(text)));",
    // A schema that happens to be called `url` or `path` is still a schema.
    "const url = z.string().url(); const u = url.parse(await r.json());",
    "import { path } from './schemas'; const p = path.parse(await r.json());",
  ],
  invalid: [
    // Real pattern: a response body read with .json() and used directly.
    { code: "const data = await res.json(); setTracks(data.tracks);", errors: [{ messageId: 'unvalidated' }] },
    { code: "const cfg = JSON.parse(fs.readFileSync(p, 'utf8'));", errors: [{ messageId: 'unvalidated' }] },
    { code: "return (await fetch(url)).json();", errors: [{ messageId: 'unvalidated' }] },
    { code: "const data = (await res.json()) as Track[];", errors: [{ messageId: 'unvalidated' }] },
    // Known false negative: these `parse` methods convert text, they do not validate a shape.
    { code: "const t = Date.parse(await r.json());", errors: [{ messageId: 'unvalidated' }] },
    { code: "const u = URL.parse(await r.json());", errors: [{ messageId: 'unvalidated' }] },
    { code: "import path from 'node:path'; const p = path.parse(await r.json());", errors: [{ messageId: 'unvalidated' }] },
    { code: "import * as p from 'path'; const q = p.parse(await r.json());", errors: [{ messageId: 'unvalidated' }] },
    { code: "const qs = require('qs'); const q = qs.parse(await r.json());", errors: [{ messageId: 'unvalidated' }] },
    { code: "const data = JSON.parse(await r.json());", errors: [{ messageId: 'unvalidated' }] },
    // The schema ran, but the unvalidated value is what gets used.
    { code: "async function f(r) { const raw = await r.json(); S.parse(raw); return raw.id; }", errors: [{ messageId: 'unvalidated' }] },
    { code: "export const raw = await r.json(); S.parse(raw);", errors: [{ messageId: 'unvalidated' }] },
    { code: "const raw = await r.json(); S.parse(raw); export { raw };", errors: [{ messageId: 'unvalidated' }] },
    { code: "const { id } = await r.json(); S.parse(id);", errors: [{ messageId: 'unvalidated' }] },
    { code: "let raw = await r.json(); raw = fix(raw); S.parse(raw);", errors: [{ messageId: 'unvalidated' }] },
    { code: "const raw = await r.json(); { const raw = other; S.parse(raw); }", errors: [{ messageId: 'unvalidated' }] },
    { code: "const raw = await r.json(); S.parse(defaults, raw);", errors: [{ messageId: 'unvalidated' }] },
    // `unknown` is only a step on the way to a type nobody checked.
    { code: "const data = (await r.json()) as unknown as Track[];", errors: [{ messageId: 'unvalidated' }] },
    { code: "const data = JSON.parse(text) satisfies unknown;", errors: [{ messageId: 'unvalidated' }] },
    { code: "const data = await r.json().catch(() => null);", errors: [{ messageId: 'unvalidated' }] },
  ],
});
