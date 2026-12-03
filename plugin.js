import pkg from './package.json' with { type: 'json' };
import modelIdRegistry from './rules/model-id-registry/rule.js';
import noHardcodedDataPaths from './rules/no-hardcoded-data-paths/rule.js';
import noSilentConfigFallback from './rules/no-silent-config-fallback/rule.js';
import oneLogger from './rules/one-logger/rule.js';
import validateExternalData from './rules/validate-external-data/rule.js';

export default {
  meta: { name: 'lintel', version: pkg.version },
  rules: {
    'model-id-registry': modelIdRegistry,
    'no-hardcoded-data-paths': noHardcodedDataPaths,
    'no-silent-config-fallback': noSilentConfigFallback,
    'one-logger': oneLogger,
    'validate-external-data': validateExternalData,
  },
};
