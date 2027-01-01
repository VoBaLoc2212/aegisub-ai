# Expanded V4 corpus preflight

Issue #11 prepares the local corpus contract for a 151–199 pair training pool. It
does not import new media, generate features, train a model, or enable deployment.
A passing synthetic test does not mean the real 100-pair corpus has expanded.

## Stage contract

An explicitly staged directory under `outputs/` contains:

- `dataset-timing/manifest.json`: the existing timing inventory schema, variable
  train size; exact original validation and test identities/label bytes.
- `recognition-only/manifest.json`: **list** of existing weak-row schema objects,
  including the original weak row. Every weak row has exact supplied transcript
  windows, no unit timing targets, and `split=train`.
- `pairs-verified.csv`: the existing pair-index schema with one row per
  timed or weak recording, exact WAV/ASS/label SHA-256, IDs, groups, scope and
  counts. Paths refer to staged local workspace files only.
- Optional feature receipt: list of objects with `id`, `audio` (WAV SHA-256),
  `mixed` and `foreground` (staged feature SHA-256). One entry for every train
  and validation source, none for test. Feature paths are derived from the
  existing cache layout, not supplied by arbitrary input.

The verifier checks the original legacy corpus against the explicit V3
checkpoint before verifying the candidate. Every old pair must retain exact
source WAV/ASS/label hashes and identity; both held-out partitions are frozen.
New rows must be train only. The contract accepts 100–199 train pairs so a
verified smaller pool can be reported honestly; only 151–199 satisfies the
expansion target. Duplicate IDs, WAV hashes, exact decoded PCM recordings and
cross-split groups are rejected. A header-only WAV change cannot inflate
the count. Exact PCM checks do not establish absence of near duplicates or
alternate encodings/edit versions. Upstream source matching, acoustic duplicate
screening, group assignment, exact labels and synchronization quality audit
remain mandatory before staging; hash verification only binds audited bytes.
No external path is accessed. Do not copy, scan, or extract additional media or
ASS without explicit source authorization.

## Read-only commands

Run inside the local workspace (replace the hypothetical candidate path with
the authorized staged corpus once it exists):

```powershell
.\workspace.bat -- -m aegisub_ai.lyrics.v4_expanded --root outputs/data-expansion-v2
.\workspace.bat -- -m aegisub_ai.lyrics.v4_expanded --root outputs/data-expansion-v2 --profile clean-timing --max-pairs 151
.\workspace.bat -- -m aegisub_ai.lyrics.v4_expanded --root outputs/data-expansion-v2 --features outputs/data-expansion-v2/features.json
```

Optional `--parent` explicitly identifies an independently compatible V3
checkpoint path; the default is the existing Singing V3 parent. The first two
commands check staged source identity and aggregate cohort choice. The last
also verifies feature receipts and calls the actual trainer collection
function, checking usable paired-view clips and keeping all weak clips free of
timing targets. An optional `--cohort` receipt in feature mode must match the
complete verified corpus through existing deterministic cohort verification.
Successful stdout contains counts and SHA-256 lineage only, never per-song
labels, filenames, or source text; failures report error type. No model or
dataset is written by these commands.

## Boundaries and next steps

The default legacy training/validation/strict resume behavior is unchanged.
The opt-in expanded collector is ready for preflight, not optimizer or release:
the whole-song evaluator currently verifies the original fixed manifest against
checkpoint provenance, so an actual expanded checkpoint would fail exact
source verification there. Do not loosen that guard. Implement explicit
expanded-candidate lineage support and exact frozen evaluation using independently
checked legacy + expanded snapshots before enabling new-corpus training.
Start fresh from the same verified V3 parent, record the original exposure and
new corpus/feature identities separately, and keep changed-corpus resume blocked.
Compare against a fresh 100-pair control with the same fixed update budget,
seed, objectives and validation decoding; rank on validation only. The
existing 12 test pairs may only be scored on a final frozen eligible candidate.

## Synthetic verification

```powershell
.\workspace.bat -- -m unittest discover -s tests -p test_v4_expanded.py
```

Fixtures are synthetic, workspace-confined and disposable. Coverage includes
100/151/199 train pairs, multiple weak rows, exact legacy/holdout identities,
strict resume mismatch, changed ASS or labels, wrong feature or transcript
digest, duplicate PCM container variants, train-group variants, held-out group
collision, explicit V3 parent lineage, and actual trainer clip preparation
without using test features or starting optimization.
