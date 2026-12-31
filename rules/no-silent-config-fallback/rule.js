import { definitionOf, docsUrl, fileMatches, globsOption, isGlobal, memberName, unwrap } from '../../lib/shared.js';

const NAME = 'no-silent-config-fallback';

// Calls that hand the same value on, so `process.env.X?.trim() || d` is still a default for X.
const SAME_VALUE_METHODS = new Set([
  'trim', 'trimStart', 'trimEnd', 'toLowerCase', 'toUpperCase', 'toString', 'replace', 'replaceAll', 'slice', 'substring', 'split', 'map', 'filter',
]);
const CONVERSIONS = new Set(['Number', 'String', 'parseInt', 'parseFloat']);

const isProcess = (node) => node?.type === 'Identifier' && node.name === 'process';

/** `process.env`, or a name for it: `const env = process.env`, `const { env } = process`, `import { env } from 'process'`. */
const isEnv = (wrapped, sourceCode) => {
  const node = unwrap(wrapped);
  if (memberName(node) === 'env') return isProcess(unwrap(node.object));
  if (node?.type !== 'Identifier') return false;
  const definition = definitionOf(node, sourceCode);
  if (definition?.type === 'ImportBinding') {
    return definition.node.imported?.name === 'env' && ['process', 'node:process'].includes(definition.parent.source.value);
  }
  if (definition?.type !== 'Variable' || definition.parent.kind !== 'const') return false;
  const { id, init } = definition.node;
  if (id.type === 'Identifier') return memberName(unwrap(init)) === 'env' && isEnv(init, sourceCode);
  return id.type === 'ObjectPattern' && isProcess(init) &&
    id.properties.some((prop) => prop.key?.name === 'env' && prop.value === definition.name);
};

/** The `process.env.X` that this expression passes on, past casts, `?.`, string methods and `Number(...)`. */
const envRead = (wrapped, sourceCode) => {
  let node = unwrap(wrapped);
  while (node?.type === 'CallExpression') {
    if (SAME_VALUE_METHODS.has(memberName(node.callee))) node = unwrap(node.callee.object);
    else if (isGlobal(node.callee, CONVERSIONS, sourceCode)) node = unwrap(node.arguments[0]);
    else return undefined;
  }
  return node?.type === 'MemberExpression' && isEnv(node.object, sourceCode) ? node : undefined;
};

/** `undefined` and `null` are not defaults: the missing value stays missing. */
const isNothing = (node) => (node.type === 'Identifier' && node.name === 'undefined') || (node.type === 'Literal' && node.raw === 'null');

/** True when only the truth of the expression is used: `if (process.env.CI || local)`, `!(...)`, `... ? a : b`. */
const isCondition = (node) => {
  const { parent } = node;
  if (parent.type === 'LogicalExpression' && parent.operator !== '??') return isCondition(parent);
  return (parent.test === node && parent.type !== 'SwitchCase') || (parent.type === 'UnaryExpression' && parent.operator === '!');
};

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
    const { sourceCode } = context;
    const report = (node) => context.report({ node, messageId: 'fallback' });
    return {
      LogicalExpression(node) {
        if (node.operator === '&&' || isNothing(node.right) || isCondition(node)) return;
        if (envRead(node.left, sourceCode)) report(node);
      },
      AssignmentExpression(node) {
        if ((node.operator === '??=' || node.operator === '||=') && envRead(node.left, sourceCode)) report(node);
      },
      ConditionalExpression(node) {
        const tested = envRead(node.test, sourceCode);
        const used = tested && envRead(node.consequent, sourceCode);
        if (used && sourceCode.getText(tested) === sourceCode.getText(used) && !isNothing(node.alternate)) report(node);
      },
      VariableDeclarator(node) {
        if (node.id.type !== 'ObjectPattern' || !isEnv(node.init, sourceCode)) return;
        for (const prop of node.id.properties) {
          if (prop.type === 'Property' && prop.value.type === 'AssignmentPattern') report(prop);
        }
      },
    };
  },
};
