# F5 / CL09 consent-aware feedback admission (#105)

**Status:** Synthetic decision matrix implemented. Real producers, actual
recording-family metadata, acoustic evidence, data capture, fitting,
transfers and serving are not enabled. The existing F0–F3 local review
and normal Save, playback and export flows remain independent. This
module is not a training dataset or permission to train.

## Authority and scope

The pure API in `aegisub_ai.feedback.admission` uses F0's strict
[record contract](FEEDBACK_CONTRACT.md) and models F3's
[lifecycle](LOCAL_FEEDBACK_QUEUE.md) without opening its real DB.
The only accepted authority mode is **synthetic**. It is a separate
in-memory object; caller-supplied authority fixtures simulate independent
verification, not actual signatures or user approval.

`build_manifest(submissions, authority)` validates the synthetic authority
schema, processes a bounded list of at most 1,000 inputs, reconciles each
primary disposition, and returns a private manifest and public aggregate.
No automatic discovery, files, media, feature bytes, DB migrations,
network, provider, model fitting or activation. A malformed/non-synthetic
authority is rejected before inspecting the input records. A malformed
submission under a valid synthetic context is quarantined and counted.

The implementation requires the following data structures; all named
fields are exact, no implicit upgrades. Opaque event/input IDs are
RFC 4122 v4 UUID hex; receipts are lowercase 64-hex F0 canonical
digests. No actual names, paths, credentials or media identifiers are
included in the public result.

### Submission envelope

| Field | Rule |
|---|---|
| input_id | Distinct opaque UUID per input; repeated ID quarantines all uses |
| event_id | F0 event ID for event inputs; null allowed for non-events |
| source | manual_save, imported_replacement, generate_history |
| kind | event, draft, activity, ai_original |
| producer_receipt | Independent producer receipt; null means unavailable |
| record | Exact F0 envelope for active event; null for observations or terminal tombstone |

A draft/activity/original-AI input is excluded without treating any
embedded body as approval. Generate history is never a positive source
of timing, text, preference or reward labels. Even a body pretending
to be confirmed on that route is ignored. If history suggests a later
explicit correction, the new reviewed F0 event enters the actual
manual/import review workflow, not the history signal.

### Separate synthetic authority

| Field | Rule |
|---|---|
| schema / mode | f5-authority-v1 / synthetic |
| research_authorized | Explicit simulated local model-research authorization separate from F0 consent |
| personal_authorized | Separate simulated opt-in for on-device personal timing preference |
| producers | Map of each of three workflow sources to trusted receipt or null |
| family_splits | Independent map of verified family digest to train, validation, frozen_test or unknown; a distinct membership list preserves detected overlaps |
| extractors | Approved extractor receipt map with exact positive integer `frame_step_cs` |
| events | Opaque event ID → authoritative lifecycle, body receipt, moderation and binding |

The event authority fields are `record`, `body_receipt`, `state`,
`active`, `superseded_by`, `moderation`, and `binding`. The
record is the authoritative immutable F0 object and body receipt must
match its recomputed canonical digest; withdrawn/deleted/quarantined
tombstones may have both null. Only active confirmed-local events can
supply labels. F3 represents supersession as confirmed-local with
an actual inactive parent and superseded_by pointer, not a second vote.
Pending, inactive or terminal rows are excluded. A submission is first
checked by opaque event ID against lifecycle; a terminal tombstone
does not require retaining, reading or hashing the old body.

Moderation is `{decision: approved|rejected|pending, receipt}`.
Positive eligibility requires approved and a valid independent receipt.
A reject excludes the event, not the other source. Pending/missing
moderation quarantines. No moderator may override consent, family split,
provenance, clock, body digest, or transitive withdrawal.

Use F0 direct parent validation against authoritative immutable parents:
same immutable source/track/model/decoder lineage and nondecreasing
creation time. Resolve all ancestors, check acyclicity and depth ≤64,
and require explicit supersession verified by an actual old
`superseded_by` pointer, otherwise quarantine. A withdrawn, deleted or
quarantined ancestor excludes descendants even if the child is still
individually marked active. No auto-reactivation or lineage guessing.

### Independent producer binding

These fields model the receipts which future producer integrations must
construct from authenticated, independently verified state. They **must
not** be accepted directly from a browser/ASS or guessed from a title.

| Field | Rule |
|---|---|
| source / producer_receipt | Match submission and installed authority producer exactly |
| provenance | Complete trusted F0 provenance, exact equality to record; paired + certain only |
| family_lyric_receipt | Canonical family-level normalized source mapping; same across workflows; not edited revision |
| span_start / span_end | Half-open normalized source-unit range, integer, positive span |
| language | Reviewed romaji or japanese; other/unknown fail closed |
| normalization_receipt / unit_alignment_receipt | Independently verified mapping to that source range |
| text_invariant | Explicit independently verified conserved normalized text for timing/style decisions |
| source_clock / reference_clock | Independently verified exact clocks (below) |
| target_window_cs | Verified [start,end] on source clock, for an acoustic task |
| acoustic | Null or separately authorized acoustic descriptor (below) |
| preference_candidates | Exact verified {task,candidate_a,candidate_b} F0 comparison, or null |

The source/reference clock object has **exact** fields
`recording_receipt, duration_cs, audio_track, time_base, offset_cs,
decoder_receipt`. Track, decoder and integer centiseconds must match
F0 provenance. Both clocks must be identical and offset zero; otherwise
recording/clock mismatches quarantine. #125 may preview a proposed
shift, but only a newly and explicitly reviewed normalized revision
with verified clocks can be bound; F5 never shifts timing silently.
No timeline derived from title, filename or similar duration counts
as recording identity.

The paired claim alone is insufficient. Require independently matched
source/edited/retry lineage and exact paired provenance, family split
train, verified normalized source-unit range, language and mapping.
Reject validation/test overlap, including explicit mixed memberships, and unknown or ambiguous family metadata. Actual
user rules still preserve 108 verified train pairs (104 groups),
12 validation and 12 frozen test; this module never opens those
artifacts or adds families. The simulated train/test split labels
in tests are entirely invented.

F0 validates individual positive line and karaoke unit spans, order
within lines, rest semantics, text concatenation and combined text/timing
shape. F5 also requires monotonic, nonoverlapping source and corrected
lines inside the independently verified recording duration. Timing
correction may split/merge segmentation without changing lyrics; require
the independent text-invariance receipt and, when text scope is actually
present, exact concatenated before/after lyric content. No undeclared
text is projected into timing-only records. A wrong/missing language or
ambiguous relation cannot enter a task.

### Acoustic descriptor (explicit evidence only)

A text correction alone never grants audio/feature access.
The F0 consent and payload must separately contain the exact named
`audio` or `features` digest, rights and research purpose, and trusted
descriptor must declare explicit authorization. Fields:

- kind: audio or features (waveform_preview is rejected).
- receipt: exact F0 audio/feature integrity digest.
- authorized: true only for independently approved scope.
- clock: exact same source recording/decoder/track/duration/clock.
- extractor_receipt, frame_origin_cs, frame_step_cs, frames:
  feature extractor must be in the approved versioned registry and
  have exact positive configured integer step. Origin must lie on
  extractor grid and each frame start inside recording bounds. The
  verified target window must fit within [origin, min(duration,
  origin + step × frames)] and any actual timing projection must lie
  inside that target window. For full aligned audio, frame/extractor
  fields are all null.

This is a **synthetic receipt check**, not proof that feature bytes or
audio are correctly generated; future #127 must verify actual integrity,
track, decoder, extractor, coverage, privacy, expiry and deletion
before creating a descriptor. Bounded windows are supported; an
uncovered target, incompatible rational/rounded clock, missing actual
extractor receipt or waveform preview cannot substitute. Acoustic
failures block the acoustic task; an independently permitted nonacoustic
task may remain eligible if its own verified source/clock is sound.

## Task-level decision table

All research correction tasks require active explicit F0 consent with
rights_confirmed true and purpose model_research, independently authorized
synthetic research, exact binding, certain relation, moderation, and
verified train-family split. F0's preliminary admission gate is reused
for corrected timing/text decisions. Local_review-only MVP submissions
cannot qualify. authorized_share does not enable any external transfer.

| Source decision / evidence | Allowed synthetic task route | Never inferred |
|---|---|---|
| corrected_timing, changed timing scope, timing/rest/split/merge, conserved text | timing_only | text target, acoustic permission |
| Same plus scoped verified acoustic descriptor/window | acoustic_timing, timing_only | extra text scope |
| corrected_text, changed text scope, valid text/split/merge/insert/remove | text_only | timing target, acoustic permission |
| Same plus scoped verified acoustic descriptor/window | acoustic_text, text_only | timing scope or recognition rollout |
| Explicit preferred_a/preferred_b/tie, trusted exact candidate pair and task scope | human_preference only | positive correction or reward model |
| intentional_style, changed timing, local_review/local_only F0 and separate personal authorization | personal_style only | community labels, research/shared model |
| AI assessment (even verified authority/lifecycle) | ai_only diagnostic disposition, zero positive tasks | human reference, pseudo-label |
| Draft, history, original AI, CHECK-only, confirmed unchanged, uncertain or skip | excluded, zero tasks | correctness or permission |
| Wrong body, incomplete producer, missing provenance/moderation, family/clock/lineage mismatch | quarantined, zero tasks | inferred repair/admission |

One F0 confirmation admits only its declared correction decision,
even if additional scopes were explicitly provided for review; no
automatic secondary correction target. Text-only still requires verified
recording family/binding under F0 but does not require acoustic features.
A text-only insertion/deletion target does not change the With Lyrics
generation input; that separate KA09 integrity gate remains mandatory.

## Deduplication, disagreement and primary dispositions

Key each candidate by family + normalized source-unit range + task;
**not** job ID, revision, filename, waveform or model output. An
independently canonical family lyric map is required across all tasks.
Conflicting family maps quarantine all candidates for that family,
including falsely disjoint offsets. Exact active idempotency keys cannot
belong to two event IDs; conflict quarantines affected targets.

Build interval components within each family/task. Distinct disjoint
ranges may supply examples but still count as one independent recording
group. A partial overlap, different corrected target digest, or different
recording/clock for timing/acoustic targets is a conflict; do not choose
the latest revision automatically. Identical range/target agreement
collapses to one deterministic opaque event ID/input ID order; repeated
saves, translated/duplicate tracks and manual/import crossovers do not
multiply votes. Equivalent preference comparisons normalize A/B order
to the chosen candidate receipt; a tie is distinct from either winner.
Different preferences on the same target remain conflicts. Acoustic
tasks may use only their individually scoped evidence and cannot bypass
a conflicting base timing/text target.

A verified supersession first removes the old active candidate. A
moderator may reject conflicting examples; a fresh rebuild is required,
not in-place mutation or silent auto-resolution. One count per approved
target **per task**; no pooling distinct tasks as greater sample size.

Each input has one primary disposition:

- admitted: at least one synthetic task eligible (other tasks may block).
- duplicate: no eligible task; matching approved target already chosen.
- quarantined: invalid or conflicting evidence/target.
- excluded: nonlabel, missing permission, terminal/inactive or explicit reject.
- ai_only: separate diagnostic AI decision, zero human targets.

Per-task status is eligible, duplicate, blocked, quarantined or
not_applicable. Report exact counts, reason counts, number of eligible
distinct recording families, agreement components (at least two distinct
identical event approvals; replay of one event is not agreement) and conflict components. Agreement counts are deterministic
target agreement, **not measured inter-rater accuracy**. Primary totals,
source-by-primary totals and task counts all reconcile; no task
training authorization is returned.

## Private manifest and revocation before use

`build_manifest` returns:

~~~text
{
  manifest: {
    schema: "f5-private-manifest-v1", evidence: "synthetic",
    authority_receipt, entries: [
      { input_id, source, event_id, primary, reason, tasks,
        eligible_tasks, body_receipt, family, evidence_receipt }
    ]
  },
  manifest_receipt, report
}
~~~

Eligible tasks carry only target and label digests plus status/reason.
No lyric/timing rows, media, names, paths, credentials or feature bytes
are included. Receipts, family IDs and event IDs are still private;
**publish only report aggregates**. Excluded/terminal/pre-admission
quarantined records carry no body/family/evidence digest. Existing
approved historical manifests must be revoked/discarded according
to dependent artifacts; an updated manifest redacts terminal references
to body content, not the minimal opaque anti-resurrection identity.
Do not write manifests publicly or assume a receipt is anonymized.

Canonical F0 JSON digest binds exact authority plus sorted entries.
Rebuilding with the same input/evidence in any order gives identical
digest. `recheck_before_use(previous, submissions, current_authority)`
verifies old manifest receipt and rebuilds from **fresh** authoritative
lifecycle, consent, producer, evidence, moderator and family state.
Any change marks the manifest stale; report removed/added task-target
receipts and affected task counts, including same-span body/evidence
revision changes. Even a replacement duplicate selected after withdrawal
is a changed receipt. Downstream artifacts must retain dependency on old
manifest receipt so they can be invalidated; no stale manifest use.
An unchanged synthetic receipt still grants no real use. For real future
consumption, independently bind immutable trusted old receipt and acquire
fresh authoritative state transactionally, then require a separate
owner-approved actual research runner; a hash is not signature/consent
or protection against a caller who replaces both content and hash.

## Synthetic source-by-disposition report

The 19-input matrix in `tests/test_feedback_admission.py` includes one
recording through manual Save, imported replacement and history;
the approved timing/acoustic target is counted once each. It also
includes separately scoped text/paired acoustic/personal/preference
examples, shifted media, a simulated held-out family, withdrawal,
a conflicting manual/import target, incompatible feature clock, AI
assessment, an unreviewed draft and a malformed input.

| Source | Admitted | Duplicate | Quarantined | Excluded | AI only | Total |
|---|---:|---:|---:|---:|---:|---:|
| Manual save | 4 | 0 | 2 | 3 | 1 | 10 |
| Imported replacement | 2 | 1 | 2 | 0 | 0 | 5 |
| Generate history | 0 | 0 | 0 | 3 | 0 | 3 |
| Unknown/malformed | 0 | 0 | 1 | 0 | 0 | 1 |
| Total | 6 | 1 | 5 | 6 | 1 | 19 |

| Task | Eligible synthetic examples | Independent synthetic groups | Agreement components | Conflict components | Actual use |
|---|---:|---:|---:|---:|---:|---|
| Timing only | 2 | 2 | 1 | 1 | NO-GO |
| Text only | 2 | 2 | 0 | 0 | NO-GO |
| Acoustic timing | 1 | 1 | 1 | 0 | NO-GO |
| Acoustic text | 1 | 1 | 0 | 0 | NO-GO |
| Human preference | 1 | 1 | 0 | 0 | NO-GO |
| Personal style | 1 | 1 | 0 | 0 | NO-GO |

One acoustic timing candidate is quarantined by base target conflict;
one incompatible feature clock and one missing acoustic descriptor
block that route (base timing is evaluated separately). Zero positive
targets from history, drafts, raw AI or AI assessment. The two
acoustic timing votes that agree collapse to one. The two conflicting
timing targets are both quarantined; no hidden acoustic training label.
No actual dataset, weight, media or held-out recording was opened.

Synthetic manifest canonical SHA-256:
`97a7784749baf5767c930c722bbf0422aef2d051149159ca778ff86ddf3054b4`.

48 focused synthetic tests passed on Windows, including matrix count
conservation/reversed order, same-target replay, cross-source conflict,
idempotency, wrong family/shift/clock/extractor, bounded feature window,
F0 invalid timing, exact text invariant, preferences, local/research
separation, AI/history zero labels, moderator actions, lineage/cycles,
terminal tombstone without body, ancestor withdrawal, stale manifest
and downstream changes.

## Integration handoff and downstream decision

The current code has **no real producer adapter**. Missing installed
producer receipt, absent independently verified binding or actual
research permission cannot yield a label. Follow-up integrations must
never create arbitrary authority records to make data eligible.

| Producer / task | Required follow-up |
|---|---|
| F0/F3 (#97–100), local MVP #101 | Existing local_review/unpaired receipts stay ineligible; a future separately approved adapter reads authoritative live lifecycle/body/parents and exact source/retry binding in the same transaction |
| #120 optional drafts | Wrap as draft (zero labels); only deliberate review via #101 may produce a new scoped F0 event, not automatic saves; preserve source/revision association |
| #123 review-priority history | Wrap as activity (zero labels); no implicit supervision even following Generate/export/retry. New explicit review belongs to its actual manual/import producer |
| #125 pairing | Supply independently verified family/recording/track/decoder/source and normalized clock receipt; unknown/shifted evidence remains unpaired; no automatic offset correction |
| #126 imported reference comparison | Supply source-family canonical normalized lyric map, half-open source relation span, language/normalization/unit-alignment receipt and independently confirmed exact target; omit uncertain, ambiguous or unmatched relations; dedup against manual scope |
| #127 acoustic prototype | Supply separately opted-in, live, integrity-verified audio/features descriptor, versioned extractor and exact matching source clock/target coverage; expiry/withdrawal invalidate binding; no waveform/raw-media retention shortcut |
| #132 With Lyrics correction dataset | Reuse exact scoped source span/clock identity; require explicit KA09 integrity and separate synthetic fixture contract; no change to supplied lyrics silently |

Downstream research dispositions (all actual execution NO-GO):

- #106 local personal timing: synthetic mechanics may use intentional
  personal scope only; actual profile requires separate on-device opt-in
  and fresh verified evidence; never shared.
- #107 supervised baseline: timing/text/acoustic task contracts available
  for synthetic interfaces; no measured authorized independent cohort
  or real acoustic labels, so no actual fitting.
- #108 AI review calibration: ai_only is explicitly not human evidence;
  independent reviewed judgments/provenance and approved measurement
  necessary; no provider calls.
- #109 human preference: synthetic routing only; actual candidates,
  explicit independent judgments and sufficient groups not available.
- #110/#111 reward/RLHF/RLAIF: no validated reward, comparison evidence
  or owner authorization; no fitting/evaluation/promotion.
- #128: consume aggregate dispositions and current manifest receipt for
  **dry-run proposal** only, recheck authority just before any later
  approved use; no execution schedule or optimizer from this task.
- #129: display source/task counts, scopes, blocked/withdrawn reasons and
  actual fitted evidence separately. The synthetic admitted status is
  not real training, model improvement or community contribution.

Reproduction in prepared project checkout (synthetic only):

~~~powershell
.\workspace.bat -- -m unittest discover -s tests -p test_feedback_admission.py -v
.\workspace.bat -- -c "import sys,json; sys.path.insert(0,'tests'); from test_feedback_admission import synthetic_matrix; from aegisub_ai.feedback.admission import build_manifest; print(json.dumps(build_manifest(*synthetic_matrix())['report'],sort_keys=True))"
~~~

See [ADR 0062](adr/0062-feedback-task-admission.md).

CL07's synthetic-only reference alignment, grouped review projection and
deduplication boundary are documented in [REFERENCE_ALIGNMENT.md](REFERENCE_ALIGNMENT.md).

The final CL09 synthetic producer-seam audit and zero-acoustic disposition are documented in [FEEDBACK_PRODUCER_MATRIX.md](FEEDBACK_PRODUCER_MATRIX.md). No real producer or training is enabled.

Studio's aggregate-only local learning status and explicit existing controls
are documented in [LEARNING_STATUS.md](LEARNING_STATUS.md) (#129).
