# ADR 0229: Filesystem capabilities for backend-owned job paths

## Context

SEC03 (#229) owns 21 path-injection findings on API reads, catalog
resolution, Studio static paths, Store tree checks and worker hashing.
UUID/manifest/allowlist checks and history-tree confinement were present
but did not consistently bind the *actual* opened path to a nonredirected,
canonical service-owned root. A configured local root is distinct from
an HTTP-supplied identifier.

## Decision

Canonicalize an explicitly authorized service/frontend root at startup;
use a shared portable-component and exact-path validator for owned job
and static asset operations. Read job identities from persisted SQLite
rows and derive storage/quarantine names from canonical UUIDs. Artifact
names must match published server-owned manifest leaves and be valid
single components. Catalog keys select exact configured paths or
successful job-owned artifacts. Reject symlink/junction/reparse and
nonregular entries, case/path aliases and unexpected hardlinked regular
job files; authorized built-in model/data hardlinks remain supported.
Recheck immediate retry, worker, metadata, history and feedback paths
so the same operation has the same boundary. Worker config must match
the existing running database row. History transactions/recovery retain
their existing dependency and explicit delete authority. Atomic JSON
uses a unique exclusive temporary file in the guarded parent.

## Consequences

The normal valid upload/export/catalog/Studio and job-recovery paths
remain available; corrupt or redirected owned storage fails closed.
Evidence distinguishes existing guard behavior and new capability
checks. This is not a kernel sandbox against a local administrator
racing path replacement; private service roots must remain protected
by normal OS access control. Production built-in catalog paths are registered from the canonical
project root; test-injected maps must likewise construct their entries
from an explicitly resolved trusted fixture root. This startup
registration normalization is distinct from accepting request aliases or
following later redirects.
Existing authorized configured external
roots are not silently removed or widened. No raw media, user data,
model or test holdout is processed in SEC03.

Per-finding state changes require exact-head CodeQL and fresh
default-branch scan evidence. A green workflow or a local test is not
by itself an alert disposition. No rule suppression, manual dismissal
or bypass is permitted.
