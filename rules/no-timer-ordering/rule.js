import { docsUrl, isGlobalValue } from '../../lib/shared.js';

const NAME = 'no-timer-ordering';
const TIMER = new Set(['setTimeout']);

const isZeroDelay = (args) =>
  (args.length === 1 && args[0].type !== 'SpreadElement') || (args.length > 1 && args[1].type === 'Literal' && args[1].value === 0);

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
        if (isGlobalValue(node.callee, TIMER, context.sourceCode) && isZeroDelay(node.arguments)) {
          context.report({ node, messageId: 'timer' });
        }
      },
    };
  },
};
