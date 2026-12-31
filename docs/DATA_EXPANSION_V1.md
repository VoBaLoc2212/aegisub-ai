# Training pool expansion and flexible cohorts

Issue #6. The owner requested a larger pool of 151–199 verified training
pairs, and experiments may use different subsets rather than always
optimizing on the same 100 recordings.

## Source capacity audit

The existing 100-pair corpus contains 96 training groups and a separate
24-song holdout (12 validation, 12 test). A read-only metadata/ASS audit
of the current local archive and authorized media library reviewed 306
source ASS files and 668 distinct media basenames, including nested
folders. This is a filename/reference audit, not audio verification.

- After excluding already used ASS/media and known held-out groups,
  four direct-reference leads form at most three distinct filename pairs.
  The existing evidence flags one overlap with a held-out song's lyrics,
  one likely near-duplicate recording, and one 200-ms sync-review source.
  None is automatically a new verified timing pair.
- 29 additional ASS filenames are referenced by local video-processing
  scripts but absent from the accessible source archive. Each would
  require the owner's matching ASS and actual audio/label verification;
  some may not have Romaji timing.
- 43 unused structurally labeled ASS files lack a direct available media
  reference; these include 19 groups not already present in the current
  corpus and existing versions. They are not 43 verified new songs.

The verified count remains **100**. Do not claim 151 or pad the manifest
with near-duplicate media, alternate subtitle copies, unknown audio,
invented timings, or any validation/test group. At least 51 additional
verified train pairs are needed for 151. The next step is to obtain
additional owner-provided matching source ASS/media and verify them
before allocating train-only groups.

Private source names and matching leads are in
`outputs/data-expansion-v1/capacity.json` and its CSVs
(`direct-leads.csv`, `missing-source-ass.csv`, and
`unmatched-local-ass.csv`). These inventories remain outside Git.

## Flexible training selection

The current dataset remains immutable. A cohort is a manifest-bound
optimization selection, not a new benchmark split. For each run, the
trainer records the selected training IDs and preserves both the original
parent exposure and the exact held-out identities. No scope is implied
for unverified source pairs.

The deterministic cohort selector currently creates these six verified
profiles, with exact original corpus and holdout digests:

| Profile | Selected train pairs | Song groups | Supplied units |
|---|---:|---:|---:|
| Full (requested cap 151) | 100 | 96 | 48,949 |
| Clean timing (lag <80 ms; coverage >=25%) | 83 | 79 | 41,940 |
| Recognition | 100 | 96 | 48,949 |
| Fast units | 33 | 33 | 17,829 |
| Sustained units | 33 | 33 | 14,391 |
| Balanced one representative per group | 96 | 96 | 46,952 |

Profile selection uses train-only structure and timing statistics; it
does not rank or sample held-out lyrics. Every profile retains the
12 validation and 12 test groups. A deterministic verifier recomputes
the selection, checks its round-trip digest and rejects tampered IDs
or source identity mismatches.

```bat
workspace.bat -- -m aegisub_ai.lyrics.v4_cohort --profile clean-timing --output outputs\data-expansion-v1\new-clean.json
workspace.bat -- -m aegisub_ai.lyrics.v4_cohort --profile full --max-pairs 151 --output outputs\data-expansion-v1\new-full.json
workspace.bat --cuda -- -m aegisub_ai.lyrics.v4_train --output outputs\training-v4\cohort-next --resume outputs\training-v4\run1\model.pt --cohort outputs\data-expansion-v1\new-clean.json --epochs-c 4
```

Use a fresh path. The training profile records actual optimization
IDs and stage-level clip counts separately from full parent exposure.
A compatible parent has already seen the original 100 train pairs,
so a subset continuation is not an independent experiment from an
untrained model. Full provenance and feature identities remain
unchanged; only the optimizer's training selection changes. The
current strict loader still validates the original 99+1 corpus; a
larger source pool requires a new separately verified manifest,
recognition-only schema, staged features and explicit compatible
lineage. A requested cap does not manufacture new pairs.
