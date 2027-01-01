# ADR 0009: Rename the source project while preserving runtime compatibility

## Context

The owner requested that the source repository and public-facing project
name change from Aegisub AI to Auto Subtitle Timing, and that every PR read
as a detailed technical report. Existing local training tools, model assets,
CI history and user workspaces must continue to work.

## Decision

Rename the existing GitHub source repository in place; preserve its numeric
identity, access visibility, default branch and full history. Update source
clone URLs and product-facing labels in README, Studio, backend API, legacy UI, docs and associated tests. Preserve the
existing ASS file metadata to maintain byte-compatible fixture/export behavior. Keep the current local
workspace name, Python package imports, private model repository and pinned
release asset names, Compose project/image identifiers and backend routes.
Add the repository PR-report template with measured outcomes, validation
methodology, required CI/ADR evidence, limitations and next steps.

## Consequences

Existing installs keep their runtime and model compatibility. New clones
use the renamed repository. Internal compatibility identifiers are not a
second project identity. The old GitHub repository URL may redirect, but the
local origin and new documentation use the canonical new path. No data,
model training, model weight or serving behavior changes are included.
