# ADR 0001: Candidate-only Singing V4 training and evaluation

Status: Accepted (architecture); model promotion rejected.

## Context

Singing V3 meets CER and CHECK objectives on a repeatedly used 12-song
regression suite, but real acoustic correction remains imperfect. The
owner wants a reproducible local training lifecycle without exposing
private training material or silently replacing the stable Studio model.

## Decision

- Use a pinned Whisper Small acoustic representation and a shared
  lightweight adapter with character CTC, VAD, onset, offset and
  duration heads. Optimize in recognition, timing and joint stages.
- Retain the original train/validation/test group and audio identities.
  Keep transcript-only supervision separate, mask unknown frame labels,
  and apply augmentation to training only.
- Store candidate checkpoint, metrics and exact source hashes in
  independent local run directories. Resume only from compatible
  provenance into a fresh run with an explicitly reset optimizer.
- Compare against Singing V3 using grouped out-of-fold validation for
  risk fitting, freeze candidate/settings, then evaluate one test
  configuration. The regression suite is not a blind holdout.
- Require actual text/timing/unchecked-error safety and target metrics,
  not fewer CHECK flags in isolation. The initial V4 run does not pass
  the final safety and target gates, so it must not replace V3 or stable
  Studio.
- Keep source, tests, ADR and aggregate documentation in Git; exclude
  personal media, subtitles, training data, all generated artifacts,
  credentials and trained weights. Source merging is distinct from
  publishing or activating a model.

## Alternatives considered

Full Whisper fine-tuning on the small local corpus is more costly and
risks overfitting. Independent timing-only stages alone cannot fix lyric
recognition. Simply loosening CHECK thresholds would obscure errors.
A candidate-only unified workflow preserves rollback and allows deliberate,
validation-led iteration.

## Consequences

The run coordinator supports repeatable experiments and a safe preview,
not an automatic production upgrade. Some training caches may need to
be staged again from existing local audio. Further experiments should
prioritize difficult recognition clips and compare validation before
spending a new regression test. A truly unseen holdout requires separate
owner-approved material.
