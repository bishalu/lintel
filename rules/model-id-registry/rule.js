import { docsUrl, fileMatches, globsOption, isModuleSpecifier } from '../../lib/shared.js';

const NAME = 'model-id-registry';
// Provider model-ID shapes: Anthropic API/Bedrock, Gemini, OpenAI. A version digit is required so CSS
// classes like "claude-panel" don't match.
export const MODEL_ID = /^(?:(?:us|eu|apac|global)\.)?(?:anthropic\.)?claude-[a-z0-9.-]*\d|^gemini-\d|^gpt-\d|^o\d-(?:mini|pro)/;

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
