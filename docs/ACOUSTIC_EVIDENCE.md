# CL08 — bounded local acoustic evidence, synthetic prototype

Roadmap #96, issue #127. Status: **no-go for persistent capture**; keep
normal Generate and local review unchanged. This prototype is not imported
by Studio, the backend worker, or any learning route. It cannot open a
media file or accept raw samples. No model, provider, account, real
recording, capture activation, sync, export of features or fitting.

## Scope and lifecycle contract (proposed, not enabled)

A new, separate, explicit pre-Generate control would have to explain that
even distilled acoustic features can be identifying, reveal private
content, and allow inference about a recording. The control is independent
of F0 review consent, CL01 draft capture, CL02 optional history counters and
ordinary playback. Default off; never infer authorization from a Save,
Generate, imported ASS, EDITED, CHECK clearance, project title or existing
permission. No backfill or retry reuse. One explicit opt-in grants one
Generate for a specific independently verified source and track; separate
rights confirmation required. A proposed **cl08-local-features-v1** sidecar
scope has purpose local-alignment-research and destination local_only only.
It is deliberately NOT a migration of the F0 v1 schema; no feature payload
is accepted by the current queue. No automatic learning label or admission.
Real source pairing is currently unavailable (F0 requires independently
verified recording family, track, model/decoder and source revision).
A synthetic recipe receipt is not evidence of a real match.

Preview should disclose capture size, duration, coverage, extractor and
expiry before consent; exposure is limited to local alignment review.
Separate explicit authorization is required for any later processing,
research, sharing or supervised learning. A future implementation would
need a versioned consent migration, independent pairing and authorization
verification, an approved durable private store, and independent privacy
review before any real capture. No raw audio or video fallback.

## Fixed numerical policy (before running)

| Parameter | Fixed value |
|---|---:|
| Source maximum duration | 60 seconds |
| Clock | integer centiseconds, origin 0, 2cs frames; toy source 1000 Hz |
| Track | one track (synthetic track 0), no implicit mixing |
| Window maximum | 2 seconds, aligned 20ms endpoints |
| Windows / aggregate cover | 4 / 8 seconds maximum, disjoint ordered |
| Per artifact / per project | 8192 / 16384 serialized bytes |
| Entire prototype / artifact cap | 65536 bytes / 32 artifacts |
| Consent / dependent count cap | 64 / 64 |
| Lifetime | at most 86400 seconds after consent, no auto-renew |
| Disk reserve (simulated) | 256 MiB consistent with #102 |
| Toy success gate | >=90% target recall, zero FP, p90 <=40ms, <=64KiB/min retained |
| Individual dependent gate | independent pairing, >=90% recall, zero FP, max <=40ms; zero targets abstains |

The toy extractor synthetic-envelope-delta-u8-v1 summarizes each
20ms frame by mean absolute sample and mean adjacent absolute
difference (integer quantization). Each row has frame start cs and two
numeric summaries; no raw waveform, phase, lyrics or file names.
Source recipe receipt, track, extractor, coverage, duration, clock, scope,
purpose and local destination are bound into canonical ASCII JSON.
A local SHA-256 over exact bytes is verified along with strict re-extraction
from the synthetic recipe before eligibility. The receipt is private
metadata, not an identity proof or anonymization. Real re-extraction would
require independently verified reselected media, which this prototype
does not possess. No digest of actual media is introduced.

## Synthetic experiment

Reproduce from a checkout using the workspace Python:
```powershell
python -B -m unittest discover -s tests -p test_feedback_acoustic_evidence.py -v
python -B -m aegisub_ai.feedback.acoustic_evidence
```

Four invented six-second non-musical deterministic signal recipes (small
integer noise, isolated impulses, steady oscillation and quiet control),
24 seconds total, nine annotated transient targets. No speech/music,
recognizable melody, file uploads or real audio. Three fixed windows
[40,100), [240,300), [440,500) cs are identical across recipes and not
adapted to target locations. Full reselection processes all frames
on-demand without a stored artifact; the off control has no evidence.
Detector fixed at mean absolute >=35 and mean difference >=65; one-to-one
match within 4cs. No threshold or window retuning after measurement.

| Mode | Matches / 9 | Misses | FP | p90 absolute error | Stored bytes / 24s | Bytes/min | Peak modeled temp+artifact | Runtime observed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Off | 0 | 9 | 0 | unavailable | 0 | 0 | 6000 B | 0.146ms |
| Explicit reselection | 9 | 0 | 0 | 10ms | 0 | 0 | 6000 B | 31.401ms |
| Bounded windows | 7 | 2 | 0 | 10ms | 5191 | 12978 | 7431 B | 51.882ms |

Runtime is one observed wall-clock pass across the four recipes, including
mock consent, capture/retrieval, integrity re-extraction and scoring;
overhead vs off about 31.3/51.7ms respectively. Not production latency/RSS
or a distribution. Peak modeled bytes are the largest simultaneous
virtual 6000-byte disposable input buffer plus retained canonical body
(also compare ephemeral serialized full rows); not actual video, Python
heap or physical disk. Test prints fresh runtime. Byte totals include
canonical envelope, not virtual registry overhead. Fixed object counts
bound metadata; actual durable storage/WAL accounting would need #102.
The bounded candidate passes storage and matched-error checks but
misses two sparse targets, recall 77.8%, below 90%. Quiet/no-support
individuals and sparse coverage cannot create an eligible dependent
record. Missing evidence and unmatched coverage remain ineligible for
acoustic tasks. Reselection passes this toy detector, not actual lyrics
alignment. Favor default-off, explicit reselection research rather than
persistent capture; neither is approved for real data or production.

## Failure, deletion and storage/privacy distinction

The implementation is an in-memory, synthetic-only virtual registry and
disposable input-buffer model; no filesystem writes or network. It models
reserve/check/commit, pending interrupted write, recovery discard, consent
expiry, wrong source/owner/track, corrupt bytes, duplicate use, confirmed
project deletion, withdrawal and dependent invalidation. Pending or corrupt
data never reads eligible. Withdrawal removes its own virtual artifacts and
dependencies, not unrelated projects. Expired data immediately invalidates
reads; explicit recover removes artifacts/consents. No forensic erasure or
unlearning claim. Quota or invalid coverage skips capture while normal
synthetic generation still succeeds. Success, failure, cancellation and
modeled crash clear the temporary buffer; no raw fallback. This is a
simulation of lifecycle ordering, not a durable process-crash proof.
The 13 focused tests include an actual Store.cleanup_videos regression using isolated dummy nonmedia files: three terminal states remove their exact temporary file and registration; running/queued retain both; all five job metadata rows remain. No feature file is created.
The existing real temporary-video registration/terminal cleanup in
backend/store.py and API's reattachment checks are unchanged. No new hook
or route can intercept or retain a real upload. A future real prototype
would need atomic #102 staging reservations, reference-safe expiry,
hardlink/reparse/unknown-file protections and tests of actual crash,
disk-pressure and video cleanup paths before activation.

On-demand reselection has no new retained features but requires user
interaction, independent source/track/timebase comparison and transient
processing; it cannot authorize reuse of an old upload. Bounded features
retain less than raw but still expose acoustic signatures and temporal
activity; compact size is not proof of privacy. Off provides no acoustic
supervision, and timing edits alone are not audio-conditioned evidence.
All decisions and numeric results above are synthetic; preserve existing
With Lyrics serving, holdouts and local review. No model improvement,
real consent, storage deployment or learning claim.
