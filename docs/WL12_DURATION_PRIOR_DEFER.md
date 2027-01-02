# WL12 duration prior - DEFER (#190)

**Disposition: DEFER / RETAIN STABLE.** Issue #190 has an explicit negative
control and insufficient measured eligible support. The diagnostic and
gate assessment are complete; uniform/installed/context prior real
comparison, optimization and release remain UNRUN. Keep the existing
installed duration component, stable fusion default and Timing V2 fallback.
No new candidate code, fit, threshold, weight or serving change.

## Receipt and scope

Reviewed #190, closed negative-control issue #133 and Phase B PR #216
aggregate head `be518bb257357eac24a8310c1039cb221d745fac`.
Baseline execution source
`26d5d514f5424f49908262b603532301ca459085`, aggregate SHA-256
`9ba9ca0d17534253092a7459d69dba6048a4b4d7cca33df361bf6619d7864398`.
This defer review uses repository source
`9819d0dd4147902dc61ffdbd9635a7fa55582131`. Refer to
[WL06/WL07](WL06_WL07_MEASURED_RECEIPT.md),
[WL08/WL09](WL08_WL09_BASELINE_RECEIPT.md) and
[WL10](WL10_RESOURCE_RECEIPT.md) for exact measured denominators and limits.

The only permitted historical annotation baseline sampled 5 recordings /
5 families admitted through WL02; 102 candidates were excluded from
historical timed-train input. Exposure to the deployed artifact is unknown.
The full reference set per arm is 159 lines, 2688 units including 137 rests.
Although all 15 runner attempts completed, only 2/5 in each arm were
valid/integrity-pass; 9/15 were invalid timing/annotation scoring attempts.
No raw audio, lyrics, prediction payloads, private records, weights or
frozen-test data accessed in this review. No actual inference, fitting,
candidate experiments, expansion, owner correction or network activity.

## Descriptive duration hypothesis and absent safety labels

| Phase B measure | Default | Fusion off / controlled unavailable (each) |
|---|---:|---:|
| Units matched / all references | 938/2688 | 937/2688 |
| Units outside Joint50 or unmatched | 2267/2688 | 2282/2688 |
| Unit Joint50 / all references | 421/2688 | 406/2688 |
| Unit Joint100 / all references | 790/2688 | 738/2688 |
| Duration-error descriptor / matched units | 228/938 | 293/937 |
| Primary duration distortion / all units | 65/2688 | 90/2688 |
| Signed unit duration residual mean / median / p90 (ms) | 21.59 / 10 / 80 | 24.11 / 0 / 120 |
| Matched annotation rests / all rests | 11/137 | 10/137 |

This is WL08 descriptive ranking #2, not selection of a viable duration
candidate. Signed duration equals predicted end minus start minus
annotated duration; it is not an acoustic release estimate. Descriptors
overlap onset/shift/endpoint descriptors; only mutually exclusive primary
causes may be added. The 1750 default (1751 control) unmatched units are
still explicit reference misses, not duration targets. No matching by
nearest-time, reference-informed input or imputed durations.

A critical missing safety stratum: 82 annotation units have duration
>=100 cs, and only 33 match in each arm. An annotation lasting at least
one second is not proof of a sustained vowel or held-final acoustic
event. All 2688 units have unknown sustain labels, with zero verified
held and zero verified non-held support; all line/unit tempo labels are
unknown. Only 2 valid paired families, below WL08 minimum of 3 families
and 10 references per supported stratum. It is impossible to establish
nonharm to held endings or short ordinary units from these annotations.
The fixed-boundary labeled allocation experiment has not been run on
real inputs; true phrase bounds must never leak into complete-generation
inputs.

Default lower CHECK (27/74 vs 53/74) comes with more severe unchecked
lines (38 vs 20), and 115/613 vs 49/258 unchecked misses. Actual human
correction operations/time are unavailable; resource gate is unavailable
beyond process-cold seam wall measurements. Failed integrity, absent
independent timing/held labels and inadequate paired support bar Phase C.
No assumption that low matched-only error generalizes. The approved
historical reference is a diagnostic, not a training authorization or
independent held-out score.

## Reusable isolated control and rejected synthetic prior (#133)

[KA04 fixed duration](KA04_FIXED_DURATION.md) already inventories the
existing duration-1 short-span density prior and Timing V2 semi-Markov
allocation (minimum four 20 ms frames = 8 cs, flat prefix-max tail from
10 frames). Production fusion config in the source is onset/offset mix
0.75, onset scale 1.6, duration weight 4 and lexical weight 0, with
declared installed binding and safe missing/incompatible fallback.
No file-level checkpoint reading or rehashing in this review.

The existing pure isolated allocator is disabled by default and retains
an unchanged-source fixed-span control, uniform diagnostic and a bounded
context research candidate. The unchanged source control represents
synthetic source timing, **not the learned production prior**. It reserves
explicit positive rests and implicit positive lead/internal/trailing gaps,
partitions spoken runs at locks, conserves each run's exact integer
centisecond budget, applies 8 cs minimum sung duration, fails atomically
on infeasible bounds, preserves IDs/text/order/locks and does not alter
CHECK or infer sustained notes from phonetic class. Uniform largest
remainder uses deterministic source order ties; context has bounded
per-unit duration change and capacity. A bound on each unit's duration
does not prove a bound on accumulated endpoint drift. Do not add a
post-outcome cap or combine this unpromoted context prior with another
candidate.

Archived synthetic-only comparison (not rerun): 17 families, 18 lines,
47 units (45 spoken, 2 rests); 6 eligible synthetic KA02 timing examples
and 12 hand-authored challenge recordings. All arm line metrics tie
18/18 because true phrase boundaries were fixed for the diagnostic.
No actual installed model, acoustic measure or complete generation was
used.

| Archive measure | Synthetic current | Uniform | Context |
|---|---:|---:|---:|
| Unit Joint50 / 47 | 29 | 31 | 41 |
| Unit Joint100 / 47 | 45 | 33 | 45 |
| Unit duration error q50/q90 ms | 50/100 | 10/200 | 30/70 |
| Held-final duration error q50/q90 ms (n=2 units) | 150/150 | 450/450 | 210/210 |
| Severe unchecked lines | 0 | 6 | 0 |
| Unchecked misses / 39 | 0 | 12 | 0 |
| Abstentions (exact source retained) | N/A (unchanged control) | 2 | 3 |
| Feasible constrained lines / 18 | control | 16 | 15 |
| Explicit rest preserved / 2 | 2 | 2 | 2 |
| k / kf export checks (combined) | 36/36 | 36/36 | 36/36 |

The context candidate's overall Joint50 gain of 12/47 came from the
synthetic KA02 subset; on the 35 challenge units Joint50 and Joint100
were unchanged at 29/35 and 33/35. Held-final subgroup worsened by
60 ms (150 to 210) and nasal/vowel-initial tails regressed; small counts
do not remove the negative safety signal. Uniform lower median hides
worse p90, Joint100 and unchecked severe errors. A fixed-span diagnostic
gain cannot justify complete-generation promotion. Prior KA09 comparison
retains stable: no actual old-skill parity, independent acoustic target or
full pipeline resource evidence. Neither prior control is a new candidate
authorized by #190.

## Verified mechanics, no duplicate experiment

Reused existing pure allocation/export tests, no new candidate needed.
17 selected KA04 tests passed: default identity, integer remainder ties
and capacities, context-bound metadata, explicit rests/implicit gaps,
locked partitions, infeasible bounds and minimum, no borrowing across
locked short runs, whole-line atomicity, invalid identity/text/anchor/time,
repeated unit identity, installed-prior *source* constants, exact k/kf
golden and whitespace rest export, target-reference independence. Shared
KA09 final-disposition and WL08 attribution tests also passed. These
tests use invented data and check guardrails; no whole synthetic
experiment, actual baseline or learned-prior run repeated.

## Reopen criteria, future protocol only

1. Carry forward WL06 integrity failures and unchanged scoring cohort;
   diagnose only under separate authorization with target-blind rules
   preserved. No replacing failed recordings with better fits. Obtain a
   newly justified registration, not a retry selected after seeing scores.
2. Secure owner-authorized, independently verified timing evidence on
   allowed development families, exact recording/track/clock, independently
   judged held vs ordinary releases and verified timing labels. Require
   valid non-sparse paired support under WL08 plus a dedicated held-final
   harm gate. Do not infer hold from long annotation duration. No new
   mappings, data copies, train fit or frozen scoring without explicit
   approval; unchanged 108 train / 104 groups, 12 validation, 12 frozen.
3. Preregister an isolated duration-only change with fixed boundaries,
   segmentation and exact duration budget; leave onset and sustain
   interventions off. Compare uniform, installed prior and one bounded
   context prior on identical allowed development input, with exact
   configuration/weights/code receipts, deterministic tie rule and
   temporal/compute limits. Use genuinely supplied locks at inference;
   reference phrase bounds only in an explicitly labeled diagnostic
   comparison, never complete-generation inputs.
4. Retain explicit rests/implicit silence, minimum audible duration,
   positive non-overlapping monotonic spans, exact centisecond sums in
   exported k/kf, locked endpoints, unchanged textual order, deterministic
   allocation, and exact original output for disabled/infeasible cases.
   Log failures and abstentions; do not relax constraints for apparent
   accuracy.
5. Compare diagnostic allocation separately from end-to-end generation.
   Under the original WL07-WL10 rules, report exact full-reference
   Joint50/100 and counts, family-balanced duration absolute MAE/p90,
   matched support, ordinary/held-final harm and paired end drift,
   correction effort and resource budgets. No candidate gains compensate
   for missed references, failed integrity, held harm or absent support.
   Fit under separately authorized protocol only; release requires all
   gates.

## Acceptance and handoff

| #190 acceptance | Current disposition |
|---|---|
| Reconcile export budgets, preserve positive spans/text/locks and disabled path | Existing synthetic guardrails pass; measured candidate UNRUN |
| Exact supports and held-final harm, distinct diagnostic and generation | HOLD: archived negative held-final result, no real held/ordinary evidence, only 2 valid paired families |
| Stable control handed to WL13/WL14 without replacing installed weights | Delivered: retain installed default and unchanged-source synthetic fixed-span mechanics as isolated control; no unpromoted context candidate |

WL13 sustain/release and WL14 pause analysis must use the installed
stable serving path/fallback as the comparator and the existing fixed
allocation guardrails unchanged. The synthetic context candidate must
not be imported, retuned, or composed into either task. WL20/WL21 receive
the explicit DEFER and missing prerequisites; no learned-prior
replacement, fitted artifact, or release eligibility.

### Reproduction (selected synthetic checks only)

In guarded workspace Python (deliberately excluding the whole prior
experiment and any worker):

```powershell
python -B -m unittest -v `
tests.test_ka04_duration.AllocationTests.test_disabled_by_default_exact_and_current_control `
tests.test_ka04_duration.AllocationTests.test_uniform_exact_largest_remainder_tie `
tests.test_ka04_duration.AllocationTests.test_capacity_constrained_exact_rounding `
tests.test_ka04_duration.AllocationTests.test_context_bounded_feasible_and_preserves_all_metadata `
tests.test_ka04_duration.AllocationTests.test_explicit_rest_reserved_exact_first `
tests.test_ka04_duration.AllocationTests.test_implicit_gaps_reserved_leading_internal_trailing `
tests.test_ka04_duration.AllocationTests.test_locked_boundaries_partition_runs `
tests.test_ka04_duration.AllocationTests.test_infeasible_minimum_keeps_source `
tests.test_ka04_duration.AllocationTests.test_context_bound_infeasible_even_when_uniform_feasible `
tests.test_ka04_duration.AllocationTests.test_locked_short_run_cannot_borrow_from_next_run `
tests.test_ka04_duration.AllocationTests.test_whole_line_atomic_when_later_run_impossible `
tests.test_ka04_duration.AllocationTests.test_invalid_identity_text_rest_anchor_and_boolean_times `
tests.test_ka04_duration.AllocationTests.test_repeated_units_keep_ids_text_and_order `
tests.test_ka04_duration.AllocationTests.test_existing_prior_source_constants_inventory `
tests.test_ka04_duration.ExportTests.test_golden_k_and_kf_with_gap_and_rest `
tests.test_ka04_duration.ExportTests.test_whitespace_rest_export_preserves_space_and_time `
tests.test_ka04_duration.ExperimentTests.test_reference_mutation_does_not_change_allocator_output `
tests.test_ka09_final_disposition `
tests.test_wl08_attribution
```

33/33 selected checks passed (17 KA04 + 10 KA09 + 6 WL08), as part of the
combined 38-check WL11/WL12 run. These are local source-level checks.
The integration PR/CI receipt must be attached after actual remote
checks; no remote pass asserted here.
