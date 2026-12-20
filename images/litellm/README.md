# LiteLLM AI Gateway

Builds the exact published LiteLLM v1.113.4 Python distribution. The existing
CVE-2026-93355 JWT-email carry is revalidated against this release. MCP 2.x follows
upstream requirements; previous security minimums remain enforced.

The image uses LiteLLM's pinned Wolfi base and `uv` without pip or a compiler, installs only
the core proxy feature set, and runs the OpenAI-compatible gateway on port 4000
as an unprivileged user. Downstream minimums enforce the Xray fix versions for
RestrictedPython, Tornado, cryptography, aiohttp, MCP, and pyasn1. Optional
`ddtrace` and `pypdf` are excluded because this gateway does not enable the
upstream `proxy-runtime` feature group that requires them.

Future approved publications use immutable tags:

- `ghcr.io/forgequill/litellm:1.113.4-vN`
- `docker.io/forgequill/litellm:1.113.4-vN`

Historical Docker Hub tags remain at `docker.io/rcamarda390/litellm`; verify the exact new target tag and digest before pulling.

The manual `Build and publish LiteLLM image` workflow calculates the next
revision from the exact version/suffix history across legacy Docker Hub, target Docker Hub and GHCR, smoke-tests the health
endpoint, and blocks publication on HIGH/CRITICAL Trivy findings.

LiteLLM 1.113.4 requires a master key at startup. Supply LITELLM_MASTER_KEY
through runtime secret management; the image never contains a default key.
The CI health test uses a disposable run-specific key.

Runtime credentials and configuration must be supplied through environment
variables or mounted files. Do not bake AWS credentials into the image.

