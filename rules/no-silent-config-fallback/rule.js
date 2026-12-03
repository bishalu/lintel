import { docsUrl, fileMatches, globsOption } from '../../lib/shared.js';

const NAME = 'no-silent-config-fallback';

/** `process.env` itself. */
const isBareProcessEnv = (node) =>
  node?.type === 'MemberExpression' && !node.computed &&
  node.object.type === 'Identifier' && node.object.name === 'process' && node.property.name === 'env';

/** `process.env.X` or `process.env['X']`. */
const isProcessEnv = (node) => node?.type === 'MemberExpression' && isBareProcessEnv(node.object);

/** @type {import('eslint').Rule.RuleModule} */
export default {
  meta: {
    type: 'problem',
    docs: { description: 'Required config must fail loudly instead of falling back to a default', url: docsUrl(NAME) },
    schema: [globsOption('settingsFiles', 'Files allowed to declare env defaults (the settings schema module)')],
    messages: {
      fallback:
        'Env var read with a silent fallback: a missing value quietly runs with the wrong config. ' +
        'Read it through the Settings schema (e.g. Zod `Settings.parse(process.env)`), and put any genuine default there. ' +
        `See ${docsUrl(NAME)}`,
    },
  },
  create(context) {
    if (fileMatches(context, context.options[0]?.settingsFiles)) return {};
    return {
      LogicalExpression(node) {
        if ((node.operator === '??' || node.operator === '||') && isProcessEnv(node.left)) {
          context.report({ node, messageId: 'fallback' });
        }
      },
      VariableDeclarator(node) {
        if (node.id.type !== 'ObjectPattern' || !isBareProcessEnv(node.init)) return;
        for (const prop of node.id.properties) {
          if (prop.type === 'Property' && prop.value.type === 'AssignmentPattern') {
            context.report({ node: prop, messageId: 'fallback' });
          }
        }
      },
    };
  },
};
