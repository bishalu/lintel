import { docsUrl, fileMatches, globsOption } from '../../lib/shared.js';

const NAME = 'one-logger';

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
    return {
      'MemberExpression[object.type="Identifier"][object.name="console"]': (node) =>
        context.report({ node, messageId: 'console' }),
      'VariableDeclarator[init.type="Identifier"][init.name="console"]': (node) =>
        context.report({ node, messageId: 'console' }),
    };
  },
};
