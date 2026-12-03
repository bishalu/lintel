import { docsUrl } from '../../lib/shared.js';

const NAME = 'no-timer-ordering';

const isZeroDelay = (args) => args.length === 1 || (args[1].type === 'Literal' && args[1].value === 0);
const isSetTimeout = (callee) =>
  (callee.type === 'Identifier' && callee.name === 'setTimeout') ||
  (callee.type === 'MemberExpression' && !callee.computed && callee.property.name === 'setTimeout');

/** @type {import('eslint').Rule.RuleModule} */
export default {
  meta: {
    type: 'problem',
    docs: { description: 'No zero-delay timers used to fix render order', url: docsUrl(NAME) },
    schema: [],
    messages: {
      timer:
        'A zero-delay timer used to fix render order hides an ordering bug. Derive the value in render, or sequence ' +
        `it with state/effects (a ref callback for DOM measurement). See ${docsUrl(NAME)}`,
    },
  },
  create(context) {
    return {
      CallExpression(node) {
        if (isSetTimeout(node.callee) && node.arguments.length > 0 && isZeroDelay(node.arguments)) {
          context.report({ node, messageId: 'timer' });
        }
      },
    };
  },
};
