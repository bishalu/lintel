import globals from 'globals';
import reactHooks from 'eslint-plugin-react-hooks';
import base, { SOURCE } from '../base/index.js';
import { docsBase } from '../lib/shared.js';

/** Banned syntax for React code. Spread it into your own `no-restricted-syntax` list, because a later entry replaces this one. */
export const restrictedSyntax = [
  {
    selector: "CallExpression[callee.name='setTimeout'][arguments.length=1], CallExpression[callee.name='setTimeout'][arguments.1.value=0]",
    message: 'A zero-delay timer used to fix render order hides an ordering bug. Derive the value in render, or sequence it with state/effects. See ' + `${docsBase}/react/README.md#no-timer-ordering`,
  },
];

export default [
  ...base,
  { ...reactHooks.configs.flat.recommended, name: 'lintel/react/hooks', files: SOURCE },
  {
    name: 'lintel/react',
    files: SOURCE,
    languageOptions: { globals: globals.browser, parserOptions: { ecmaFeatures: { jsx: true } } },
    rules: { 'no-restricted-syntax': ['error', ...restrictedSyntax] },
  },
];
