# KA06: Pause-only suggestions and authored-rest preservation

Issue #136 / Roadmap #96. Depends on KA01 (#130), KA02 (#132), the
locked KA09 protocol (#131), and coordinates the minimum-duration
contract with KA04 (#133). **Disposition: retain stable.** This is
a pure, off-by-default synthetic challenge and reversible editing
demonstration, not a real acoustic detector, production alignment
change or training run. No real media, features, feedback, checkpoint,
validation/frozen records, external service or fitting is accessed.

## Representation and activation boundary

An authored positive-duration rest has a source unit ID, exact
empty/whitespace text and rest flag. Preserve the exact text, ID,
positions, anchors and duration. A natural gap between timed units
is an implicit interval; do not add a second rest for the same time.
The current renderer already advances time using empty karaoke tags.
Leading/trailing unassigned line time is not an internal pause.

The locked KA09 v1 scorer requires exact source unit identities,
text and rest semantics. A new explicit rest ID (even with zero
lexical width and correct time) is a structural change, not automatically
a valid timing improvement. KA06 offers only an implicit-gap sidecar
and reversible endpoint preview: trim the **flexible end of the left
spoken unit**, preserving the next start and all source IDs/text.
No new source unit, hidden whitespace, silence token, changed line
duration or shifted onset is introduced. The resulting implicit gap is
supported by the current editor and renderer.

The pure module accepts ordered KA09 source unit IDs, exact integer
centiseconds, source text concatenation, rest flags and optional exact
line/unit anchors. Invalid spans, overlaps, malformed identities,
changed concatenation or inconsistent anchors are refused. It shares
KA04's 8 cs minimum spoken duration (4 × 20 ms); existing gaps and
authored rests are fixed. No KA04 allocation or KA05 sustain change is
combined.

- `propose_line(line, frames, enabled=False, sustain_enabled=False)`:
  sidecars, review-only/ignored reasons and bound source/evidence/
  policy/plan receipts. Off does not ingest evidence. Sustain-on abstains.
- `preview(line, frames, plan, selected_ids, confirmed=True)`:
  copy only after explicit confirmation and exact plan revalidation.
  Reject stale/changed plans, unapproved or duplicate IDs. No storage.
- `assert_preserved(before, after)`: exact text/line bounds/CHECK,
  IDs/text/rest/onsets, locks and old gaps; valid flexible end trim only.
- `rest_inventory`: disjoint authored/implicit intervals.
- `editor_projection`: supported exact Studio rows, no auto-save.
- `inspect_supplied_rest_syntax`: explicit unsupported syntax warning
  by input line number, no conversion.

## Pre-score fixed policy

A single mechanical prototype, not calibrated or learned thresholds.
The synthetic challenge and policy are digested before proposal
computation; no post-outcome tuning, alternate variant or sustain.

| Rule | Frozen v1 |
|---|---:|
| Evidence clock | Complete ordered 2 cs frames, no overlap/missing support |
| Quiet-run min/max | 12 cs (6 frames), 150 cs |
| Spoken remainder | ≥8 cs |
| Energy evidence (integer 0…1000) | ≤180 throughout |
| Vocal/consonant/breath evidence | ≤200 throughout |
| Pause support | ≥800 throughout |
| Start/end boundary support | ≥800 first and last quiet frame |
| Geometry | Run ends exactly at next onset of touching spoken pair; entirely in previous unit |
| Existing gaps/rests | Preserve; no duplicate/extension |
| Rest matching | Ordered one-to-one, both endpoints within 5 cs inclusive, overlap required |
| Sustain | Disabled |

Threshold policy SHA-256: `73a4ed57992a082240c681bccc8a5c20a108b9cc6a381219b066d761654ba28e`.
Synthetic challenge manifest SHA-256: `5df82e93c678066237e7417813509493422a513cb9f725338e737454cfa72f7c`.

Form contiguous low-energy runs, not cherry-picked high-confidence
subframes. A single weak frame makes its entire run review-only.
Micro-gaps are preserved but not newly labeled; line-edge silence is
not internal. Runs covered by an existing rest/gap are ignored;
overlap across existing gap/rest and spoken time, lock, impossible
geometry, too-short remainder, weak evidence or incomplete clock
abstain with reason. No rounding/extrapolation; incomplete odd terminal
coverage abstains. This deliberately excludes pauses inside a single
long unit and any movement of next onset. Strong evidence can still
be wrong; the challenge retains that adverse case.

## Unsupported encodings and editing evidence

KA01's With Lyrics grammar does not support `ka||na` or a
whitespace-only part (`ka| |na`); the actual tokenizer rejects them.
The prototype returns `explicit_empty_pipe_rest_unsupported`;
production parsing is unchanged, nothing silently becomes a rest.
KA01's existing Japanese compound-pipe failure is not reinterpreted.

KA02 includes an authored zero-lexical-width rest with positive
timing. It is valid numeric evidence and preserved exactly by pure
KA06; the existing editor cannot round-trip it as a distinct editable
empty-text unit because empty ASS karaoke tags become implicit gaps.
The prototype refuses the exact editor conversion with
`empty_authored_rest_not_editor_roundtrip_supported` before rendering,
rather than losing its identity. Nonempty whitespace rests are
supported. Text subject to override escaping, control-whitespace
normalization or first-word trimming is likewise refused by this
exact prototype. These warnings are prototype-only, not parser/UI
activation.

The actual isolated Chrome smoke uses the existing backend renderer
with a supported touching-unit candidate and separate authored
whitespace rest. Existing #122 ASS track preview/cancel is explicit.
Preview and copy export preserve exact cs; Undo restores touching
units and Redo restores the gap. Only Save changes updates the
timeline, and reopen preserves the exact gap and authored rest.
Karaoke preview's next unit remains unhighlighted within the gap.
Actual Studio k/kf downloads and backend-rendered files parse to
identical text, unit/rest spans and line bounds with no invented word.
Source artifact and feedback stay unchanged. No acoustic suggestion
UI is deployed.

## Synthetic comparison

16 families/16 lines/35 fixed source units, using the shared KA02
empty-rest layout plus separately specified synthetic baseline timing,
independent reference timing/pause labels and numeric observations.
The detector receives only baseline and frames, never targets.
No model/audio inference.

No-new-rest and current-representation controls are identical by
design: current representation already retains implicit gaps and
authored rests, so do not erase correct baseline gaps to exaggerate
improvement. Rest precision/recall counts meaningful **non-authored
internal gaps** ≥12 cs against nine independent pause labels;
authored exact preservation is separate. A pause label conflicting
with a locked/minimum-duration target remains a miss, not an override.

| Gap metric | No new / current | Pause-only |
|---|---:|---:|
| TP / FP / FN | 1 / 1 / 8 | 4 / 2 / 5 |
| Precision | 1/2 (50.0%) | 4/6 (66.7%) |
| Recall | 1/9 (11.1%) | 4/9 (44.4%) |
| Predicted meaningful gap total | 36 cs | 116 cs |
| Independent target total | 176 cs | 176 cs |
| Sum absolute per-case total-duration error (incl misses/FP) | 140 cs | 112 cs |
| Mean matched duration error (support) | 0 cs (1) | 0 cs (4) |
| Adjacent onset drift | 0 cs | 0 cs |
| Authored rests preserved exactly | 2 | 2 |
| Existing implicit gaps preserved (incl microgap) | 3 | 3 |
| Additional review advice | 0 | 7 |

| Challenge category | Pause-only TP/FP/FN | Outcome |
|---|---:|---|
| Touching continuous | 0/0/0 | No low-run proposal |
| Micro-gap | 0/0/0 | Existing 2 cs unchanged |
| Authored whitespace | 0/0/0 | Exact rest; no duplicate |
| Existing gap | 1/0/0 | Exact existing gap |
| Instrumental break | 1/0/0 | Implicit gap preview |
| Quiet consonant | 0/0/0 | Weak vocal/pause, review |
| Breath | 0/0/0 | Weak pause, review |
| Overlap existing gap | 0/1/1 | Existing interval outside tolerance; no extension |
| Locked endpoint | 0/0/1 | Preserve lock and review |
| End-of-line silence | 0/0/0 | Not internal |
| Weak-cut true pause | 0/0/1 | Review-only miss |
| Minimum spoken remainder | 0/0/1 | Review-only miss |
| Confident quiet vocal | 0/1/0 | **New false positive despite strong evidence** |
| Multiple internal pauses | 2/0/0 | Two disjoint previews |
| Missing frame support | 0/0/1 | Abstain |
| KA02 authored empty rest | 0/0/0 | Numeric preservation, editor warning |

## KA09 timing gate and disposition

Actual locked KA09 functions are exercised on a **separate toy challenge
registration**, explicitly labeled actual_ka01_comparator:false.
It is not the KA01 comparator cohort or measured runtime/model
evidence. A dummy 1 ms per record is bookkeeping, and no model loads.
Old-skill evidence remains unavailable in the toy bundle, not
fabricated. Optional declared candidate commit metadata can accompany
a reproducibility receipt; absent it an all-zero field is an explicitly
unavailable placeholder. Actual KA01 audit remains blocked by its
documented invalid Japanese compound boundary.

Review-only advice is conservatively mapped to extra line CHECK in the
diagnostic bundle. Reversible preview itself does not change CHECK.
Both fixed-ID arms match all 16 lines and 35 units, zero unmatched/extra.

| KA09 paired challenge | Current | Pause-only |
|---|---:|---:|
| Line start/end/joint ±50 and ±100 ms (each) | 16/16 | 16/16 |
| Unit start ±50/100 ms (each) | 35/35 | 35/35 |
| Unit end/joint ±50 ms (each) | 29/35 | 31/35 |
| Unit end/joint ±100 ms (each) | 30/35 | 32/35 |
| Unit end absolute q50 / q90 | 0 / 144 ms | 0 / 36 ms |
| All line endpoint and unit-start q50/q90 | 0 / 0 ms | 0 / 0 ms |
| CHECK | 0/16 | 7/16 (43.75%) |
| Review units | 0/35 | 14/35 |
| Flagged line-span union | 0 cs | 640 cs |
| Unchecked miss rate | 5/35 | 1/21 |
| Severe unchecked lines | 1 | 0 |

Equal-family unit joint ±100 ms macro delta +25/6 pp (+4.17),
but 2 improve, 13 unchanged and **1 worsens by 50 pp**. Paired
family non-regression, CHECK count/rate, review units and flagged
duration fail. Pooled endpoint gains and lower unchecked misses
from additional flags cannot override mandatory gates. Explicit
new-rest-ID probe has one extra prediction plus sequence/identity/
rest violations; excluded from the candidate arm.

**Blocked / retain stable.** No serving/parser/weight change.
Synthetic mechanics do not establish real acoustic safety. Do not
retune on these outcomes, combine duration/sustain interventions,
or introduce a new explicit rest ID under fixed v1 scoring.
A separate owner-authorized independent acoustic evidence adapter,
predeclared families/margins and reviewed representation/protocol
extension are required before reconsideration.

## Reproduction

```powershell
.\workspace.bat -- -m unittest discover -s tests -p test_ka06_pauses.py -v
.\workspace.bat -- -m aegisub_ai.v2.ka06_pauses
node tests/studio_ka06_pauses_smoke.cjs
```

Append `--candidate-commit` with the exact source revision for a declared
receipt. [Synthetic aggregate JSON](../examples/feedback/ka06-synthetic-aggregate.json)
holds only aggregate numeric/reason data and synthetic receipts, no
lyrics, waveform, actual recording IDs or raw observations.

16 focused unit tests pass. Seven actual isolated Chrome smoke checks
pass for explicit preview/cancel, Undo/Redo, Save/reopen and exact
k/kf round trips; zero implicit feedback requests or JS exceptions.
An initial browser test harness failure due to duplicated synthetic
download filenames was fixed by removing only each test-created
download after reading; final run passed. All fixtures and downloads
were contained within the assigned workspace.
