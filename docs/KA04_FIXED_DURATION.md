# KA04: Fixed-boundary syllable duration allocation (#133)

**Decision:** implement a local synthetic-only allocation control and one
bounded candidate; **do not promote**. KA03, KA05 and KA06 are off in this
comparison. No actual acoustic measurement, model/weight read, corpus
access, fitting, frozen-test score, transfer or serving change occurred.
Timing V2, the installed Singing V3 weights and current With Lyrics
default/fallback are unchanged.

## Preregistration and current-prior inventory

The allocator, fixed challenge fixtures and experiment were committed
before any run at `64db59eefcbd4a87f7085bff84852f0c1107bc10`, based on
`0203f55eb258e1bdc0bb14ce173e274dc478ebdd`. The reporting-only follow-up
adds all-unit/spoken-only aggregates and explicitly unavailable zero
class support; no weights, fixture timings, bounds or variants changed
after the outcome.

KA04 rules canonical SHA-256:
`e064e954ca6f26673ea4bdeb2a09956a5649634fe47cab774eed5e354532c049`.

KA09 locked rules canonical SHA-256:
`ac3cacbd94716b3dcc2af6571a0d3859668ea38c6175e98fbfc94ef80208932e`.

The source implementation of the existing supplied-lyrics prior is
documented in [DURATION.md](DURATION.md) and
[MANUAL_TIMING.md](MANUAL_TIMING.md). Inventory **code only**:

| Component | Existing behavior |
|---|---|
| duration.py / duration-1 | Smoothed short-span densities by line position, vowel and initial-consonant presence, sparse classes shrunk to position parent |
| align.py / duration_max | Exact semi-Markov update; four 20ms minimum frames (8 cs); explicit penalties at 4..9 frames, flat prefix-max tail ≥10 frames (200 ms) |
| manual_fusion.py / apply_installed | Exact declared timing/duration/onset checkpoint bindings; missing/incompatible assets fallback to Timing V2 |
| DEPLOYED_CONFIG | Onset/offset mix .75, onset scale 1.6, duration weight 4, lexical weight 0 |
| within_lines | Anchored timing constrains line windows; existing acoustic DP is not this fixed-span allocator |

The optional prior weight file is **not opened or rehashed**. The
focused test verifies MIN_FRAMES, PLATEAU, config values and Prior
behavior using an invented six-bin table, not model inference. Previous
recognition and manual-fusion evaluations are historical, not a new
With Lyrics benchmark.

## Fixed input/output contract

Pure module `aegisub_ai.v2.ka04_duration`:

~~~python
receipt = allocate_line(line, mode="context")    # explicit synthetic use
# default mode="off": exact unchanged input, disabled
result = receipt["line"]                        # unchanged on abstention
~~~

The synthetic line follows
[KA09](KA09_REGRESSION_PROTOCOL.md): exact ordered source IDs and unit
text/rests, integer centisecond start/end, optional exact locked start/end
at line or unit, and existing review metadata. A line must have at least
one spoken unit. Positive, ordered, nonoverlapping units lie inside the
positive line span; all unit text concatenates to its exact source line.
Do not change IDs, text, lexical segmentation, explicit pipe cuts,
anchor metadata, review status, or absolute line Start/End.

Reserve every explicit positive rest at its exact source-clock interval.
Also reserve all original implicit positive leading/internal/trailing
gaps. This task does not discover, shrink or insert silence. Partition
adjacent spoken units into independent runs at explicit rests, implicit
gaps and locked unit starts/ends. Each run keeps its outer source
endpoints fixed. No borrowed duration across a fixed boundary.

A feasible run of N sung units requires at least 8N cs in its fixed
span, the existing four-frame minimum. Rest duration stays exact,
independent of this sung-unit minimum. Infeasible minimum, inconsistent
span/ID/text/anchor, bounded capacity failure or unsupported mode
abstains on the **whole line**, keeping exact source metadata and timings.
No hidden repair, no partial write. A pre-existing positive sub-minimum
unit in an infeasible source is visible as a retained source defect, not
a newly created unit or a successful minimum-duration result.

### Fixed arms

- **Off/current control:** exact input source allocation (off is the
  default). The current control represents supplied synthetic source
  timings; it is not a run of the installed learned prior.
- **Uniform diagnostic:** allocate the 8 cs minimum first, then equally
  apportion remaining integer cs within each run. Largest fractional
  remainder; ties by source unit ordinal. This is a control, not a second
  registered candidate.
- **Bounded context candidate:** use only current-unit duration, phonetic
  class, source-derived local tempo and final position.

Exact context constants fixed before measurement:

1. Tempo = integer median of current spoken unit durations, even median
   rounded half-up, clamped to 8..120 cs. No human label, reference
   duration, acoustic score or annotation enters the candidate.
2. Romaji text classes via existing `units.latin`: consonant+vowel
   adjustment 0%, vowel-initial +12%, isolated nasal n −12%, unknown
   neutral. Last spoken position adds +12%. The text-only class is
   not sustained-note evidence.
3. Scale adjustment by 1/2 for tempo ≤20 cs, 3/4 for tempo ≥60 cs,
   otherwise full; sign-symmetric integer rounding.
4. Desired weight = 75% current duration + 25% adjusted local tempo.
   Per-unit delta budget = max(4, min(20, floor(current duration / 4)))
   centiseconds; lower bound max(8, source−delta), upper max(8,
   source+delta). A sub-minimum source can reach the minimum only if
   the bounded run is feasible.
5. Allocate all lower bounds; exact rational shares of residual
   target weight above lower bounds; saturate capacities and recompute;
   floor remaining shares and distribute largest remainders in stable
   source order. Conserve every integer centisecond exactly.

The context bound is on **duration**, not a global accumulated boundary
displacement guarantee in arbitrarily long runs. A later measured
candidate would need an independently preregistered endpoint/harm check;
do not add a post-hoc cap to this experiment.

Verify every feasible output: same line/text/metadata, exact IDs/order and
locks, same explicit rests and implicit gaps, minimum positive sung span,
context capacity, nonoverlapping units. Sum unit durations **plus gaps**
equals line duration. The candidate does not modify CHECK confidence,
review reasons or thresholds. Audition and serving integration are
deliberately absent.

## Evidence: identical fixed synthetic inputs

Use fresh `ka02_fixtures.fixture_inputs()`, actual F5-backed
`build_unit_manifest`, and `read_task(...,"duration",...)`.
Six eligible duration correction examples from five recording families
are available, including two separate source rows in one repeated family.
The other 28 of 34 synthetic inputs are not duration examples and are not
silently converted. Compare exact before/after fixed timing, stable
source-unit IDs, verified source clock and conserved rests/gaps.
Source text comes separately from the supplied synthetic input fixture,
never from a timing-only correction scope or private feedback.

In addition, freeze 12 hand-authored challenge recordings for mechanics:
fast runs, infeasible short line, held final, repeat, explicit rest,
implicit gap, rounding tie, locked endpoints, bounded-infeasible min
repair, single unit, locked-short run, and whitespace rest.
These hypothetical reference timings are not real measured acoustic
truth or additional admitted labels. They are constructed once before
candidate outcomes, never passed to the allocator. A golden test
mutates a target without changing the source and proves output invariant.

Both controls and the one context candidate see **exactly the same**
source rows, fixed clocks and reference IDs. KA02 results and challenge
results are also reported separately. The combined total is 17 synthetic
recording families, 18 lines, 47 units (45 sung, 2 rests).
Nothing is inferred about real train/validation/frozen data, and
existing 108 verified train pairs/104 groups and exact holdouts remain
unchanged.

## Synthetic outcome

### Feasibility and export

| Metric | Current input | Uniform | Bounded context |
|---|---:|---:|---:|
| Lines evaluated (including abstentions) | 18 | 18 | 18 |
| Applied changed lines | — | 15 | 12 |
| Feasible unchanged lines | — | 1 | 3 |
| Abstained, exact source retained | — | 2 | 3 |
| Feasible lines meeting all constraints | — | 16 | 15 |
| Moved units | 0 | 37 | 28 |
| Maximum observed endpoint displacement (cs) | 0 | 30 | 7 |
| Explicit rests kept | 2/2 | 2/2 | 2/2 |
| Export checks (k and kf per line) | 36/36 | 36/36 | 36/36 |

Uniform abstains on two minimum-infeasible lines (short and locked-short).
Context abstains on both and the bounded-infeasible line. It does not
relax capacities after observing the uniform repair. Every feasible
output conserves duration, and every abstention is unchanged source;
no negative/overlapping/zero sung unit, lost lyric, moved anchor,
changed explicit rest or implicit gap is introduced.

The actual backend ASS renderer is invoked in memory for both modes.
All 108 tag/line checks have positive durations and exactly conserve the
line span. Golden synthetic row (line 0:00:00.10–0:00:01.00, CHECK,
5cs lead, 20cs sung, 20cs explicit empty rest, 30cs sung, 15cs trail):

~~~ass
Dialogue: 0,0:00:00.10,0:00:01.00,Lyrics,CHECK,0,0,0,,{\k5}{\k20}ka{\k20}{\k30}na{\k15}
Dialogue: 0,0:00:00.10,0:00:01.00,Lyrics,CHECK,0,0,0,,{\k5}{\kf20}ka{\kf20}{\kf30}na{\k15}
~~~

Implicit gaps use empty k tags in either mode; explicit empty/whitespace
rest participates in the chosen k/kf timing, matching current export
semantics. No ASS or media files committed.

### Exact KA09 timing metrics

Reference line/unit denominators are identical; all 18 lines and 47 units
matched in every arm, zero extras/unmatched/identity changes.
Line Start, End and joint hits at both ±50 and ±100 ms are 18/18 in all
arms (both endpoint q50/q90 = 0 ms); line-level accuracy cannot tell
whether internal durations improved.

| Unit metric (47 refs) | Current | Uniform | Context |
|---|---:|---:|---:|
| Start ±50ms | 38 | 39 | 44 |
| End ±50ms | 38 | 39 | 44 |
| Joint ±50ms | 29 | 31 | 41 |
| Start ±100ms | 46 | 40 | 46 |
| End ±100ms | 46 | 40 | 46 |
| Joint ±100ms | 45 | 33 | 45 |
| Duration absolute error q50 / q90 (ms) | 50 / 100 | 10 / 200 | 30 / 70 |
| Spoken-only duration q50 / q90 (45 units) | 50 / 100 | 20 / 200 | 30 / 70 |
| Onset absolute error q50 / q90 (ms) | 0 / 100 | 0 / 200 | 0 / 40 |
| End absolute error q50 / q90 (ms) | 0 / 100 | 0 / 200 | 0 / 40 |

Duration error is the absolute difference of unit lengths, **not**
onset or end error. Matched error support is 47 per endpoint; q50/q90
linearly interpolated on exact integer ms, as #131.

| Workload metric | Current | Uniform | Context |
|---|---:|---:|---:|
| CHECK / predicted lines | 4/18 | 4/18 | 4/18 |
| Review units / predicted units | 8/47 | 8/47 | 8/47 |
| Flagged duration (cs) | 211 | 211 | 211 |
| Severe unchecked lines | 0 | 6 | 0 |
| Unchecked miss / unchecked units | 0/39 | 12/39 | 0/39 |

All flags are **declared synthetic source review flags**, preserved in
every arm. No recalibration or real manual-review time measured. Uniform
lower median hides major timing and safety regressions. Context improves
one toy metric but no actual review workload reduction.

### Per-class and position duration error

q50 / q90 in milliseconds, identical support across arms.

| Unit class | n | Current | Uniform | Context |
|---|---:|---:|---:|---:|
| Consonant+vowel | 37 | 50 / 100 | 20 / 200 | 30 / 52 |
| Nasal n | 2 | 10 / 18 | 30 / 46 | 15 / 27 |
| Vowel-initial | 6 | 35 / 125 | 25 / 265 | 35 / 145 |
| Explicit rest | 2 | 0 / 0 | 0 / 0 | 0 / 0 |
| Unknown | 0 | N/A | N/A | N/A |
| Internal sung position | 27 | 40 / 100 | 10 / 200 | 30 / 52 |
| Final sung position | 18 | 60 / 100 | 40 / 200 | 30 / 73 |

All per-class onset/end q50/q90 and inclusive joint hit counts are present
in the aggregate runner output. Context does **not** uniformly improve
duration: nasal and vowel-initial P90 regressions, very sparse support.

### Challenge and KA02 evidence remain separate

| Scenario / cohort | Units | Current duration q50/q90 | Uniform | Context |
|---|---:|---:|---:|---:|
| Fast | 4 | 5/10 | 5/10 | 5/10 |
| Short infeasible | 2 | 0/0 | 0/0 (abstain) | 0/0 (abstain) |
| Held final | 2 | **150/150** | **450/450** | **210/210** |
| Repeated | 3 | 10/18 | 10/18 | 10/10 |
| Explicit silence | 4 | 50/100 | 40/80 | 40/80 |
| Implicit silence | 4 | 50/50 | 30/30 | 40/40 |
| Rounding tie | 3 | 10/10 | 0/0 | 10/10 |
| Locked endpoints | 4 | 30/40 | 30/50 | 30/30 |
| Bounded infeasible | 2 | 70/70 | 0/0 | 70/70 (abstain) |
| Single unit | 1 | 0/0 | 0/0 | 0/0 |
| Locked-short | 2 | 0/0 | 0/0 (abstain) | 0/0 (abstain) |
| Whitespace rest | 4 | 25/50 | 0/0 | 20/40 |
| **12 challenge recordings total** | 35 | 10/88 | 0/68 | 10/76 |
| **KA02 duration view** | 12 | 100/100 | 200/200 | 30/30 |

Challenge-only joint ±50/100 ms: current 29/35 and 33/35, uniform
31/35 and 33/35, context **29/35 and 33/35 unchanged**. KA02 subset
joint ±50/100 ms: current 0/12 and 12/12, uniform 0/12 and 0/12,
context 12/12 and 12/12. Thus the aggregate context ±50 ms gain is
entirely due to the repeated KA02 synthetic pattern, not the challenge
set (held-final timing worsens). This is a negative generalization
signal, not a reason to tune the candidate after seeing results.

## KA09 decision and next handoff

Run #131's existing exact scorer on one registered **toy fixture
comparison**, unchanged synthetic current source vs the context
candidate only. Uniform is separately descriptive. The toy registry
pins the exact fixture input/reference digests, synthetic split, synthetic
no-weights model metadata, off fusion in this fixture, and candidate
implementation commit. It does **not** assert actual KA01 default worker
inference. The full KA01 comparator audit is still blocked by the
unsupported Japanese explicit pipe case and unavailable actual acoustic
evidence. No actual validation/frozen score is performed.

All 12 line/unit hit rates, matched endpoint q50/q90, family joint100,
CHECK/workload/unchecked metrics pass toy non-regression; context meets
the meaningful joint50 gate only. Paired unit joint50 families: 5 better,
12 same, 0 worse (macro +500/17 pp); joint100 all 17 same. But full
pipeline runtime support is unavailable, old-skill independent paired
suite receipts unavailable, actual comparator blocked. The toy scorer's
strict structural/evidence gate is also false due to missing runtime
receipts, despite the independent allocation structural checks passing.
Synthetic fixture declares fusion off (zero fallback receipts), **not**
real default fallback rate. Result: protocol_pass false,
eligible_for_owner_review false, release retain_stable.

**NO-GO for deployment or real fitting.** Keep unchanged-source
fixed-line control and the bounds/gap/rest helpers as an isolated
experimental contract for #138 (sustain-only), #136 (pause-only) and
future authorized comparison. Do not combine the unpromoted context
candidate with KA05 or KA06. The held-final harm, very limited synthetic
class/family support, lack of audio and no real comparator make acoustic
evidence essential before considering a duration model. KA05 must
separately identify held vowels vs repeated attack/silence without
inferring sustain from length alone; KA06 must not consume explicit
rests/gaps. No change to the existing prior or production Review rules.

Provide this disposition to #131 final evaluation and #114. A
separately owner-authorized, independently verified real benchmark,
compatible duration feature/evidence receipts and valid old-skill
regression suite are prerequisites for fitting or release.

## Reproduce locally (synthetic only)

~~~powershell
.\workspace.bat --cuda -- -m unittest discover -s tests -p test_ka04_duration.py -v
.\workspace.bat -- -m aegisub_ai.v2.ka04_experiment --candidate-commit 64db59eefcbd4a87f7085bff84852f0c1107bc10
~~~

The experiment takes only candidate source commit metadata, no source
path/audio/dataset/model arguments. Output is aggregate synthetic counts,
exact errors and dispositions; no lyric rows or source IDs. Run after
the separately pre-registered source implementation, not candidate tuning.
27 focused tests pass, including actual KA02 task recheck, all fixed
constraints, integer apportioning, exact export, reference-independent
input, negative subgroup/abstention accounting and blocked KA09 decision.
See [ADR 0068](adr/0068-fixed-boundary-duration-allocation.md).
