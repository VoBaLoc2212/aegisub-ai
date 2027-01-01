# Expanded V4 training and evaluation

Issue #21 enables an opt-in, candidate-only train/validation path for a
verified staged corpus. The existing legacy training defaults and strict
resume checks remain unchanged. No source expansion, held-out scoring, or
optimizer execution on the real corpus was performed by this implementation.

## Controlled fresh comparison

The owner-authorized candidate has 108 train pairs in 104 groups. The
legacy pool has 100. Both retain exactly the original 12 validation and
12 test identities. Use a separate private output directory for each run,
the same verified V3 parent, seed, batch size, and positive fixed update
budget for each stage. The local feature receipts must exist and verify
every train/validation mixed/foreground cache; they contain no test features.
Controlled comparison commands (choose the same approved budget values for both runs):

```powershell
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_train --output outputs/training-v4/control100 --feature-index outputs/data-expansion-v3/features-legacy.json --updates-a 1000 --updates-b 750 --updates-c 750 --seed 931 --batch-size 24
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_train --output outputs/training-v4/expanded108 --expanded-root outputs/data-expansion-v3/corpus --feature-index outputs/data-expansion-v3/features-expanded.json --updates-a 1000 --updates-b 750 --updates-c 750 --seed 931 --batch-size 24
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_eval validation --run outputs/training-v4/control100 --feature-index outputs/data-expansion-v3/features-legacy.json
.\workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_eval validation --run outputs/training-v4/expanded108 --expanded-root outputs/data-expansion-v3/corpus --feature-index outputs/data-expansion-v3/features-expanded.json
```

Issue #30 executed these exact budgets; see the [controlled results](V4_CONTROLLED_COMPARISON.md). Use fresh output directories for any separately authorized future experiment. For fixed budgets, stage A/B/C
uses exactly the requested number of full-size optimizer batches, shuffles
cycles deterministically, applies cosine scheduling per update, and selects
the terminal checkpoint at each stage (one validation measurement per
stage, not unequal epoch-based early selection). The checkpoint and history
record requested and actual optimizer updates and seed. The number of
frames per batch can differ, so this matches optimizer updates and clip
count, not exact FLOPs or wall-clock time. Weak transcription-only clips
participate only where their supervision permits. The old epoch-based path
retains epoch-based scheduling and validation selection.

Expanded mode requires fresh initialization, explicit root/receipt, complete
verified pool and all three update budgets. Resume, hard mining, sequence
ranking and cohort filtering cannot be combined with this controlled mode.
Legacy fixed-budget control can also bind its verified feature receipt.

## Evaluation and safety

The expanded checkpoint records the explicit workspace-relative root and
receipt path, receipt byte hash, exact original and expanded source
lineage (including parent and frozen holdouts), and each development
feature digest. Evaluation re-verifies the actual expanded corpus and
receipt and uses that same context to select the original frozen validation
or test rows. Validation locks include the context and baseline/decoder
hashes. It verifies context again at completion; modified or relocated
receipts, source bytes, feature digests, parent, model, or baseline lock
fail closed. Test is rejected before scoring when validation is ineligible;
explicit-context candidates cannot use the failed-validation diagnostic
test override. Structural hash checks can read frozen source WAV and
annotation bytes, but do not build/read test feature caches before the
eligible lock.

Only after comparing whole-song validation and selecting one eligible
candidate should the operator run direct `v4_eval test` with the same
context arguments for that one candidate. The existing fixed 12-song
regression gate is not a blind benchmark or release approval. Do not use
the unified pipeline for an explicit-context candidate: it has no context
arguments and is deliberately blocked from auto-test when a context lock
exists. Candidate preview is not enabled for these explicit contexts.

Existing historical validation locks bind evaluator code; they are not
silently rewritten after a source revision. Stable serving, published
model assets, and user project jobs remain unchanged.
