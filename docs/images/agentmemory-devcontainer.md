# AgentMemory devcontainer tarball (worklab)

[Script](../../tools/build-agentmemory-devcontainer-tarball.sh) ·
[Workflow](../../.github/workflows/build-agentmemory-devcontainer.yml) ·
[Server image](../../images/agentmemory-server/)

The worklab devcontainer is client-only. It runs the `@agentmemory/mcp` shim
and connects to the `agentmemory-mcp` server over HTTP. This tarball carries
that shim for the same AgentMemory version as the server image.

## When it is built

**Build AgentMemory devcontainer tarball** runs after every successful
**Build and publish AgentMemory MCP image** run (PR, main, or dispatch), on the
same commit. An AgentMemory image update therefore always produces a matching
tarball. It can also be dispatched by hand. It publishes no image.

The artifact is `agentmemory-devcontainer-<version>-<commit>`, kept 90 days.
Take the one from the run that follows the image publication you deploy.

## Contents

- `agentmemory-mcp-<version>-linux-x64.tar.gz`: a flat archive root with
  `node_modules`, `package.json` and `package-lock.json`.
- `.sha256` sidecar, plus a copy of `package.json` and `package-lock.json`
  for review and Xray.

The version is `upstream_version` from `images/agentmemory-server/image.yaml`.
`@agentmemory/mcp` pins `@agentmemory/agentmemory` to the same version.

## Security parity with the image

The script reads the npm `overrides` and `III_SDK_VERSION` from
`images/agentmemory-server/Dockerfile.wolfi`, so the client resolves the same
Xray-fixed versions as the image. It then runs the image's
`verify-runtime-dependencies.mjs` on the installed tree, and fails on any
version below a fix floor. Edit the overrides only in the Dockerfile.

Differences from the image, by design:

- Optional dependencies (`@huggingface/transformers`/onnx, `@node-rs/jieba`)
  are omitted. The shim entrypoint (`dist/standalone.mjs`) imports only Node
  builtins.
- The image's server-side source patches are not applied; they change files
  the shim does not load.

Upload the tarball or the lockfile to Xray before relying on it. A passing
build is not a scan result.

## Install in the devcontainer

```bash
sha256sum -c agentmemory-mcp-<version>-linux-x64.tar.gz.sha256
sudo mkdir -p /opt/agentmemory-mcp
sudo tar -xzf agentmemory-mcp-<version>-linux-x64.tar.gz -C /opt/agentmemory-mcp
node /opt/agentmemory-mcp/node_modules/@agentmemory/mcp/bin.mjs
```

Runtime settings: `AGENTMEMORY_URL` (server) and `AGENTMEMORY_SECRET` (from
the protected deployment secret, never baked into the devcontainer image).

## Validation in the build

- Shim and server package versions equal `upstream_version`.
- Image fix floors hold for every installed package.
- Gzip integrity, checksum, required paths and clean extraction are checked.
- The extracted shim starts with no server reachable and answers MCP `initialize` and
  `tools/list` over stdio (local fallback). Proxy mode against a live server is
  not exercised in CI; check it in the devcontainer.

Run locally: `bash tools/build-agentmemory-devcontainer-tarball.sh [outdir]`
(Node 20+, npm registry access).
