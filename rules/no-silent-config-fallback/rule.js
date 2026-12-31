import { definitionOf, docsUrl, fileMatches, globsOption, importSource, isGlobal, isGlobalValue, isWrapper, memberName, unwrap } from '../../lib/shared.js';

const NAME = 'no-silent-config-fallback';

// Calls that hand the same value on, so `process.env.X?.trim() || d` is still a default for X.
const SAME_VALUE_METHODS = new Set([
  'trim', 'trimStart', 'trimEnd', 'toLowerCase', 'toUpperCase', 'toString', 'replace', 'replaceAll', 'slice', 'substring', 'split', 'map', 'filter',
]);
const CONVERSIONS = new Set(['Number', 'String', 'parseInt', 'parseFloat']);

const PROCESS = new Set(['process']);
const BOOLEAN = new Set(['Boolean']);

const PROCESS_MODULES = new Set(['process', 'node:process']);

/** `process`, `globalThis.process`, or the name a file imports the whole module under. */
const isProcess = (node, sourceCode) => {
  if (node?.type !== 'Identifier') return isGlobalValue(node, PROCESS, sourceCode);
  if (node.name === 'process') return true;
  const definition = definitionOf(node, sourceCode);
  return definition?.type === 'ImportBinding' && definition.node.type !== 'ImportSpecifier' && PROCESS_MODULES.has(importSource(definition));
};

/** `process.env`, or a name for it: `const env = process.env`, `const { env } = process`, `import { env } from 'process'`. */
const isEnv = (wrapped, sourceCode) => {
  const node = unwrap(wrapped);
  if (memberName(node) === 'env') return isProcess(unwrap(node.object), sourceCode);
  if (node?.type !== 'Identifier') return false;
  const definition = definitionOf(node, sourceCode);
  if (definition?.type === 'ImportBinding') {
    return definition.node.imported?.name === 'env' && PROCESS_MODULES.has(importSource(definition));
  }
  if (definition?.type !== 'Variable' || definition.parent.kind !== 'const') return false;
  const { id, init } = definition.node;
  if (id.type === 'Identifier') return memberName(unwrap(init)) === 'env' && isEnv(init, sourceCode);
  return id.type === 'ObjectPattern' && isProcess(init, sourceCode) &&
    id.properties.some((prop) => prop.key?.name === 'env' && prop.value === definition.name);
};

/** The read behind a const: `const port = process.env.PORT` or `const { PORT: port } = process.env`. */
const boundRead = (node, sourceCode) => {
  const definition = definitionOf(node, sourceCode);
  if (definition?.type !== 'Variable' || definition.parent.kind !== 'const') return undefined;
  const { id, init } = definition.node;
  if (id.type === 'Identifier') return envRead(init, sourceCode, false);
  if (id.type !== 'ObjectPattern' || !isEnv(init, sourceCode)) return undefined;
  return id.properties.find((prop) => prop.value === definition.name);
};

/**
 * The read of an environment variable that this expression passes on, past casts, `?.`, string methods, `Number(...)`,
 * a chain of variables (`process.env.A ?? process.env.B`) and, when `follow` is set, one const.
 */
function envRead(wrapped, sourceCode, follow = true) {
  let node = unwrap(wrapped);
  for (;;) {
    if (node?.type === 'UnaryExpression' && node.operator === '+') node = unwrap(node.argument);
    else if (node?.type !== 'CallExpression') break;
    else if (SAME_VALUE_METHODS.has(memberName(node.callee))) node = unwrap(node.callee.object);
    else if (isGlobal(node.callee, CONVERSIONS, sourceCode)) node = unwrap(node.arguments[0]);
    else return undefined;
  }
  if (isFallback(node)) {
    if (hasDefault(node, sourceCode, follow)) return undefined;
    return operands(node).map((part) => envRead(part, sourceCode, follow)).find(Boolean);
  }
  if (node?.type === 'MemberExpression') return isEnv(node.object, sourceCode) ? node : undefined;
  return follow && node?.type === 'Identifier' ? boundRead(node, sourceCode) : undefined;
}

const isFallback = (node) => node?.type === 'LogicalExpression' && node.operator !== '&&';

/** `a`, `b` and `c` of `a ?? b ?? c`. */
const operands = (wrapped) => {
  const node = unwrap(wrapped);
  return isFallback(node) ? [...operands(node.left), ...operands(node.right)] : [node];
};

/** Not a default: `undefined` and `null` (the missing value stays missing), another variable, and Vite's `import.meta.env.X`. */
const isDefault = (node, sourceCode, follow = true) =>
  !(node.type === 'Identifier' && node.name === 'undefined') && !(node.type === 'Literal' && node.raw === 'null') &&
  !(node.type === 'MemberExpression' && memberName(unwrap(node.object)) === 'env' && unwrap(node.object).object.type === 'MetaProperty') &&
  !envRead(node, sourceCode, follow);

/** True when a default comes after a variable: `process.env.A ?? process.env.B ?? 'x'`. */
const hasDefault = (chain, sourceCode, follow = true) => {
  const parts = operands(chain);
  const first = parts.findIndex((part) => envRead(part, sourceCode, follow));
  return first !== -1 && parts.slice(first + 1).some((part) => isDefault(part, sourceCode, follow));
};

/** True when the chain is only a part of a longer one, which is reported as a whole. */
const isInnerPart = (node) => {
  let { parent } = node;
  while (isWrapper(parent)) parent = parent.parent;
  return isFallback(parent);
};

/** True when only the truth of the expression is used, or nothing: `if (process.env.CI || local)`, `(...) && go()`, `!(...)`. */
const isCondition = (node, sourceCode) => {
  const { parent } = node;
  switch (parent.type) {
    case 'LogicalExpression':
      return (parent.operator === '&&' && parent.left === node) || (parent.operator !== '??' && isCondition(parent, sourceCode));
    case 'UnaryExpression':
      return parent.operator === '!';
    case 'CallExpression':
      return parent.arguments[0] === node && isGlobal(parent.callee, BOOLEAN, sourceCode);
    case 'ExpressionStatement':
      return true;
    default:
      return parent.test === node && parent.type !== 'SwitchCase';
  }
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
        if (!isFallback(node) || isInnerPart(node)) return;
        // With `??` a literal decides the condition when the variable is unset, and an assignment sets the default.
        const right = unwrap(node.right);
        const decides = (node.operator === '??' && right.type === 'Literal') || right.type === 'AssignmentExpression';
        if (!decides && isCondition(node, sourceCode)) return;
        if (hasDefault(node, sourceCode)) report(node);
      },
      AssignmentExpression(node) {
        if (node.operator !== '??=' && node.operator !== '||=') return;
        if (envRead(node.left, sourceCode) && isDefault(unwrap(node.right), sourceCode)) report(node);
      },
      ConditionalExpression(node) {
        const negated = node.test.type === 'UnaryExpression' && node.test.operator === '!';
        const tested = envRead(negated ? node.test.argument : node.test, sourceCode);
        const used = tested && envRead(negated ? node.alternate : node.consequent, sourceCode);
        if (!used || sourceCode.getText(tested) !== sourceCode.getText(used)) return;
        if (isDefault(unwrap(negated ? node.consequent : node.alternate), sourceCode)) report(node);
      },
      VariableDeclarator(node) {
        if (node.id.type !== 'ObjectPattern' || !isEnv(node.init, sourceCode)) return;
        for (const prop of node.id.properties) {
          if (prop.type === 'Property' && prop.value.type === 'AssignmentPattern' && isDefault(unwrap(prop.value.right), sourceCode)) report(prop);
        }
      },
    };
  },
};
