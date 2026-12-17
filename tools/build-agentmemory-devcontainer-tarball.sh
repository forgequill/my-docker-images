#!/usr/bin/env bash
# Build the worklab devcontainer tarball for the AgentMemory MCP client shim
# (@agentmemory/mcp), matching the agentmemory-mcp server image version.
#
# Version and npm overrides are read from the server image sources, so the
# client resolves the same Xray-fixed dependency versions as the image:
#   images/agentmemory-server/image.yaml        upstream_version
#   images/agentmemory-server/Dockerfile.wolfi  III_SDK_VERSION, overrides
# The image's verify-runtime-dependencies.mjs then checks the client tree.
#
# Output (default dist/agentmemory-devcontainer/):
#   agentmemory-mcp-<version>-linux-x64.tar.gz   unpack into /opt/agentmemory-mcp
#   package.json, package-lock.json, node_modules/ at archive root
#   agentmemory-mcp-<version>-linux-x64.tar.gz.sha256
#   package.json, package-lock.json           resolved tree, for review/Xray
#
# Optional dependencies (transformers/onnx, jieba) are omitted: the shim's
# standalone entrypoint imports only Node builtins. Server-side source patches
# in the image are not applied; they target files the shim does not load.
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
img="$repo/images/agentmemory-server"
out=${1:-"$repo/dist/agentmemory-devcontainer"}
mkdir -p "$out"
out=$(cd "$out" && pwd)

version=$(sed -n 's/^upstream_version:[[:space:]]*//p' "$img/image.yaml" | tr -d '"')
[ -n "$version" ] || { echo "upstream_version missing in image.yaml" >&2; exit 1; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
root="$work/opt/agentmemory-mcp"
mkdir -p "$root" "$out"

# Same overrides JSON the Dockerfile writes; fail if its shape changes.
node - "$img/Dockerfile.wolfi" "$version" "$root/package.json" <<'NODE'
const fs = require('node:fs');
const [dockerfile, version, dest] = process.argv.slice(2);
const text = fs.readFileSync(dockerfile, 'utf8');
const sdk = text.match(/^ARG III_SDK_VERSION=(\S+)$/m)?.[1];
const tmpl = text.match(/printf '(\{"name":"agentmemory-deploy".*?\})\\n'/)?.[1];
if (!sdk || !tmpl) throw new Error('III_SDK_VERSION or overrides printf not found in Dockerfile.wolfi');
const {overrides} = JSON.parse(tmpl.replace('%s', sdk));
if (overrides?.['iii-sdk'] !== sdk) throw new Error('overrides missing iii-sdk pin');
fs.writeFileSync(dest, JSON.stringify({
  name: 'agentmemory-mcp-client', version, private: true,
  dependencies: {'@agentmemory/mcp': version}, overrides,
}, null, 2) + '\n');
console.log(`iii-sdk ${sdk}; ${Object.keys(overrides).length} overrides`);
NODE

(cd "$root" && npm install --ignore-scripts --omit=optional --omit=dev --no-fund --no-audit)

# Resolved versions: shim and server package match the image; Xray floors hold.
for pkg in @agentmemory/mcp @agentmemory/agentmemory; do
  got=$(node -p "require('$root/node_modules/$pkg/package.json').version")
  [ "$got" = "$version" ] || { echo "$pkg $got != $version" >&2; exit 1; }
done
# The image verifier reads every lock entry; omitted optional packages are in
# the lock but not on disk (and not shipped), so check only installed entries.
check="$work/check"
mkdir -p "$check"
ln -s "$root/node_modules" "$check/node_modules"
node - "$root" "$check/package-lock.json" <<'NODE'
const fs = require('node:fs');
const [root, dest] = process.argv.slice(2);
const lock = JSON.parse(fs.readFileSync(`${root}/package-lock.json`, 'utf8'));
for (const [path, entry] of Object.entries(lock.packages)) {
  if (!path) continue;
  if (!fs.existsSync(`${root}/${path}/package.json`)) {
    if (!entry.optional) throw new Error(`non-optional package not installed: ${path}`);
    delete lock.packages[path];
  }
}
fs.writeFileSync(dest, JSON.stringify(lock));
NODE
AGENTMEMORY_ROOT="$check" node "$img/verify-runtime-dependencies.mjs"

tarball="agentmemory-mcp-$version-linux-x64.tar.gz"
tar --sort=name --owner=0 --group=0 --numeric-owner --mtime=@0 \
  -C "$root" -czf "$out/$tarball" package.json package-lock.json node_modules
cp "$root/package.json" "$root/package-lock.json" "$out/"
(cd "$out" && sha256sum "$tarball" > "$tarball.sha256" && sha256sum -c "$tarball.sha256")
gzip -t "$out/$tarball"
tar -tzf "$out/$tarball" > "$work/contents"
for entry in node_modules/@agentmemory/mcp/bin.mjs \
  node_modules/@agentmemory/agentmemory/dist/index.mjs \
  node_modules/@agentmemory/agentmemory/dist/standalone.mjs; do
  grep -Fxq "$entry" "$work/contents"
done
if grep -Eq '^(opt/|package/|extract/)' "$work/contents"; then
  echo "unexpected nested archive layout" >&2
  exit 1
fi
# Verify the extracted deliverable, not just the staging tree.
extracted="$work/extracted"
mkdir -p "$extracted"
tar -xzf "$out/$tarball" -C "$extracted"
test "$(node -p "require('$extracted/node_modules/@agentmemory/mcp/package.json').version")" = "$version"
echo "wrote $out/$tarball"

# Smoke: start the shim offline (no server reachable) and complete MCP
# initialize + tools/list over stdio.
data=$(mktemp -d)
AGENTMEMORY_URL=http://127.0.0.1:9 AGENTMEMORY_DATA_DIR="$data" HOME="$data" \
  node - "$extracted/node_modules/@agentmemory/mcp/bin.mjs" <<'NODE'
const {spawn} = require('node:child_process');
const child = spawn(process.execPath, [process.argv[2]], {stdio: ['pipe', 'pipe', 'inherit']});
const timer = setTimeout(() => { child.kill(); throw new Error('MCP smoke timed out'); }, 30000);
let buf = '';
const seen = new Map();
child.stdout.on('data', (d) => {
  buf += d;
  for (let i; (i = buf.indexOf('\n')) >= 0;) {
    const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
    if (!line) continue;
    const msg = JSON.parse(line);
    if (msg.id != null) seen.set(msg.id, msg);
  }
  if (seen.has(1) && !seen.has('sent2')) {
    if (!seen.get(1).result?.serverInfo) throw new Error('initialize failed: ' + JSON.stringify(seen.get(1)));
    seen.set('sent2', true);
    child.stdin.write(JSON.stringify({jsonrpc: '2.0', method: 'notifications/initialized'}) + '\n');
    child.stdin.write(JSON.stringify({jsonrpc: '2.0', id: 2, method: 'tools/list'}) + '\n');
  }
  if (seen.has(2)) {
    const tools = seen.get(2).result?.tools ?? [];
    if (tools.length === 0) throw new Error('tools/list empty: ' + JSON.stringify(seen.get(2)));
    console.log(`MCP smoke OK: ${seen.get(1).result.serverInfo.name}, ${tools.length} tools`);
    clearTimeout(timer); child.kill();
  }
});
child.stdin.write(JSON.stringify({jsonrpc: '2.0', id: 1, method: 'initialize', params: {
  protocolVersion: '2025-06-18', capabilities: {}, clientInfo: {name: 'tarball-smoke', version: '0'}}}) + '\n');
NODE
rm -rf "$data"
