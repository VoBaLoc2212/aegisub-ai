# ADR 0038: Fixed B5 prediction identities and rematched endpoint tails

## Status

Accepted for #69 offline validation timing analysis.

## Context

The earlier #43 both-endpoint refinement improved the rematched median
end absolute error from 220 to 170 ms, but worsened p90 from 3,200 to
3,360 ms. Time-only rematching may change partners; aggregate quantiles
alone cannot identify error changes for the same reference and prediction.

## Decision

Bind the unique completed #68 timing-only projection and historical
aggregate receipts with a prospective #62 ledger attempt. Freeze the
B0 exact B5 time-only assignment before variant scoring and preserve
explicit baseline prediction identities in B1/B2/B3. Report fixed
measured versus expected pairs with no imputation, paired signed and
absolute timing distributions, tails, crossings and baseline strata.
Rematch independently and reconcile #68 and #43 historical B0/B3
quantiles and endpoint tolerance events. Use exact inclusive event
thresholds, half-open interval overlap and deterministic stable ties.
Analyze already preregistered margin and displacement risk bins on B2
accepted input-stage end moves; support only complete non-sparse bins
with worsened tail and net observed harm. A risk pattern does not
simulate a guard outcome.

No text-based match, acoustic inference, source media, model weights,
training, frozen test, deployment or release. Keep private pair IDs
local and publish only aggregate counts. If pairing evidence unavailable,
stop rather than inferring fixed effects from aggregate quantiles.

## Consequences

A difference between fixed and rematched tails is attributable to
assignment churn or partner displacement, not automatically acoustic
error. The #70 guard decision must consider the independent #68 end
effect and observed risk pattern; unsupported/sparse evidence warrants
deferral. ASS reference timings remain annotation proxies; no omitted
vocal claim or resumed gap-recovery branch. See
[fixed-tail protocol](../V43_FIXED_TAILS.md).
