import { ruleTester } from '../../tests/rule-tester.js';
import rule from './rule.js';

ruleTester.run('no-hardcoded-data-paths', rule, {
  valid: [
    "const manifest = path.join(settings.DATA_ROOT, 'catalog_manifest_v1.json');",
    "const url = '/api/home/feed';",
    "const rel = './data/train.jsonl';",
    // `~/` is a common tsconfig path alias for src/, not a home directory.
    "import { cn } from '~/lib/utils';",
    "export { Button } from '~/components/ui/button';",
    "const mod = await import('~/lib/heavy');",
    // Allowed in the settings module, where DATA_ROOT's default is declared once.
    { code: "export const DATA_ROOT = z.string().default('/mnt/d/data');", filename: 'src/config/settings.ts',
      options: [{ settingsFiles: ['**/config/settings.ts'] }] },
  ],
  invalid: [
    // Real pattern: an evaluation script's data path (as TS).
    { code: "const CATALOG = '/home/alice/projects/app/data/catalog_manifest_v1.json';",
      errors: [{ messageId: 'path' }] },
    { code: "const ckpt = '/mnt/d/experiments/best.pt';", errors: [{ messageId: 'path' }] },
    { code: "const out = '~/outputs/run1';", errors: [{ messageId: 'path' }] },
    { code: "const p = 'C:\\\\Users\\\\me\\\\data';", errors: [{ messageId: 'path' }] },
    { code: "const p = `/Users/me/data/${name}`;", errors: [{ messageId: 'path' }] },
  ],
});
