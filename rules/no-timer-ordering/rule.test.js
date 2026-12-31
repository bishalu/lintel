import { ruleTester } from '../../tests/rule-tester.js';
import rule from './rule.js';

ruleTester.run('no-timer-ordering', rule, {
  valid: [
    'const id = setTimeout(save, 300);',
    'setTimeout(poll, POLL_MS);',
    'window.setTimeout(() => setOpen(false), 2000);',
    // Known false positive: somebody else's setTimeout, where the only argument is a duration.
    "server.setTimeout(120000);",
    "req.setTimeout(ms);",
    "page.setTimeout(ms);",
    "this.setTimeout(ms);",
    "import { setTimeout } from 'node:timers/promises'; await setTimeout(0);",
    "function f(window) { window.setTimeout(done); }",
    "setTimeout(...args);",
  ],
  invalid: [
    { code: 'setTimeout(() => setReady(true));', errors: [{ messageId: 'timer' }] },
    { code: 'setTimeout(() => inputRef.current.focus(), 0);', errors: [{ messageId: 'timer' }] },
    { code: 'window.setTimeout(scrollToBottom, 0);', errors: [{ messageId: 'timer' }] },
    { code: "window.setTimeout(done);", errors: [{ messageId: 'timer' }] },
    { code: "globalThis.setTimeout(done, 0);", errors: [{ messageId: 'timer' }] },
    { code: "self.setTimeout(done, 0);", errors: [{ messageId: 'timer' }] },
    { code: "global.setTimeout(done);", errors: [{ messageId: 'timer' }] },
    { code: "window['setTimeout'](done, 0);", errors: [{ messageId: 'timer' }] },
  ],
});
