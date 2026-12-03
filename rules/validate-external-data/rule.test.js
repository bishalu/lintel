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
  ],
  invalid: [
    // Real pattern: 228 bare .json() calls and 70 bare JSON.parse calls across the audited repos.
    { code: "const data = await res.json(); setTracks(data.tracks);", errors: [{ messageId: 'unvalidated' }] },
    { code: "const cfg = JSON.parse(fs.readFileSync(p, 'utf8'));", errors: [{ messageId: 'unvalidated' }] },
    { code: "return (await fetch(url)).json();", errors: [{ messageId: 'unvalidated' }] },
    { code: "const data = (await res.json()) as Track[];", errors: [{ messageId: 'unvalidated' }] },
  ],
});
