# WL04 — Selected-track ASS compatibility and safe replacement (#181)

**Disposition: synthetic compatibility and transactional verification complete;
actual project import measurement BLOCKED pending explicit local disposable-import
scope.** No real ASS file was imported, edited or exported in this issue.

## Scope and comparator

Use the existing Studio parser and replacement surfaces from #122 and #124
(`frontend/ass_tracks.js`, `frontend/ass_track_preview.js`, Manual Editor).
WL04 adds a pure synthetic audit helper and tests, not a new import mode.
A supported selected track is not the entire ASS project, nor proof of source
audio identity or training authorization. ASS styling/render modes are not
promised on k/kf export. Selection does not time-shift or rewrite source.

For a caller-provided oracle, one attempt uses explicit style, layer, karaoke
kind and expected source event numbers. Compare exact integer-centisecond line
start/end, text and ordered unit start/end/text/rest, including implicit
leading/trailing gaps and explicit positive whitespace rests. No timestamp
tolerance, searching by text, candidate-chosen identity, or target-driven shift.
The helper is not a general real-reference matcher: changed unit ordinals or
unknown event IDs cannot claim correspondence. Nonexact reference events and
units remain missing from exact support; nonexact or unmatched predictions are
counted as extras. Exact support + missing = reference support; exact support
+ extras = selected predictions. Report valid and excluded events, selected
and other rows separately. Rejected parse has unknown event census (null);
ambiguous/unavailable track has no selected prediction, not zero source units.

## Synthetic acceptance matrix

| Attempt | Decision | Ref events | Exact events | Missing / extra events | Ref units | Exact units | Missing / extra units |
|---|---|---:|---:|---:|---:|---:|---:|
| Explicit Romaji, mixed k/K/ko/kf/gaps | exact | 1 | 1 | 0/0 | 3 | 3 | 0/0 |
| Same track: clean, two effects, overrun | partial | 4 | 1 | 3/0 | 12 | 3 | 9/0 |
| Parallel karaoke without choice | ambiguous | 1 | 0 | 1/0 | 3 | 0 | 3/0 |
| Explicit track missing | rejected | 1 | 0 | 1/0 | 3 | 0 | 3/0 |
| Malformed Events | rejected | 1 | 0 | 1/0 | 3 | 0 | 3/0 |
| Same text but wrong event identity | partial | 1 | 0 | 1/1 | 3 | 0 | 3/3 |
| **Total (synthetic only)** | 1 exact, 2 partial, 2 rejected, 1 ambiguous | 9 | 2 | 7/1 | 27 | 6 | 21/3 |

The mixed-mode fixture preserves timing/text, not each original visual mode.
The partial fixture excludes both a benign-looking marker `karaoke` and an
actual scroll effect, plus one deliberate karaoke overrun. No marker is
whitelisted from its name alone. The duplicate-oracle input is rejected rather
than scoring it twice. These examples are synthetic hand-authored references,
not actual ASS compatibility rates.

## Known actual reference-preflight evidence, not an import benchmark

Merged WL02 #178 annotation-clock receipt (PR #205) reported 107 timed train
recordings attempted: 5 whole-recording eligible (5 families; 159 lines,
2551 text units + 137 rests), 8 missing full staged-label retention (261 lines,
4614 units), and 94 unsupported bound captions (2741 lines, 44913 units).
The 94 first reported failures were 93 nonempty event Effect fields and one
invalid karaoke duration. First-failure counts are not exhaustive event-level
failure taxonomies. All counts are annotation reference screening, not Studio
import/save/reopen/export measurements. The five-recording baseline remains
fixed and neither this issue nor a later relaxed parser may change it using
prediction outcomes.

Prioritized compatibility gaps:

1. **Effect metadata (93/94 first failures).** Distinguish explicitly
   documented inert metadata from transformations (Scroll/Banner, template
   expansion, arbitrary unknown marker). A field string is not itself proof
   of harmlessness. Current parser intentionally rejects every nonempty effect,
   including a benign-looking marker. Preserve exclusion and no silent loss.
   A future prospective compatibility contract may inspect authorized examples,
   enumerate exact semantics, test safe supported caption text and duration
   independently, and explicitly warn about presentation loss. Do not broadly
   remove effect strings or whitelist unknown markers, do not execute scripts,
   and do not treat unchanged ASS annotations as established acoustic gold.
2. **Full staged-label retention (8/107).** Preserve line inclusion/exclusion
   ledger. Do not select only easy matching lines or infer labels from import.
3. **Invalid karaoke duration (1/94 first failures).** Never clamp/repair
   automatically; require explicit corrected reference.

Actual Studio import numerator and denominators remain unavailable: zero
real attempts in WL04. No real compatibility or accuracy claim. To perform
the separate real-import measurement, the owner must explicitly approve
read-only existing authorized timed ASS into disposable isolated projects for
import/Save/reopen/export checks, exact cohort/retention and resource budget,
without modifying the active projects or original media. No copying media,
new feedback labels, fitting, or frozen scoring. Aggregate only can leave the
workstation. This approval is distinct from the existing reference/baseline
read permission.

## Verification and handoff

Synthetic Node command from isolated local worktree:

```powershell
node --test tests/studio_ass_tracks.test.js tests/studio_manual.test.js
node tests/studio_ass_replacement_smoke.cjs
```

33/33 focused Node tests passed (including 5 WL04 tests via the existing CI
test entry point). The loopback disposable-project Chrome smoke passed all
13 checks: selected non-default stream warning, ambiguous/preview cancel,
malformed/empty input preservation, cancel retains unsaved draft, atomic
85→80 replacement, undo/redo, quota-failure preservation then successful
Save, opted-in synthetic draft only after Save, undo-after-save origin,
reopen/AI toggle/preview/k/kf export exact, stale Storage refusal, standalone
no-job export, no feedback transport or runtime errors. Synthetic silent WAV
only; no real project access. No automatic timing offset, training or source
modification. The production code is unchanged. The independent live
pairing/acoustic admission decisions remain WL05 and WL18 scope.
