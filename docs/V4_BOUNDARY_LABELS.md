# V4 boundary label dictionary (Workstream A)

Issue #42: training-only annotation audit, not model fitting or acoustic
onset measurement. Every boundary in this manifest is an annotation proxy.

## Reproducible command and identity guard

Run only in the approved local workspace, choosing a fresh output child:

```powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v4_boundary_labels --root outputs/data-expansion-v3/corpus --parent outputs/singing-v3/ctc.pt --out outputs/training-v4/phase2-boundary-audit/labels/run1
```

The expanded lineage canonical hash is pinned to the approved 108-pair
receipt. The audit first checks the lineage digest, original and expanded
timing manifest hashes, expanded weak manifest and pair-index hashes, both
legacy/expanded source identity digests and unchanged original membership;
it checks the original parent checkpoint SHA without loading the model.
Validation and test identity lists are compared by metadata **only**; no
held-out WAV, ASS, label, model feature or transcript files are opened. Their
12+12 rows remain frozen and their group/audio identities cannot intersect
train. This audit does not rerun the original receipt's holdout byte/PCM
verification; it relies on that prior approved verification.

The expected train counts are exactly 108 pairs, 104 recording groups,
107 timing-supervised and one recognition-only. All actual train ASS, WAV
and staged label/transcript bytes are SHA-256 checked before any event
extraction. WAV headers must be 16 kHz mono PCM16; complete audio centiseconds
are floor(sample_count / 160), checked against the recorded duration. No
external filesystem scan/import or new feature loading. A drift aborts
without extracting or writing a new report; the original receipt stays
untouched. Output paths must be inside the fresh approved labels subtree.

## Event selection and parser rules

Read the pair-indexed ASS source in the workspace, never a different source
with a coincident filename. Inventory Dialogue, Comment, and legacy
Picture/Sound/Movie/Command rows, preserving one-based source line numbers.
Other ASS headers, formats, style declarations and blank lines are not
events. Unsupported event kinds are excluded, malformed Dialogue/Comment
rows are quarantined. The weak pair's event rows are counted but all excluded
with no unit labels; its transcript windows are never timing truth.

Use the repository's exact ASS centisecond parser (`ass.read_time`), karaoke
tag regex (`v2.dataset.KARAOKE`), and indexed override syntax/stripping
convention in `v2.fresh_holdout.parse_audited_ass`. The bulk production
parser cannot be called on the whole raw file: it rejects overlaps and
restricts to Dialogue events, whereas the approved source audit has also
selected raw Comment tracks. This audit parses individually, checks the
original staged lyric-label binding, and does not use the production parser's
whole-file nonoverlap assertion or any old clipping/reconciliation heuristics.

The already hash-bound train label song ID follows the existing
`v2.network.labels` numeric equality convention: leading-zero digit-only
aliases are accepted, counted as `numeric_id_alias_rows`, and do not alter
the actual pair ID, group, split or receipt. Nonnumeric differences and all
group/split discrepancies fail. The existing verified train label `ass_line`
is authoritative. If the
index is absent in older staged labels, accept only the unique exact match
of raw start, tag-derived end, unit kind/time and normalized Romaji text;
when indexed bindings exist, use their event type/style/layer to constrain
unindexed candidates. Never remap a provided but stale index, choose a
different layer according to line count, or select an event using approximate
lyric similarity. Exact normalization is `latin`: lowercase, NFKD and a-z;
it does not repair unit timing. Record a distinct quarantine if the indexed
event's raw unit timing differs from its staged label.

Comments may be the original lyric source; Dialogue may contain translations
or rendered effects. Neither kind, style name, layer number nor effect field
alone authorizes supervision. An event is eligible only when bound to the
already verified timed label. Nonselected tracks are excluded, not treated as
missing vocals. A duplicate source interval and timed-unit signature across
layers retains a uniquely bound original; ambiguous/unindexed duplicates are
quarantined rather than guessed. An unverified event in a selected track
does not supply supervision, even if its tag syntax looks valid. Repeated
lyric text at distinct times is not a duplicate.

## Manifest schema (version 1)

All timestamps/durations are integer centiseconds (1 cs = 10 ms).
No source times are shifted, clamped, rounded or synthesized. Time strings
must have exactly two fractional digits. Pair WAV end is floored to complete
centiseconds; an event or tag duration extending past that bound is
out-of-audio. Private manifest contains pair ID, recording group, split,
source ASS SHA-256, audio duration, label reconciliation counts, raw event
rows, per-pair and per-group counts, and aggregate summary.

| Field | Meaning |
| --- | --- |
| event_key, source_line | Stable pair ID + 1-based original source line |
| kind, layer, style, actor, effect | Original event metadata, where parsed |
| event_start_cs, event_end_cs, event_duration_cs | Display interval as authored |
| tag_sum_cs, tag_end_cs | Sum of original tag durations and start + sum |
| tag_offset_cs | tag_end_cs minus event_end_cs, signed |
| first_text_cs, last_text_cs | Start of first, end of last positive text-bearing timed unit |
| text_duration_cs | last_text_cs minus first_text_cs (includes internal timed gaps) |
| leading_nontext_cs, trailing_nontext_cs | Text-start minus event-start, tag-end minus text-end |
| units | Ordered original units; start_cs/end_cs, text/gap/zero kind, label; retained events only |
| staged_label_indices | Zero-based verified label rows bound to source event |
| previous_event_key | Preceding retained event in display-start then source-line order |
| display_gap_cs, lyric_gap_cs | Current start minus previous end, respectively display and timed lyric |
| display_overlap_cs, lyric_overlap_cs | max(0, -corresponding signed gap) |
| disposition, primary_reason, flags | One mutually exclusive outcome + one reason; multiple observation flags |
| start_eligible, end_eligible, gap_eligible | Separate supervision eligibility indicators |

First event has no paired gap. Equal starts break ties by source line, with
negative overlaps preserved. The manifest contains overlapping valid vocals
rather than deleting or clipping them. Where retained source identities
overlap, start/end boundaries remain individual annotation proxies, not proof
of a monophonic segment. A gap is eligible only if adjacent display and lyric
gaps are nonnegative and no intervening unretained selected-track event or
other active lyric event invalidates the pause interpretation.

Possible sustained unit (>=100 cs), rapid unit (<=10 cs), touching display,
rapid lyric transition (0–20 cs), long annotated pause (>=200 cs), same
normalized repeated text, display versus lyric overlap, nontext spans, effect
field and tag mismatch are descriptive flags, not acoustic or intent labels.
A touching display split may be intentional; overlapping lyric intervals
may represent multiple parts. An annotated pause is not verified silence;
no independent onset/offset reference is supplied, so acoustic onset accuracy
is null/unavailable. No VAD, waveform energy, inference or listening is used
to convert these proxies into acoustic ground truth.

## Disposition and counts

- **Retained / verified_lyric_event:** valid positive in-audio event,
  nonempty timed lyric text, exactly one bound staged label and exact raw
  normalization/unit timing. A display/tag mismatch remains visible if the
  staged tag interval is exact, not silently repaired.
- **Excluded:** recognition_only_pair; nonselected_event_track;
  not_in_verified_labels (selected-looking but not verified); unsupported_event_kind.
- **Quarantined:** malformed_event; nonpositive_event_duration;
  out_of_audio; missing_karaoke_tags; unsupported_karaoke_tags;
  invalid_text_unit; no_timed_lyric_text; duplicate_source_event;
  ambiguous_source_event; verified_label_differs_from_source. A malformed
  nonselected event is still counted; non-lyric tracks with ordinary
  non-karaoke text are excluded rather than counted as failed lyric labels.

Retained + excluded + quarantined = all identified source events.
Staged labels reconcile separately into retained, bound-but-quarantined and
unbound (including stale/ambiguous index). Eligibility counts apply only to
retained events. The one weak pair supplies zero boundary labels. Raw source
events and staged lyric labels are different denominators.

Summary reports per-pair and per-group event counts privately and aggregate
event/scope counts, all reasons/flags, and distribution count, median,
p90 and p95 for event duration, timed-text span, positive pause, signed gaps,
overlap magnitude, leading/trailing nontext, display/tag offset and the
timed onset/offset relative to display boundaries. Median is the conventional
midpoint for an even sample (may be half a centisecond); p90/p95 use nearest
rank (ceil(p*n)); empty distributions are null. These distributions include
all retained annotation proxies, not just eligible gaps.

## Outputs and limitations

A fresh private run contains canonical UTF-8 JSON manifest bytes (sorted keys,
compact separators, no timestamp or absolute file paths), summary JSON with
SHA-256, and aggregate CSV counts. Repeated extraction from the same source
bytes/receipt/code must yield identical canonical manifest bytes/digest.
Repeat verification can recompute the manifest in memory, compare the
existing manifest bytes' SHA-256 and summary receipt without writing a
second copy:

```powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v4_boundary_labels --out outputs/training-v4/phase2-boundary-audit/labels/run1 --verify-repeat
```

All output is local, ignored by Git; never publish IDs, individual timings,
source text or manifests. Only aggregate English findings may be published.

Synthetic unittest verifies clocks, malformed events, duplicate layers,
ambiguity, nontext, rapid/sustained units, overlap/adjacency/repeated text,
empty inputs, splits, group identity, and deterministic digest. To run:

```powershell
.\workspace.bat -- -m unittest discover -s tests -p test_v4_boundary_labels.py -v
```

A passed implementation test is not proof the real training labels are
reliable. Actual audit results and independent validation-window sensitivity
must guide the #43/#44 decision. No fitting, new inference, held-out test
access, source alteration, cleanup or serving change belongs to this stage.
