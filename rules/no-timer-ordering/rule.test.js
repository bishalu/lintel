import { ruleTester } from '../../tests/rule-tester.js';
import rule from './rule.js';

ruleTester.run('no-timer-ordering', rule, {
  valid: [
    'const id = setTimeout(save, 300);',
    'setTimeout(poll, POLL_MS);',
    'window.setTimeout(() => setOpen(false), 2000);',
  ],
  invalid: [
    { code: 'setTimeout(() => setReady(true));', errors: [{ messageId: 'timer' }] },
    { code: 'setTimeout(() => inputRef.current.focus(), 0);', errors: [{ messageId: 'timer' }] },
    { code: 'window.setTimeout(scrollToBottom, 0);', errors: [{ messageId: 'timer' }] },
  ],
});
