import { definitionOf, docsUrl, isGlobal, isWrapper, memberName } from '../../lib/shared.js';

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

// These have a `parse` method too, but it converts text and checks no shape.
const PARSING_GLOBALS = new Set(['Date', 'URL']);
const PARSING_MODULES = new Set(['path', 'path/posix', 'path/win32', 'url', 'querystring', 'qs']);

/** The module a variable was imported or required from. */
const moduleOf = (definition) => {
  if (definition?.type === 'ImportBinding') return definition.parent.source.value;
  const init = definition?.type === 'Variable' ? definition.node.init : undefined;
  return init?.type === 'CallExpression' && init.callee.name === 'require' ? init.arguments[0]?.value : undefined;
};

const isTextParser = (receiver, sourceCode) => {
  if (receiver.type !== 'Identifier') return false;
  if (isGlobal(receiver, PARSING_GLOBALS, sourceCode)) return true;
  const source = moduleOf(definitionOf(receiver, sourceCode));
  return typeof source === 'string' && PARSING_MODULES.has(source.replace(/^node:/, ''));
};

/** `.catch(...)` or `.finally(...)` called on this promise: the call, whose result is the same data. */
const chainedPromise = (node) => {
  const member = node.parent;
  if (member?.type !== 'MemberExpression' || member.object !== node || !['catch', 'finally'].includes(memberName(member))) return undefined;
  return member.parent.type === 'CallExpression' && member.parent.callee === member ? member.parent : undefined;
};

/** The outermost expression that is still this value: past `await`, TypeScript casts, `?.` and `.catch()`. */
const wholeValue = (node) => {
  let value = node;
  for (;;) {
    const next = value.parent.type === 'AwaitExpression' || isWrapper(value.parent) ? value.parent : chainedPromise(value);
    if (!next) return value;
    value = next;
  }
};

/** True when the value is the first argument of a schema call, or of a JSON.parse, which this rule checks by itself. */
const isValidated = (value, sourceCode) => {
  const call = value.parent;
  if (call.type !== 'CallExpression' || call.arguments[0] !== value || call.callee.type !== 'MemberExpression') return false;
  return isJsonParse(call) || (SCHEMA_METHODS.has(memberName(call.callee)) && !isTextParser(call.callee.object, sourceCode));
};

const isUnknown = (type) => type?.type === 'TSUnknownKeyword';

/** `x as unknown`. Not `x satisfies unknown`, which leaves the type as it was. */
const isCastToUnknown = (node) => node.type !== 'TSSatisfiesExpression' && isUnknown(node.typeAnnotation);

/** `const raw = <value>` where raw is typed `unknown`, or where every use of raw is validated. */
const isHeldUntilValidated = (value, sourceCode) => {
  const declarator = value.parent;
  if (declarator.type !== 'VariableDeclarator' || declarator.id.type !== 'Identifier') return false;
  if (isUnknown(declarator.id.typeAnnotation?.typeAnnotation)) return true;
  if (declarator.parent.parent.type === 'ExportNamedDeclaration') return false;
  const uses = sourceCode.getDeclaredVariables(declarator)[0].references.filter((ref) => !ref.init);
  return uses.length > 0 && uses.every((ref) => isValidated(wholeValue(ref.identifier), sourceCode));
};

const isSafe = (node, sourceCode) => {
  const value = wholeValue(node);
  return isCastToUnknown(value) || isValidated(value, sourceCode) || isHeldUntilValidated(value, sourceCode);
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
        if (((isJsonParse(node) && !isJsonClone(node)) || isBodyJson(node)) && !isSafe(node, context.sourceCode)) {
          context.report({ node, messageId: 'unvalidated' });
        }
      },
    };
  },
};
