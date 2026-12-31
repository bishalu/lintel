import { docsUrl, fileMatches, globsOption, isModuleSpecifier } from '../../lib/shared.js';

const NAME = 'model-id-registry';
// The whole string has to be a model ID: an optional region and vendor or gateway prefix, a family with a version digit
// (so the CSS class "claude-panel" does not match), then only suffixes that model names use (so "gpt-5-column" does not).
export const MODEL_ID = new RegExp(String.raw`^(?:(?:us|eu|apac|global|jp|au)\.)?(?:(?:anthropic|openai|google|gemini|models|openrouter|vertex_ai|bedrock|azure)[/:.])*(?:claude-(?:[a-z]+-)?v?\d+(?:\.\d+)*[a-z]?|gemini-\d+(?:\.\d+)*[a-z]?|(?:chat)?gpt-\d+(?:\.\d+)*[a-z]?|gpt-oss-\d+(?:\.\d+)*[a-z]?|o\d-(?:mini|pro)|o[134])(?:-(?:mini|nano|lite|pro|max|ultra|flash|turbo|codex|chat|latest|preview|exp|thinking|fast|instruct|vision|image|audio|realtime|live|native|dialog|tts|transcribe|diarize|search|deep|research|computer|use|customtools|opus|sonnet|haiku|v?\d+(?:\.\d+)*[a-z]?))*(?:[:@][a-z0-9.-]+)?(?:\[1m\])?$`);

/** @type {import('eslint').Rule.RuleModule} */
export default {
  meta: {
    type: 'suggestion',
    docs: { description: 'Model IDs live in one registry module', url: docsUrl(NAME) },
    schema: [globsOption('registryFiles', 'The module(s) allowed to name model IDs')],
    messages: {
      literal:
        'Model ID "{{id}}" is hardcoded at a call site, so switching models means hunting literals. ' +
        'Add it to the models registry (API and Claude CLI backends both live there) and import it by role. ' +
        `See ${docsUrl(NAME)}`,
    },
  },
  create(context) {
    if (fileMatches(context, context.options[0]?.registryFiles)) return {};
    const check = (node, value) => {
      if (typeof value === 'string' && MODEL_ID.test(value)) {
        context.report({ node, messageId: 'literal', data: { id: value } });
      }
    };
    return {
      Literal: (node) => isModuleSpecifier(node) || check(node, node.value),
      TemplateLiteral(node) {
        if (node.expressions.length === 0) check(node, node.quasis[0].value.cooked);
      },
    };
  },
};
