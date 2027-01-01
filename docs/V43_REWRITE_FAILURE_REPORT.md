# Issue #64 — Fixed E2/F0 rewrite failure attribution

**Development diagnostic; no decoding policy change.** Preregistered by
[the V4.3 protocol](V43_DEVELOPMENT_PROTOCOL.md), protocol SHA-256
e16c469044c11ecf54edbf5671038209185fe2aa739eabeed73eba617923eec6.
Starting source base: 007b1041465612bd94fee5bb462907a0eabaf260.
Actual working source and input hashes are registered separately per arm
before either outcome is accessed.

## Motivation and fixed historical comparators

The #41 report established 507 live predicted phrases per arm, 131 fixed
one-to-one matches, 3,773 reference characters, 92 erroneous incumbents
and 482 incumbent edits. Existing E2/F0 candidate evidence is frozen.

| Historical quantity | Control100 | Expanded108 |
|---|---:|---:|
| F0 survivors (all live) | 1,395 | 1,416 |
| Legal in either mode (all live) | 285 | 309 |
| Sparse mapping failures (all live) | 1,111 | 1,107 |
| Surviving oracle minimum edits | 393 | 390 |
| Sparse legal oracle minimum edits | 475 | 475 |
| Sparse legal-to-surviving loss | 82 | 85 |
| Sparse eligible minimum edits | 482 | 482 |
| R0 selection gap | 0 | 0 |
| Exact legal sparse alternatives on erroneous matched phrases | 2 | 3 |

These are *historical* values to reproduce, not new #64 measurements.
They do not establish an acoustic error or imply that relaxing the
timing constraints is safe.

## Evidence and privacy boundary

Metadata inspection of existing #38, #39, #40 and #41 private records
found generation phrase extent, baseline normalized text, candidate units
and CTC spans, and #41 per-candidate coarse eligibility/legality. They
do **not** retain original baseline word units and intervals. Those are
necessary for sparse partition feasibility. The registered optional one
cached baseline replay per arm is therefore required to resolve the
missing evidence.

The new audit does not call the historical full-inventory verifier (which
would hash all WAVs). Instead it verifies the exact registered metadata and
original validation identity set before constructing data paths. It reads
only original validation labels, raw/foreground cached feature arrays and
historical recovery/recognition records; no WAV reads, test data paths,
new V4 inference or new candidate search. Existing V3 segment, singing and
timing operations are replayed unchanged for baseline reconstruction.
Original validation feature/label receipts bind bytes. Stage input receipts
also bind V3 lock/checkpoints, historical upstream recovery and predecessor
validation inputs, lexicon, and #41 aggregate/protocol/private bytes.
Actual source receipt binds the specific code and starting commit. Both
receipts must equal the open registered attempt and are verified again
after execution. CUDA requires 4 GiB free, a single compute lock and
maximum runtime 3,600 seconds; record elapsed and peak allocated memory.
Run arms sequentially. No private candidate text or individual timing
records are printed or committed.

## Diagnostic semantics

Legacy output and legacy coarse rejection reasons remain unchanged.
Diagnostic instrumentation is optional. Sparse unit_mapping uses the
same legacy dynamic program and return values. On failure an independent
reachability diagnostic tests per-unit capacity, changed-unit limits,
token/lexicon validity, and their combination. A failed local transition
does not establish a terminal-path blocker. Early empty or length
overflow is exact. A tied final minimum is explicitly ambiguous. If
constraints allow a path but the legacy dynamic program did not produce
a terminal state, record unknown legacy DP, not an assumed acoustic error.
The first failed rule follows the actual check order; independent
secondary flags may overlap, so do not add them.

Aligned mode separates missing, wrong-length, malformed and overlapping
CTC evidence, raw short duration, clipping-induced duration loss and
overlap-induced duration loss. Diagnostic-only raw flags inspect the
whole valid span list even if the actual rewrite stops early. Local
final-extent, nonempty units, normalized text, ordered intervals and
segment-index invariants are separately checked. Confidence and
phrase-level gates are preserved independently, including flag-only;
multiple threshold flags are not rewrite causes. A diagnostic reason
must exist for each illegal candidate, with unknown explicit rather
than hidden.

For each immutable candidate, independently audit sparse config 3 and
aligned config 6, then set union. The legacy audit and actual first
eligible R0 candidate identities must equal their frozen #41 records.
Count all survivors, legal/illegal and secondary flags on all 507
live phrases. Compute edit loss only on the original 131 matches
using the frozen private edit evidence, incumbent fallback and actual
historical candidate IDs. When tied, choose incumbent, then immutable
generation rank, then normalized candidate text. Attribute each
phrase's entire legal-minimum minus surviving-minimum loss to that
single best survivor's first rejection; union uses a joint sparse
and aligned reason. This is a non-overlapping decomposition of lost
oracle opportunity, not a causal estimate of gains from independently
relaxing each rule. Union is a theoretical set, not an executed design;
it has no applied output or selection-gap metric.

The structural #66 upper bound requires one normalized edit, ≤20%
whole-phrase expansion, not recovered, valid existing CTC spans and
finite independent-view evidence within the frozen F0 support floor.
It is only a necessary-shape upper bound, not a remapper or proof of
unique valid replacement units/timing. The edit upper bound takes
the minimum over all shape-compatible failed sparse candidates plus
legacy legal candidates and incumbent separately per phrase; no
overlapping gains are summed. The #66 decision must still require
evidence consistent with the full preregistered definition and #65
comparability; no inference-side behavior is changed here.

## Reproduction

From the workspace, substitute the exact current starting commit and
registered protocol SHA. First run only receipt preparation:

~~~powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v43_rewrite_audit prepare --arm control --attempt 1 --protocol-sha256 <protocol-sha> --commit <source-git-sha>
.\workspace.bat -- -m aegisub_ai.lyrics.v43_rewrite_audit prepare --arm expanded --attempt 1 --protocol-sha256 <protocol-sha> --commit <source-git-sha>
~~~

The two commands print only input and source receipt SHA-256 values.
Use those exact receipts with the protocol attempt-start command for
64-control and 64-expanded. Only after registration, run sequentially:

~~~powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v43_rewrite_audit run --arm control --attempt 1 --protocol-sha256 <protocol-sha>
.\workspace.bat -- -m aegisub_ai.lyrics.v43_rewrite_audit run --arm expanded --attempt 1 --protocol-sha256 <protocol-sha>
~~~

Fresh private path:
outputs/training-v4/phase4-v43-rewrite/{arm}/attempt-01. A completed
run prints aggregate SHA only. Finish each ledger attempt with its
aggregate digest. Do not retry after usable outcomes. Failed technical
runs are governed by the protocol's single retry budget and unchanged
input manifest, not by discretionary extra validation.

Synthetic tests (no real data or GPU):
~~~powershell
.\workspace.bat -- -m unittest discover -s tests -p test_v43_rewrite_audit.py -v
~~~

Synthetic tests exercise insertions, deletions, repeated characters,
ambiguous mappings, changed-unit and lexical constraints, missing,
invalid and overlapping spans, raw short/clipped units, post-rewrite
invariants, exact on/off output and audit parity, independent gates,
candidate and matched-loss conservation, deterministic tie policy and
frozen-test path refusal.

## Measured results — both registered attempts completed

The two arm replays completed sequentially on the same locked validation
inputs. Every per-phrase historical R0 candidate audit and first-eligible
choice matched exactly; the new diagnostic fields did not change
legality, eligibility, or output decisions. Both arms independently
reproduced the stable full-validation counts: 1,978/11,786 character
errors, 158/507 CHECK lines, 4,361/5,920 joint hits, 18 severe unchecked
lines and 877/4,431 unchecked misses. These are comparator counts, not
an intervention outcome. Each arm retains all 507 live windows, 131
historical 1:1 matched phrases, 3,773 matched reference characters, 92
erroneous matched incumbents and 482 incumbent edits.

### All-live feasibility waterfall

| Count | Control100 | Expanded108 |
|---|---:|---:|
| F0 surviving candidates | 1,395 | 1,416 |
| Sparse legal | 284 | 309 |
| Sparse rejected | 1,111 | 1,107 |
| Sparse eligible | 27 | 20 |
| Sparse R0 applied (historical decision audit) | 20 | 16 |
| Aligned legal | 1 | 0 |
| Aligned rejected | 1,394 | 1,416 |
| Aligned eligible / R0 applied | 0 / 0 | 0 / 0 |
| Theoretical union legal | 285 | 309 |
| Theoretical union rejected | 1,110 | 1,107 |
| Theoretical union eligible | 27 | 20 |

The single additional Control aligned-legal candidate is outside the
sparse legal set and makes no improvement to the matched legal oracle.
Survivors equal legal plus rejected in each mode and in their union;
union membership is set-based, not the sum of mode counts.

### First verifiable failure and overlap-aware flags

| Sparse primary rejection | Control100 | Expanded108 |
|---|---:|---:|
| Changed-unit limit | 762 | 739 |
| Length overflow | 311 | 331 |
| Invalid token or lexicon | 11 | 14 |
| Tied mapping | 27 | 23 |
| Unknown or other primary rejection | 0 | 0 |
| Total | 1,111 | 1,107 |

The aligned mode rejects 1,394/1,416 candidates, all due to raw CTC
unit duration below the existing 8-cs minimum. It has no unknown
primary rejection, and none with missing, malformed or overlapping
spans as the first failure. Clipping is still present as an independent
warning on 153/161 aligned candidates; 1,394/1,416 have short raw CTC
units and short output units. These overlapping flags must not be added.
For sparse mode the independent changed-unit-limit flag appears on
762/739, the lexical/token flag on 239/250 and the combined-constraint
flag on 773/753. The latter flags can co-occur, including when the
first rejection is the earlier changed-unit rule. Capacity overflow
and tied mapping are reported directly rather than assumed acoustic
failures. There are no unexplained candidate counts or unknown primary
failure assignments.

### Matched oracle waterfall and exact blockers

| Minimum or gap (edits over 3,773 chars) | Control sparse | Expanded sparse | Control aligned | Expanded aligned |
|---|---:|---:|---:|---:|
| Incumbent | 482 | 482 | 482 | 482 |
| Surviving F0 oracle | 393 | 390 | 393 | 390 |
| Legal oracle | 475 | 475 | 482 | 482 |
| Legal mapping loss | 82 | 85 | 89 | 92 |
| Confidence/phrase eligibility loss | 7 | 7 | 0 | 0 |
| Eligible oracle | 482 | 482 | 482 | 482 |
| Audited historical R0 applied | 482 | 482 | 482 | 482 |
| Eligible-to-applied ordering gap | 0 | 0 | 0 | 0 |

The theoretical union has legal minima 475/475 and eligible minima
482/482, with the same 82/85 mapping loss and 7/7 eligibility loss as
sparse. No union design was executed. Both historical sparse legally
exact Control candidates are blocked by the phrase-level flag-only rule.
Expanded has three legally exact candidates: two flag-only blocked and
one blocked by the historical mean-delta threshold. No exact correction
is eligible and R0 has zero ordering gap in both arms. Do not interpret
these gates as an instruction to unflag or lower a confidence threshold.

### Lost-edit attribution (one deterministic best survivor per phrase)

| Sparse legal loss attribution | Control100 | Expanded108 |
|---|---:|---:|
| Changed-unit limit | 51 | 53 |
| Length overflow | 30 | 30 |
| Invalid token or lexicon | 0 | 1 |
| Tied mapping | 1 | 1 |
| Unknown | 0 | 0 |
| Total | 82 | 85 |

The aligned mapping losses (89/92) are all attributed to short raw
CTC units. Joint union-rejection attribution is identical to the sparse
loss table with short CTC unit as the aligned rejection in every
positive-loss case. These sums conserve each arm's legal-minimum loss
exactly and do not double-count overlapping counterfactuals. Changed-unit
limits dominate the attributed loss (62.2%/62.4%), followed by length
overflow (36.6%/35.3%). This demonstrates a structural mismatch with the
current mapper, not that those hypotheses are correct or safely
expressible by a local rewrite.

### Conditional mapper decision

**Defer #66 and #67; retain stable serving.** Each arm contains 43
failed sparse candidates satisfying the necessary one-edit structural
shape, expansion limit, existing span validity and paired-view evidence
floor. Even if every one were rescued successfully, their combined
per-phrase oracle opportunity over the legacy legal subset is only
**one edit per arm** (475 to a theoretical 474). This is a 0.0265
percentage-point matched-subset upper bound, covering only 1/82 and
1/85 of the observed mapping losses, respectively. It is not a proven
valid mapping, applied gain, whole-song gain, or loosening of the
existing confidence/flag rules. Most of the gap requires changes
outside the preregistered one-edit mapper envelope.

The broader 65-coverage stage is blocked by an incompatible historical
mode schema (KeyError); its registered attempt must be recorded as
blocked, not retried or replaced with a different denominator. Hence
#67 cannot establish the component-based comparability and safety
required by ADR 0031. The tiny necessary-shape ceiling and lack of
evidence for a unique legal local mapping do not satisfy #66's
conditional evidence requirement. Do not perform a mapper sweep,
expand the one-edit limit, tune thresholds or train new models to
force a result. #64 is complete as a measured diagnostic and a
well-supported negative recommendation for this branch; final
intervention disposition remains with the Roadmap #60 ledger.

## Evidence and regression receipts

Both attempts recorded exact source and input SHA-256 before measurement
and reverified them before output. No new V4 inference, feature
generation, training, frozen-test scoring or production change occurred.
The only GPU work was the permitted cached baseline reconstruction.

| Receipt / resource | Control100 | Expanded108 |
|---|---|---|
| Input receipt SHA-256 | f894639418f99dbe6281f2dabbab081ffd3ae4db381dd4e32f9566901c56a688 | a1af2a68db05781e2d32d49f6d0138d0d8f348c871d882c6709a43c8df5288ed |
| Aggregate SHA-256 | d083d5fc430a4fc752180b4f69a8611441dff09ef85f4ba50051dfd3a6caca75 | 2517d3057efbffd5a636dad2af2f989ad97a031bc83759ad161b11a0448dfd5a |
| Elapsed seconds, including receipt checks | 11.516 | 10.438 |
| Peak allocated GPU bytes | 182,551,552 | 182,551,552 |

Common source receipt SHA-256:
1735ceafea6780b97bf253c3b3f94ced90f4c9311b1b91530051762b02996642.
Private manifests and raw diagnostics are not included in Git.

**Local targeted regression:** 48/48 passed through the workspace
entrypoint: 9 rewrite-attribution, 21 existing decoder and trace,
8 ranking benchmark, and 10 character CTC tests. Actual source and
aggregate parity checks passed. Required repository CI and PR linkage
are recorded by the integrating parent.
