# ForgeQuill forward-only registry publishing

The canonical destinations are `ghcr.io/forgequill/<image>:<tag>` and
`docker.io/forgequill/<image>:<tag>`. Existing `docker.io/rcamarda390`
artifacts stay in place; there is no historical tag copy, overwrite, deletion,
or change to existing Worklab deployments.

## Cutover status — routine publishing approved 2026-12-21

Robert explicitly approved leaving `FORGEQUILL_PUBLISH_ENABLED=true` on
2026-12-21, after the namespace migration validation. Keep this variable true
for routine publishing; do not toggle it off after individual releases. The gate
remains available for an explicitly requested pause or incident rollback. This
approval does not authorize deployment changes, legacy artifact retirement, or
unrelated namespace changes.

### Historical cutover procedure

- The Docker Hub individual account is `forgequill`. Its repository Read & Write
  PAT is staged in Actions secret `DOCKERHUB_FORGEQUILL_TOKEN`. Keep legacy
  `DOCKERHUB_TOKEN` and `DOCKERHUB_USERNAME` untouched for now.
- The reusable workflow rejects publication unless the repository owner is
  `forgequill`, the ref is `refs/heads/main`, the event is a push or manual
  dispatch, and repository variable `FORGEQUILL_PUBLISH_ENABLED` is exactly
  `true`. Leave the variable unset or false during review and testing.
- After approval, set the variable and dispatch **one** selected main workflow.
  Verify the new public repository, both versioned references, manifest
  digests, platforms, and smoke/scan results. Pause using the variable again
  if verification fails; it does not cancel an already-running publication.
- Never dispatch an old revision or merge other image changes as part of
  validation. PR #243 merged the new guarded workflow into main. Do not resume
  scheduled agents or enable routine publishing before approval.

## Immutable revision continuity

All three histories are inventoried: legacy public Docker Hub, authenticated
target Docker Hub, and public GHCR. The published-tag revision mode uses the
highest numeric revision for the exact upstream version and suffix, plus one.
For example, old Hub v3, new Hub absent, GHCR v5 produces v6. A new upstream
version starts at v1 if the complete matching histories have no revisions.
Other revision modes keep their configured calculation but a candidate at or
below the maximum is rejected. A second inventory immediately before the
push refuses collisions or regression.

Unexpected HTTP/JSON/pagination/authorization errors abort, not reset to v1.
The target account is inventoried with a short-lived Docker API token exchanged
from the staged PAT only during publication. GHCR lookups use a public
pull-scoped token; no registry writes occur during lookup. New GHCR package
names (not yet accessible via public tag listing) must be onboarded explicitly
rather than silently treating access errors as absence. Legacy Docker Hub
repositories must remain public/readable. Do not manually push competing
tags; the built-in per-image concurrency serializes repository workflows,
but cannot eliminate races with outside publishers.

The PR validation workflow uses no publishing credentials and only runs
mocked tests and a public read-only Bifrost registry probe. This did not prove the PAT's push permissions. The separately authorized
[Bifrost pilot](https://github.com/forgequill/my-docker-images/actions/runs/50625268876)
on 2026-12-20 did: both registries published and pulled `bifrost-mcp:2.9.2-wolfi-v2`
by the identical digest `sha256:af02a42094eee6551ac2f0169e9757df8d764132a76fb68b50ed84e281263dfa`.
The linux/amd64 and Git checks passed. Trivy reported 8 HIGH and 0 CRITICAL
findings under advisory policy; this was publishing validation, not deployment clearance.
The pilot was followed by the authorized copy-only [run 50876985817](https://github.com/forgequill/my-docker-images/actions/runs/50876985817) on 2026-12-21. Existing Gnosis `0.17.5-wolfi-v5` and Headroom `0.46.0-wolfi-v2` were copied without rebuilding; anonymous Docker Hub manifest GETs matched GHCR SHA-256 digests for both and the existing Bifrost `2.9.2-wolfi-v2`. Routine publication was then approved and the gate was verified true.

## Rollback

Set `FORGEQUILL_PUBLISH_ENABLED=false` and check for running jobs before
considering reverting the workflow. Retain both old and new image references,
digest evidence, and old access until a separate retirement decision.
