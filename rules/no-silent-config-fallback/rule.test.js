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
  ],
});

ruleTester.run('no-silent-config-fallback message', rule, {
  valid: [],
  invalid: [{
    code: "const a = process.env.A || 'x';",
    errors: [{ message: /Settings schema.*rules\/no-silent-config-fallback\/README\.md/s }],
  }],
});
