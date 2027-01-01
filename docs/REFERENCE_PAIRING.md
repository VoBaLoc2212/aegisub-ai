# CL06: Recording/track/timebase pairing evidence (#125)

**Status: synthetic-only verifier and visible unpaired warning; no production
pairing activation.** The ordinary imported-track editor remains editable
and exportable. No actual media/ASS/lyrics, retained media, real collection,
dataset access, fitting, provider call, transfer or frozen evaluation is
authorized or performed.

## Why container identity is insufficient

Generate's supplied-lyrics aligner uses recognize.decode(path, track).
That decoder invokes FFmpeg mapping 0:a:{track}, where track is the
zero-based audio ordinal. The local Manual Editor waveform endpoint
currently uses manual_waveform.decoder_command with **fixed 0:a:0**.
Browser audio/video playback may pick its default stream; its displayed
time or audition is not independent selected-track verification.
Matching container bytes and similar durations do not prove the selected
decoded stream, exact reference or timebase.

The ASS track preview and Manual Editor now visibly warn for a non-default
Generate audio ordinal. The preview is always unpaired in the current
product: missing original media, unknown ordinal, only reselected media,
browser audition or no independent reference association all leave
pairing unverified. Standalone import has no Generate source. The warning
does not block edit, Save or export, and the existing extent differences
remain hints rather than a verified proposed offset. No waveform API/decoder
expansion, actual data retention or media transfer is introduced.

## Fixed protocol (before fixture tests)

The pure module aegisub_ai/feedback/reference_pairing.py declares
CL06 pairing protocol v1 and the following conservative thresholds. The
protocol constants were fixed before the fixture tests; the receipt binds
their exact serialized values, not real population calibration.

Protocol SHA-256: 78bf2167fb7399530e4ae5dc110118a02d7e986a9c80671e9bb9093238752c90

| Gate | Fixed rule |
|---|---|
| Container evidence | Exact digest against independent source authority |
| Decoded stream evidence | Exact decoded recording receipt, selected audio ordinal, decoder receipt |
| Clock | Exact duration, integer centiseconds, identical source/reference clocks, zero offset for verification |
| Independent landmarks | At least 3 monotone paired landmarks; source span at least 100 cs and at least half the recording duration |
| Alignment residual | At most 2 cs absolute deviation from lower median shift; every absolute delta at most 2 cs for zero-offset verification |
| Constant shift | At most 500 cs proposed magnitude; only a bounded preview if residual passes but shift/offset is nonzero |
| Drift/tempo change | Reject nonconstant residual beyond tolerance; never scale reference timestamps |
| Bounds | At most 256 landmarks, 512 entries per registry, positive recording span within ASS centisecond limits |

No filename/title/range-based pairing. No threshold selection on actual
data. A future real-data protocol must be independently preregistered and
approved. Tolerances are synthetic mechanics only.

## Versioned authority and evidence

The verifier consumes in-memory exact schemas, not user-submitted
"verified" booleans, paths, file titles, lyrics or media bytes. Only
authority mode synthetic is accepted. The separately constructed
synthetic authority simulates trusted state; it is not a signature or
real provenance. Opaque IDs use UUID-v4 hex, digests are 64 lowercase
hex. The request names these independent registry entries:

- **Source**: current Generate job ID, immutable source and exact edited
  revision, retry-parent lineage, recording-family receipt, original
  container receipt, selected zero-based audio ordinal, active state,
  independently attested decoded stream clock.
- **Media evidence**: exact job/source binding, available flag, separate
  approved-job or explicit-reselection method, exact container identity,
  independently verified selected stream/clock. Manual waveform and browser
  audition are disallowed substitutes even on the same container.
- **Reference association**: exact job, source/edited/retry/ordinal,
  immutable ASS receipt and selected ASS-track receipt, family,
  independently associated reference clock, active state. Filename-only
  or unknown associations remain unpaired; multiple active matching
  associations are ambiguous rather than silently chosen.
- **Timing evidence**: association digest, exact job/revision/track/ASS
  binding and independent ordered source/reference centisecond landmarks.

Current #98/#124 state does not provide these independently trusted
producer registries, raw-reference/selected-ASS-track receipts or decoded
stream evidence. A real reattachment in Studio therefore remains
unpaired even if the name, size or audible preview matches. No actual
producer is activated by this issue.

## Decision and handoff

verify_pair returns one of verified, unpaired, ambiguous or rejected with
a bounded reason code. Nonverified decisions never carry a pairing
receipt; editing/export remain allowed. For a constant independently
observed shift, the verifier returns a read-only signed shift proposal
(reference-minus-source and the opposite proposed correction), support,
residual, exact request/association/timing digest and preview receipt.
confirm_shift requires an explicit confirmed flag bound to that fresh
preview receipt. A confirmation alone **still supplies no pair**: the
user must create and explicitly review a newly normalized revision with
fresh independent association and timing evidence. No existing imported
time is modified. Conflicting offsets, drift or different cuts cannot be
normalized silently.

Only verified synthetic cases supply a scope-bound receipt with job,
immutable source/edited/retry lineage, ASS file/selected track, family,
audio ordinal, exact source/reference clocks and evidence digests.
check_receipt reruns the current authority checks and requires exact
receipt equality: edited/source changes, retry lineage, selected tracks,
lost/deleted media, superseded/withdrawn associations or stale timing
invalidate it. No actual persistence, auto-reactivation or feedback API
integration. Pairing is not consent, training authority or an acoustic
label.

For #126, use a freshly checked receipt and compare exactly its verified
source/edited reference scope; preserve uncertainty/unmatched relations.
For #105/F5, source_clock and reference_clock carry the exact six fields
recording_receipt, duration_cs, audio_track, time_base, offset_cs and
decoder_receipt, equal with zero offset. A real binding still requires
separate independently verified producer, F0 provenance, normalized
range, language, evidence, explicit consent, moderation, authority
and family split; this synthetic receipt cannot replace those gates.

## Synthetic results

29 fixed registry cases: **2 verified, 12 unpaired, 2 ambiguous, 13
rejected; 0 false accepts, 0 unexpected outcomes.** Verified examples
are an invented approved-job association and an explicit media
reselection with exact identity. None grants permission or measured
quality. Reasons (counts):

| Reason | Count |
|---|---:|
| synthetic_exact_pair | 2 |
| stale_source_revision_or_track | 2 |
| different_recording_or_cut | 2 |
| browser_track_unverified | 1 |
| constant_shift_confirmation_required | 1 |
| container_identity_mismatch | 1 |
| decoder_or_timebase_mismatch | 1 |
| duration_or_cut_mismatch | 1 |
| independent_timing_missing | 1 |
| landmarks_insufficient | 1 |
| media_evidence_missing_or_deleted | 1 |
| media_reselection_not_explicit | 1 |
| multiple_reference_associations | 1 |
| nonconstant_shift_or_drift | 1 |
| reference_association_missing | 1 |
| reference_association_unverified | 1 |
| reference_association_withdrawn | 1 |
| reference_provenance_mismatch | 1 |
| selected_stream_decode_unverified | 1 |
| source_unavailable_or_withdrawn | 1 |
| synthetic_authority_unavailable | 1 |
| timing_evidence_stale | 1 |
| timing_not_independent | 1 |
| waveform_not_pairing_evidence | 1 |
| wrong_audio_track | 1 |
| wrong_reference_track | 1 |

An actual local FFmpeg test creates a four-second, two-audio-stream
Matroska container from silent PCM with one-sample, non-musical impulses.
Ordinal 0 transients are at 20/110/260 cs, ordinal 1 at 50/160/300 cs.
The renamed container has the same exact bytes. Actual
recognize.decode(track=1) returns the ordinal-1 transient positions,
while the actual Manual waveform decoder maps ordinal 0 and returns
20/110/260 cs. The decoded selected-stream digests differ despite the
matching container receipt. The trusted synthetic ordinal-1 association
passes; using the ordinal-0 waveform as evidence rejects wrong_audio_track;
browser-default audition remains unpaired. Temporary files are created
only under the isolated checkout outputs/ and removed on exit. No music or
user media was accessed.

## Reproduction

Use the checkout's workspace Python environment:

    python -m unittest discover -s tests -p test_reference_pairing.py -v
    python -m aegisub_ai.feedback.pairing_fixtures

Focused Node tests are in tests/studio_ass_tracks.test.js. The existing
synthetic 85-to-80 browser replacement smoke includes the non-default
ordinal warning check (track 2 versus waveform ordinal 0) and preserves
ordinary Save/export. This issue deliberately does not activate actual
pairing or alter existing recognition/timing systems.

CL07's synthetic-only reference alignment, grouped review projection and
deduplication boundary are documented in [REFERENCE_ALIGNMENT.md](REFERENCE_ALIGNMENT.md).
