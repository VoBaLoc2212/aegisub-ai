## 1. Executive summary and linked issue

Closes #<!-- issue number -->

- Objective and background:
- Outcome (what changed and what did not):

## 2. Scope, constraints and non-goals

- In scope:
- Out of scope:
- Compatibility, privacy and data boundaries:

## 3. Technical implementation

Explain the architecture or algorithm, affected components/files, important
decisions and why. Link the detailed docs/ADR. Include an explicit
before/after behavior comparison when applicable.

## 4. Measured results and methodology

| Metric / evidence | Before | After | Interpretation |
|---|---|---|---|
| | | | |

State the actual data split, sample counts, seed, compute budget and
selection criteria for model experiments. Distinguish train, validation and
test. For non-model work, report reproducible functional evidence instead.
Do not invent measurements or present unrun benchmarks as results.

## 5. Files and artifacts

- Changed source/components:
- Documentation and ADR:
- Local/private artifacts (aggregate evidence only; never commit raw
  source media, ASS lyrics, datasets, caches, tokens or model weights):

## 6. Verification and required checks

- [ ] Local tests: exact commands, pass/fail counts and limitations
- [ ] Relevant entry-point/smoke checks
- [ ] ADR/privacy checks
- [ ] GitHub Windows CI (record actual run/head)
- [ ] GitHub Ubuntu CI (record actual run/head)
- [ ] GitHub ADR check (record actual run/head)

Update this report with verified CI outcomes before merging. Do not check
boxes before the respective evidence exists.

## 7. Limitations, risks and release decision

Explain remaining work, regressions/known failures, model quality gates,
rollback/compatibility and whether any deployment or release is authorized.

## 8. Follow-up plan

List specific Workboard tasks, dependencies and the next validation
hypothesis or acceptance criterion. State if the loop is blocked or paused.
