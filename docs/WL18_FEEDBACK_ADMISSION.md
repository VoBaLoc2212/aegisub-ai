# WL18 synthetic feedback admission and membership invalidation (#196)

**Decision: BLOCKED for actual use; synthetic contract complete.** No real
pilot, feedback ingestion, provider, model fitting, weights, frozen test,
or sender has been executed or authorized. This is a pure bounded helper.

## Authority and interface

The #209 acknowledgement is a receipt, not evidence of correctness. #211
produces review candidates and cannot authorize training. #196 joins each
screened candidate to a separate synthetic authority confirmation and invokes
the existing #105/#132 F5 admission checks on that exact correction. A
candidate needs a bound immutable source and edited revision, family, track,
source clock, independent contributor, current research purpose and expiry.
The scope digest must match the #211 family/track/source revision/span
contract; the target digest must match the exact timing geometry. Timing
corrections must match the confirmed F5 after-timing. Text requires a separately
confirmed F5 text correction and distinct authorized lyric reference; the
timing-only inbox itself contains no text labels. Acoustic tasks additionally
require the verified paired F5 acoustic receipt. Personal offsets remain local,
not general acoustic gold.

Call `build_manifest(observations, confirmations, submissions, authority, now)`
using the synthetic F5 authority and submissions. Observations have a source
and, for screened inbox observations, the exact #211 private candidate object.
Confirmations are supplied independently and keyed by the canonical candidate
digest; no automatic lookup or reconnection to private sources is attempted.
Opaque hashes in fixtures stand in for authority evidence, not real
signatures. The caller supplies current UTC integer seconds deterministically.
Only synthetic authority is accepted.

Results separate a private membership manifest and exclusion ledger from
public aggregate counts. Each observation has exactly one disposition per
task. Distinct source populations are never combined with historical WL01,
browser activity, legacy fixtures or unverified real data. F5 de-duplicates
target revisions across saves/imports; WL18 additionally resolves duplicate
screen bindings and conflicting label/evidence assignments. A protected or
unknown family, invalid scope, missing lineage, withdrawal or expiry admits
nothing. No private manifest is committed or published.

The versioned `wl18-eligibility-v1` envelope pins the manifest, family/split
digest, current revocation authority and earliest expiry. Its receipt digest
covers every field except itself. For #194/#212, call
`recheck_before_use(previous, observations, confirmations, submissions, authority, now)`
with fresh authority; changed membership, changed evidence, expiry or a
tampered manifest signals stale. A same-count membership swap is not valid.
It never grants execution. No executable #128 proposal may rely on a stale
eligibility receipt; withdrawal/expiry must invalidate any downstream pin.

## Readiness and results

Task-group counts use #107's exact split floors and isolate recording families
and contributors between fit, development and evaluation. Separate task counts
overlap and must never be summed. One owner cannot satisfy multi-contributor
isolation.

| Task | Required groups (fit/dev/evaluation) | Actual verified groups | Decision |
|---|---:|---:|---|
| Timing-only | 20 (12/4/4) | 0 | Blocked |
| Text-only | 20 (12/4/4) | 0 | Blocked |
| Acoustic timing | 40 (24/8/8) | 0 | Blocked |
| Acoustic text | 40 (24/8/8) | 0 | Blocked |

Synthetic tests cover exact candidate/confirmation binding, acoustic and
separate text reference, zero membership on withdrawal, expiry, protected
collision, missing proof or mismatched revisions/clocks/scope, duplicate
observations and receipt invalidation. One synthetic scenario demonstrates
40 fixture groups with separate contributors, then fails isolation when
reassigned to a single contributor; this is **simulated support**, not
measured model readiness. Reporting actual eligible examples as zero records
the absence of authorized real evaluation, not measured production quality.

Run from the workspace's approved environment:
`.\workspace.bat -- -B -m unittest tests.test_wl18_admission`

Ordinary editing is unchanged. Actual admission remains blocked pending
independent current authorization and evidence; no inferred consent.
