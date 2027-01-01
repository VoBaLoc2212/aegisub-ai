# F2 #101 local review implementation report

Date: 2027-01-01. Base: `0a9f5b4c53ae5302c9f715a5e12e57f3ce664b60`.
Scope: local MVP only; no real projects, media, model weights, training,
evaluation holdouts or external providers were accessed.

## Changes

- Optional Studio modal beside manual/saved timeline controls, source/edited
  relation cards, original CHECK reasons, signed line/unit deltas and
  explicit local bounded audition for attached media.
- Explicit select/decision/scope controls, initially empty; preview of exact
  projected fields and separate approval checkbox before writing.
- Same-origin authenticated F3 writes with strict F0 envelope, separate UUIDs,
  unpaired provenance, local-only review purposes, and no implicit approval.
- Job-scoped receipt list, distinct pending/failed/confirmed outcomes, exact
  idempotent retry and explicit withdrawal. Each write rechecks the saved
  revision; grouped A-to-B CAS advances only after a successful receipt.
- Studio dark/light theme, keyboard-native controls, narrow-screen layout,
  Vietnamese/English UI text with English fallback for other locale choices.
- Docker/static assets, test workflow and ADR 0052 updated.

## Verification

| Check | Result |
|---|---|
| All Studio Node tests | 94 passed, 0 failed (includes six new controller tests) |
| Python Studio, Docker config, feedback queue/contract | 42 total, 41 passed, 1 skipped, 0 failed |
| Actual isolated loopback backend + headless Chrome | 15/15 checks passed |
| JS syntax and git diff whitespace | pass |

The actual browser fixture ran against a private disposable backend rooted
inside the isolated worktree with its worker disabled. It used synthetic
two-row text and a synthetic silent WAV solely to check media playback.
Browser checks: edit/save/reopen and actual local ASS export/project switch produced zero feedback traffic; Vietnamese and English text plus Japanese-locale English fallback, original LOW_ASR_CONFIDENCE reason, computed light/dark dialog backgrounds, and real keyboard Space/Tab/Enter/Escape selection/approval-cancel/focus-return passed; defaults
unchecked, no attached media still reviewable; text-only selected relation
posted exactly once and excluded the unselected row; receipt confirmed by
the actual backend, then explicitly withdrawn; source/edited auditions
stopped at their line boundary; cancel produced no new POST; 390px layout
had no horizontal overflow; actual same-origin second tab saved-byte change
invalidated approval; blocked storage produced no new POST; no JS exceptions.

Node fault-injection tests: two selected relations after prior head A send
A then B, timing bodies contain no lyric text; a lost second response keeps
the exact event/body for idempotent retry and receipt lookup; second HTTP
failure stops the batch without rolling back first; stale second snapshot
stops before a POST; uncertain/skip or incompatible scope reject the entire
prepared batch before writes; receipt listing reconciles ambiguous commits.

## Remaining limits / release gate

This is local review, not human-feedback or agent-feedback model training.
Unverified provenance remains unpaired; no acoustic or training eligibility
claim is made. The pending exact envelope is memory-only; after full page
reload an already committed event is discoverable by the receipt list, but
an uncommitted exact retry body is no longer available. Supersession and
non-local contribution are outside this issue. Python's optional Docker
validation may be skipped where tooling is unavailable. Required hosted
CI, PR merge and live rollout are separately controlled by the integrator.
