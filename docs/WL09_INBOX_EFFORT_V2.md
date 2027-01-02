# WL09 automatic inbox effort extension â€” v2 (#184, #209, #211)

Status: prospectively registered before WL06. The original WL09 workload
protocol and its rules digest remain unchanged. This additive measurement
contract does not read or depend on a live inbox. New digest:
`9f080f11060aa3fbacef9840d19f5cd27dd98b7d826d82b3cd44a984acd8b181`.

## Frozen local measurement schema and procedure

Use `aegisub_ai.v2.wl09_inbox_effort.measurement(sessions, expected=registry)`.
Before outcome inspection register tasks, each with local opaque `task`,
`family`, `scope` strings and boolean `eligible`. Scope binds the identical
review task, offered timeline, permitted edits, instructions and time budget.
The registry is authoritative even if both arm records are missing. There
must be at most one session per registered task and arm; unknown tasks,
mismatching family/scope or conflicting repeated IDs fail closed. Preserve the
registry and protocol digest locally before use.

Session records contain:

| Field | Contract |
| --- | --- |
| task, family, scope, eligible | Exact registry match; no public identities |
| arm | baseline or candidate |
| reviewed | Boolean; independent review actually observed |
| capture | off, complete, incomplete, truncated, unknown |
| judgment | complete, missing, incomplete, truncated, noncomparable |
| change | changed, empty, unknown; net result separately from actual effort |
| activity | Observed id, kind, outcome rows, not effort |
| operations | Independently adjudicated id, kind, adjudication rows |
| measured_edit_ms, time_source | Optional integer milliseconds, independently measured only |

Activity kinds: generate, save_edit, save_ass_import, retry, regeneration,
export. Normalize WL22 generate/save/import/retry/regeneration/export to
those labels. Outcome success/failed/unknown refers to observation of that
action, not file delivery or label correctness; export dispatch is not
download proof. Deduplicate transport/retry representations of the same
observed completion ID, preserve distinct repeated user actions. The local
operation token is identity, not evidence of an edit. Report observed counts
by kind, non-success counts, session capture coverage and incomplete/truncated
rows; absent storage or capture off is not proof of zero activity.

Operation kinds: boundary_move, rest_insert, rest_remove, split, merge,
whole_ass_replacement, text_edit. Adjudication confirmed/rejected/unknown.
Stable local operation identity is assigned by explicit review of a genuine
executed operation, not by the Save event or automatic diff magnitude.
One Save may contain multiple separately adjudicated edits; ten repeated
saves do not create ten operation labels. Confirmed reverse boundary motion
executed manually is a separate operation even when the final result reverts;
simple cancellation/automatic undo or an unadjudicated revert is not evidence
of a manual operation. Preserve net-empty change independently. Neither
captured centisecond change arrays nor skipped/truncated diff rows prove
adjudication, consent, correction or an operation count. Text edits and whole
ASS replacements are separate; a bulk replacement must not be treated as a
manual sequence. Text changes and unequal line counts can leave zero comparable
timing deltas; mark noncomparable rather than deducing no effort. A complete
judgment requires actual review and no unknown operation. Missing, incomplete
or truncated evidence must not establish zero effort. Independently observed
complete judgments are possible with capture off.

Retain eligible and reviewed tasks, paired reviewed/comparable task support,
missing pairs, unavailable judgments, bulk pairs, empty changes and capture
coverage. Time is independent stopwatch/session evidence excluding navigation,
waiting and idle. No activity counter/timestamp substitutes for it. Compare
the same registered eligible tasks and family/scope on both arms, all counted,
no cherry-picking. Whole-replacement pairs are separate and make the manual
endpoint unavailable. Relative manual workload reduction is exact rational
(baseline operations minus candidate operations)/baseline operations, available
only with complete paired comparable evidence and positive baseline support.
The 15% test is exact integer arithmetic, and no benefit implies promotion
without other WL21 gates. Actual measured effort and time remain unavailable
until a separately approved WL17 pilot; no collection or fit occurs here.

## Worked synthetic examples and integration bounds

- One Save containing a boundary move, rest insertion and split: three
  confirmed manual operations. Ten separate repeated saves of the same
  edit history: ten activity actions, still three distinct operations.
  Both paired arms have three operations, so relative reduction 0/3, not a
  benefit despite fewer saves.
- Two independently confirmed forward/reverse boundary moves ending at the
  original timeline: two operations, net-empty final change. Export without
  correction: one observed export, zero operations only if complete
  independent review confirms no correction.
- Whole ASS replacement: one separate confirmed replacement, never a
  manually executed edit sequence. Manual paired endpoint unavailable.
- Paired 20 versus 17 confirmed manual operations: exact 3/20 = 15%.
  Both zero or missing comparison pair: unavailable, not 100% benefit.
- Missing or truncated captures report coverage and observed actions only;
  missing adjudication yields unknown effort. Capture on/off with the same
  independently reviewed ledger leaves objective timing scorer outputs and
  denominators unchanged.

Six focused synthetic tests cover these contracts and prove the objective
scorer is independent of the measurement helper. This is pure protocol/helper
invariance, not proof of actual UI behavior; WL22's own integration tests must
prove the feature does not alter inference/rendering. No live collector is
required by WL06. Hand off the registered schema, independent confirmation rules,
support and exact endpoint to WL17 and WL21. No owner audio/ASS edits, live
activity, measured sessions, labels or actual operations are used here.
Run after WL07/WL09 integration: `python -B -m unittest tests.test_wl09_inbox_effort -v`.
