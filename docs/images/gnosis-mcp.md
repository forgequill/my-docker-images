# Gnosis MCP image

[Back to repository README](../../README.md) · [Image source](../../images/gnosis-mcp/)

## Upstream (single source of truth)

Gnosis MCP upstream is **https://github.com/nicholasglazer/gnosis-mcp** (releases and tags there). There is one project and one release line.

The image installs that project's own tagged release, hash-locked in `requirements.lock`, so the build never pulls a mutable GitHub archive. The installable file is the release artifact of the same GitHub release; its version always equals the GitHub tag. Do not treat it as a separate upstream, fork or version stream.

Version checks: compare `image.wolfi.yaml` `upstream_version` with the latest GitHub release/tag. Unreleased commits on GitHub `main` are not candidates.

The repository contains an air-gap-oriented Gnosis MCP image at:

```text
images/gnosis-mcp/
```

Current Wolfi release metadata: [image.wolfi.yaml](../../images/gnosis-mcp/image.wolfi.yaml). The retained [image.yaml](../../images/gnosis-mcp/image.yaml) describes the retired Debian build.

Its purpose is to provide a self-hosted MCP documentation server suitable for restricted/offline runtime environments.

The image pre-bundles the local embedding model required by Gnosis rather than downloading it after deployment. The Docker build downloads the required tokenizer and ONNX model artifacts into:

```text
/gnosis-model-cache
```

Runtime defaults include:

```text
GNOSIS_MCP_HOST=0.0.0.0
GNOSIS_MCP_PORT=8000
GNOSIS_MCP_DATABASE_URL=sqlite:////data/docs.db
GNOSIS_MCP_EMBED_PROVIDER=local
GNOSIS_MCP_WRITABLE=false
XDG_DATA_HOME=/gnosis-model-cache
```

Persistent state is expected under:

```text
/data
```

and the image exposes port:

```text
8000
```

The runtime runs as the non-root `gnosis` user.

### Gnosis Streamable HTTP support

Gnosis 0.17.5 includes the REST/StreamableHTTP lifespan handling required to
initialize the MCP session manager when both transports are mounted together.
The image therefore no longer carries a local `rest.py` patch; the build still
verifies the resulting runtime and exercises the combined transport through
the image smoke test.

The image starts Gnosis with:

```text
gnosis-mcp serve --transport streamable-http --rest
```

The image also includes security-hardening work, including Python 3.13 and Debian package updates. Security scanner findings should remain a release gate when a critical base-library vulnerability does not yet have an upstream distribution fix.

### Historical Debian build and publish process (retired workflow)

The former Debian Gnosis workflow validates relevant pull requests without publishing. Changes
under the image directory merged to main build and publish automatically; manual
workflow dispatch also publishes. Run titles explicitly identify Gnosis.

Before publishing, the candidate must pass database checks, HTTP health,
Streamable HTTP initialization, and a search_docs call with Docker networking
disabled. Trivy HIGH/CRITICAL findings, including unfixed findings, block release.

Successful publication pushes the same immutable 0.17.5-vN tag to Docker Hub
(rcamarda390/gnosis-mcp) and GHCR. The next N is one above the highest existing
Docker Hub revision for the upstream version; failed builds do not consume it.
The workflow summary supplies the exact image reference to import into Artifactory.

A new upstream GitHub release requires updating image.yaml and requirements.in,
regenerating requirements.lock, and validating compatibility before publication.

## Upgrade to 0.17.6 (Wolfi)

Upstream: https://github.com/nicholasglazer/gnosis-mcp/releases/tag/v0.17.6.
The dependency declarations are unchanged; uv regenerated the hash lock with
only Gnosis itself updated. The query-embedding schema carry still applies and
was verified against tagged server.py. Keep the local embedding provider and
existing model/cache, and preserve /data. Back up the database before upgrade;
force re-ingest of approved documentation may be needed to rebuild corrected
relative links. Default searches now exclude git-history/ (explicit category
or search_git_history still works). Remote embedding providers now receive
search query text; do not enable them in restricted deployments without approval.
The retired Debian manifest is historical and is not a build target.

## Wolfi pilot line

`Dockerfile.wolfi` + `image.wolfi.yaml` build `gnosis-mcp:<version>-wolfi-v<revision>`
through `build-gnosis-mcp-wolfi.yml` (dispatch/PR only; publishes from `main` only). The Debian workflow was removed.
The Debian Dockerfile is kept in the repo but has no workflow. Future approved Wolfi publications target `docker.io/forgequill/gnosis-mcp` and `ghcr.io/forgequill/gnosis-mcp`; legacy Docker Hub tags remain under `rcamarda390`. The next revision is the highest exact version/suffix revision across the three registry histories plus one. See the [ForgeQuill publishing policy](../FORGEQUILL_PUBLISHING.md).
Stock Wolfi base, locked wheels, one CVE carry (`patches/anyio`, XRAY-1170984; see
[2026-12-21 review](../security/XRAY-20261221.md)), no glibc/dash/SQLite/zlib/tokenizers
rebuilds, no package removals; glibc >= 2.44-r8 and zlib >= 1.3.2.1_rc20260601-r0
asserted. Scan is advisory. Baseline candidate: not deployable until its scan is reviewed.

### Wolfi v2: `query_embedding` hidden from `search_docs`

Symptom: Cline with gnosis enabled stalled for minutes on a trivial prompt, produced gibberish
and repeated failed tool calls. The server itself was healthy (stdio and SSE returned valid JSON,
logs clean). Cause: the upstream 0.17.5 `search_docs` tool schema includes
`query_embedding: list[float] | None`; the model tries to generate an embedding vector.
Fix: `patches/gnosis/hide-query-embedding.py` removes the parameter from the tool signature in
`Dockerfile.wolfi`; the server still embeds queries itself (`GNOSIS_MCP_EMBED_PROVIDER=local`),
so search results are unchanged. The build asserts the patch anchors and the final signature.
Revalidate on every upstream bump; drop it if upstream stops exposing the parameter. The Debian
line (`Dockerfile`) has the same upstream schema and is not yet patched.
