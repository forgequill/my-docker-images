# AgentMemory image

This image intentionally follows the upstream `rohitg00/agentmemory` deployment pattern as closely as possible while adding a connected-build, air-gapped local embedding runtime.

## Upstream components

- AgentMemory: `0.9.41`
- iii engine: `0.25.1`
- iii SDK: `0.25.1`
- Runtime base: Wolfi with Node.js 26
- Local embedding runtime: `@huggingface/transformers` `4.2.0`
- Local embedding model: `Xenova/all-MiniLM-L6-v2` (`q8`, 384 dimensions)
- Published architecture: `linux/amd64` (the RHEL EC2 deployment target)

The Dockerfile uses the official `iiidev/iii` image as a build stage and copies `/app/iii` into the final AgentMemory image, matching upstream. AgentMemory itself is installed from npm at build time.

The Dockerfile downloads the pinned model revision during the connected build, verifies SHA-256 checksums, and stores the model under `/opt/agentmemory/models/`. A preload module configures Transformers.js to use that path, disables remote model loading, and uses the explicit read-only cache path `/opt/agentmemory/transformers-cache`. Runtime embedding therefore does not require OpenAI, Voyage, Cohere, Gemini, or OpenRouter credentials and does not download model files.

## Build metadata

`image.yaml` controls the upstream AgentMemory version, iii version, and local revision/tagging used by the reusable GitHub Actions workflow.

The published image is named `agentmemory-mcp` in both registries:

- Docker Hub (new publications): `docker.io/forgequill/agentmemory-mcp`
- GHCR: `ghcr.io/forgequill/agentmemory-mcp`
- Legacy Docker Hub: `docker.io/rcamarda390/agentmemory-mcp` (existing tags remain there; do not assume they were copied).

The source repository is `forgequill/my-docker-images`. Historical OCI source labels may still show the former owner; update them only in a separately authorized revisioned release. Earlier images published as
`agentmemory` remain under their original name. This name change does not rename
the application, its HTTP paths, or the persistent `agentmemory-data` volume.

Revision lookup uses legacy Docker Hub, target Docker Hub and public GHCR tags under `agentmemory-mcp`, so the old `agentmemory` image name does not determine the next revision. After a
successful main-branch publication, set `AGENTMEMORY_IMAGE_TAG` to the exact
versioned tag reported in the Actions summary before using `docker-compose.yml`
or the validation command below. The compose file requires this value instead
of assuming a tag has already been published.

The first build of a new upstream version is published as `UPSTREAM_VERSION-wolfi-v1`; subsequent security or packaging revisions increment the `vN` suffix without changing the upstream version.

## Runtime data

Persist `/data` for AgentMemory state and the generated HMAC secret. Port `3111` exposes the AgentMemory HTTP service and health endpoint. The image starts with graph extraction, consolidation, auto-compression, and context injection disabled; enable graph extraction and consolidation only after the Headroom path is validated.

## Upgrade to 0.9.41

Upgrade the daemon, CLI and MCP bridge together. The release adds opt-in
project-scoped graph retrieval, capture deny paths and Codex-turn recovery,
plus fixes for project graph replacement safety and skipped imports. The
published package has no runtime dependency changes from 0.9.40. The image
does not enable Codex-turn capture or change graph scope by default.

Back up `/data` before deployment. Upgrade the daemon before previewing graph
compaction; use `"repairIndexes": true` when rebuilding a snapshot if lookup
keys need repair. Retained Codex turns require a compatible worker: pause hooks,
resolve pending captures and spool files before switching versions, and use a
separate store if an older worker is required. This image does not enable
retained-turn capture.

Upstream now gates session-stop graph extraction with
`AGENTMEMORY_GRAPH_AUTO_EXTRACT`, which defaults to true. The image sets it to
false to preserve its previous behavior; `GRAPH_EXTRACTION_ENABLED` remains
false to keep LLM relation extraction off. Manual extraction remains available.
The other four downstream patch assertions and the graph behavior runtime smoke
remain blocking checks.

Upstream: https://github.com/rohitg00/agentmemory/releases/tag/v0.9.41

## Upgrade to 0.9.40

Upgrade the server, CLI and MCP bridge together; iii engine/SDK remains
0.25.1 (confirmed in the published npm package dependencies). Back up /data
and pause agents before any snapshot replacement. The incremental summary,
workspace isolation and graph extraction changes require runtime validation.
The session-stop graph gate is retained against the new sessionId payload;
all five compatibility patch scripts were exercised against the published
0.9.40 bundle. The normal offline runtime smoke and tarball workflow remain.

Upstream: https://github.com/rohitg00/agentmemory/releases/tag/v0.9.40

## Upgrade to 0.9.39

Upgrade the server, CLI and MCP bridge together; the iii engine/SDK remains
0.25.1. The release adds project history imports with preview, skill discovery
over stdio and Streamable HTTP, and improves recall scoping, embedding
dimension detection and recovery of accepted captures. Back up persistent
`/data` before deployment and consult upstream downgrade guidance after
offline deletions.

The five downstream compatibility patches were checked against the published
0.9.39 npm bundle. The vector readiness carry now targets only the boot
metadata assignment in `load()`, preserving the newly added
`hasVectorHistory()` metadata declaration. The build retains the offline
runtime smoke and security checks.

Upstream: https://github.com/rohitg00/agentmemory/releases/tag/v0.9.39

## Upgrade to 0.9.38

Upgrade the server and MCP bridge together. The iii engine/SDK stays at
0.25.1. This release improves recall diagnostics and MCP reconnection.
Remote Pi and filesystem-watcher integrations now require HTTPS, even
without a secret. Keep existing scope configuration; the optional
`AGENTMEMORY_PROJECT_FROM_CWD=1` is not enabled by this image.

The source code targeted by the five downstream compatibility patches
remains applicable at the v0.9.38 tag. The build checks the actual npm
bundle patch matches and runs the existing offline/runtime regressions.
Back up persistent /data before deploying.

Upstream: https://github.com/rohitg00/agentmemory/releases/tag/v0.9.38

## Upgrade to 0.9.37

Upgrade the server and MCP bridge together for session-qualified evidence
references. The iii engine/SDK remains 0.25.1. This release improves evidence
retrieval, workspace crash recovery and vector recovery during shutdown.

Stop the daemon before backing up a file-backed workspace. Keep
`state_store.db/.workspace-recovery/` with its matching store, and use only
one writer per data directory. Back up the persistent /data volume before
deployment; do not run a second daemon against the live volume.

All five downstream compatibility patches were revalidated against the
published 0.9.37 bundle: generated-output limits, session-stop graph gate,
container HTTP bind, offline worker model loader and vector state readiness.

Upstream: https://github.com/rohitg00/agentmemory/releases/tag/v0.9.37

## Upgrade to 0.9.34

AgentMemory 0.9.34 keeps iii engine/SDK 0.25.1 and the bundled state 0.22.22
and HTTP 0.22.8 workers. It adds Streamable HTTP MCP at
`POST /agentmemory/mcp`, bounded reflection and compression timeout controls,
and bridge agent attribution/isolation fixes.

Back up `/data` before deployment. New graph retrieval indexes use 64 state
scopes and cannot be read by 0.9.33. Existing indexes retain their layout until
an explicit `agentmemory graph-index migrate --allow-legacy-scan`; this image
does not trigger that migration. Rollback after creating or migrating indexes
requires restoring the backup. A bridge with its own `AGENT_ID` now sends that
identity to the server; check project/agent visibility after upgrading.

The four downstream compatibility patches were revalidated against the
published 0.9.34 bundle. Runtime validation still covers authentication, local
offline embeddings, save/search, and persistence across restart.

## Upgrade to 0.9.33

Back up the persistent `/data` volume before the first start. AgentMemory runs
one-time data migrations; test rollback against the backup rather than assuming
the upgraded store is readable by 0.9.29. The image preserves `/data/.hmac` and
the existing state/stream paths. REST requests now require Bearer authentication
by default. Configure remote MCP shims with `AGENTMEMORY_SECRET` from the
protected persistent secret; do not copy it into an image or source control.
The MCP client shim is installed separately from npm (`@agentmemory/mcp`); `slim-agentmemory-mcp` is retired.

AgentMemory 0.9.32 changes provider activation. Remote LLM features (summaries, compression,
consolidation, and reflection) require `AGENTMEMORY_LLM_PROVIDER` plus the matching provider key;
an API key by itself no longer enables them. Cloud embeddings require an explicit
`EMBEDDING_PROVIDER`; this image explicitly keeps local embeddings enabled. The removed
`OPENAI_API_KEY_FOR_LLM` variable is not supported. Remote hooks will not send data to a plain
`http://` server, and PreCompact memory injection requires `AGENTMEMORY_INJECT_CONTEXT=true`.
Check deployment environment variables before upgrading, especially if hooks use a remote
AgentMemory URL or PreCompact injection is expected.

AgentMemory 0.9.33 pairs iii engine and SDK 0.25.1 with the baked state
0.22.22 and HTTP 0.22.8 workers. Use `?limit=N` to page `/memories` and
`/relations` responses that exceed the iii transport limit.

OpenTelemetry still enters through @iii-dev/helpers; its Resource and log
processor APIs are adapted for the coordinated 2.9.0 / 0.220.0 security pins.
The generated-output array bound remains necessary and is regression-tested
against the installed 0.9.33 entry bundle.

## Worker environment and restarts (0.9.31)

AgentMemory 0.9.31 launches its worker through Worker Compose, which forwards only an
allowlisted environment. The image `NODE_OPTIONS`/`TRANSFORMERS_*` therefore do not reach the
worker; `patch-worker-offline-embeddings.mjs` adds `--import /opt/agentmemory/transformers-offline.mjs`
to the generated worker command so local embeddings use the baked model offline (without it they
fail with `fetch failed`). `patch-vector-state-ready.mjs` waits for the state worker before the
vector checkpoint is read; without it a start-up race reports the checkpoint unavailable and
pauses vector recovery until restart. Both fail the build if upstream changes the patched code.

The 0.9.31 graph index needs a one-time, explicit migration on an existing store:
`POST /agentmemory/graph/index/migrate` with `{"allowLegacyScan":true}` (or
`agentmemory graph-index migrate --allow-legacy-scan`). Back up `/data` first. Recreate the
container with `docker stop -t 60` before `docker rm`, not `docker rm -f`.

The image defines a `HEALTHCHECK` (30 s interval) that runs `node` with global `fetch` against
`http://127.0.0.1:3111/agentmemory/livez`; the Wolfi runtime has no `curl` or `wget`. A launcher can
still override it. `docker inspect <container> --format '{{.State.Health.Status}}'` shows the result.

## Combined runtime

The image contains one AgentMemory process and its compatible iii engine. Do not add a separate `iii-engine` container or process. The existing MCP client shim remains outside this image at:

```text
/opt/agentmemory-mcp/node_modules/@agentmemory/mcp/bin.mjs
```

Devcontainers remain client-only and connect to the persistent service over HTTP.

## Headroom readiness

When Headroom is available, inject these values at runtime through the protected deployment environment; do not put them in Git, the Dockerfile, compose files, or image layers:

```env
AGENTMEMORY_LLM_PROVIDER=openai
OPENAI_API_KEY=<Headroom inbound token>
OPENAI_BASE_URL=http://<headroom-host>:<port>/v1
OPENAI_MODEL=<exact model ID accepted by Headroom and Bedrock>
EMBEDDING_PROVIDER=local
GRAPH_EXTRACTION_ENABLED=true
CONSOLIDATION_ENABLED=true
AGENTMEMORY_AUTO_COMPRESS=false
AGENTMEMORY_INJECT_CONTEXT=false
```

The image defaults to `GRAPH_EXTRACTION_ENABLED=false`, which disables automatic graph writes on session stop. Set `true` to restore structural extraction and LLM relation extraction when an LLM provider is configured. Graph data can grow quickly in this mode. Manual extraction, graph rebuilds, and imports remain available. Existing graph data stays on its volume.

The path is `AgentMemory -> Headroom -> Bifrost/LiteLLM -> AWS Bedrock`. Headroom is an HTTP LLM proxy, not an MCP server, so it does not belong in `cline_mcp_settings.json`. From inside the container, `localhost` refers to the AgentMemory container; use the Headroom Docker service name or a reachable host gateway instead.

## Existing vector data

AgentMemory 0.9.30 persists its search vector index as serialized Float32 vectors in the iii state store. The local provider and model above use 384 dimensions. AgentMemory checks persisted vector dimensions at startup and refuses to load mismatched vectors unless `AGENTMEMORY_DROP_STALE_INDEX=true` is explicitly set.

Before changing embedding providers, back up `/data` and export the AgentMemory data. If the existing vector index was written by another provider, start the new image once with `AGENTMEMORY_DROP_STALE_INDEX=true`; this discards only the stale vector index while preserving memories and observations. Re-import the export with the AgentMemory API using `strategy: "replace"` so the imported records are indexed again with the local provider. Confirm the service log reports `Embedding provider: local (384 dims)` and `Loaded persisted vector index` after the re-index completes. Do not mix vectors from different providers or dimensions.

## Downstream patches

As of AgentMemory 0.9.41, upstream gates automatic session-stop graph
extraction with `AGENTMEMORY_GRAPH_AUTO_EXTRACT`. The image sets this to
`false`, preserving the prior disabled-by-default behavior without the
downstream graph patch. `GRAPH_EXTRACTION_ENABLED=false` separately keeps
LLM-based relation extraction off. Manual graph extraction, imports and
rebuilds remain available.

The runtime smoke verifies that automatic extraction stays off while manual
extraction succeeds, then restarts with automatic extraction enabled and
verifies session-stop extraction. The other four compatibility patches retain
their strict source and behavior assertions.
## Validation

The image build runs `/usr/local/lib/agentmemory/offline-embedding-smoke.mjs` in a `RUN --network=none` layer. The image-specific workflow repeats the test in a disposable container with `--network none` and then checks `/agentmemory/livez`. To run the embedding check locally:

```bash
docker run --rm --network none "${AGENTMEMORY_IMAGE_REPO:?Set AGENTMEMORY_IMAGE_REPO to the verified registry/image}:${AGENTMEMORY_IMAGE_TAG:?Set AGENTMEMORY_IMAGE_TAG to the exact published tag}" --offline-embedding-test
```

The expected result is `dimensions=384` with `remote_models=false`.

## Security follow-up: 2026-10-02

See [SECURITY-20261002.md](SECURITY-20261002.md) for the Xray findings,
patched components, required runtime libraries, and unresolved findings.
Pull requests affecting this image now run the existing build, offline runtime
smoke, health, and advisory Trivy checks without publishing or consuming a tag.
Merging a validated image change triggers the main workflow. Publication requires the explicit ForgeQuill gate and approved rollout. For new Docker Hub tags set `ARTIFACTORY_REGISTRY=docker.io/forgequill` only after the exact tag/digest is verified; the legacy compose default is deliberately unchanged.

## Security follow-up: 2026-10-12

See [SECURITY-20261012.md](SECURITY-20261012.md) for the complete disposition
of the supplied findings, additional fixes, removal guards, and residual risks.
