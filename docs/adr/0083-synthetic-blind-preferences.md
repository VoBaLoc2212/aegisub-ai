# ADR 0083: Verify opportunity before blind pairwise preference research

- Status: accepted
- Date: 2027-01-01
- Issue: #109 / Roadmap #96

## Context

A preference between subtitle candidates is not a correction or reward,
and a ranker cannot improve unavailable alternatives. Historical #41
found zero better eligible R0 alternatives on its matched subsets.
#105 has zero actual independently authorized human preference labels.

## Decision

Implement a separate synthetic-only preference schema, strict candidate/
media context verifier, normalized random blind A/B presentation and
memory-only mock workflow. The common bounded playback context must match;
both completed auditions and separate approval precede a decisive choice.
Tie, neither, uncertain and skip are distinct; missing/abstention cannot
create negative votes. Use stable candidate IDs and separate human/agent
roles, deduplicate normalized pairs, and redact on explicit withdrawal
with anti-resurrection. No production integration, persistence, upload,
real data, F0/F5 adapter or training eligibility.

Freeze synthetic pairs, independent reference/choice fixtures and fixed
score before evaluation. Measure eligibility opportunity, group coverage,
explicit decision denominator and applied timing error, correct-incumbent
damage and changed-review volume. Compare a keep-original baseline,
fixed current ordering and an illustrative unfitted abstaining scorer.

## Consequences

Only 2/8 toy cases have a better eligible alternative across 2/4 groups;
four synthetic human preferences/tie do not justify fitting. The fixed
scorer worsens applied error and damages two correct incumbents;
current ordering also damages one. Retain incumbent and abstention.
No actual fit or reward model is authorized. A later approved run needs
independent rights/labels, recording-family splits, adequate opportunity
and preregistered safe applied gains before further work.
