# WL05 — Local media reselection and acoustic evidence (#182)

**Disposition:** Synthetic protocol and composed verification completed;
actual live-job pairing, acoustic capture, and owner-feedback admission remain
blocked. This is not a new acoustic benchmark on private recordings.

## Scope and method

Reuse CL06 reference-pair verification (#125) and CL08 ephemeral feature
mechanics (#127). WL05 adds a synthetic-only composition seam. It checks
pairing before allowing on-demand evidence extraction; a verified pairing
receipt alone does not authorize capture. It requires explicit reselection,
the exact supported stream ordinal and independently bound fixture clock,
source and duration. A rejected, unpaired or ambiguous result leaves editing
and ordinary export available; the wrapper does not touch the live application.

Matching container bytes alone never identify its selected audio stream.
Matching filenames or equal duration also cannot establish either stream or
reference provenance. CL06 verifies exact source and edited revisions, retry
parent, selected ASS and audio track, independent decoded-stream clock,
association and monotone landmarks. A constant shift requires explicit
confirmation; drift, alternate cuts or conflicts fail closed. The current
Manual Editor waveform is not evidence of arbitrary selected-stream identity.
No production capture, implicit consent, persistent feature store, model
fit, or change to installed serving is introduced.

## Frozen synthetic comparisons

The complete 29-case CL06 fixture ledger defines known positives, known
negatives and unpaired/ambiguous unknowns before evaluation. No unknown is
counted as a successful observed negative. The acoustic comparator is fixed
to the four CL08 supported invented recipes, all completed runs. Independent
cancellation-before, cancellation-after, and failure probes are specified
separately, not selectively removed from the comparable population.
Positive stream-1 pairing is permitted in CL06; the CL08 extractor supports
only stream 0 of its invented recipes, so stream-1 pairing stays pairing-only.
Pairing success for a different fixture cannot authorize extraction.

The aggregate retains the preregistered minimum target recall 9/10, zero
false positives and nearest-rank p90 <= 40 ms (integer milliseconds).
A zero target or missing successful receipt cannot pass. Lifecycle probes
use transient modeled bytes, no files or persisted raw/feature artifacts;
cancellation/failure must not return a score.

| Evidence | Support and observed result |
|---|---|
| Known positive pairing | 2/2 verified |
| Known negative pairing | 13/13 rejected; 0 false accepts |
| Unknown pairing | 12 unpaired + 2 ambiguous; 0 falsely verified |
| Comparable synthetic reselection | 4/4 scored; target recall 9/9, false positive 0, p90 10 ms |
| Same-container wrong stream | Blocked; no score |
| Correct pairing but wrong acoustic fixture | Pairing-only; no score |
| Cancellation/failure | 2 cancelled, 1 failed, no score or retained evidence |
| Retention | Peak modeled disposable buffer 6,000 bytes; 0 afterward, 0 retained raw/feature bytes |
| Actual live pairing | 0 attempted; positives, negatives and unknown support unavailable |

The historical annotation-clock verification for WL06 baseline is distinct
from live reference pairing. Owner scope permits only read-only verification
of the existing 107 verified timed train WAV/ASS pairs and local baseline
measurement (no extra copies, fit, frozen payload or live feedback
collection). WL02 revalidates source/derived-label/WAV receipts, annotation
mapping and the staged audio clock, and WL03 labels component exposure; WL05
does not reread these sources or turn an annotation-clock receipt into live
independent acoustic gold. WL02 reports 107 candidate rows, five eligible recordings/families, 159 lines, 2688 units and 137 explicit rests after strict reference gating; see the final merged PR #205 receipt; this is not a live pairing census. Historical exact identity and clock receipts may
support a labeled annotation-based development baseline; they do not prove
newly confirmed human feedback or independently measured acoustic onset truth.

## Reproduction and decision

Use the workspace Python guard and isolated worktree:

~~~powershell
python -B -m unittest tests.test_wl05_reselection
python -B -c "from aegisub_ai.feedback.wl05_reselection import report; import json; print(json.dumps(report(), sort_keys=True))"
~~~

The deterministic public aggregate is
[wl05-reselection-aggregate.json](../examples/feedback/wl05-reselection-aggregate.json).
It exposes no individual recording identifiers or input paths, and no private
payload, uploaded media, real telemetry, source changes or model weights.
Five focused synthetic tests exercise the composition, support gate,
reselection refusal, selected stream/revision mismatch and cancellation.

No actual live independent selected-stream/landmark population or separate
live owner-pilot scope is authorized. Actual coverage, false acceptance and
p90 are unavailable, not zero. The synthetic result demonstrates mechanics
only; persistent capture remains disabled and no acoustic-training eligibility
is established. Ordinary editing/export remain operational. Hand off WL02's
separate historical annotation-clock admission and WL03 exposure to WL06,
and require a separate scoped owner pilot for WL17/WL18.
