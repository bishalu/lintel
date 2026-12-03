import nextPlugin from '@next/eslint-plugin-next';
import globals from 'globals';
import react from '../react/index.js';
import { SOURCE } from '../base/index.js';

export default [
  ...react,
  { name: 'lintel/next', files: SOURCE, plugins: { '@next/next': nextPlugin }, rules: { ...nextPlugin.configs['core-web-vitals'].rules } },
  { name: 'lintel/next/server-files', files: ['**/next.config.*', '**/middleware.{js,ts}', '**/app/**/route.{js,ts}'], languageOptions: { globals: globals.node } },
];
