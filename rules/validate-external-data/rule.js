import { docsUrl } from '../../lib/shared.js';

const NAME = 'validate-external-data';
const SCHEMA_METHODS = new Set(['parse', 'safeParse', 'parseAsync', 'safeParseAsync']);

const isJsonParse = (node) =>
  node.callee.type === 'MemberExpression' && node.callee.object.type === 'Identifier' &&
  node.callee.object.name === 'JSON' && node.callee.property.name === 'parse';

/** `JSON.parse(JSON.stringify(x))` deep-copies internal data; it is not external input. */
const isJsonClone = (node) => {
  const arg = node.arguments[0];
  return arg?.type === 'CallExpression' && arg.callee.type === 'MemberExpression' &&
    arg.callee.object.type === 'Identifier' && arg.callee.object.name === 'JSON' && arg.callee.property.name === 'stringify';
};

const isBodyJson = (node) =>
  node.callee.type === 'MemberExpression' && !node.callee.computed &&
  node.callee.property.name === 'json' && node.arguments.length === 0;

/** Walk up through `await` and parentheses-free wrappers to see whether a schema call consumes the value. */
const consumedBySchema = (node) => {
  let child = node;
  let parent = node.parent;
  while (parent?.type === 'AwaitExpression') {
    child = parent;
    parent = parent.parent;
  }
  return parent?.type === 'CallExpression' && parent.arguments[0] === child &&
    parent.callee.type === 'MemberExpression' && SCHEMA_METHODS.has(parent.callee.property.name);
};

/** @type {import('eslint').Rule.RuleModule} */
export default {
  meta: {
    type: 'problem',
    docs: { description: 'Parse external data with a schema at the entry point', url: docsUrl(NAME) },
    schema: [],
    messages: {
      unvalidated:
        'External data is used without validation, so a shape change fails far from its cause. ' +
        'Pass it straight into a schema at the entry point: `Body.parse(await res.json())` / `Body.safeParse(JSON.parse(text))`. ' +
        `See ${docsUrl(NAME)}`,
    },
  },
  create(context) {
    return {
      CallExpression(node) {
        if (((isJsonParse(node) && !isJsonClone(node)) || isBodyJson(node)) && !consumedBySchema(node)) {
          context.report({ node, messageId: 'unvalidated' });
        }
      },
    };
  },
};
