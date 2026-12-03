import astroPlugin from 'eslint-plugin-astro';
import base, { sourceRules } from '../base/index.js';
import lintel from '../plugin.js';

export default [
  ...base,
  ...astroPlugin.configs['flat/recommended'],
  { name: 'lintel/astro', files: ['**/*.astro'], plugins: { lintel }, rules: sourceRules },
];
