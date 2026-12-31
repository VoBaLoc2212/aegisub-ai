# Priority quality pass

**Baseline:** local commit `981207e`
**Date:** 31 December 2026

[Project status](PROJECT_STATUS.md) · [Quality stages](QUALITY.md) · [Onset](ONSET.md) · [Architecture](ARCHITECTURE.md)

Four independent workstreams investigated recognition, multi-hypothesis
correction, sustained phrase-end timing, and genuinely unseen evaluation.
Each used the local workspace and separate candidate outputs. Existing
deployed models and the previous benchmark report remained byte-identical.
Only improvements that passed a predeclared quality gate were promoted.

## 1. Error analysis

The fixed Onset + Recovery output contains 3,177 validation character
errors and 3,400 test errors. Minimum Levenshtein edit paths show that
insertions, rather than only wrong phonemes, are the largest error class.

| Character edit operations | Validation (12 songs) | Regression test (12 songs) |
|---|---:|---:|
| Insertions | 1,783 | 1,780 |
| Substitutions | 1,024 | 1,224 |
| Deletions | 370 | 396 |
| Reference characters | 11,786 | 13,670 |
| Predicted characters | 13,199 | 15,054 |

Tie-breaking can change the individual operations of an optimal edit
path; their summed edit distance is exact. In particular, removing
predicted text merely to reduce insertions is not an acceptable success
criterion: it may delete real sung words.

## 2. Recognition experiments (not installed)

A 90-song CTC continuation trained 12 epochs on 2,526 training segments
with context jitter and a character-risk auxiliary loss. Validation
selected epoch 5. Oracle segment character error improved 18.41% →
17.93% (known reference windows and OOV placeholders, not full-song CER).
The actual paired validation result improved; the frozen test did not.

| Metric | Fixed baseline | Robust CTC candidate |
|---|---:|---:|
| Validation character errors | 3,177 | 3,153 |
| Validation joint text/onset ±100 ms | 4,292 | 4,311 |
| Test character errors | 3,400 | 3,437 |
| Test CER | 24.87% | 25.14% |
| Test joint text/onset ±100 ms | 4,963 | 4,961 |
| Test CHECK | 279 | 279 |

The checkpoint `outputs/priority-v1/recognition/robust-ctc.pt` and the
reproducible `recognition_v2*.py` modules are retained for research;
the test gate forbids promotion. A separate validation-only character-level CTC experiment addresses the measurable OOV issue:
168 of 5,920 validation reference units (529 of 11,786 characters) are
not representable by the current 219-token unit vocabulary. The character head uses 26 Latin letters plus blank; it directly models
all reference characters without an <other> token. On the 365 oracle
validation segments, parent CER was 19.46% and character prefix decoding
with a validation-selected insertion penalty achieved 16.03%. However,
the first full-pipeline validation mode reduced character errors only
3,177 → 3,165 while losing 22 joint ±50/100 ms matches. An additional sparse
edit mode preserved existing timestamps and all joint match counts, but
character errors rose 3,177 → 3,178. Both were rejected for promotion.
The character checkpoint and implementation are retained as a research
candidate; the new experiment did not access or evaluate the exposed
test partition. See the local CHARACTER_REPORT.md in the recognition run.

## 3. Multi-hypothesis correction (not installed)

The multipass candidate generates acoustically supported substitutions
and internal-unit deletions, rescores the complete CTC sequence and uses
independent phonetic evidence. Existing boundaries and CHECK reasons
are preserved.

| Metric | Fixed baseline | Candidate |
|---|---:|---:|
| Validation character errors | 3,177 | 3,126 |
| Validation joint text/onset ±100 ms | 4,292 | 4,306 |
| Test character errors | 3,400 | 3,386 |
| Test joint text/onset ±50 ms | 4,395 | 4,411 |
| Test joint text/onset ±100 ms | 4,963 | 4,981 |
| Test CHECK | 279 | 279 |
| Historical 3-test character errors | 351 | 354 |

Although aggregate test results improved, five of the twelve test songs
regressed, with eight additional character errors in those songs.
This exceeded the predetermined maximum total harm of seven.
The original three-song compatibility regression also worsened. The
`multipass*.py` implementation, validation choice and reports are
preserved in `outputs/priority-v1/correction/`, but not activated.
No gate was relaxed after seeing the test.

## 4. Phrase-end timing (installed)

A comparison of matched final versus internal units identified early
clipping of sustained notes at the original coarse ASR boundary.
The new stage extends only the last unit of a phrase through locally
observed vocal activity to a nearby acoustic offset peak, capped at
2 seconds, the next line's start and the recording duration.
It never moves an onset or changes text. The selected release/snap
parameters were frozen from validation before testing.

| Paired metric | Before | After |
|---|---:|---:|
| Validation matched phrase-end absolute P90 | 832 ms | 226 ms |
| Expanded test matched phrase-end absolute P90 (220 endpoints) | 602 ms | **280 ms** |
| Test final-word offset absolute P90 | 602 ms | 285 ms |
| Test sustained final-unit offset P90 (46 units ≥1 s) | 1,500 ms | **615 ms** |
| Test joint text/onset ±50 ms | 4,395 | 4,395 |
| Test joint text/onset ±100 ms | 4,963 | 4,963 |
| Test CHECK | 279 | 287 |
| Historical test phrase-end P90 | 609 ms | 264 ms |

Test final-unit absolute error improved from mean 257 ms to 178 ms,
and median 110 ms to 90 ms. Ten of twelve test songs improved
phrase-end MAE; two regressed. This is not a guarantee of improvement on
every recording. The eight additional CHECK lines reflect unresolved
duration/drift warnings, not weaker review thresholds. The user
should judge real timing and listen to sustained notes.

The profile `models/romaji-phrase-end.json` is deployed after recovery,
before confidence. It binds exact timing, CTC, duration, onset, VAD
and recovery profile SHA-256 identities. With compatible settings it
is enabled by default; use `--no-phrase-end` in the auto CLI or set
`phrase_end=false` in desktop/backend generation to retain the prior
timeline. Existing deployed weights are unchanged.

### Recalibrated confidence

The endpoint extension changes line-level features, so reusing the old
calibration would be misleading. The new model
`models/romaji-confidence-phrase-end.json` was fitted with grouped
validation folds on the revised timeline. Its Brier score on the expanded
test is 0.15687 (old calibrated baseline 0.15633;
constant prevalence 0.19474; raw mean onset 0.44114). Historical test
Brier is 0.15489. It remains advisory, never clears CHECK, and is used
only with the new profile's exact identity. If disabled, the old
calibration is used; if the new calibration is unavailable, no stale
confidence is displayed.

## 5. Fresh blind holdout (paused at owner request)

The archive audit reviewed 306 ASS records, 22 historical checkpoint
identities and five manifests. All 114 previously paired music groups
have already appeared in some previous train/validation/test partition.
Four previously suggested leads are already training groups.
Re-splitting these songs cannot produce a genuinely new blind holdout.

The strict audit found **12 potentially unseen groups** with 421 clean
annotated lines and 5,817 units. None has matching media in the current
workspace. There are zero verified fresh pairs; candidate counts are not
new test results.

The new CLI `aegisub_ai.v2.fresh_holdout` supports `audit`, `freeze`
and `verify`. It rejects known group/audio/text/spectral duplicates,
invalid timing, unconfirmed source versions or synchronization,
outside-workspace paths, and partial provenance. The import plan is
`outputs/priority-v1/holdout/import-plan.csv`; complete it only with
authorized local copies of the exact media. The frozen dataset is
test-only; do not train or tune on it. A subsequent explicitly authorized read-only search of 668 media filenames
in the source archive found no exact, normalized title or relative-directory
match for these candidates. No media files were copied and no external source
files were decoded. The owner paused further expansion and designated a
single video-source directory for future work. The audit and import plan are
retained, with no misleading empty holdout dataset or test claim.

## 6. Verification and workspace isolation

All agents worked on the Windows project workspace, with exclusive
candidate directories, local temp/cache paths, and no external media decoding or remote builds. The only external lookup
was the separately authorized read-only source-archive filename scan;
no external files were written. The final automated test process verified
that its interpreter, temp paths and configured cache destinations
resolved inside the workspace; it disabled Hub downloads. A configured
working directory is not itself an OS sandbox. Strict raw-audio inference
also requires pretrained assets staged inside the workspace; this pass
did not change launcher defaults or read external caches to acquire assets.

Cached desktop entry-point replay on the three historical test songs
exercised the actual installed timing, CTC, onset, VAD, recovery and
phrase-end stages with cached ASR and feature inputs. All 145 lines
retained exact text and onset timing; 42 final ends changed as expected.
New confidence was selected, old confidence restored when the stage was
disabled, and plain/kf render endpoints matched. No uncached ASR run
was claimed under the strict workspace rule.

The complete automated suite passed 128/128 tests in both Windows
environments, including the strict wrapper, 43 new regression tests,
Python compilation and JavaScript syntax checks.

Private aggregate reports and reproduction inputs are under
`outputs/priority-v1/` and remain excluded from Git.
