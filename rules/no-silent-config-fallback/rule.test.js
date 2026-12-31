import { ruleTester } from '../../tests/rule-tester.js';
import rule from './rule.js';

ruleTester.run('no-silent-config-fallback', rule, {
  valid: [
    // Read through a validated settings schema instead.
    "const settings = Settings.parse(process.env); fetch(settings.BACKEND_URL);",
    // Fallbacks are fine inside the settings module itself (the schema default lives there).
    { code: "export const url = process.env.BACKEND_URL ?? 'http://localhost:8000';", filename: 'src/config/settings.ts',
      options: [{ settingsFiles: ['**/config/settings.ts'] }] },
    // Plain access with no fallback is not this rule's concern.
    "const token = process.env.API_TOKEN;",
    // A condition, not a default.
    "const mode = process.env.CI ? 'a' : 'b';",
    "const mode = process.env.A ? process.env.B : 'c';",
    "const v = process.env.MODE?.startsWith('prod') || force;",
    // Known false positive: `||` as a condition gives no variable a value.
    "if (process.env.CI || isLocal) skip();",
    "const quiet = !(process.env.CI || verbose);",
    "const reporter = (process.env.CI || verbose) ? 'dot' : 'spec';",
    // Known false positive: a missing value stays missing.
    "const token = process.env.TOKEN || undefined;",
    "const port = process.env.PORT ? Number(process.env.PORT) : undefined;",
    // Some other `env`.
    "const a = x.env.A ?? 'z';",
    "const a = env.A ?? 'z';",
    "const env = loadSettings(); const a = env.A ?? 'z';",
    "const env = process.env; function f(env) { return env.A ?? 'z'; }",
    "import { env } from './settings'; const a = env.A ?? 'z';",
    // Known false positive: another variable is not a default, and a missing value stays missing.
    "const a = process.env.A ?? process.env.B;",
    "const a = process.env.A || process.env.B || process.env.C;",
    "const { A, B } = process.env; const a = A ?? B;",
    "const a = process.env.A ? process.env.A : process.env.B;",
    "const a = process.env.A || import.meta.env.A;",
    "const a = process.env.A ?? process.env.B ?? null;",
    // Known false positive: only the truth of the expression is used, or nothing is.
    "const ci = Boolean(process.env.CI || process.env.GITHUB_ACTIONS || local);",
    "if (process.env.CI ?? local) go();",
    "import env = require('./env'); const a = env.A ?? 'x';",
    "(process.env.CI || local) && go();",
    "const ci = !!(process.env.CI || local);",
    "process.env.TOKEN || fail('TOKEN is not set');",
    "const port = process.env.PORT; if (port || local) go();",
    // The name is some other value.
    "const { PORT } = process.env; function f(PORT) { return PORT || 3000; }",
    "const port = options.port; listen(port || 3000);",
    "const { PORT } = options; listen(PORT || 3000);",
    "const known = process.env.PORT === '1'; listen(known || 3000);",
  ],
  invalid: [
    // Real pattern: a demo app's backend client. A missing BACKEND_URL silently pointed prod at localhost.
    { code: "export function backend() { return process.env.BACKEND_URL || 'http://localhost:8000'; }",
      errors: [{ messageId: 'fallback' }] },
    // Real pattern: an end-to-end test. Hardcoded deploy URL as a silent default.
    { code: "const FRONTEND = process.env.APP_FRONTEND_URL ?? 'https://example-frontend.a.run.app';",
      errors: [{ messageId: 'fallback' }] },
    { code: "const { PORT = '3000' } = process.env;", errors: [{ messageId: 'fallback' }] },
    { code: "const port = process.env['PORT'] ?? 3000;", errors: [{ messageId: 'fallback' }] },
    // Known false negative: `process.env` under another name.
    { code: "const env = process.env; const host = env.HOST ?? 'x';", errors: [{ messageId: 'fallback' }] },
    { code: "const env = process.env as Record<string, string>; const load = () => env.HOST ?? 'x';", errors: [{ messageId: 'fallback' }] },
    { code: "const { env } = process; const host = env.HOST ?? 'x';", errors: [{ messageId: 'fallback' }] },
    { code: "import { env } from 'node:process'; const host = env.HOST ?? 'x';", errors: [{ messageId: 'fallback' }] },
    { code: "const env = process.env; const { PORT = '3000' } = env;", errors: [{ messageId: 'fallback' }] },
    // Known false negative: TypeScript casts and optional chaining.
    { code: "const host = (process.env.H as string) || 'x';", errors: [{ messageId: 'fallback' }] },
    { code: "const host = process.env.H! || 'x';", errors: [{ messageId: 'fallback' }] },
    { code: "const host = process?.env?.H ?? 'x';", errors: [{ messageId: 'fallback' }] },
    { code: "const host = (process.env as Env).H ?? 'x';", errors: [{ messageId: 'fallback' }] },
    // Known false negative: the value is converted first.
    { code: "const host = process.env.H?.trim() || 'x';", errors: [{ messageId: 'fallback' }] },
    { code: "const hosts = process.env.HOSTS?.split(',').map((h) => h.trim()) ?? ['x'];", errors: [{ messageId: 'fallback' }] },
    { code: "const port = Number(process.env.PORT) || 3000;", errors: [{ messageId: 'fallback' }] },
    { code: "const port = parseInt(process.env.PORT ?? '', 10);", errors: [{ messageId: 'fallback' }] },
    // Known false negative: a default written as a conditional or an assignment.
    { code: "const port = process.env.P ? process.env.P : '3';", errors: [{ messageId: 'fallback' }] },
    { code: "const port = process.env.P ? Number(process.env.P) : 3;", errors: [{ messageId: 'fallback' }] },
    { code: "process.env.TZ ??= 'UTC';", errors: [{ messageId: 'fallback' }] },
    // A default inside a condition's operand is still a default.
    { code: "if ((process.env.MODE || 'dev') === 'dev') start();", errors: [{ messageId: 'fallback' }] },
    { code: "switch (mode) { case process.env.MODE || 'dev': go(); }", errors: [{ messageId: 'fallback' }] },
    { code: "if (start(process.env.MODE || 'dev')) go();", errors: [{ messageId: 'fallback' }] },
    // Known false negative: the variable is read into a const first.
    { code: "const { PORT } = process.env; listen(PORT || 3000);", errors: [{ messageId: 'fallback' }] },
    { code: "const { PORT: port } = process.env; listen(port ?? 3000);", errors: [{ messageId: 'fallback' }] },
    { code: "const port = process.env.PORT; listen(port || 3000);", errors: [{ messageId: 'fallback' }] },
    { code: "const port = process.env.PORT; const n = port ? Number(port) : 3000;", errors: [{ messageId: 'fallback' }] },
    { code: "const port = Number(process.env.PORT); listen(port || 3000);", errors: [{ messageId: 'fallback' }] },
    { code: "const url = process.env.A ?? process.env.B; open(url ?? 'x');", errors: [{ messageId: 'fallback' }] },
    // Known false negative: other ways to write the same default.
    { code: "const port = !process.env.PORT ? 3000 : process.env.PORT;", errors: [{ messageId: 'fallback' }] },
    { code: "const port = globalThis.process.env.PORT ?? 3000;", errors: [{ messageId: 'fallback' }] },
    { code: "const port = +process.env.PORT || 3000;", errors: [{ messageId: 'fallback' }] },
    // A const that names itself must not send the rule round in circles.
    { code: "const port = port ?? process.env.PORT ?? 3000;", errors: [{ messageId: 'fallback' }] },
    // A chain that ends in a default is one finding.
    { code: "const a = process.env.A ?? process.env.B ?? 'x';", errors: [{ messageId: 'fallback' }] },
    { code: "const a = process.env.A || options.a || 'x';", errors: [{ messageId: 'fallback' }] },
    { code: "const a = options.a ?? process.env.A ?? 'x';", errors: [{ messageId: 'fallback' }] },
    { code: "const a = Number(process.env.A ?? process.env.B) || 1;", errors: [{ messageId: 'fallback' }] },
    { code: "const a = process.env.A ?? 'x' ?? null;", errors: [{ messageId: 'fallback' }] },
    // Known false negative: with ?? the default decides the condition.
    { code: "const cache = Boolean(process.env.CACHE ?? true);", errors: [{ messageId: 'fallback' }] },
    { code: "if (process.env.CACHE ?? true) enable();", errors: [{ messageId: 'fallback' }] },
    // Known false negative: the statement's value is unused, but it sets the default.
    { code: "process.env.PORT || (cfg.port = 3000);", errors: [{ messageId: 'fallback' }] },
    // Known false negative: process under its imported name.
    { code: "import proc from 'node:process'; const p = proc.env.PORT ?? 3000;", errors: [{ messageId: 'fallback' }] },
    { code: "import * as proc from 'node:process'; const p = proc.env.PORT ?? 3000;", errors: [{ messageId: 'fallback' }] },
  ],
});

ruleTester.run('no-silent-config-fallback message', rule, {
  valid: [],
  invalid: [{
    code: "const a = process.env.A || 'x';",
    errors: [{ message: /Settings schema.*rules\/no-silent-config-fallback\/README\.md/s }],
  }],
});
