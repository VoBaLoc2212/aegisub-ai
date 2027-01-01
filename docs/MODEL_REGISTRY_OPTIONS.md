# Registry delivery comparison and owner decision

This design is independent of transport. A provider may deliver bytes,
but it may not confer model identity, permission to train, or approval.
Verification uses signed manifests, immutable IDs and trusted local policy.

| Delivery concept | Strengths | Risks and operational constraints |
|---|---|---|
| Existing private model repository | Already separates code and stable assets; existing collaborator authorization and pinned release workflow; minimal migration for current compact releases | A release tag or asset URL is not immutable by itself; large artifacts/export frequency may create release/download constraints; access and retention require owner management |
| Private object storage | Can use content-addressed object keys, scoped read credentials, versioning and range/resumable downloads when supported; a useful architecture for larger immutable packages | Separate access control, service lifecycle, egress/retention costs, key management and configuration; requires owner provisioning and verified policies |
| Drive-style private file sharing | Convenient human-managed storage and small trial packages; owner already considering it | File sharing/access changes are not an artifact approval registry; availability, download limits and file identity can vary; clients must use immutable manifest/digests and tested retries; avoid treating a shared link as enduring trust |

For the current project, preserve the existing private repository and verified
legacy setup. For future large adapters/weights, review owner-selected
versioned object storage as a candidate if measured package sizes and
delivery needs justify it; neither this design nor Drive is assumed to have
unlimited file size, bandwidth or downloads. Current provider-specific
limits, pricing, retention and credentials are not evaluated here.
A real provider comparison and account configuration are separate approved
work, not silently provisioned by this issue.

Use content-addressed, read-only model delivery for clients, separate
private candidate staging, independently authorized stable pointer publication,
and separately stored signing credentials. Feedback submission is its own
least-privilege write interface with no registry write/read capability beyond
what its task needs. Neither client nor feedback endpoint can publish,
overwrite or approve artifacts. Private evaluation evidence stays private;
publish only allowed compact receipt/summary metadata, no raw recordings,
lyrics, user identifiers or weights in public code.
