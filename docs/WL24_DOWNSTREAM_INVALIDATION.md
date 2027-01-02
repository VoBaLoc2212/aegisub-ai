# WL24 downstream invalidation checkpoint (#212)

Roadmap #177 · Singing V5.1 · Phase D · P0

**Draft synthetic receipt, 2027-01-02 04:44 UTC.** This is the second
checkpoint, separate from the [preflight](WL24_CONSENT_LIFECYCLE.md).
Executed against isolated #196 and #194 development files; **repeat on
the integrated #196 head before finalizing #212, and repeat the cross-check
when #194 lands.** This draft does not establish a current operational
authorization, an owner pilot, training eligibility or a release.

## Dependencies and reproducibility boundary

| Dependency | Exact tested draft identity |
|---|---|
| #209 browser adapter PR #217 | Commit `3eb8d82cf08ad5abc5d615f9ff17065cd95db753` (preflight recheck 04:43 UTC: 8/8 Node, 7/7 Chrome) |
| #196 candidate admission module | Git blob `b3ef253100a576fd855726afc849475c3431ee75` |
| #196 candidate admission test fixture | Git blob `dc4d0ea58be36026b5b7bdf066fd00875855c804` |
| #194 candidate gate module | Git blob `a26726b968582f074791a30592b299370a5014a7` |
| #194 gate test fixture | Git blob `9e0e24a1791da97f7acda1cbeeb5127b12069d1a` |

The four Git blob identities identify synthetic development source bytes,
not private data or model receipts. The final #212 PR must provide exact
integrated head, CI/ADR links and updated counts; do not infer that from this
draft. #194 deliberately follows downstream #212, so two gate cross-check
tests explicitly skip while #194 module is absent. If it exists, import or
assertion failure is a test failure, not a skip.

## Exact membership pin for legacy proposal ledger (#128)

The existing #128 controller verifies the F5 manifest and F6 plan before
its synthetic mock review, but WL18 has an additional confirmation expiry
and revocation authority. An unchanged F5 manifest alone is insufficient
to establish current WL18 membership.

The synthetic-only `DryRunLedger.consider(..., wl18=...)` and
`review(..., wl18=..., executor=MockExecutor())` interfaces now accept
an explicit context with exactly `previous` (WL18 snapshot),
`observations`, and `confirmations`. They recheck through
`wl18_admission.recheck_before_use` using the very same F5 submissions,
authority, and current clock as the existing ledger checks. The pin must
match current receipt, legacy manifest receipt, task, exact target, label,
family, contributor and split assignments. Equal row counts are not enough.

A bound proposal stores only a WL18 receipt digest, not raw confirmation
payloads. The digest must match a freshly rebuilt membership at each
consider/review and after the mock review, before receipt commit. Missing,
invalid, expired, revoked, corrupted, or mismatched input cancels the
bound proposal. A stale or omitted binding cannot fall back to the
unbound legacy interface. A canceled row cannot be resurrected by replay
of its old snapshot or by restoring a synthetic confirmation flag.
Pre-existing unbound #128 behavior is unchanged; it is not an alternative
way to claim WL18 authorization.

There is still **no live receiver, proposal executor, scheduler, trainer,
or consumer**. This is an explicit synthetic ledger boundary, not an
automatic link between a browser withdrawal and a real training registry.
A future real deployment needs its own authenticated authoritative
confirmation/withdrawal ledger, exact lineage and atomic invalidation;
treat caller fixture dictionaries as mock inputs, not durable revocation
authority.

## Synthetic results

Use workspace-managed Python inside the integrated worktree:

```text
python -B -m unittest discover -s tests -p test_wl24_downstream.py -v
python -B -m unittest discover -s tests -p test_dry_run_proposals.py -v
```

| Scenario | Observed synthetic result |
|---|---|
| Cohort with 20 groups, 12/4/4 split | 20 timing membership rows; exact pin permits a pure mock proposal only |
| Revoke one WL18 confirmation, leave legacy F5 unchanged | 19 other rows retained, revoked candidate has zero membership; old exact snapshot stale, pending proposal canceled, zero mock executions |
| Expire all at exact clock boundary | 0 members / 0 permitted tasks; pending proposal canceled, zero mock executions |
| Withdraw linked F5 authority, replay confirmation | Single example with timing/acoustic rows falls from 2 to 0; prior snapshot remains stale |
| Prior snapshot corruption / equal-size plan mismatch / omitted binding | Bound proposal blocked or canceled, zero mock executions |
| Revocation during pure mock review | No review receipt committed; row canceled |
| Revocation after reviewed history | Historical mock receipt retained, state canceled; no executable work |
| #194 draft gate cross-check | Fresh exact snapshot permits mock-only check; revoked, expired, corrupt and mismatched current receipt all block with 0 mock checkpoints |

New focused suite: **9/9** passed with both drafts present
(7 core + 2 #194 cross-check). Legacy #128 suite: **16/16** passed.
#194 cross-check is intentionally skipped before its implementation lands,
not a claimed integrated result. Actual examples consumed, optimizer calls,
training runs, scores and executable proposals: **0**. No owner browser
data, media, lyric data, external transfer, frozen-test access or release.

## Logical deletion and remaining gates

A stale snapshot may survive as historical audit evidence but cannot
authorize a new operation. A reviewed mock receipt may survive after its
ledger row is canceled; active proposal count is zero. The synthetic
ledger stores its state transactionally; logical invalidation is not
forensic deletion. If a past fit existed, a separate lineage disposition
must mark affected weights and downstream uses; it must not silently
erase model history or assume retraining removes prior exposure.

The preflight legacy opt-out accessibility finding remains independent
and unresolved. Do not move to a live pilot on this draft or a passing
synthetic CI. Re-run on exact integrated #196 head and verify no stale
membership or executable proposals before #194. #198 must record both
dated WL24 receipts, integration references, skipped checks and absent
actual evidence.

### Checkpoint 2 — integrated #196, 2027-01-02 12:16 ICT

Rebased onto merged PR #221 (`5763e46611b1a00ada292976067233934d550cf4`).
The committed #196 module was used, not a copied draft. Exact integrated
synthetic core: 7 passed; 2 explicit skips because #194 has not landed.
All 16 existing #128 proposal checks passed. Withdrawal, expiry, corrupted
receipt, omitted binding, mismatched plan and replay cancelled bound mock
proposals before use; no actual proposal or fit was executed. #194 must
repeat both cross-checks after integrating its gate. The earlier #219
preflight's legacy opt-out finding remains unresolved and real pilot
remains blocked. No actual owner records, training, transmission or
frozen payloads were accessed.
