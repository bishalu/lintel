import { ruleTester } from '../../tests/rule-tester.js';
import rule from './rule.js';

ruleTester.run('one-logger', rule, {
  valid: [
    "import { log } from '@/lib/log'; log.info('started', { id });",
    { code: "export const log = { info: (...a) => console.info(...a) };", filename: 'src/lib/log.ts',
      options: [{ loggerFiles: ['**/lib/log.ts'] }] },
  ],
  invalid: [
    { code: "console.log('debug', data);", errors: [{ messageId: 'console' }] },
    { code: "console.error(err);", errors: [{ messageId: 'console' }] },
    { code: "const { warn } = console;", errors: [{ messageId: 'console' }] },
  ],
});
