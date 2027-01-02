# WL17 — owner-only correction pilot protocol (#197)

**Disposition: protocol and synthetic checks complete; actual owner session
BLOCKED pending separate explicit pilot scope, verified live pairing and
owner availability. No actual observations or labels were collected.**

Rules digest (canonical JSON):
`4ff74c271db419cc13341af4cd02515b6bc1b59a7a989913cbbc7132e6dac7f6`.

## Before any session

Reuse F0/F1/F2/F3 (#97–101) explicit consent, source-bound snapshot,
correction diff and local review queue. Save, export, Generate, clearing
CHECK, reopening, ASS preview or ordinary playback never imply a label.
#120 local drafts and activity signals remain OFF; #124 atomic ASS
replacement preserves origin and does not itself imply pairing or
correction authority. WL04/#181 compatibility and WL05/#182 exact
recording/stream/timebase plus revision receipts are prerequisites.
WL09's annotation disagreement and CHECK proxy are not measured owner effort.

Obtain an explicit separate owner approval covering the following:
local owner-only pilot (no network contribution or fitting), exact four
independently eligible recording families, matching review scope and
equivalent instructions, statistics/selected timing/text scopes, maximum
retention seven days and immediate withdrawal/deletion. Source projects
remain untouched; disposable trials only, with exact source and saved
snapshot independently bound. The existing historical five-family
annotation baseline is not evidence of eligibility for live paired feedback.
If any prerequisite or approval is unknown, stop the affected trial or
record unavailable support. No owner is enrolled under this issue.

## Fixed paired design

Register four eligible families in predeclared order before viewing
performance. Each family has two disposable trials: manual edit and
verified ASS replacement. Counterbalance exactly two manual-first and
two ASS-first families. Use byte-equivalent original copies and equal
review targets/instructions, maximum eight minutes per trial (64 minutes
total; offer breaks between trials, not counted). Restore the untouched
original before each arm; do not show prior result or candidate metrics.
No replacement after results or failures; if learning/carryover remains,
report limitation rather than infer a causal effect. Cancellation or
withdrawal is available at any time.

Register target IDs and exact current revision, scope and pairing before
review; do not invent these from row number, lyrics or similar duration.
Count all eight planned trials, including missing, cancelled, failed,
withdrawn, incomplete/unpaired. Only complete paired trials with verified
pairing provide comparable effort. Compare operations and time by paired
families; arm-level partial support remains diagnostic, not a pass.

## Local audit ledger contract

The pure helper `aegisub_ai.v2.wl17_pilot` accepts already-prepared
ephemeral summary inputs. It performs no collection, persistence, transport
or admission and cannot validate operational permission itself. In an
approved session, clock intervals must fully cover elapsed trial time with
no overlap or omission; review/edit = active, navigation separate, idle/
waiting separate. Unknown coverage blocks. Do not count navigation, preview,
idle, repeated Save or cancelled commands as actual corrections.

Count only committed, individually confirmed operations with exact
revision/target identities: line or unit boundary, rest change, split,
merge, text. Reopening/repeated save or replay of the same op/revision/
target/kind does not add a vote. Conflicting duplicates and multiple
revisions of a target fail closed; caller must establish latest valid
snapshot rather than count superseded revisions. Unconfirmed/failed
operations are excluded explicitly. Actual owner effort requires separately
confirmed operation counts and active time, not number of CHECK flags.

Each registered target gets corrected, intentional style, valid unchanged,
uncertain or skipped. Missing judgments and unknown scope/consent remain
separate support. Only explicit current corrected target with proper
timing/text scope, independently verified pairing, immutable current
snapshot and confirmed batch may be forwarded for WL18 review. That count
is a reviewable candidate, **not admitted training data**. Repeat
confirmations deduplicate, uncertain and skipped never become positives.
Local queue withdrawal/deletion invalidates pending example and preserves
ordinary original/project timeline. Revoked trial/owner scope contributes
no comparable effort or label; expired/revoked individual judgment cannot
be admitted. No actual queue mutation or new collection is needed here.

## Synthetic verification

Six focused tests: balanced registration and missing trial accounting,
time/operation conservation and deduplication, exact scoped judgment and
missing support, cancellation/whole-session withdrawal, unverified pairing
and per-judgment revocation, fail-closed invalid scope/time/order/replay.
Run guarded on isolated worktree:
`python -B -m unittest tests.test_wl17_pilot`.

Synthetic examples use invented IDs only. Actual sessions, complete paired
families, confirmed owner corrections, actual workload, actual labels and
fits: **0 attempted / unavailable measured metrics**. No private media,
lyric, trace or path uploaded or published, no active project change or
frozen access. The existing F3 local review/tombstone mechanisms remain
unchanged; this does not enable background telemetry or consent settings.

## Handoff and limitations

A single owner cannot establish community performance or contributor
isolation; four planned families are a feasibility pilot, below the
supervised #107 minimum. WL18 must independently verify eligibility,
deduplicate and recheck revocation before any use; no automatic training,
remote sync or production activation. Proceed only with explicit approved
settings, verified live pairing and disposable trial implementation.

## Prospective amendment: consent-only workflow v2

The preceding v1 paired-effort registration is preserved unchanged; it is
not a user-facing settings specification. V2 rules digest:
`499f5f1bf4d92150fd0033236640496accfd27555f1cf43e260a5958588b0241`.
V2 is a new prospective synthetic receipt reconciliation contract, not a
retroactive rewrite of earlier registrations. It assumes consent-only Studio
as introduced in d7aecc4 and requires completed #209 adapter integration,
frozen #211 screening rules and passing #212 synthetic preflight before real
collection. Neither implementing this helper nor passing its tests establishes
those dependency receipts. The historical 108-pair train baseline authorization
does not authorize a real owner pilot.

### One-step dry run (before any owner session)

Start from empty isolated synthetic browser profiles and disposable project
copies. Run declined/closed dialog controls: zero capture and no hidden
enrollment. Use the same scripted project with capture off and on. The on
arm has one explicit local capture choice per consent session and no
draft/profile/statistics toggles, configuration prompts or per-Save dialog.
The research plan and adjudication remain separate from ordinary Studio UI.
The frozen script: Generate With Lyrics; move a boundary (including multiple
changes in one Save); Save; import a compatible verified ASS replacement;
Save; retry; regenerate; export; repeat a Save ten times; revert a change;
abandon a change; attempt incompatible import. Compare final canonical
timeline and ASS byte/content fingerprints, not visual similarity. Include
failed and missing actions in coverage. Exercise withdrawal, preservation of
project and export, then fresh re-consent and attempted stale-session replay.
The new session requires a new explicit opt-in; old records must never
resurrect. The #209/#212 operational proofs are required separately, including
storage, cross-tab, offline, expiry and contribution-network checks.

Keep ordinary local capture within timing-only-local-v1. Independent draft,
activity-statistics or personal-profile systems remain off; no legacy UI must
be enabled. The pilot research clock can be measured only under the separate
owner scope described above, not by assuming a hidden statistics setting.
No capture action authorizes transfer or model fitting. At most one batch
review step after each registered trial (or a separately authorized owner
adjudication) confirms selected current revisions and their scoped judgments.
There is no per-save prompt and an unchanged Save, export, CHECK removal,
retry or Generate is activity only. Whole ASS replacement counts separately
from individually adjudicated manual operations; absent independent review
the actual correction effort endpoint remains unavailable.

### Reconcile distinct denominators

- Observed activity (#209): six kinds, including success or attempted
  failure, abandonment and incompatible action. Distinguish retained capture
  from duplicate, dropped, off, stale, withdrawn and not-applicable.
  Export action is not proof of completed download.
- Comparable timing (#209/#184): count retained events with valid comparable
  changes and the change count. Empty (zero) is explicit; truncated/missing
  comparisons are separate, never zero. Changed text, unequal row count and
  unsupported unit sizes may prevent comparisons. Do not treat these
  counts as executed manual corrections.
- Distinct confirmed targets (#184/#211): independent current snapshot and
  pairing verification, explicit batch correction judgment and a canonical
  family/track/source revision/span/target identity. Duplicate Save or
  manual/import overlap cannot multiply targets. Style/unchanged/uncertain/
  skipped are not positives. #211 owns primary disposition and exclusion
  decisions; the helper requires one supplied disposition per retained
  event and refuses unbound or stale candidates.
- Eligible-for-handoff families (#196): count distinct independently verified
  families among reviewable corrected targets. This is potential support for
  #196 review, not training eligibility or membership. #196 alone admits
  examples after rechecking evidence, rights, expiry, revocation and group
  splits. The same group across arms does not add independent support.
- Actual effort (#184): v1 paired operations and independently measured
  active time excluding navigation/idle. Report valid paired task count and
  actual support separately. Workload reduction is (baseline operations minus
  candidate operations)/baseline operations; zero baseline or missing matched
  support is unavailable, never 0%. A change in Save frequency cannot meet
  the 15% manual-effort target.

### Synthetic contract checks and findings

The pure v2 helper receives **preconstructed** receipt summaries and screening
outcomes only. It does not launch a browser, capture real activity, perform
screening itself, verify actual consent or implement the adapter. The invented
fixture reports 20 observed actions: six retained, ten duplicate Saves, two
not-applicable failed/abandoned operations, one withdrawn and one stale
re-consent operation. Two retained comparable events supply three timing
changes, with overlapping independently confirmed target identities collapsing
to one distinct synthetic target and one synthetic family for handoff.
There are four activity-only and two candidate-for-review dispositions. All
six event types are represented; the fixture simulates equal script/timeline/
ASS fingerprints, not an actual end-to-end browser run. Negative variants
reject missing evidence represented as zero, stale epoch, absent preflight,
unreconciled screens, multiple prompts and output mismatches; unconfirmed and
intentional style do not become corrections. These are 5 additional synthetic
unit tests (11 total including v1), all passed. No actual labels, real owner
sessions, community claims, admission or fitting. No new media or frozen
test access. Aggregate real pilot metrics remain unavailable.

**Decision:** design and synthetic contract checks complete; real pilot
BLOCKED by #209/#211/#212 dependency evidence, verified independent live
pairing, disposable implementation and explicit separate owner approval of
scope, exact families, duration and retention. Do not enrol the owner,
read active projects, collect corrections or activate consent as part of this
issue. No private identifiers, per-event traces, raw lyrics, media or path
may appear in published evidence.

### Dated prerequisite disposition (2027-01-02)

The #209 adapter (PR #217, merged d916da58) and #211 screening / #212
preflight (PR #219, merged 4e968d6d) now have exact-head synthetic and
CI/CodeQL receipts. The latter demonstrated the new timing-only withdrawal
flow but found legacy independent opt-outs inaccessible. That unresolved
control, absent verified independent live pairing, and absent separate
owner authorization keep the actual pilot BLOCKED. No owner project or
browser storage was inspected, no sessions were enrolled, and no real
review targets were handed to #196. All actual pilot quantities remain
unavailable (no collected sample), not a measured zero-error claim.
