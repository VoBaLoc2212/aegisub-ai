# ADR 0006: Explicit expanded-corpus verification and dry-run

## Context

The V4 legacy loader requires 99 timing + 1 recognition-only training pairs.
The requested larger training pool should not change the 12 validation or
12 test songs. Existing parent checkpoints and evaluator verify exact dataset
identity; cohort filtering alone cannot import a larger source pool.

## Decision

Add a candidate-only expanded verifier with explicit staged root, multiple
recognition-only rows, exact existing pair/held-out identities, source hashes,
duplicate PCM/group checks and an optional staged feature receipt. Reuse the
actual trainer clip collector in a dry-run, preserving the legacy single-row
contract by default. Protect weak clips from timing supervision. Keep the
current training entry point and whole-song evaluation exact-provenance guards
unchanged, and do not allow changed-corpus resume. Synthetic verification must
not read new sources, generate features or optimize a model.

## Consequences

The source/feature/clip contract can be validated before source import or GPU
work. It does not establish new real pair count, correct source pairing, or
absence of perceptual duplicates; upstream audit and authorization remain
required. Actual expanded optimization and whole-song evaluation require
explicit lineage-aware evaluator integration; a fresh same-parent comparison
with a fixed update budget is preferred. Stable serving and published models
remain unchanged.
