# WL03 — Recording-family split and exposure audit (#180)

Disposition: **metadata lock complete; independent generalization unavailable**.
This is not a new training/evaluation result. No raw audio, ASS, feature tensors,
weights or protected rows' payload opened. Existing train and protected identity
receipts are verified via WL01, not re-derived from source archives.

## Locked population and selection

WL01 permits read-only verification of 107 timed train slots in 103 families.
The full 108 train / 104 family census includes one weak recognition-only row;
the original 12 validation identities and 12 frozen test identities stay outside
the comparison. Verify the pinned expanded lineage with matching legacy protected
identity receipts before assigning groups. Exact duplicate identity/audio and
cross-partition family or alias conflicts fail closed; distinct family aliases
must be reconciled from independently verified metadata before registration.
No search for new aliases, unverified source rescans or holdout payload access.
Alternate edits sharing a verified family stay together.

Reuse #62's deterministic seed 931 five-fold algorithm: sort families by decreasing
pair count, then SHA256 of seed/NUL/family and family key; assign whole families
to least-loaded fold, tie-break group count then fold index. The weak pair is
bookkeeping only; the timed population is 22/22/22/21/20 across folds. These
folds do not make an already trained model out-of-fold.

The primary future baseline is the fixed 107 candidate IDs, subject to WL02/WL05
independent access, provenance, selected track and clock verification. Sort family
IDs by seed/NUL/family digest then ID, and members by exact receipt ID. The private
lock has the full ordered population, preflight pilot flags and fold membership.
Before inference, register the actual admitted ID list with `select_attempts`:
first two admitted families in frozen order for parity, all their admitted
members, remaining admitted rows for expansion, excluded rows separately.
Never choose using accuracy, substitute a failed measured pilot or reorder
selection after measured results. Zero eligible rows blocks real measurement.
The preliminary first two candidate families contain two rows; this does not
establish actual admission.

## Exposure and serving path

The existing [#62 registration](V43_DEVELOPMENT_PROTOCOL.md) pins historical
V3 parent, Control100, Expanded108 and #43 receipts. The existing #62 protocol and registration receipt are verified by the pinned
canonical digest; reconstructed fold membership matches its private fold digest.
WL01 verified the lineage;
the existing recorded #62 model receipt hashes are retained only in the private
lock. They identify historical checkpoints, not actual serving assets.
The [KA01 contract](WITH_LYRICS_BASELINE.md) declares Timing V2,
optional onset/duration fusion, and base/small acoustic encoders. The tracked
setup asset declarations match the source fusion bindings for timing/onset/duration.
No installed bytes were checked; no complete component-level direct train,
development selection or inherited pretraining family receipts are available
for the serving path. Version identity alone cannot establish exposure.

Each candidate has a component-level exposure category and condition category
(default, fusion off, controlled unavailable). Known direct or transitive family
exposure is in_sample; absence, incomplete or ambiguous parent graph, and
known disjoint direct sets are unknown, **not** independent. Known ancestor
exposure cannot be erased by a fresh child. Actual serving job receipts must
bind effective component versions/branch before comparison; report unknown
exposure even if the historical training family count is known. No out-of-fold
claim absent actual fold-specific fit lineage and parent exposure proof.

| Metadata component | In-sample timed rows | Unknown timed rows |
|---|---:|---:|
| Historical Control100 | 99 | 8 |
| Historical Expanded108 | 107 | 0 |
| Historical #43 boundary | 107 | 0 |
| Historical V3 | 0 | 107 |
| Serving Timing V2, base/small encoder, onset, duration (each) | 0 | 107 |
| Default, fusion off, enhancement unavailable (each) | 0 | 107 |

All 107 timed rows have an exposure category; zero independent rows, zero
operationally admitted at metadata lock. Historical training receipts are
not new feedback or out-of-fold proof, and previously used development
identities are not fresh evaluation. The scope is development diagnostics only.
No model fitting, frozen score, media copy or production change.

## Reproduction

From the merged workspace:

```powershell
.\workspace.bat -- -B -m unittest tests.test_wl03_exposure -v
.\workspace.bat -- -B -m aegisub_ai.v2.wl03_exposure
```

Five focused synthetic checks exercise reordered input, family grouping,
cross-split identity and alias collision, ambiguous/transitive parent graph,
and deterministic eligibility/pilot selection. The actual metadata-only run
was repeated with identical private/public lock bytes. The private lock,
including digest, remains ignored under outputs; public
[aggregate](../examples/feedback/wl03-exposure-aggregate.json) has no raw
identity/file names or private hashes. Code only reads exact preapproved
historical metadata and tracked setup/source binding declarations.

Handoff: WL02/WL05 establish actual admissibility. WL06 must freeze eligible
attempt IDs before inference and use these exposure categories; WL07–10
must preserve actual branch and unknown exposure through all reports.
No training, frozen test access, release or candidate recommendation.
