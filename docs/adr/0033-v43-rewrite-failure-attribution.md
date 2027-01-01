# ADR 0033 — Audit legal rewrite bottlenecks before remapping

- Status: accepted for diagnostic implementation only
- Date: 2027-01-01
- Issue: #64, Roadmap #60
- Protocol: ADR 0031

## Context

The fixed E2/F0 candidate set has a large gap between surviving matched
oracle and sparse legal minimum. First-eligible ranking has zero
conditional selection gap. The previous sparse_mapping rejection
collapsed capacity, tokenization, unit change and ambiguous partition
constraints, obscuring whether a bounded local mapper is warranted.
Historical private traces lack original incumbent units and timings.

## Decision

Add only opt-in diagnostic fields to the legacy sparse mapping,
aligned construction and fixed ranking audit. Preserve the actual
legacy policy, output, coarse reasons, confidence and CHECK.
On sparse failure test exact terminal reachability independently
under the actual capacity, changed-unit and lexical constraints.
Keep ties and unexplained legacy pruning distinct. For aligned mode
separate spans, clipping, short duration, overlap and final invariants.
Do not infer an acoustic error from mapping failure.

Reconcile original R0 candidate audit and first-eligible choice from the
frozen records. Use one registered validation-only cached baseline
reconstruction per arm to restore missing incumbent word units. Never
call full inventory that would access frozen files. Freeze candidate
order, matches and edit evidence. Attribute legal-minimum losses once per
matched phrase with incumbent/rank/text tie precedence, and report sparse,
aligned and theoretical union separately; no simulated applied union.
Only compare necessary one-edit structural upper bounds for future mapper
research. No new model, proposal, threshold, hypothesis, training,
test or serving behavior.

## Consequences

The diagnostic can identify a concrete constraint or leave explicit
unknowns; the evidence may justify deferring the conditional mapper.
It does not establish safe rewrite behavior or permit lowering any
confidence/flag gate. The missing original baseline evidence requires
bounded cached replay, resource and input receipts and exact parity.
Raw records remain private and only aggregate results are reported.

See the [issue #64 report](../V43_REWRITE_FAILURE_REPORT.md).
