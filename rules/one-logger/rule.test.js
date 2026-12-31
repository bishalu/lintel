import { ruleTester } from '../../tests/rule-tester.js';
import rule from './rule.js';

ruleTester.run('one-logger', rule, {
  valid: [
    "import { log } from '@/lib/log'; log.info('started', { id });",
    { code: "export const log = { info: (...a) => console.info(...a) };", filename: 'src/lib/log.ts',
      options: [{ loggerFiles: ['**/lib/log.ts'] }] },
    // Known false positive: a local `console` or `window` is not the global one.
    "import { console } from './log'; console.log('x');",
    "function f(console) { console.info('x'); }",
    "function f(window) { window.console.log('x'); }",
    // Somebody else's `console` property.
    "page.console.log('x');",
    "const hasConsole = typeof console !== 'undefined';",
  ],
  invalid: [
    { code: "console.log('debug', data);", errors: [{ messageId: 'console' }] },
    { code: "console.error(err);", errors: [{ messageId: 'console' }] },
    { code: "const { warn } = console;", errors: [{ messageId: 'console' }] },
    // Known false negative: the same object reached through the global object.
    { code: "globalThis.console.log('x');", errors: [{ messageId: 'console' }] },
    { code: "window.console.error('x');", errors: [{ messageId: 'console' }] },
    { code: "window?.console?.error('x');", errors: [{ messageId: 'console' }] },
    { code: "const { warn } = globalThis.console;", errors: [{ messageId: 'console' }] },
    { code: "const out = window.console;", errors: [{ messageId: 'console' }] },
    // Known false negative: behind a TypeScript cast.
    { code: "(console as Console).log('x');", errors: [{ messageId: 'console' }] },
    // Written another way.
    { code: "console?.log('x');", errors: [{ messageId: 'console' }] },
    { code: "console['log']('x');", errors: [{ messageId: 'console' }] },
  ],
});
