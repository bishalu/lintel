import astroPlugin from 'eslint-plugin-astro';
import tseslint from 'typescript-eslint';
import base, { sourceRules, typescriptRules } from '../base/index.js';
import lintel from '../plugin.js';

export default [
  ...base,
  ...astroPlugin.configs['flat/recommended'],
  {
    // The frontmatter and the template. ESLint does not see inside a <script> block here.
    name: 'lintel/astro',
    files: ['**/*.astro'],
    plugins: { lintel, '@typescript-eslint': tseslint.plugin },
    rules: { ...sourceRules, ...typescriptRules },
  },
];
