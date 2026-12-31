import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import semver from 'semver';
import lintel from '../package.json' with { type: 'json' };

const root = fileURLToPath(new URL('../', import.meta.url));

for (const [name, range] of Object.entries(lintel.peerDependencies)) {
  test(`the tests run on a ${name} that package.json allows`, async () => {
    const { default: installed } = await import(`../node_modules/${name}/package.json`, { with: { type: 'json' } });
    assert.ok(semver.satisfies(installed.version, range), `${installed.version} is outside ${range}`);
  });
}

test('links and install steps name this release', () => {
  const args = ['grep', '-nE', '(lintel/blob/|checkout )v[0-9]+[.][0-9]+[.][0-9]+', '--', 'README.md', 'docs', 'rules', 'python', ':!python/test_*.py'];
  const lines = execFileSync('git', args, { cwd: root, encoding: 'utf8' }).trim().split('\n');
  assert.deepEqual(lines.filter((line) => !line.includes(`v${lintel.version}`)), []);
});
