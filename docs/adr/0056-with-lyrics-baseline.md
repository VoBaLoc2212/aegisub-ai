# ADR 0056: Freeze the supplied-lyrics comparator without real acoustic evidence

- Status: accepted
- Date: 2027-01-01
- Issue: #130 / Roadmap #96

## Context

The Studio entry point now accepts supplied lyrics only for new jobs.
Automatic transcription CER is not a timing baseline. A test that substitutes
entire aligner results cannot expose parsing, dispatch, fallback, anchor,
review, or ASS projection errors. Reading conversion and manual source text
are different identities.

## Decision

Lock the source revision, model IDs and declared optional fusion bindings.
Exercise real Studio submit/TXT entry functions and actual API, job worker,
aligner and render routes with only deterministic synthetic acoustic evidence
and dummy asset paths. Fail if ASR or a real encoder is called. Preserve
requested versus effective control and audit reason. Attach positional
reference IDs only after verifying exact normalized content and structural
integrity. Store exact synthetic surface and span mapping separately from
Japanese readings. Compare default, disabled and genuinely unavailable
enhancement on identical inputs; retain every invalid or rejected job.

Use a versioned synthetic manifest schema and exact deterministic golden
projection. Runtime remains synthetic. Keep real model/data and serving
unchanged; KA09 separately locks evaluation rules before candidate runs.

## Consequences

The comparison can guard deterministic mechanics and source fidelity but
cannot demonstrate real timing gains or release eligibility. Japanese compound
pipes are a baseline structural failure; explicit empty-pipe rests and mixed
anchored input remain unsupported. These limitations cannot be hidden by
counting only valid jobs. Legacy automatic job history and API compatibility
remain. Actual training, private data, frozen test scoring, providers and
production updates need separate approval.
