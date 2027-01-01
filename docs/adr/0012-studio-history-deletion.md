# ADR 0012: Confirmed and confined Studio project deletion

## Context

The owner requested deleting individual Studio projects and clearing history.
Studio jobs hold generated outputs, saved configuration, progress and
sometimes uploaded media. Retry/revision jobs can depend on other jobs.
Training and dataset records must remain intact, as must running/queued
projects and original source media outside private job storage.

## Decision

Expose authenticated single-job deletion and a read-only clear-history
preview plus explicit ID-snapshot deletion. Do not widen the confirmed
snapshot when new jobs appear or become terminal. Revalidate eligibility
under a SQLite write transaction and protect all retained dependency
ancestors. Enqueue rechecks dependency existence using the same lock to
prevent a concurrent retry from referencing a deleted source.

Before removing metadata, validate the UUID and reject symlink, junction,
other reparse-point or escaping paths. Move the private job directory
into a deterministic confined quarantine and write a committed cleanup
marker in the metadata transaction. On rollback, restore the move;
recover interrupted restores on startup/periodic queue passes. Only a
committed marker authorizes destructive quarantine cleanup. Report
post-commit I/O failures as pending cleanup rather than claiming that
all files are gone. Bulk staging failure rolls back the eligible batch.

## Consequences

Deletion removes only selected terminal Studio history, requires explicit
user confirmation in the frontend, and does not cancel active jobs or
delete non-Studio jobs, model assets, training data or source media.
The prior Studio results cannot be reconstructed from the deleted
history; export required artifacts beforehand. There is no secure erasure
guarantee, and locked paths may need deferred cleanup. A retained retry
chain may require deleting dependent jobs first or clearing an eligible
terminal chain as one confirmed snapshot. Synthetic tests exercise
authentication, snapshot races, scope, dependencies, path confinement,
Windows junctions and failure/recovery paths without touching live data.
