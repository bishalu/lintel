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
    "import v = require('valibot'); const b = v.parse(Body, await r.json());",
    "import Body = Schemas.Body; const b = Body.parse(await r.json());",
    // A schema that happens to be called `url` or `path` is still a schema.
    "const url = z.string().url(); const u = url.parse(await r.json());",
    "import { path } from './schemas'; const p = path.parse(await r.json());",
    // Known false positive: libraries that take the schema first and the data second.
    "import * as v from 'valibot'; const b = v.parse(Body, await r.json());",
    "import * as v from 'valibot'; const b = v.safeParse(Body, JSON.parse(text));",
    "import { parse } from 'valibot'; const b = parse(Body, await r.json());",
    "import * as v from 'valibot'; const raw = await r.json(); const b = v.parse(Body, raw);",
    "import { Value } from '@sinclair/typebox/value'; const b = Value.Parse(Body, await r.json());",
    "import { Value } from 'typebox/value'; const b = Value.Decode(Body, await r.json());",
    "import Value from 'typebox/value'; const b = Value.Parse(Body, await r.json());",
    // The project may re-export such a library, so an imported name gets the benefit of the doubt.
    "import { v } from './schemas'; const b = v.parse(Body, await r.json());",
    // Known false positive: validated by the next step of the promise chain.
    "const b = await r.json().then(Body.parse);",
    "const b = await r.json().then((d) => Body.parse(d));",
    "r.json().then((d: unknown) => use(d));",
    "r.json().then(function (d) { return Body.parse(d); });",
    "const b = await fetch(u).then((r) => r.json()).then((d) => Body.parse(d));",
    "const b = Body.parse(await fetch(u).then((r) => r.json()));",
    "const b = await r.text().then(JSON.parse).then(Body.parse);",
    "import * as v from 'valibot'; r.json().then((d) => v.parse(Body, d));",
    // A local JSON is not the global one.
    "import { JSON } from './json5'; const a = JSON.parse(text);",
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
    // Known false negative: other ways to reach the same calls.
    { code: "const d = await r.text().then(JSON.parse);", errors: [{ messageId: 'unvalidated' }] },
    { code: "const d = window.JSON.parse(t);", errors: [{ messageId: 'unvalidated' }] },
    { code: "const d = JSON['parse'](t);", errors: [{ messageId: 'unvalidated' }] },
    { code: "const d = await r['json']();", errors: [{ messageId: 'unvalidated' }] },
    // Known false negative: these convert text.
    { code: "import path from 'node:path'; const p = path.win32.parse(await r.json());", errors: [{ messageId: 'unvalidated' }] },
    { code: "const t = globalThis.Date.parse(await r.json());", errors: [{ messageId: 'unvalidated' }] },
    { code: "r.json().then(Date.parse);", errors: [{ messageId: 'unvalidated' }] },
    // In these libraries the first argument is the schema, not the data.
    { code: "import * as v from 'valibot'; const b = v.parse(await r.json(), Body);", errors: [{ messageId: 'unvalidated' }] },
    { code: "import * as v from 'valibot'; r.json().then(v.parse);", errors: [{ messageId: 'unvalidated' }] },
    { code: "import { Value } from 'typebox/value'; const b = Value.Check(Body, await r.json());", errors: [{ messageId: 'unvalidated' }] },
    // TypeScript's own imports, which name their module differently or not at all.
    { code: "import cfg = require('./cfg'); cfg.check(await r.json());", errors: [{ messageId: 'unvalidated' }] },
    { code: "import cfg = NS.cfg; cfg.check(await r.json()); cfg(await r.json());", errors: [{ messageId: 'unvalidated' }, { messageId: 'unvalidated' }] },
    { code: "import path = require('node:path'); const p = path.parse(await r.json());", errors: [{ messageId: 'unvalidated' }] },
    // The chain validates nothing, or not everything.
    { code: "r.json().then((d) => use(d));", errors: [{ messageId: 'unvalidated' }] },
    { code: "r.json().then((d) => { Body.parse(d); return d.id; });", errors: [{ messageId: 'unvalidated' }] },
    { code: "r.json().then(({ id }) => use(id));", errors: [{ messageId: 'unvalidated' }] },
    { code: "r.json().then(() => done());", errors: [{ messageId: 'unvalidated' }] },
    { code: "fetch(u).then((r) => r.json()).then(use);", errors: [{ messageId: 'unvalidated' }] },
    // Known limit: the rule cannot tell a log call from a real use. Type `raw` as unknown, or log result.error.
    { code: "const raw = await r.json(); const result = Body.safeParse(raw); if (!result.success) log.warn(raw);", errors: [{ messageId: 'unvalidated' }] },
  ],
});
