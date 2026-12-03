import globals from 'globals';
import reactHooks from 'eslint-plugin-react-hooks';
import base, { SOURCE } from '../base/index.js';

export default [
  ...base,
  { ...reactHooks.configs.flat.recommended, name: 'lintel/react/hooks', files: SOURCE },
  {
    name: 'lintel/react',
    files: SOURCE,
    languageOptions: { globals: globals.browser, parserOptions: { ecmaFeatures: { jsx: true } } },
    rules: { 'lintel/no-timer-ordering': 'error' },
  },
];
