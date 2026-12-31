import { definitionOf, docsUrl, importSource, isGlobalValue, isWrapper, memberName, unwrap } from '../../lib/shared.js';

const NAME = 'validate-external-data';
const SCHEMA_METHODS = new Set(['parse', 'safeParse', 'parseAsync', 'safeParseAsync']);

const JSON_GLOBAL = new Set(['JSON']);

/** `JSON.parse` or `window.JSON.parse`, called or passed on. */
const isJsonMethod = (node, name, sourceCode) => memberName(node) === name && isGlobalValue(node.object, JSON_GLOBAL, sourceCode);

/** `JSON.parse(JSON.stringify(x))` deep-copies internal data; it is not external input. */
const isJsonClone = (node, sourceCode) => {
  const arg = node.arguments[0];
  return arg?.type === 'CallExpression' && isJsonMethod(arg.callee, 'stringify', sourceCode);
};

const isBodyJson = (node) => memberName(node.callee) === 'json' && node.arguments.length === 0;

// The schema libraries that take the schema first and the data second.
const VALIBOT = /^valibot$/;
const TYPEBOX = /^(?:@sinclair\/)?typebox(?:\/value)?$/;
const TYPEBOX_METHODS = new Set(['Parse', 'Decode']);

// These have a `parse` method too, but it converts text and checks no shape.
const PARSING_GLOBALS = new Set(['Date', 'URL']);
const PARSING_MODULES = new Set(['path', 'path/posix', 'path/win32', 'url', 'querystring', 'qs']);

/** The module a variable was imported or required from. */
const moduleOf = (definition) => {
  if (definition?.type === 'ImportBinding') return importSource(definition);
  const init = definition?.type === 'Variable' ? definition.node.init : undefined;
  return init?.type === 'CallExpression' && init.callee.name === 'require' ? init.arguments[0]?.value : undefined;
};

const isTextParser = (wrapped, sourceCode) => {
  const receiver = unwrap(wrapped);
  if (isGlobalValue(receiver, PARSING_GLOBALS, sourceCode)) return true;
  if (['win32', 'posix'].includes(memberName(receiver))) return isTextParser(receiver.object, sourceCode);
  if (receiver.type !== 'Identifier') return false;
  const source = moduleOf(definitionOf(receiver, sourceCode));
  return typeof source === 'string' && PARSING_MODULES.has(source.replace(/^node:/, ''));
};

/** The argument positions in which a schema function takes the data; none when it is not a schema function. */
const dataPositions = (callee, sourceCode) => {
  const receiver = callee.type === 'MemberExpression' ? unwrap(callee.object) : callee;
  const definition = receiver.type === 'Identifier' ? definitionOf(receiver, sourceCode) : undefined;
  const source = moduleOf(definition) ?? '';
  if (callee.type === 'Identifier') {
    return definition?.type === 'ImportBinding' && VALIBOT.test(source) && SCHEMA_METHODS.has(definition.node.imported?.name) ? [1] : [];
  }
  const method = memberName(callee);
  if (TYPEBOX.test(source) && TYPEBOX_METHODS.has(method)) return [1];
  if (!SCHEMA_METHODS.has(method) || isTextParser(receiver, sourceCode)) return [];
  if (VALIBOT.test(source)) return [1];
  // An imported name may be a schema or a re-exported library; nothing in this file says which.
  return definition?.type === 'ImportBinding' ? [0, 1] : [0];
};

/** The `.then(...)` call that this function is the first argument of. */
const thenCall = (callback) => {
  const call = callback.parent;
  return call.type === 'CallExpression' && call.arguments[0] === callback && memberName(call.callee) === 'then' ? call : undefined;
};

/** For the value that a `.then(...)` callback returns: that call, whose result is the same data. */
const returnedToChain = (value) => {
  let node = value.parent;
  if (node.type === 'ArrowFunctionExpression') return node.body === value ? thenCall(node) : undefined;
  if (node.type !== 'ReturnStatement') return undefined;
  while (node && !/Function/.test(node.type)) node = node.parent;
  return node && thenCall(node);
};

/** `.catch(...)` or `.finally(...)` called on this promise: the call, whose result is the same data. */
const chainedPromise = (node) => {
  const member = node.parent;
  if (member?.type !== 'MemberExpression' || member.object !== node || !['catch', 'finally'].includes(memberName(member))) return undefined;
  return member.parent.type === 'CallExpression' && member.parent.callee === member ? member.parent : undefined;
};

/** The outermost expression that is still this value: past `await`, TypeScript casts, `?.`, `.catch()` and a `.then()` that returns it. */
const wholeValue = (node) => {
  let value = node;
  for (;;) {
    const next = value.parent.type === 'AwaitExpression' || isWrapper(value.parent)
      ? value.parent : chainedPromise(value) ?? returnedToChain(value);
    if (!next) return value;
    value = next;
  }
};

/** True when a schema call takes the value as its data, or a JSON.parse does, which this rule checks by itself. */
const isValidated = (value, sourceCode) => {
  const { parent } = value;
  if (parent.type === 'MemberExpression' && parent.object === value && memberName(parent) === 'then') {
    const callback = parent.parent.type === 'CallExpression' ? parent.parent.arguments[0] : undefined;
    return callback !== undefined && validatesArgument(callback, sourceCode);
  }
  if (parent.type !== 'CallExpression') return false;
  const position = parent.arguments.indexOf(value);
  if (position === 0 && isJsonMethod(parent.callee, 'parse', sourceCode)) return true;
  return dataPositions(parent.callee, sourceCode).includes(position);
};

/** True when every use of the variable is validated. */
const isOnlyValidated = (variable, sourceCode) => {
  const uses = variable.references.filter((ref) => !ref.init);
  return uses.length > 0 && uses.every((ref) => isValidated(wholeValue(ref.identifier), sourceCode));
};

/** For a `.then(...)` callback: `Body.parse`, `(d) => Body.parse(d)` or `(d: unknown) => ...`. */
function validatesArgument(callback, sourceCode) {
  if (callback.type === 'MemberExpression') {
    return isJsonMethod(callback, 'parse', sourceCode) || dataPositions(callback, sourceCode).includes(0);
  }
  const param = callback.params?.[0];
  if (param?.type !== 'Identifier') return false;
  if (isUnknown(param.typeAnnotation?.typeAnnotation)) return true;
  return isOnlyValidated(sourceCode.getDeclaredVariables(callback).find(({ name }) => name === param.name), sourceCode);
}

const isUnknown = (type) => type?.type === 'TSUnknownKeyword';

/** `x as unknown`. Not `x satisfies unknown`, which leaves the type as it was. */
const isCastToUnknown = (node) => node.type !== 'TSSatisfiesExpression' && isUnknown(node.typeAnnotation);

/** `const raw = <value>` where raw is typed `unknown`, or where every use of raw is validated. */
const isHeldUntilValidated = (value, sourceCode) => {
  const declarator = value.parent;
  if (declarator.type !== 'VariableDeclarator' || declarator.id.type !== 'Identifier') return false;
  if (isUnknown(declarator.id.typeAnnotation?.typeAnnotation)) return true;
  if (declarator.parent.parent.type === 'ExportNamedDeclaration') return false;
  return isOnlyValidated(sourceCode.getDeclaredVariables(declarator)[0], sourceCode);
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
    const { sourceCode } = context;
    const check = (node, value) => {
      if (!isSafe(value, sourceCode)) context.report({ node, messageId: 'unvalidated' });
    };
    return {
      CallExpression(node) {
        const parses = isJsonMethod(node.callee, 'parse', sourceCode) && !isJsonClone(node, sourceCode);
        if (parses || isBodyJson(node)) check(node, node);
      },
      MemberExpression(node) {
        // `res.text().then(JSON.parse)`
        const call = isJsonMethod(node, 'parse', sourceCode) ? thenCall(node) : undefined;
        if (call) check(node, call);
      },
    };
  },
};
