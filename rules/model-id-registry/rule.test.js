import { ruleTester } from '../../tests/rule-tester.js';
import rule from './rule.js';

const registry = [{ registryFiles: ['**/models.ts', '**/models/registry.ts'] }];

ruleTester.run('model-id-registry', rule, {
  valid: [
    "import { encode } from 'gpt-3-encoder';",
    { code: "export const MODELS = { judge: { backend: 'api', id: 'claude-haiku-5-5' }, cli: { backend: 'claude-cli', id: 'claude-opus-5-5' } };",
      filename: 'src/llm/models.ts', options: registry },
    { code: "import { MODELS } from './models'; call(MODELS.judge);", filename: 'src/judge.ts', options: registry },
    // Words that merely start the same way are not model IDs.
    { code: "const cls = 'claude-panel'; const g = 'gpt-ish';", options: registry },
  ],
  invalid: [
    // Real pattern: an LLM utils module and its tests. Model literals scattered across call sites.
    { code: "const res = await client.messages.create({ model: 'claude-haiku-5-5', messages });",
      filename: 'src/bakeoff.ts', options: registry, errors: [{ messageId: 'literal' }] },
    { code: "const m = 'gemini-3.8-flash';", filename: 'src/x.ts', options: registry, errors: [{ messageId: 'literal' }] },
    { code: "const m = `us.anthropic.claude-sonnet-5-5-v1:0`;", filename: 'src/x.ts', options: registry, errors: [{ messageId: 'literal' }] },
    { code: "const m = 'gpt-5.1-mini';", filename: 'src/x.ts', options: registry, errors: [{ messageId: 'literal' }] },
  ],
});
