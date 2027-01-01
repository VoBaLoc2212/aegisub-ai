# V4 fixed-candidate single-filter diagnostic (#40)

## Scope and prerequisites

Phase 1 is a **development diagnostic** on both existing #30 checkpoints,
using only the original 12 validation songs per arm. See the
[#39 N-best report](V4_NBEST_BENCHMARK_REPORT.md): E2 (beam width 5, return N=3)
is the smallest cost-effective search setting, and the generated versus
surviving exact gains were 5/4 on Control and 6/5 on Expanded. This suggests
an additional potentially useful exact alternative rejected by a generation
filter. The identity and reason must be measured, not inferred from
aggregate rejection frequencies.

No production default changes, training of recognition weights, frozen-test
access or scoring, new source imports, release, deployment, or promotion.
The same live windows, incumbent text, original normalization, candidate
order and tie precedence, source attributions, model, lexicon and reference
matches are frozen. Input verification fails closed: exact #30 checkpoints,
parent, feature receipts, historical validation locks, Phase 0 aggregate and
private receipts and #39 aggregate/protocol/private receipts. The three
working-source files normalized from CRLF to LF by Git are accepted only
when their original byte digest is reproduced by pure newline conversion;
all other source differences are refused, and full E2 trace parity is
required before the variants on each song.

## Predeclared variants

| Variant | Length interval | Edit ceiling | Min per-view delta | Timing eligibility |
|---|---|---:|---:|---|
| F0 | 0.70–1.12 | 0.45 | -0.025 | current |
| F1a | **0.60**–1.12 | 0.45 | -0.025 | current |
| F1b | 0.70–**1.20** | 0.45 | -0.025 | current |
| F2 | 0.70–1.12 | **0.55** | -0.025 | current |
| F3 | 0.70–1.12 | 0.45 | **-0.050** | current |
| F4 | 0.70–1.12 | 0.45 | -0.025 | require at least one valid sparse/aligned rewrite |

Thresholds are inclusive; the length lower and upper bounds are tested
separately. Hard gates for recovered/invalid/empty windows, empty or
incumbent-equal hypotheses, nonfinite baseline and per-view evidence, and
valid Romaji segmentation stay unchanged. The F4 timing probe is a
**stricter**, not relaxed, generation eligibility guard: use the existing
sparse/aligned rewrite algorithms unchanged, requiring at least one
locally valid rewrite (positive monotonic intervals, original bounds,
correct segment index and concatenated normalized units). No permission
to violate timing invariants; all final results must pass the existing
full-pipeline verification. Timing eligibility is also tabulated for F0
survivors separately by mode.

## Fixed-candidate materialization and parity

Re-extract acoustic evidence for the original validation rows once using the
#39 runner; reproduce the complete saved E2 trace, including its selected
mode-none design, for each song. For every nonempty, non-incumbent candidate
from that trace, materialize the full evidence once: length ratio, normalized
edit distance, exact independent CTC support per view, Viterbi probability,
segmentation and possible aligned/sparse timing eligibility. This is necessary
because the original pipeline does not compute later quantities after an
early rejection. Candidate IDs and normalized candidate text are never added
or regenerated in a variant; reconstruct the exact existing integer-tuple
set iteration and stable ranking to preserve tie precedence. Filter the
same fully materialized candidates with only the designated rule changed.
F0 must reproduce candidate reasons, ranks, complete proposals, selected
mode-none oracle and historical selected whole-song validation counts.

The incumbent fallback is always present in the oracle and unchanged
selection can retain it. No reference text, label, matching ID, oracle
edit, or validation outcome enters full evidence materialization,
candidate filtering, text ranking, or rewrite. Reference information is
only used after materialization and design for offline fixed matching/
scoring and validation diagnostic calibration. Search remains E2.
Each variant must preserve generated minima and all match identities:
131 matched phrases, 3,773 reference characters, 92 erroneous incumbents,
482 original edits per arm. No pooling across arms.

## Applied diagnostics

Three fixed existing downstream configurations (no tuning):
- Historical selected mode none, Control radius 3 / Expanded radius 2.
- Historical sparse diagnostic configuration index 3.
- Historical aligned diagnostic configuration index 6.

The active configurations are **diagnostics**, not chosen alternatives to
the historical selected mode. Their design thresholds and ordering stay
unchanged. A newly surviving proposal may still fail the design thresholds
or timing, and no change is not evidence of rewrite precision. Their
baseline is E2/F0 under that same active configuration, not the selected
mode-none result. Report full metrics/gates for all three independently.

For CHECK/unchecked measurement, reconstruct the historical leave-one-song-out
validation calibration algorithm at threshold .32, fit only F0 outcomes of
the other eleven validation songs for each mode and held-out song, and
freeze those fold models across every filter variant. This procedure **uses
validation labels** in the other-song diagnostic calibration; it is
not training a production model and no label from a held-out validation
song enters its own calibration fit. It is never an input to candidate
generation, filtering, ranking or model selection/promotion, and the
entire development validation cohort cannot be treated as untouched test
data. Do not fit/reselect on each variant, change CHECK threshold or claim
active safety merely because mode none rewrites no text.

## Measurements and decision

- All live windows: total candidates, baseline/surviving IDs, recovered
  candidates, newly rejected, formerly first-failed candidates that pass
  the varied rule and later rejection reason; legal sparse/aligned/neither
  timing eligibility.
- Fixed matched subset: generated/surviving oracle CER, exact corrective
  recall, first rejected exact reasons, exact rescued/newly rejected,
  net surviving edits and paired phrase/song variation. Short-phrase
  stratum is incumbent normalized length <=10 characters; report its
  separate matched/error/reference-character denominators, absolute edits
  and exact hits.
- Each fixed mode: actual changed, improved, harmed, exact corrections,
  correct-incumbent harm and precision (undefined when no changes), plus
  F0-relative actual damage to a previously correct phrase. Whole-song
  counts/rates are from the complete validation cohort, separate from
  matched oracle. Report CER, CHECK, joint onset, severe unchecked and
  unchecked-miss rate, original stable candidate eligibility, and
  non-regression vs F0 for that same mode.

An isolated rule is eligible for development follow-up only when it
improves surviving oracle edits or exact corrective recall, at least one
fixed active mode has positive net actual paired savings, and both fixed
active modes pass all five non-regression gates vs their own F0 and show
no newly damaged F0-exact matched line, no gross paired harm and no
increase in correct-incumbent harm. No threshold choice from test.
Potential oracle gain without an applied gain is recorded as oracle-only;
that can support a scoped #41 fixed-candidate diagnostic but is not grounds
for changing production filters. Prefer retaining existing thresholds
if none qualify consistently across the arms. F4 may demonstrate why
apparently useful text cannot be legally timed; a surviving-oracle
regression is not eligible. The historical stable V3 + Timing V2 pipeline
remains unchanged, independent of any diagnostic outcome.

## Reproduction

Run sequentially on RTX CUDA in the repository workspace:

~~~powershell
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_filter_benchmark --arm control
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_filter_benchmark --arm expanded
~~~

Requires 4 GiB free CUDA memory before model load; protects ComputeLock.
Each arm is an exclusive new private destination
`outputs/training-v4/phase1-filters/{control,expanded}`. The protocol file
records baseline source/artifact receipts, exact policies, mode configs,
hardware, seed 931 and calibration method before inference. Output
`aggregate.json` contains only aggregate counts and parity checks.
`private.json` contains song/phrase candidate traces and reference-derived
rows, must remain strictly in the local workspace. No raw private trace,
IDs, lyrics, model weights or acoustic features may be published.
All output writes are fresh; preserve incomplete evidence on failure
and diagnose parity without rerunning by score.

The accompanying unit suite is synthetic only and refuses test CLI input.
The English result report is produced after authorized real runs.

## Measured outcome

Both arms passed E2/F0 parity; no isolated change qualified. Retain F0.
See [final report](V4_FILTER_BENCHMARK_REPORT.md).
