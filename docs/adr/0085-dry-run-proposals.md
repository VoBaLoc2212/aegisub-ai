# ADR 0085: Deterministic CL11 dry-run proposals without automatic execution

Status: Accepted for isolated synthetic planning only.
Issue #128, Roadmap #96; depends on #105 and #107.

## Context

Repeated saves and multiple edits to one recording do not establish
independent supervision. CL09 has zero actual eligible examples and
F6 explicitly blocks measured fitting. A planned candidate is not a
trained checkpoint or permission to deploy.

## Decision

Pin a versioned synthetic trigger policy to exact F6 task minima,
new distinct approved targets/families, cooldown and bounded
resource/ledger budgets. Rebuild F5 and F6 at proposal, mock review
and pre-commit boundaries. Store one immutable proposal per task,
manifest and policy in a synthetic-only SQLite ledger; stale parent,
withdrawal or pin changes cancel rather than re-propose. Include
matched replay/control plans, exclusion/split/parent receipts, exact
evaluation requirements and #113 known-good rollback prerequisites.
The only executor calculates a mock receipt, with zero work and
no score/package. Publish only the aggregate, not private plan or
manifest. See [CL11 report](../DRY_RUN_PROPOSALS.md).

## Consequences

Public CL09 produces zero actual proposals. Qualifying invented
fixtures prove thresholds, concurrency, restart and cancellation
without training, scheduling or promotion. This does not activate a
producer or modify serving. Real fitting, scheduler, evaluation and
release require separate authorization and independently verified
evidence; preserve all held-out data and current baseline.
