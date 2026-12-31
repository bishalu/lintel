import path from 'node:path';
import pkg from '../package.json' with { type: 'json' };

export const docsBase = `https://github.com/bishalu/lintel/blob/v${pkg.version}`;
export const docsUrl = (rule) => `${docsBase}/rules/${rule}/README.md`;

const compiled = new Map();
const globToRegExp = (glob) => {
  if (compiled.has(glob)) return compiled.get(glob);
  const body = glob
    .replace(/[.+^${}()|[\]\\]/g, '\\$&')
    .replace(/\*\*\//g, '\u0000')
    .replace(/\*\*/g, '.*')
    .replace(/\*/g, '[^/]*')
    .replace(/\?/g, '[^/]')
    .replace(/\u0000/g, '(?:.*/)?');
  const regex = new RegExp(`^${body}$`);
  compiled.set(glob, regex);
  return regex;
};

/** True when the linted file matches one of the globs (relative to the ESLint cwd). */
export const fileMatches = (context, globs = []) => {
  const rel = path.relative(context.cwd, context.filename).split(path.sep).join('/');
  return globs.some((g) => globToRegExp(g).test(rel));
};

export const globsOption = (name, description) => ({
  type: 'object',
  properties: { [name]: { type: 'array', items: { type: 'string' }, description } },
  additionalProperties: false,
});

const MODULE_SOURCE_PARENTS = new Set(['ImportDeclaration', 'ExportNamedDeclaration', 'ExportAllDeclaration', 'ImportExpression']);

/** True when the string literal names a module (`import x from '~/lib'`, `import('~/lib')`, `require('~/lib')`), not data. */
export const isModuleSpecifier = (node) => {
  const parent = node.parent;
  if (MODULE_SOURCE_PARENTS.has(parent?.type)) return parent.source === node;
  return parent?.type === 'CallExpression' && parent.callee.type === 'Identifier' &&
    parent.callee.name === 'require' && parent.arguments[0] === node;
};

const TYPE_WRAPPERS = new Set(['TSAsExpression', 'TSSatisfiesExpression', 'TSTypeAssertion', 'TSNonNullExpression']);

/** True for syntax that leaves the value alone: a TypeScript cast or `!`, and the node around an `a?.b` chain. */
export const isWrapper = (node) => TYPE_WRAPPERS.has(node?.type) || node?.type === 'ChainExpression';

/** The expression inside any wrappers: `x` for `(x as string)!`. */
export const unwrap = (node) => {
  let inner = node;
  while (isWrapper(inner)) inner = inner.expression;
  return inner;
};

/** `name` for `x.name`, `x?.name` and `x['name']`; undefined for anything else. */
export const memberName = (node) => {
  if (node?.type !== 'MemberExpression') return undefined;
  if (!node.computed) return node.property.name;
  return typeof node.property.value === 'string' ? node.property.value : undefined;
};

/** What declares this identifier in the file, or undefined for a global. */
export const definitionOf = (identifier, sourceCode) => {
  for (let scope = sourceCode.getScope(identifier); scope; scope = scope.upper) {
    const variable = scope.set.get(identifier.name);
    if (variable) return variable.defs[0];
  }
  return undefined;
};

/**
 * The module an import binding comes from. TypeScript's `import x = require('m')` holds the name elsewhere, and
 * `import x = A.B` has none.
 */
export const importSource = (definition) =>
  definition.parent?.source?.value ?? definition.node.moduleReference?.expression?.value;

/** True when the node is one of these global names and nothing in the file shadows it. */
export const isGlobal = (node, names, sourceCode) =>
  node?.type === 'Identifier' && names.has(node.name) && !definitionOf(node, sourceCode);

const GLOBAL_OBJECTS = new Set(['globalThis', 'window', 'self', 'global']);

/** The same for `console` and for `globalThis.console`, `window.console` and so on. */
export const isGlobalValue = (wrapped, names, sourceCode) => {
  const node = unwrap(wrapped);
  if (names.has(memberName(node))) return isGlobal(unwrap(node.object), GLOBAL_OBJECTS, sourceCode);
  return isGlobal(node, names, sourceCode);
};
