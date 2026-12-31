import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { ESLint } from 'eslint';

const cwd = fileURLToPath(new URL('./fixtures/', import.meta.url));

async function ruleIds(configModule, file) {
  const { default: config } = await import(configModule);
  const eslint = new ESLint({ cwd, overrideConfigFile: true, overrideConfig: config });
  const [result] = await eslint.lintFiles([file]);
  assert.equal(result.messages.filter((m) => m.fatal).length, 0, JSON.stringify(result.messages));
  return { ids: new Set(result.messages.map((m) => m.ruleId)), messages: result.messages };
}

test('base config catches the real-shaped mistakes in bad.ts', async () => {
  const { ids, messages } = await ruleIds('../base/index.js', 'src/bad.ts');
  for (const id of [
    '@typescript-eslint/no-explicit-any', '@typescript-eslint/no-non-null-assertion', '@typescript-eslint/ban-ts-comment',
    '@typescript-eslint/no-floating-promises', 'no-empty', 'no-warning-comments',
    'lintel/no-silent-config-fallback', 'lintel/validate-external-data', 'lintel/one-logger', 'lintel/no-hardcoded-data-paths',
  ]) assert.ok(ids.has(id), `expected ${id}`);
  const lintelMessages = messages.filter((m) => m.ruleId?.startsWith('lintel/'));
  for (const m of lintelMessages) assert.match(m.message, /See https:\/\/github\.com\/bishalu\/lintel\/blob\/v[\d.]+\/rules\/.+\/README\.md/);
});

test('size caps fire just above the cap', async () => {
  const { caps, default: config } = await import('../base/index.js');
  const eslint = new ESLint({ cwd, overrideConfigFile: true, overrideConfig: config });
  const body = Array.from({ length: caps.maxLinesPerFunction + 1 }, (_, i) => `  const v${i} = ${i};`).join('\n');
  const [result] = await eslint.lintText(`export function big() {\n${body}\n  return 0;\n}\n`, { filePath: 'src/big.js' });
  assert.ok(result.messages.some((m) => m.ruleId === 'max-lines-per-function'));
});

test('react config adds hooks rules and the timer-ordering ban', async () => {
  const { ids, messages } = await ruleIds('../react/index.js', 'src/Component.tsx');
  assert.ok(ids.has('react-hooks/rules-of-hooks'));
  assert.ok(messages.some((m) => m.ruleId === 'lintel/no-timer-ordering' && /render order/.test(m.message)));
});

test("a repo's own no-restricted-syntax/imports does not drop lintel's bans", async () => {
  const { default: react } = await import('../react/index.js');
  const repoBans = {
    name: 'repo/bans',
    files: ['**/*.{ts,tsx}'],
    rules: {
      'no-restricted-syntax': ['error', { selector: 'WithStatement', message: 'no with' }],
      'no-restricted-imports': ['error', { paths: [{ name: 'lodash', message: 'use the platform' }] }],
      'no-restricted-globals': ['error', { name: 'event', message: 'use the handler argument' }],
    },
  };
  const eslint = new ESLint({ cwd, overrideConfigFile: true, overrideConfig: [...react, repoBans] });
  const [result] = await eslint.lintFiles(['src/Component.tsx']);
  assert.ok(result.messages.some((m) => m.ruleId === 'lintel/no-timer-ordering'), JSON.stringify(result.messages));
});

test('next config loads and keeps react + base rules', async () => {
  const { ids } = await ruleIds('../next/index.js', 'src/Component.tsx');
  assert.ok(ids.has('react-hooks/rules-of-hooks'));
});

test('astro config parses .astro files and applies base rules', async () => {
  const { ids } = await ruleIds('../astro/index.js', 'src/Page.astro');
  for (const id of ['lintel/no-silent-config-fallback', '@typescript-eslint/no-explicit-any']) assert.ok(ids.has(id), id);
});

test('node config loads', async () => {
  const { ids } = await ruleIds('../node/index.js', 'src/bad.ts');
  assert.ok(ids.has('lintel/one-logger'));
});
