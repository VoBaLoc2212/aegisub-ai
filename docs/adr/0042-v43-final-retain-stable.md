# ADR 0042: Retain stable unless an actual registered candidate passes every gate

## Status

Accepted for roadmap #60 final decision, Issue #73.

## Context

The prior roadmap had zero eligible candidates. Roadmap #60 completed
the receipt/scoring and rewrite feasibility diagnostics, measured
endpoint attribution and fixed-pair tails, and recorded blocked and
conditional no-attempt branches. #72 independently audited the approved
aggregate evidence, with all measured source entries resolved, and
reported zero candidates. The decision must not turn oracle gains,
historical comparators or attribution-only rows into a new candidate.

## Decision

Pin the exact allowlisted #47/#63/#64/#68/#69/#72 aggregate receipts,
original and corrected report hashes, #72 source/input receipts and
the immutable registered protocol/split and all prerequisite ledger
dispositions. Verify the historical 52 actual / 12 excluded oracle /
11 exact-vector census and four #68 attribution rows including shared
B0 (56 total, 14 distinct exact vectors). Recompute all exact quality
gates, compare unchanged production evaluator, preserve workload
and branch protections, and validate aggregate uncertainty/counts.
A complete actual candidate-stage measurement and all required
receipts/gates are necessary. No such eligible row exists in the
actual evidence. The frozen deterministic tie rule applies only to
qualifying actual interventions, not historic or oracle rows.

Retain Singing V3 + Timing V2. Do not combine failed policies.
Keep #65 blocked without retry, #66/#67 and #70/#71 deferred without
attempts, and #44/#46 deferred. The #69 auxiliary stratum deviation
remains exploratory; do not promote those bins to preregistered proof.
No raw/private/model/feature/test bytes are opened, and opaque recorded
input receipt hashes are not independently rehashed here.

## Consequences

The registered research question closes with an auditable negative
decision and no regression execution, promotion, deployment, or
release. Protect the existing training pool and frozen test; repeated
validation measurements are not independent generalization evidence.
Any future intervention requires a separately justified authorized
experiment or new verified mapping, not a combination of rejected
changes. See [final decision procedure](../V43_FINAL_DECISION.md).
