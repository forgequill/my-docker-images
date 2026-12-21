// Restore the session-stop graph extraction gate (rohitg00/agentmemory#1238).
// Remove this downstream patch when upstream gates automatic structural extraction.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const root = process.env.AGENTMEMORY_ROOT || '/opt/agentmemory';
const dist = join(root, 'node_modules/@agentmemory/agentmemory/dist');
const version = JSON.parse(readFileSync(join(dist, '../package.json'), 'utf8')).version;
assert.equal(version, '0.9.39', 'revalidate graph gate patch on upstream upgrades (#1238)');

const before = 'if (compressed.length > 0) fireVoid("mem::graph-extract", { observations: compressed });';
const after = 'if (isGraphExtractionEnabled() && compressed.length > 0) fireVoid("mem::graph-extract", { observations: compressed });';

const targets = readdirSync(dist)
  .filter((file) => file.endsWith('.mjs'))
  .map((file) => {
    const path = join(dist, file);
    return { file, path, source: readFileSync(path, 'utf8') };
  })
  .filter(({ source }) => source.includes(before));

assert.equal(targets.length, 2, 'expected both 0.9.39 session-stop bundles to require patching');
for (const { file, source } of targets) {
  assert.equal(source.split(before).length - 1, 1, `trigger changed: ${file}`);
  assert.match(source, /function isGraphExtractionEnabled\(|as isGraphExtractionEnabled/, `guard symbol missing: ${file}`);
}
for (const { file, path, source } of targets) {
  const patched = source.replace(before, after);
  assert.equal(patched.split(after).length - 1, 1, `guarded trigger count changed: ${file}`);
  assert.ok(!patched.includes(before), `unguarded trigger remains: ${file}`);
  writeFileSync(path, patched);
  console.log(`graph-extract trigger gated by GRAPH_EXTRACTION_ENABLED: ${file}`);
}
