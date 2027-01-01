# ADR 0082: Keep deterministic reviewer checks separate from calibrated AI feedback

- Status: accepted
- Date: 2027-01-01
- Issue: #108 / Roadmap #96

## Context

F5's final producer matrix contains no real gold, usable acoustic
examples or independent preference votes. An agent may reinforce
its own errors, and syntax, acoustic correctness and human preferences
are distinct evidence types.

## Decision

Define four scoped, versioned synthetic reviewer interfaces for ASS
validity, timing consistency, exact supplied lyric agreement and
explicit segmentation. Rules produce advisory certificates, not
calibrated probabilities. Learned reviewers abstain. Keep separately
authored synthetic assessor gold out of reviewer inputs; block
self/shared ancestry, teacher/student cycles, reference leakage,
external access and unsupported evidence. Conflicts, low confidence,
uncertainty and verified human correction lock route to human review.
No agent action grants consent, enters human gold, changes verified
correction or authorizes training.

## Consequences

The synthetic scorecard exposes raw denominators, intervals, recording
family support, abstentions, disagreement and an actual fixture false
rejection of an unlisted human-valid spelling. Learned disagreement
and calibration are unavailable. All tasks underpowered and unvalidated;
RLAIF eligibility false, no fitting, external provider or production
change. Separate verified real human gold and independent calibrated
evidence must pass predeclared task gates before any later research.