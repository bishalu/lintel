import { docsUrl, fileMatches, globsOption, isGlobal, memberName, unwrap } from '../../lib/shared.js';

const NAME = 'one-logger';
const CONSOLE = new Set(['console']);
const GLOBAL_OBJECTS = new Set(['globalThis', 'window', 'self', 'global']);

/** `console`, `globalThis.console` or `window.console`, unless the file declares its own. */
const isConsole = (wrapped, sourceCode) => {
  const node = unwrap(wrapped);
  if (memberName(node) === 'console') return isGlobal(unwrap(node.object), GLOBAL_OBJECTS, sourceCode);
  return isGlobal(node, CONSOLE, sourceCode);
};

/** @type {import('eslint').Rule.RuleModule} */
export default {
  meta: {
    type: 'suggestion',
    docs: { description: 'All logging goes through the project logger', url: docsUrl(NAME) },
    schema: [globsOption('loggerFiles', 'The logger module(s), which may call console')],
    messages: {
      console:
        'Direct console use bypasses the project logger (levels, structure, redaction). ' +
        'Import the logger (e.g. `log.info(...)`) instead. ' +
        `See ${docsUrl(NAME)}`,
    },
  },
  create(context) {
    if (fileMatches(context, context.options[0]?.loggerFiles)) return {};
    const check = (node, value) => {
      if (isConsole(value, context.sourceCode)) context.report({ node, messageId: 'console' });
    };
    return {
      MemberExpression: (node) => check(node, node.object),
      VariableDeclarator: (node) => check(node, node.init),
    };
  },
};
