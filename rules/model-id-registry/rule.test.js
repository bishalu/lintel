import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import { ruleTester } from '../../tests/rule-tester.js';
import rule, { MODEL_ID } from './rule.js';

const literal = (id) => ({ code: `const m = '${id}';`, errors: [{ messageId: 'literal' }] });
const registry = [{ registryFiles: ['**/models.ts', '**/models/registry.ts'] }];

ruleTester.run('model-id-registry', rule, {
  valid: [
    "import { encode } from 'gpt-3-encoder';",
    { code: "export const MODELS = { judge: { backend: 'api', id: 'claude-haiku-5-5' }, cli: { backend: 'claude-cli', id: 'claude-opus-5-5' } };",
      filename: 'src/llm/models.ts', options: registry },
    { code: "import { MODELS } from './models'; call(MODELS.judge);", filename: 'src/judge.ts', options: registry },
    // Words that merely start the same way are not model IDs.
    { code: "const cls = 'claude-panel'; const g = 'gpt-ish';", options: registry },
    // Known false positive: a longer name, a file or a sentence that starts like a model ID.
    "const s = 'gpt-5-column';",
    "const s = 'gemini-3-card';",
    "const s = 'claude-3-panel';",
    "const s = 'gpt-4.png';",
    "const s = 'gpt-5 is slower here';",
    "const s = '/blog/gpt-5';",
    "const s = 'docs/gpt-5';",
    "const s = 'o3-panel';",
    "const s = 'o2';",
    "const s = 'o365';",
    "const s = 'foo3';",
  ],
  invalid: [
    // Real pattern: an LLM utils module and its tests. Model literals scattered across call sites.
    { code: "const res = await client.messages.create({ model: 'claude-haiku-5-5', messages });",
      filename: 'src/bakeoff.ts', options: registry, errors: [{ messageId: 'literal' }] },
    { code: "const m = 'gemini-3.8-flash';", filename: 'src/x.ts', options: registry, errors: [{ messageId: 'literal' }] },
    { code: "const m = `us.anthropic.claude-sonnet-5-5-v1:0`;", filename: 'src/x.ts', options: registry, errors: [{ messageId: 'literal' }] },
    { code: "const m = 'gpt-5.1-mini';", filename: 'src/x.ts', options: registry, errors: [{ messageId: 'literal' }] },
    // Known false negative: bare o-series IDs, a vendor or gateway prefix, ChatGPT and open-weight IDs.
    ...['o3', 'o1', 'openai/gpt-5', 'openai:gpt-5', 'openrouter/anthropic/claude-sonnet-5-5', 'models/gemini-3.8-flash',
      'chatgpt-4o-latest', 'openai.gpt-oss-120b-1:0', 'claude-3-opus@20240229'].map(literal),
    // IDs that matched before the pattern had an end must still match.
    ...['claude-2.1', 'claude-instant-v1', 'claude-3-5-sonnet-latest', 'claude-3-7-sonnet-20250219', 'claude-haiku-4-5-20251001',
      'claude-opus-5-5[1m]', 'eu.anthropic.claude-sonnet-5-5-v1:0', 'gpt-4', 'gpt-4o', 'gpt-4o-2024-08-06', 'gpt-3.5-turbo-16k-0613',
      'gpt-4-1106-preview', 'gpt-5-chat-latest', 'gpt-5.1-codex-max', 'gpt-4o-mini-transcribe', 'gemini-2.5-flash-lite-preview-06-17',
      'gemini-1.5-pro-002', 'gemini-2.0-flash-thinking-exp-01-21', 'o4-mini', 'o3-pro', 'o3-mini-2025-01-31'].map(literal),
  ],
});

test('the ast-grep rule uses the same pattern', () => {
  const yml = fs.readFileSync(new URL('./model-id-registry.yml', import.meta.url), 'utf8');
  assert.equal(/^ {2}regex: '(.*)'$/m.exec(yml)?.[1], MODEL_ID.source);
});
