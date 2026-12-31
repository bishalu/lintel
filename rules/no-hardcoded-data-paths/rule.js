import { docsUrl, fileMatches, globsOption, isModuleSpecifier } from '../../lib/shared.js';

const NAME = 'no-hardcoded-data-paths';
// Machine-specific roots: Linux/WSL homes and mounts, macOS homes and volumes, tilde, Windows drives. A home directory needs a
// slash after the user, because '/home/dashboard' is a web route. A lower-case drive needs a folder of two letters
// or more and a slash after it, because 'x:\\d+' is a regular expression.
export const MACHINE_PATH = /^(?:\/home\/[^/\s:]+\/|\/root\/|\/mnt\/[a-z]|\/Users\/[^/\s:]+\/|\/Volumes\/[^/\n:]+\/|~\/|[A-Z]:[\\/]+[^\\/\s'\"]|[a-z]:[\\/]+[\w .-]{2,}[\\/])/;

/** @type {import('eslint').Rule.RuleModule} */
export default {
  meta: {
    type: 'problem',
    docs: { description: 'Data locations come from settings, not machine-specific literals', url: docsUrl(NAME) },
    schema: [globsOption('settingsFiles', 'Files allowed to declare the default data roots')],
    messages: {
      path:
        'Machine-specific path "{{path}}" only works on one disk layout. ' +
        'Join it onto a schema-validated setting such as `settings.DATA_ROOT` (set per machine, so the data can live on any disk). ' +
        `See ${docsUrl(NAME)}`,
    },
  },
  create(context) {
    if (fileMatches(context, context.options[0]?.settingsFiles)) return {};
    const check = (node, value) => {
      if (typeof value === 'string' && MACHINE_PATH.test(value)) {
        context.report({ node, messageId: 'path', data: { path: value.length > 60 ? `${value.slice(0, 57)}...` : value } });
      }
    };
    return {
      Literal: (node) => isModuleSpecifier(node) || check(node, node.value),
      TemplateLiteral: (node) => check(node, node.quasis[0].value.cooked),
    };
  },
};
