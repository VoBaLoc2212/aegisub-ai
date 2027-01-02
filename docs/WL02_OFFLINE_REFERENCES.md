# WL02 — Offline reference extraction and target-blind inputs (#178)

**Disposition:** reference contract and annotation-clock preparation completed; original video selected-stream binding and acoustic gold remain unavailable. No actual baseline inference.

## Contract

An approved, exact style and layer is required (never guessed from name,
language or duration). Reuse the explicit track-selection boundary in
#122/#124 and the independent pairing requirement from #125/#132. The
offline parser is deliberately stricter than the editor: unsupported mixed
overrides, effects, non-dialogue events and other tracks are counted;
malformed structure fails the file. A selected-track unsupported caption
makes an entire primary input unavailable rather than using only easy
lines. Repeated lyrics retain distinct source-event positions. Overlap
or unsorted time order makes scoring unavailable without reordering.
Only exact supported ASS karaoke tags are parsed; no rendering effects
are executed. Empty tagged durations and whitespace-only fragments are
explicit rests, and a positive untagged tail is an implicit rest.
Time is integer centiseconds. Positive tagged text duration, contained
spans, track selection, raw text slices and original tag modes are checked.
Leading zeros in duration spelling are canonicalized on semantic round-trip;
timing, tag type and text are preserved. No claim of lossless original ASS
project rendering, acoustic onset truth, or translation fidelity.

The primary condition is plain line text: concatenate displayed caption
fragments without adding separators, retain same text/spaces/line order,
never include timing, IDs, tags, reference-derived pipe cuts or anchors.
Reject literal text that would activate predictor anchor/pipe grammar.
The separate offline reference retains line and unit centiseconds, original
karaoke mode, source-event index, code-point text offsets and rest markers.
The caller must export predictor input alone (not the reference object);
inference must never receive the offline packet or timing-bearing filename.
Japanese reading normalization is still performed by stable serving and
must be audited separately; no inverse reading map or inferred acoustic
label is created by this extractor. Optional pipe and anchor conditions
require separately supplied user text, are not derived from annotations,
are labeled separately and cannot substitute for the primary comparator.
The declaration of independent source is not proof of user consent.

## Real metadata preflight

WL01's owner-scoped 107 timed candidates in 103 families were considered.
Existing metadata paths were checked for workspace containment and presence
without opening WAV/ASS/label bytes. 107 of each path type exist locally.
The pinned pair-index contains hash, lag and artifact references but no
independent selected audio stream, explicit reference track or clock receipt
for this use. WL01 reports zero independently verified selected track/clock
bindings. Matching local path is not evidence of a verified hash or clock;
therefore **0/107 independently verified live stream/clock bindings**.
One weak-only pair is excluded. No new media copied, no frozen payload,
no private raw contents read, no fitting. The metadata count is a preflight, not actual reference coverage. Historical staged annotation-clock preparation below is distinct from live pairing.

WL05 may establish live binding with exact source and artifact receipts; independent evidence must bind correct recording,
selected stream, selected lyric track, timebase and offset. Existing
verified historical timing labels are annotations, not proof of acoustic gold.
Recheck WL01 rights/identity and only open explicitly allowlisted local
eligible train artifacts. Keep private reference and input files separate,
write locally only, avoid duplicate media, and publish aggregate counts.
Without independent live binding, WL06 may only measure the narrow historical annotation cohort, explicitly exposed and in-sample, not acoustic accuracy or generalization. WL03 exposure remains separately pinned.

## Synthetic reproduction

    .\workspace.bat -- -B -m unittest tests.test_wl02_reference -v

Fixtures cover repeated lines, exact stream/style selection, mixed styles,
mixed karaoke tag types, explicit/implicit rests, unsupported overrides,
invalid durations, overlapping spans, literal grammar injection, reordered
Events columns and comma text. Unit offsets are reversible against the
exact concatenated input. Changing only timing and reference segmentation
leaves predictor text unchanged. Every recognized excluded tag is counted
as such; unparseable excluded units are not invented. The report's
actual readiness check is metadata-only. See the local WL01 census;
no private artifact identities or paths are exposed.

## Historical annotation-clock preparation

The historical #42 [boundary-label audit](V4_BOUNDARY_LABELS.md) independently
bound approved staged WAV/ASS/label bytes to exact source events; the historical
audio representation is a 16 kHz mono PCM16 WAV, not a newly selected original
video stream. Revalidate the 107 timed train artifacts by exact SHA-256,
verify the WAV clock, and re-run the existing #42 staged-label association
algorithm per pair. This is an annotation-reference clock, not independent
vocal ground truth. No skipped/frozen artifact opened.

The new primary arm is intentionally strict: require every staged lyric label
to be retained, a single bound source track, original staged line order,
nonoverlapping display intervals and exact supported raw karaoke tags
(including bound Comment events). No annotation normalization or unit
separator from the source is fed to inference. A whole recording fails if
any bound line fails. No selection on inference outcomes.

| Final disposition | Recordings | Staged lines | Staged timed text units |
|---|---:|---:|---:|
| Eligible historical annotation-only | 5 | 159 | 2551 |
| Staged label not retained | 8 | 261 | 4614 |
| Unsupported bound caption | 94 | 2741 | 44913 |
| Total | 107 | 3161 | 52078 |

Five independent recording families, 159 line references and 2688 total
reference units (2551 text + 137 explicit rest; no implicit rest) are
available for the first diagnostic measurement. The 102 excluded
recordings are not silently dropped: their cohort exclusion reasons and
staged label support remain reported. This tiny strict subset is not
representative of all historical projects or new music. No claim of
acoustic gold, original stream verification, independent evaluation, or
a trained improvement.

Private packets were saved in distinct ignored local files:
predictor packet contains the recording join key and text only; evaluation
packet contains recording/family identity, duration, line/word ranges,
source event position, rest and text offsets, and source receipt bindings.
Runner passes only the text to inference; never passes reference rows,
reference-derived separators, anchors, filenames or timings.
The local per-recording ledger keeps excluded reasons separately.
Public aggregate only; no protected payload, source filenames, identifiers,
raw lyrics or private hashes. No actual inference/fitting or media copy.

The selection and order are fixed before baseline measurement. Report the
same five recordings, all attempted condition failures and exact support;
do not rematch, silently prune or expand cohort after observing timing.
The 94 unsupported recording first-failure reasons are 93 nonempty event
Effect fields (presentation metadata, not proof of invalid timing) and
one invalid karaoke-duration span. This is first-failure accounting at
recording level, not a claim that these are the only unsafe events.
WL04 should investigate the safe handling of presentation metadata
separately; do not change this cohort once the initial baseline starts.

The actual compact packet aggregate was identical on a repeat run without
writing a second copy; see [annotation clock aggregate](../examples/feedback/wl02-annotation-clock-aggregate.json).
To reproduce into a fresh private output dir only, with the recorded owner
baseline scope still valid, use the explicit command from the workspace:

    .\workspace.bat -- -B -m aegisub_ai.v2.wl02_historical --out outputs/roadmap177/wl02/new-exclusive-dir --record-owner-baseline-scope

The flag records an already granted scope; it confers no permission by itself.

### Reproducibility and inference interface

The public staged-support counts are recomputed directly from each
hash-verified staged label list before extraction. A text unit counts once
when its kind is text; gap/zero units are excluded from this staged-support
denominator. If the verified label payload is invalid or unreadable for a
candidate, its disposition reports unavailable support (null and an
unknown-recording count), not zero. The separate reference-unit denominator
includes exact explicit rests.

A fresh preparation automatically writes a private-cohort-receipt.json
using cohort_receipt() from wl02_historical. It binds the exact bytes of
the independent input packet, reference packet, attempt ledger and aggregate.
The original annotation-v1 receipt was generated with the identical
four-file SHA-256 method before the publication aggregate was augmented
with staged-support and failure subcategory counts. It remains unchanged.
To verify the original packet receipt and recompute the augmented published
aggregate without writing a second copy, use run(workspace, None,
record_owner_scope=True) and compare the returned aggregate to the public
aggregate; cohort_receipt(original_directory) must equal the saved private
receipt before and after. No protected payload is opened.

The join key is strictly a ledger key. WL06 should call
predictor_text(input_packet, pair_id) and pass its returned plain string
alone to the ordinary alignment interface; never pass the input packet
itself, reference packet, its path, or the join key as lyrics or metadata
visible to inference. Do not expose reference-bearing file names to the
model. The audio remains the exact approved staged WAV; its receipt and
identity are checked separately by the runner.
