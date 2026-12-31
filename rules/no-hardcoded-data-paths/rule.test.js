import { ruleTester } from '../../tests/rule-tester.js';
import rule from './rule.js';

ruleTester.run('no-hardcoded-data-paths', rule, {
  valid: [
    "const manifest = path.join(settings.DATA_ROOT, 'catalog.json');",
    "const url = '/api/home/feed';",
    "const rel = './data/train.jsonl';",
    // `~/` is a common tsconfig path alias for src/, not a home directory.
    "import { cn } from '~/lib/utils';",
    "export { Button } from '~/components/ui/button';",
    "const mod = await import('~/lib/heavy');",
    // Known false positive: web routes with one segment, or a route parameter.
    "router.push('/home/dashboard');",
    "const href = `/Users/profile`;",
    "app.get('/home/:section/items', list);",
    "const help = '/home/dashboard shows a/b tests';",
    // Allowed in the settings module, where DATA_ROOT's default is declared once.
    { code: "export const DATA_ROOT = z.string().default('/mnt/d/data');", filename: 'src/config/settings.ts',
      options: [{ settingsFiles: ['**/config/settings.ts'] }] },
    // Known false positive: a bare drive root, a short pair such as `a:/b`, and a regular expression.
    "const root = 'C:/';",
    "const root = 'C:\\\\';",
    "const pair = 'a:/b';",
    "const re = new RegExp('x:\\\\d+');",
    "const re = new RegExp('x:\\\\d\\\\d');",
    // Known limit: /media/<user>/ is a mount on Linux, but far more often a web path.
    "const src = '/media/uploads/cat.png';",
    "const src = '/Volumes/data';",
  ],
  invalid: [
    // Real pattern: an evaluation script's data path (as TS).
    { code: "const CATALOG = '/home/alice/projects/app/data/catalog.json';",
      errors: [{ messageId: 'path' }] },
    { code: "const ckpt = '/mnt/d/experiments/best.pt';", errors: [{ messageId: 'path' }] },
    { code: "const out = '~/outputs/run1';", errors: [{ messageId: 'path' }] },
    { code: "const p = 'C:\\\\Users\\\\me\\\\data';", errors: [{ messageId: 'path' }] },
    { code: "const p = `/Users/me/data/${name}`;", errors: [{ messageId: 'path' }] },
    { code: "const p = '/home/alice/data';", errors: [{ messageId: 'path' }] },
    { code: "const p = '/Users/me/x';", errors: [{ messageId: 'path' }] },
    { code: "const p = `/home/alice/${name}`;", errors: [{ messageId: 'path' }] },
    // Known limit: a deep web route looks the same as a home directory.
    { code: "router.push('/home/dashboard/settings');", errors: [{ messageId: 'path' }] },
    { code: "const p = 'D:/data';", errors: [{ messageId: 'path' }] },
    { code: "const p = 'c:\\\\users\\\\me';", errors: [{ messageId: 'path' }] },
    { code: "const p = 'd:/data/train.csv';", errors: [{ messageId: 'path' }] },
    // Known false negative: macOS mounts.
    { code: "const p = '/Volumes/data/train.csv';", errors: [{ messageId: 'path' }] },
    { code: "const p = '/Volumes/My Drive/train.csv';", errors: [{ messageId: 'path' }] },
  ],
});
