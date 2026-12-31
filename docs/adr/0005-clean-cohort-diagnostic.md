# ADR 0005: Clean-cohort experiment is diagnostic only

Status: Accepted experiment decision; candidate rejected.

## Context

The owner wants 151–199 verified train pairs and flexible training
cohorts. Additional source references were found but the matching ASS
files are not yet accessible under the current permission. A cleaner
83-pair cohort can test the value of timing-label trust independently
of simply increasing the number of training examples.

## Decision

Continue the existing full-pool-parent V4 only on the verified
clean-timing cohort, with exact parent exposure, source hashes and
validation/test identities preserved. Compare whole-song validation
with the fixed previous baseline. Reject the candidate because the
meaningful-gain gate fails; do not test it or deploy it.

## Consequences

Keep the cohort as an optional selection tool. The next substantial
experiment should expand diverse verified data rather than repeatedly
retraining smaller subsets. Wait for explicit authorization before
reading additional external ASS sources; no fabricated labels or
duplicate recordings are accepted to reach the numerical goal.
