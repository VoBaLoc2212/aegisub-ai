# KA03: bounded monotonic onset placement

**Issue:** #134, Roadmap #96. **Decision:** retain stable, research mechanics
only. **Prerequisites:** KA01 (#130), KA02 (#132), KA09 protocol (#131).
KA02 exposes eight alignment examples (seven synthetic families) but
no authorization to fit or use real evidence. This intervention neither
consumes correction target times nor combines with KA04 duration.

## Method and exact path

The candidate is an isolated Python function in aegisub_ai/v2/ka03_alignment.py.
It is not imported by the production worker or Studio. Its enabled flag
defaults false and returns the original result unchanged. The harness
uses the actual KA01 API, worker, supplied lyrics normalization, real
alignment and ASS/result inspection, with mock decoder, model loader,
features and boundary detector. Default uses actual deployed fusion
dispatch with synthetic neutral duration table and supplied boundary
scores; fusion-disabled uses the unchanged Timing V2 path. The candidate
wraps the actual default result in the test only, using the identical
original onset frames. No recognizer/transcriber; all model-related
assets in the mock are placeholders. The detector receives the same
synthetic frame values as the base model, so agreement in these cases
is not a measurement of the real ensemble.

The predictor sees normalized rows, current baseline spans, acoustic
onset scores, centisecond duration, selected track, score track, and
genuine user-provided line anchors, never the timed reference.
Each word keeps its exact duration and ordered text; no segmentation,
rest creation, removal or renumbering. Search each original start plus
or minus 16 cs, in 2 cs increments with the original parity. Maximize
clipped onset score minus 0.10 per displaced cs; forbid overlap, crossing
recording/anchor limits, changing named track or nonmonotonic paths.
Global dynamic programming keeps only one best prefix per start,
ties favor less total displacement then earlier start. Constraints are
checked before applying the result; unsupported plain/rest-like or
invalid baseline spans return the original. Fixed line anchors remain
exact, unanchored line bounds follow the first/last word. Preserve
baseline CHECK/evidence reasons; only add reason codes, never
automatically clear CHECK. Re-render using the existing ASS renderer.

Cost: at most 17 states per unit, each testing at most 17 predecessor
states (O(U*17^2)); cap at 2,000 units and 65,534 frames. No expansion
of search or timing labels when evidence is weak. Out-of-track, invalid
or insufficient clocks, insufficient onset dynamic range, mismatched
baseline identity, incompatible anchors or infeasibility give an
explicit fallback reason. The existing aligner rejects conflicting
anchors and insufficient frames before the intervention. A narrow
bounded search deliberately cannot solve a repeated-chorus displacement
beyond 160ms, infer missing syllables, or change unit durations.

## Synthetic comparison

Six declared cases, three arms = 18 actual isolated synthetic API jobs.
All three arms yielded the same four scored cases (six lines, twelve
units), and the same two expected rejected inputs (overlapping anchors,
too few frames). No ASR, missing successful output, extra predictions,
or mismatched identities. The clipped case used explicit start 0/end
60cs and nondefault track 2; repeated chorus used track 1; long break
left over two seconds of gap. The weak case has no differentiated
onset peaks, triggers candidate fallback; the other three candidates
were feasible but made zero shifts. Synthetic acoustic cues are
independent literals, not generated from scorer reference spans; a test
mutates the references and asserts unchanged scores. The candidate
has a separate movement unit test with two independent onset peaks,
fixed durations, global order, retained CHECK and unchanged source.

| Metric (all three arms) | Lines (n=6) | Units (n=12) |
|---|---:|---:|
| Start within 50 ms | 4 | 9 |
| End within 50 ms | 4 | 10 |
| Joint within 50 ms | 3 | 7 |
| Start/end/joint within 100 ms (each) | 6 | 12 |
| Start median / P90 error ms | 30 / 70 | 30 / 60 |
| End median / P90 error ms | 20 / 60 | 20 / 56 |
| Unmatched refs / extra predictions | 0 / 0 | 0 / 0 |

One CHECK of six lines (16.67%), two reviewed units of twelve, 680ms
flagged time, zero severe unchecked errors and zero unchecked misses
across ten unchecked units in every arm. Drift by positional source
unit is in the generated receipt. For example the chorus early two
starts drift +60ms each, later starts +20/+40ms; the long break second
line starts -20/+20ms; weak onset first start -80ms. These errors are
not corrected by the candidate. Failure retention matters more than
a superficial synthetic score improvement.

Fusion fallback is 0/4 default, 0/4 disabled, 0/4 candidate (fusion
status is separately recorded); candidate intervention fallback 1/4
and applied 3/4 (no moves). Rejected inputs do not enter denominator.
One Windows synthetic run wall time for four successful jobs was
about 146-230ms/job default, 126-155ms/job fusion-off, 116-161ms/job
candidate. Includes mock API, filesystem, worker and export overhead;
not a throughput claim or deterministic value. Runtime may vary;
exact per-job sample is in local receipt.

KA09 registers the same four reference families and all six cases
before running the candidate. Default effective fusion is applied;
fusion-disabled separately scored per record. Candidate has one
registered intervention only. Actual score_recording and compare
return retain_stable / blocked: no meaningful gains, old skill suite
parity not supplied (do not fabricate pass; tests here cover the
candidate mechanics and KA01 export only). Runtime gate can vary
with machine load. The candidate revision receipt names the checkout
base; final PR identifies the code revision. A missing or unexpected
output is a scorer miss/structural block, not silently matched by time.

## Reproduction and handoff

From workspace checkout with dependencies provisioned, use
python -B -m aegisub_ai.v2.ka03_fixtures --output outputs/ka03-synthetic.json
and python -B -m unittest discover -s tests -p test_ka03_alignment.py -v.
Create the workspace-local outputs directory if necessary; the fixture
uses a private temporary directory inside outputs. No actual checkpoint,
real audio/video, user corrections, external transfers or frozen
evaluation. The local receipt has synthetic IDs, exact drift, per-case
output/rejection status, effective fusion, candidate fallback reason,
latency and the full registered comparison.

KA09 final decision must carry forward this negative/no-gain outcome.
No candidate rollout, fitting, retuning or next variant from these
scores. A future owner-authorized real comparison needs verified
independent acoustic evidence and recording-family split, complete
old-skill parity, calibrated fallback behavior and meaningful measured
timing gains. Same exact production Timing V2/fusion fallback and
legacy reopen/export remain unchanged.