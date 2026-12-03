import globals from 'globals';
import base, { SOURCE } from '../base/index.js';

export default [...base, { name: 'lintel/node', files: SOURCE, languageOptions: { globals: globals.node } }];
