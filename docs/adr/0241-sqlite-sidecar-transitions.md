# ADR 0241: Guard transient SQLite sidecar paths independently

- Status: accepted for engineering implementation, remote CI pending
- Related issue: #241, SEC03/#229, roadmap #226

## Context

Windows push CI after SEC06 (run 53264728317, job 164951482471,
main 8c43d82) failed one of 1,090 Python tests. The worker-success test
terminated because Store.connect rejected a noncanonical path while
checking optional SQLite sidecars. The traceback located the sidecar
loop, not the persistent database guard. It did not include the exact
sidecar name, resolved spelling or scheduling interleaving.

WAL, SHM and rollback journal files can be created or removed when
independent connections open or close. Resolving an optional leaf
non-strictly across a disappearance can produce a stale or incomplete
canonical spelling; conflating the optional leaf with the stable
parent made ordinary lifecycle transitions fail as security violations.
This is a plausible inferred cause; the hosted runner's exact native
filesystem transition was not directly observed.

## Decision

Use a dedicated validator for the three fixed SQLite sidecar names
only. Keep the original generic exact_path and owned_path checks,
including the persistent database and all other job/catalog/Studio
paths. Validate the canonical existing service root independently.
Observe the leaf with lstat, allow absence only after a second
not-found observation with revalidated parent, and use strict
resolution for an existing regular leaf. If the leaf disappears
during resolution or changes identity, repeat the full leaf checks
with a finite four-attempt bound. Revalidate the parent before
returning. Do not accept a mismatching spelling for a still-present
leaf; persistent inconsistency fails closed.

Reparse points, symlinks, hardlinks and unsupported file types remain
rejected before opening SQLite. The names are server-fixed, not HTTP
values. No case normalization of existing leaf aliases is added.
This does not expand any workspace path authority or create an OS
sandbox against an administrator racing filesystem replacement.

## Consequences

A deterministic regression models the previous path guard's exact
noncanonical exception on an optional absent leaf, verifies the old
call fails, and verifies the new guard accepts only confirmed absence.
Additional tests exercise appearance, disappearance, stale spelling,
persistent inconsistency, alias, wrong type, reparse, hardlink, strict
parent and Store.connect integration. Actual synthetic worker
lifecycle repetition complements the deterministic model.

Fresh exact-head hosted Windows/Ubuntu CI and CodeQL remain mandatory;
a local test or prior fixed alert is not sufficient to mark this
follow-up complete. No real data, model fitting, audio, network
contribution or frozen-test access is involved.
