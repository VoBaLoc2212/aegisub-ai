# Issue #45 — Verified expansion feasibility: final report

## Summary and scope

**Completed as a bounded negative feasibility audit.** The verified pool
remains 108 train pairs / 104 train groups; no additional pair is independently
admissible on the available evidence. The minimum 151-pair target remains
43 verified pairs away. Defer #46: no new corpus exists to compare with the
108-pair control, and adding arbitrary duplicate/weak examples would not
isolate an acoustic-data effect.

Phase 0 and #39–#43 identified limitations in search hypotheses, candidate
filtering/selection and phrase boundaries. They do not establish that more
recordings alone would solve the observed end-to-end failures. #39's E2
generated minima remained 370/369 of 482 matched incumbent edits;
#40 found partial filter recovery but no applied correction in locked mode
none, #41 did not establish safe active ranking improvement, and #43 did
not satisfy all end-to-end safety gates. A larger diverse verified corpus
may still help; that is a future hypothesis, not a reason to manufacture
151 pairs or loosen verification.

## Method and artifact receipts

A new local-only feasibility CLI rechecks pinned prior aggregate/source
inventory receipts and exact current metadata lineage. It enumerates only
the local `Aegisub Full Project` directory's ASS **basenames**, not their
raw contents, and refuses duplicate normalized names or linked folders.
The current names are reconciled with the historical 306-file source
inventory by exact NFC/case-insensitive basename. No fuzzy grouping or
similarity matching establishes new identities.

Historical private proposal rows from the earlier #6/#13 and
owner-confirmed source audits are reconciled into one final disposition
per association. Previously accepted owner mappings are verified against
the staged expanded pair hashes, group IDs, timing evidence, and old
corpus metadata. Held-out identity checks use immutable metadata receipts
only: no test audio, annotation bytes, feature inputs or inference.
The existing feature verifier runs over the complete non-test receipt,
checking actual mixed/foreground cache hashes, finite shapes and matching
50 Hz frame lengths. No cache is generated.

Actual local command:

~~~powershell
.\workspace.bat -- -m unittest discover -s tests -p test_v4_expansion_feasibility.py -v
.\workspace.bat -- -m aegisub_ai.lyrics.v4_expansion_feasibility
~~~

The real run succeeded in 15.3 seconds. Base Git commit
`3cc05dd80e9449bc2b99499410f717bcaf865d73`, measured source SHA-256
`c59402354eee8b5809f5675a8b5d9b1c1571dbf2ff2f0fef767ccb1c4fb7a32c`.
The fresh private output is
`outputs/training-v4/phase3-expansion-audit/run1`. Aggregate SHA-256
`65be08c85d05de535012d17455c693b7ed7e2fe3e08a5338cf21dcf1385dc02f`.
The aggregate binds 17 historical input receipt hashes and the exact
source revision; the private mapping retains only local source-name
dispositions and remains outside Git.

## Current source and corpus reconciliation

| Metadata inventory | Count |
|---|---:|
| Current distinct local ASS basenames | 306 |
| Historical distinct local ASS basenames | 306 |
| Additional/missing basenames relative to historical inventory | 0 / 0 |
| Distinct ASS sources bound to staged corpus (all splits) | 132 |
| Remaining ASS sources not admitted | 174 |
| Newly verified distinct train pairs in this audit | 0 |

This checks filename coverage, not proof that bytes of every unverified
ASS remained unchanged. Prior acoustic classifications below reflect the
historical screened proposals and immutable receipts; they are not new
audio verification. The earlier authorized media inventory contained
668 distinct media basenames and 29 referenced ASS sources absent from
the source archive. **668 is a historical count, not a current rescan.**
The owner explicitly provided eleven exact aliases after that audit and
directed skipping other unmatched ASS. With unchanged local archive
names, no newly authorized source list, and no known independently
verified unused pairing, repeating a full external inventory is not
justified. In this run neither G: nor another external directory was
opened, scanned or copied.

Historical dispositions for the **174 remaining ASS**, after removing
the eight owner-confirmed source files already added:

| Prior per-source disposition | Remaining ASS |
|---|---:|
| No direct verified media | 27 |
| Timing mismatch | 4 |
| Annotation insufficient or not screened | 33 |
| Duplicate recording | 16 |
| Holdout group do not train | 26 |
| Media already represented | 67 |
| Other unverified disposition | 1 |
| **Total** | **174** |

These are per-ASS classifications, not independent audio-pair counts.
In particular, 33 annotation-insufficient-or-not-screened records are
**unverified**, not proven unavailable or definitively textless. They
cannot be admitted without new exact owner-authorized source pairing
and independent supervision evidence. Similarly, a timing-mismatch
record is not automatically a recognition-only source.

## Earlier proposal and exact owner-alias evidence

The 27 historical filename/reference associations reconcile as follows.
The association denominator differs from the per-ASS inventory because
some ASS have multiple media proposals.

| Historical #13 final proposal disposition | Associations |
|---|---:|
| Near-duplicate recording at first screen | 11 |
| Same recording across alternate edit lengths | 6 |
| Repeated candidate PCM | 1 |
| Sync was acceptable but final acoustic review confirmed duplicate | 2 |
| Independent sync outside timing gate | 5 |
| Held-out lyric group collision | 1 |
| Insufficient exact karaoke annotation | 1 |
| **Total** | **27** |
| **New verified timing pairs** | **0** |

Both final duplicate proposals were independently supported by all five
waveform-matching windows; minimum correlation across both = 0.9077,
maximum offset spread = 0 seconds. For each of the five excluded sync
proposals, the worse of two independent detector lags exceeded the
120 ms timing cap; across those maxima the range is 140–540 ms. Do not
correct a recording shift or assume that an alternate edit is a new pair.

The eleven exact owner-provided mappings were all historically resolved
to one local ASS and authorized media association:

| Historical owner alias disposition | Associations |
|---|---:|
| Previously accepted distinct timing-supervised + recognition pairs | 8 |
| Already represented exact media/group | 2 |
| Existing train lyric group overlap | 1 |
| **Total** | **11** |

All eight accepted mappings are already in the 108-pair corpus and
remain metadata/hash-bound to the staged rows. They contribute 8 new
groups, 234 lines, 3,865 timed units and 2,235.6925 recording seconds
relative to the *old 100-pair pool*. Both historical independent timing
detectors agree for all eight; maximum absolute lag and regional anchor
lag are each 80 ms. These are existing additions, not eight more after
108.

## Frozen lineage and feature verification

| Verified partition/scope | Count |
|---|---:|
| Train (total) | 108 |
| Train distinct recording groups | 104 |
| Timing-supervised + recognition | 107 |
| Recognition-only (no timing target) | 1 |
| Original validation | 12 |
| Original frozen test | 12 |
| Actual verified non-test feature receipt rows | 120 |
| New features generated | 0 |

The 120 receipt rows cover 108 train + 12 validation, each with pinned
mixed and foreground feature arrays, no test-feature row. The actual
existing verifier confirmed all hashes and valid finite shapes/clock
lengths. Expanded feature receipt SHA-256
`71b21f3ed0b1f35d392e4d0ed521ecaf20c6530344147cee6f1b25aa5e89ac97`.
Canonical immutable expanded lineage SHA-256
`9d66ec061bf839ced46d89398677bf6f1f2b44966749718837b54a74044e441a`;
original heldout metadata identity SHA-256
`ad16885c3e72eb3650993b557304bdadba08cc406aca9fe4838d8fd51d436a9b`.
No existing source, labels, feature arrays, model weights or receipts
were changed.

Staged train manifest metadata (not a new waveform inspection) reports
29,572.4221 seconds of timed recording audio, 11,226.94 seconds of
annotated line spans and 52,078 timed units; the weak recognition-only
recording contributes an additional 387.875 seconds. Together these are
approximately 8.32 recording hours, with annotation spans about 38.0%
of timed-recording duration. Annotation-span coverage is not independent
vocal coverage. There is no newly verified duration or training group.

## Decision and future staging prerequisite

**Zero additional verified pairs; 43 more needed for 151.** No new
versioned corpus is staged, because there are no independently supported
additions. Do not expand the existing pool using unmatched ASS, duplicate
media, overlapping groups, timing-shifted recordings or invented
transcriptions. Do not train a nominal #46 expansion on the same corpus.

If the owner later supplies new exact media/ASS associations or a
verified authorized source inventory changes, the safe procedure is:

1. Match exact recordings to exact user-provided annotated text, separately
   assess duplicate PCM, near duplicates/alternate edits and recording
   family identity against current train and both frozen holdout identity
   receipts. If those receipts alone cannot rule out collision, quarantine;
   do not open or score the frozen test to obtain new evidence.
2. Independently verify annotation bounds, exact text supervision, and
   dual-detector whole-track and regional onset agreement; require the
   existing numerical timing gate. Recognition-only requires separate
   demonstrated exact-text window supervision, not automatic downgrade of
   failed timing.
3. Stage only verified additions in a fresh, versioned workspace-only
   corpus, leaving original 108 and holdouts unchanged. Verify audio/label
   identities, recording family/group separation, actual staged feature
   hashes and duration/scope totals with the existing expanded preflight.
4. Reopen #46 only with sufficient independent new pairs and an explicit
   measurable hypothesis, same fresh parent/seed/decoder/fixed update
   budgets, two matched development variants and no frozen-test
   inference. A shortfall remains an acceptable negative result.

## Verification and privacy

Focused synthetic suite: **7/7 passed** (Unicode/case alias collision,
historical media path guard, missing screen evidence, shifted recordings,
false duplicate offsets, exact threshold equality/regional drift,
owner staging hashes/heldout collision, unchanged archive partition).
Actual read-only CLI passed as reported above. Required CI and merge
are recorded in the implementation PR. Raw source names/IDs, lyrics,
individual timings, source mappings, media, feature arrays and weights
remain local and private. No inference, optimizer, data copy or
production change occurred. See [ADR 0028](adr/0028-v4-expansion-feasibility.md).

## Combined regression verification

409 Python tests, 407 passed, 2 expected Windows permission skips;
29 Studio Node tests passed. Exit code 0, synthetic fixtures only.
