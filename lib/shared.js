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
