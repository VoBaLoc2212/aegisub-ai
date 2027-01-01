# ADR 0036: Defer the bounded-mapper comparison (#67)

Status: Accepted — research deferral, 2027-01-01

## Context

#67 requires #63 exact quality/workload scoring, #64 failure
attribution, #65 component coverage, and a supported #66 mapper.
The preregistered comparison is legacy vs bounded mapping on the
fixed E2/F0 list across none/sparse/aligned modes, separately for
Control100 and Expanded108. The research goal is a reduction of at
least 25% of their 82/85-edit legal gaps: legal minima at most
454/453 with surviving minima 393/390.

#64's optimistic one-edit structural ceiling is 474 in both arms.
Even that unrealistically optimistic bound is 20/21 edits above
the two targets. It is neither actual legal recovery nor a whole-song
gain; unchanged eligibility has 482/482 matched edits and zero R0
ordering gap. #66 is therefore deferred. #65's registered attempt
failed on an incompatible historical mode key and produced no
durable component evidence; the post-attempt correction was synthetic
only and no retry is permitted by the protocol.

## Decision

Defer both registered #67 arms without an attempt. The owner issue
explicitly calls for deferral if the mapper opportunity or paired
evidence is incomplete; both constraints apply. Do not execute the
12-row comparison, manufacture a result, widen the mapper envelope,
weaken a hard CHECK reason, change thresholds, or substitute the old
1:1 subset for complete component safety. Preserve all historical
evidence and stable serving. Report no actual quality/workload,
precision, latency or timing gain for an unexecuted mapper.

## Verification and consequences

The NEXORA Workboard disposition job
`80446389163a468da889ecaecfd2ed66` succeeded. Ledger dispositions:

- `67-control`: deferred,
  `ed65254474cbfdbb6c685e618b6bc095345ee772410b8dae5059120de5aac637`.
- `67-expanded`: deferred,
  `809e75b2a0bd8c87bf7117502a05c48e672f9d61c2db894e76deafe4df6e7b35`.

No additional validation outcome, frozen-test access or production
change occurred. #63's gate implementation, #64's aggregate report
and #65's blocked disposition are the evidence; conditional
benchmark acceptance tests are not applicable. See
[shared scorer](../V43_SCORING.md),
[attribution report](../V43_REWRITE_FAILURE_REPORT.md),
[coverage limitations](../V43_COMPONENT_COVERAGE.md), and
[ADR 0035](0035-v43-mapper-deferral.md).

Endpoint research #68 onward is independent and remains eligible.
Final #72/#73 must include the explicit deferred dispositions rather
than counting them as measured rows or candidate successes.
