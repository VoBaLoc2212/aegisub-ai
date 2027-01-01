# KA09 supplied-lyrics regression protocol (#131, protocol lock)

**Status:** Protocol v1 is locked for synthetic mechanics. Final #131
release decision remains open until KA02–KA08 have individual dispositions.
No real acoustic comparison, fitting, frozen-test access or model update
was performed. Timing V2 and the currently installed Singing V3 weights
remain unchanged.

Rules canonical SHA-256: `ac3cacbd94716b3dcc2af6571a0d3859668ea38c6175e98fbfc94ef80208932e`.

## Purpose and comparator

Automatic transcription CER is not a comparator for supplied lyrics.
KA01's production entry point at commit
`01be1810951e774a4e21bc06721c6ce9edd9d231` submits `align_romaji`.
The primary comparator is its **effective default**, including its
observed fusion/fallback state. Fusion disabled and enhancement unavailable
are separate diagnostic controls; neither may replace the default in an
eligible comparison. Do not pool across paths or silently substitute an
oracle alignment.

The pure module `aegisub_ai.v2.ka09_protocol` exposes four interfaces:

| Interface | Result |
|---|---|
| `rules()` and `digest(value)` | Fixed rule payload and canonical compact, sorted-key UTF-8 JSON receipt |
| `score_recording(reference, prediction)` | Diagnostic raw counts, quantiles, workload and evidence problems |
| `score_ka01_receipt(receipt)` | Aggregate three-path audit of the explicit synthetic KA01 manifest |
| `register(...)` and `compare(...)` | Canonically bound synthetic comparison; never authorizes release |

This module does not walk directories, read checkpoints, open actual media,
decode lyrics, fit parameters, change Studio behavior or write outputs.
The caller supplies deliberately prepared synthetic fixtures. Identifiers
are synthetic opaque keys, never filenames or personal data. Do not
publish actual normalized text, reference timing, result hashes of private
records or raw identifiers. JSON results contain aggregate counts, reason
codes and synthetic receipt metadata, not lyric rows.

## Fixed identity and integrity

One recording object carries `recording_id`, `family_id`,
`duration_cs` (positive integer), and ordered `lines`. Every line has a
stable source-derived `id` such as `l1`, exact normalized `text`,
integer `start_cs`, `end_cs`, and ordered `units`. A unit has its
own stable recording-unique ID (e.g. `l1:u1`), exact normalized
`text`, boolean `rest`, and centisecond span. Optional source
`locked_start_cs` / `locked_end_cs` anchors on either level must equal
the reference timestamp, and prediction timestamps must honor them
exactly, not merely within a timing tolerance.

The reference text and source identity come from KA01 and independently
reviewed KA02 mappings. Reference IDs are assigned before inference.
No nearest-time rematching, duplicated ID, discarded reference or
invented ID is allowed. Match by recording, line ID + normalized text,
then unit ID + text + rest within the matched line. Lost/invented lyric
units, broken explicit boundaries, changed rest semantics, identity/order
changes, invalid/overlapping/zero spans or anchors block the comparison.
A reference unit with a broken text identity is unmatched even if
the times are perfect. Input normalization and reading substitutions
must be declared before scoring. The scorer does not re-normalize
a predicted string to hide a content change.

Timing spans must be positive, in recording bounds, monotonically
ordered, and units must stay inside their line. Legitimate gaps and
explicit positive rests are allowed; rests have empty/whitespace text,
spoken units have nonempty text. The v1 fixed-ID gate does not
automatically license new segmentation or inserted rests: KA06/KA07 may
make reversible **suggestions** on unmarked cuts. A future independently
approved deterministic source-character projection for new segmentations
would need a new pre-outcome protocol version; never retrofit matching
after inspecting a result. Explicit supplied boundaries stay locked.

An output adds boolean line `review` and recording-level
`effective_path` (default, fusion_disabled, enhancement_unavailable),
`effective_fusion` (applied, off, mixed, fallback, unavailable),
`fallback` (true for mixed/fallback/unavailable), and positive
integer `runtime_ms`. The reported fallback count includes partial
fallback. A missing output is represented by None or a missing record.
A declared invalid status, malformed IDs, duplicate IDs, or bad spans
invalidate the recording; all reference rows become unmatched. No
invented prediction counts for malformed objects: reported counts are
for valid emitted rows, and `output_counts_complete` is false when
invalid/unexpected output makes the denominator incomplete. Such rows
cannot pass gates. Missing expected recordings contribute reference
misses rather than being dropped.

## Canonical registration

Freeze the protocol and comparator before inspecting a candidate outcome.

- Supply KA01's source/normalization identifier, declared synthetic
  model/config receipt and input manifest receipt. The reference receipt is
  canonical over the **complete** sorted, validated reference cohort.
- `score_ka01_receipt` checks all three paths have exactly the same
  declared input IDs, source descriptors, rejection dispositions and
  reference receipts. It reconciles source cases as scored references,
  expected predeclared rejection, unscorable invalid, missing, or unexpected
  rejection. An expected rejection is not a timed sample. The input audit
  and case manifest receipt include unscorable/invalid cases, so success on
  the valid subset cannot be advertised as an overall comparator pass.
- `register` binds `input_audit`, reference digest, model/input digest,
  effective default fusion by recording, exact source commit, normalization
  identifier, family splits and candidate schedule. The audit must conserve
  the full case count; its reference count/digest must exactly match the
  scored cohort, and its input digest must match the full manifest.
- Every family belongs to exactly one explicit split.
  This implementation accepts only `synthetic_development`; real
  development, validation, historical evidence and frozen-test execution
  are disabled. Existing 108 train pairs/104 groups and the original
  12 validation/12 frozen test are preserved without opening them.
- Register one isolated candidate variant each for #133, #134, #135,
  #136, #137 and #138. Controls are separately descriptive; no intervention
  combination, tuning on the final outcome, alternate cohort or post-hoc
  variant selection. Future measured candidates require separate owner
  approval and an independent preregistered family split and comparison
  budget. Keep tuning and evaluation independent, no final-test calls.
- Baseline/candidate bundles declare `evidence="synthetic"`,
  `role` (comparator/candidate), fixed protocol/input receipt, exact
  source commit/model receipt, variant ID, `uses_reference_timing=False`,
  `asr_calls=0`, output list and old-skill suite counts. Candidates also
  declare their registered issue. The comparator must be the exact
  KA01 source/model/default path/fusion registration. Receipt drift,
  unregistered variants, missing evidence, ASR and oracle arms fail closed.
- `compare` reconstructs the registration from immutable code constants
  and current references and checks the digest, then computes the metrics
  itself from supplied rows. Returned arm digests bind the exact synthetic
  observed output. The receipt is not a signature or proof of inference;
  a separately reviewed, write-once registration record and execution
  audit must establish chronology and real acquisition. It cannot prove
  an arbitrary caller did not look at reference timing or omit real inputs.

For the synthetic KA01 receipt prepared in its own task, call
`score_ka01_receipt` explicitly with that object. Its result provides
`input_receipt`, `comparator_model_receipt`, and
`paths.default.input_audit`. For toy isolated unit tests construct an
equivalent synthetic audit and declared digests directly. Actual scores
are not valid from declared hash strings alone.

## Exact scoring

Counts preserve their own numerator and denominator. A missing denominator
is JSON null, not a zero percentage. Quantiles use only matched rows and
report their support separately; unmatched rows still miss every hit
metric. Each level has start/end/joint hits at inclusive 5/10 cs
(±50/100 ms); joint needs both endpoints within the same threshold.
Each hit denominator is the original reference line/unit count. Extra
predictions and unmatched references are separate counts. Absolute
endpoint errors are integers in ms; q50 and q90 use linear interpolation
over ordered matched values. Exact rational arithmetic determines gates;
the floating value is display only.

| Metric | Definition |
|---|---|
| CHECK | Flagged valid predicted lines / valid predicted lines |
| Review units | All units on CHECK lines / actual valid predicted units; also absolute count |
| Flagged span | Union duration of CHECK lines in cs (line overlap invalid); not human edit time |
| Unchecked misses | Predicted unflagged units without a text/ID/rest match and joint ±100 ms hit / predicted unflagged units |
| Severe unchecked | Unflagged output line missing a matched line-joint ±100ms hit, missing reference units, or with strictly more than half of output units missing joint ±100ms |
| Jobs | Expected, valid, missing, invalid, unexpected; invalid denominators distinguished |
| Runtime | Sum and support, average ms; all known on both arms before eligibility |
| Fallback | Any partial/full fallback / jobs with valid fallback receipt; all support required |

Paired family summaries group all recordings of a family before
calculating changes. Report equal-family macro delta, paired support,
better/same/worse/undefined and worst delta for each timing hit metric.
Also report raw direction counts and macro deltas for absolute burden
and own-denominator CHECK/unchecked/review-unit rates. They are
descriptive; no independent generalization or uncertainty claim can
come from synthetic families.

## Preregistered numerical gates

All following are mandatory; unavailable evidence is **not a pass**.
Do not adjust the numbers after observing candidates.

| Gate | Margin |
|---|---|
| Structural integrity & complete input audit | 0 failures: unchanged normalized IDs/text/rests, exact locked anchors and all expected scored references; no unexpected ASR |
| All 12 start/end/joint hit rates (two levels × six) | No decrease (0 pp allowance) |
| Both levels, each start/end q50/q90 | No increase (0 ms), supported matched rows |
| Each recording family's line and unit joint ±100ms | No decrease (0 pp) |
| CHECK rate and absolute CHECK count | No increase (0 pp / 0 lines) |
| Review units, flagged duration, severe unchecked | No absolute increase |
| Unchecked miss rate | No increase (0 pp); both nonzero denominators |
| Runtime, complete support for all jobs | Candidate total ≤ 110% default, inclusive |
| Fallback, complete support for all jobs | No additional fallback jobs |
| Old-skill compatibility suites | Same nonzero suite support and suite digest; all checks pass in both arms |
| Independent family support (mechanics only) | At least 2 synthetic families, no empty paired support |

The separately named old-skill suites cover legacy reopening, legacy
export, legacy API/CLI compatibility, Timing V2 fallback, and input
contract/rejection behavior. Test-count/digest parity is synthetic only;
it cannot stand in for automatic recognition quality or a real
regression check.

Require **at least one** meaningful improvement on top of every
non-regression/safety gate:

- Line or unit joint ±50/100 ms: at least +0.20 percentage points.
- CHECK rate: at least −1.00 percentage point **and** at least one fewer
  flagged line.
- Review units: at least 5% fewer **and** at least one fewer unit.
- Severe unchecked: at least two fewer lines.

All comparisons are deterministic fractions or integers. Equality meets
a non-regression margin but unchanged metrics do not meet the meaningful
gain requirement. A lower CHECK rate caused by a changed output
denominator or a suppressed severe unchecked error cannot pass.

An arm passing synthetic mechanics returns
`status=synthetic_mechanics_pass`, but still
`eligible_for_owner_review=false` and `release=retain_stable`.
There is no measured authorization path in v1. A later release decision
requires a separate, verified evidence-producing runner, explicit consent,
fresh independent provenance and owner review. No model weights or
registry channels change here.

## Protocol evidence and handoff

43 focused synthetic golden checks passed on the Windows workspace.
Golden cases cover threshold-equal 50/100ms endpoints, q50/q90 support,
exact +0.20pp gain (1 of 500 units), exact 110% runtime bound, equal
arms, changed line counts, dishonest CHECK improvement, paired harm
hidden by pooled sums, wrong anchors/rests/identity/text, invalid and
missing jobs, wrong comparator path, unavailable denominators,
oracle/ASR/non-synthetic or unregistered arm rejection, old-skill suite
mismatch, changed registration and incomplete input audit. No actual
candidate work was started for the protocol.

Cross-task synthetic KA01 receipt check (the actual isolated worker
fixture receipt, not installed model weights) found:

| Path | Expected inputs | Scored | Expected rejected | Unscorable invalid | Lines | Units | ASR calls |
|---|---:|---:|---:|---:|---:|---:|---:|
| Default / fusion applied | 12 | 7 | 4 | 1 | 9 | 21 | 0 |
| Fusion disabled / off | 12 | 7 | 4 | 1 | 9 | 21 | 0 |
| Enhancement unavailable / fallback | 12 | 7 | 4 | 1 | 9 | 21 | 0 |

All three reference receipts are equal. Scored synthetic cases have
9/9 line and 21/21 unit joint ±50/100ms, 1/9 CHECK, 2/21 review units,
0 severe unchecked, and 0/19 unchecked misses on each path. Those are
controlled fixture timings, not acoustic accuracy. Across 36 input
attempts, 21 were score-eligible, 12 were expected rejections, and 3
were structurally unscorable (the same Japanese explicit-pipe case on
each path). **The comparator audit is BLOCKED** because the invalid
explicit boundary is not silently filtered. Expected unsupported
inputs stay visible; a future corrected source contract and protocol
receipt would be required for a full comparison. No quality promotion
can follow from the otherwise perfect synthetic subset.

| Candidate issue | Protocol-stage disposition |
|---|---|
| #132 evidence contract | Prerequisite pending; no candidate evaluation |
| #134 monotonic alignment | Not measured; fixed solo variant after prerequisites |
| #133 duration allocation | Not measured; fixed solo variant after prerequisites |
| #138 sustained vowel | Not measured; requires #133 control |
| #136 pauses/rests | Not measured; requires verified representation/fixture coverage |
| #135 segmentation | Not measured; fixed-ID integrity gate remains unchanged |
| #137 personal timing | Not measured; requires #106, #132, and same #131 gates |
| #131 final decision | Open; retain stable, complete table after all dispositions |

Code/tests are deliberately standalone so later synthetic research can
use the metric contract, and document any blocked/deferred path instead
of inventing a result. Pass the locked rule digest, exact per-arm counts,
input audit and disposition into #113 and #114. The workboard task
should remain pending for #131 final disposition after this protocol PR.

## Reproduction

In a prepared project checkout, these commands use only source and
synthetic tests:

~~~powershell
.\workspace.bat -- -m unittest discover -s tests -p test_ka09_protocol.py -v
.\workspace.bat -- -c "from aegisub_ai.v2.ka09_protocol import digest,rules; print(digest(rules()))"
~~~

The synthetic cross-task audit is reproducible by explicitly passing
KA01's generated synthetic receipt to `score_ka01_receipt`, without
discovering files or reading a private artifact. See
[ADR 0057](adr/0057-with-lyrics-regression-protocol.md).
