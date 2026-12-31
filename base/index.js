import tseslint from 'typescript-eslint';
import lintel from '../plugin.js';

/** Size caps: lines per file, lines per function, cyclomatic complexity. See python/README.md#size-caps. */
export const caps = { maxLines: 1000, maxLinesPerFunction: 150, complexity: 25 };

export const SOURCE = ['**/*.{js,mjs,cjs,jsx,ts,tsx,mts,cts}'];
export const TYPESCRIPT = ['**/*.{ts,tsx,mts,cts}'];
export const TESTS = ['**/*.{test,spec}.{js,jsx,ts,tsx,mjs}', '**/{test,tests,__tests__,e2e}/**'];

/** Rules that apply to any source file, including .astro frontmatter. */
export const sourceRules = {
  // Swallowed errors
  'no-empty': ['error', { allowEmptyCatch: false }],
  // Workaround comments: fix the cause, or encode the constraint as a test or type.
  'no-warning-comments': ['error', { terms: ['todo', 'fixme', 'hack', 'xxx', "don't remove", 'do not remove'], location: 'anywhere' }],
  // Size caps (see `caps`)
  'max-lines': ['error', { max: caps.maxLines, skipBlankLines: true, skipComments: true }],
  'max-lines-per-function': ['error', { max: caps.maxLinesPerFunction, skipBlankLines: true, skipComments: true }],
  complexity: ['error', caps.complexity],
  // lintel rules: each message says what to do instead and links its README.
  'lintel/no-silent-config-fallback': 'error',
  'lintel/no-hardcoded-data-paths': 'error',
  'lintel/one-logger': 'error',
  'lintel/validate-external-data': 'error',
  'lintel/model-id-registry': 'warn',
};

/** The TypeScript rules that need no type information, so they also run in .astro frontmatter. */
export const typescriptRules = {
  '@typescript-eslint/no-explicit-any': 'error',
  '@typescript-eslint/no-non-null-assertion': 'error',
  '@typescript-eslint/ban-ts-comment': ['error', { 'ts-expect-error': 'allow-with-description', minimumDescriptionLength: 10 }],
};

export default [
  {
    name: 'lintel/base/ignores',
    ignores: ['**/node_modules/**', '**/dist/**', '**/build/**', '**/coverage/**', '**/.next/**', '**/.astro/**', '**/.lint-config/**'],
  },
  {
    name: 'lintel/base',
    files: SOURCE,
    plugins: { lintel },
    linterOptions: { reportUnusedDisableDirectives: 'error' },
    rules: sourceRules,
  },
  {
    name: 'lintel/base/typescript',
    files: TYPESCRIPT,
    languageOptions: { parser: tseslint.parser, parserOptions: { projectService: true } },
    plugins: { '@typescript-eslint': tseslint.plugin },
    rules: { ...typescriptRules, '@typescript-eslint/no-floating-promises': 'error' },
  },
  {
    name: 'lintel/base/tests',
    files: TESTS,
    rules: { 'max-lines-per-function': 'off', 'lintel/model-id-registry': 'off' },
  },
];
