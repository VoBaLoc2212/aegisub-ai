# Personal display timing profile (F11/CL10, #106)

Personal display choices are separate from AI confidence, feedback consent,
acoustic correction and model training. Studio exposes **Personal display
timing** beside Manual Editor and Review corrections when a completed result
is available. This feature is off by default and runs entirely in the
browser. It does not send events to the local feedback queue or any remote
service. No profile is read/written by ordinary Generate, retry, Save,
history, project deletion or regular export actions.

## User flow

1. Save a locally corrected timeline as usual. Opening the profile alone
   does not capture an example. Enable the local-only switch.
2. Inspect candidate start/end changes from the exact immutable AI result
   and saved revision. Select individual examples that reflect deliberate
   display style and separately confirm that they are personal preferences.
   Nothing is selected by default. Explicit style confirmation here is
   independent from #101's consented local-review queue.
3. After five distinct selected examples across at least two local job
   groups, inspect the A/B preview. A is the original saved timeline (or AI
   result when no edit exists). B is a bounded proposed copy. Attached
   playable media permits explicit bounded A/B time-window audition; no
   attachment is required for timing comparison.
4. Select Apply to copy, then optionally export an independent ASS copy
   (plain, k or kf). Undo copy immediately returns to A; the ordinary
   preview, timeline, original AI result, Save and regular exports were
   never changed. Downloaded copies bear an explicit display-only marker.
   Studio refuses to import that known marked copy as an acoustic
   correction; this is not a cryptographic guarantee against externally
   edited or stripped markers.
5. Disable to obtain a neutral preview while retaining examples.
   Withdraw an individual example or confirm Delete all and reset to
   erase the local key and disable the profile. Profile retention is
   independent of project history: deleting a job does not secretly
   recreate or remove previously explicit preferences.

All labels are Vietnamese/English, with the existing English fallback
for other interface languages. No provider credentials or media uploads
are needed.

## Local schema and privacy

One origin-local key, studio.personal.display.v1, contains version 1,
an enabled boolean and at most 256 examples (100 KiB maximum read).
Each record has six fields:

| Field | Meaning |
|---|---|
| key | Canonical digest of a domain-separated job group, source revision and exact source-row index |
| group | Domain-separated opaque digest of the job ID, not verified recording identity |
| source | Canonical AI source revision receipt |
| revision | Canonical saved revision receipt |
| start_cs, end_cs | Signed integer centisecond display offsets |

The store accepts no other fields; never stores lyrics, names, full
timelines, timestamps, audio, features, raw job IDs or account identifiers.
These are pseudonymous local receipts, not anonymous public data.
Browser storage is not encryption; other same-origin privileged scripts
or browser access can read it. Do not export it or treat the group count
as independent-recording evidence.

The explicit immutable comparison reuses F1a and F1b locally: exact
one-to-one unambiguous timing-only relations, identical text and absolute
karaoke/rest units, no unit edits or segmentation changes, and nonzero
offsets within +/-200 cs. Imported style is allowed only via the same
deliberate selection; it is not an acoustic label. History events, split,
merge, status flags, edits to lyrics or units, repeated no-op saves and
ambiguity provide no example. Candidates are bounded and read only on
opening this panel.

Confirm by stable key, not by append: same key/revision is idempotent,
later confirmed revision supersedes it, and a confirmed changed source
replaces incompatible examples in that group. A withdrawn record can only
return by a new explicit confirmation. Recompute median from the current
list. Require five examples from two job groups; clamp each median to
+/-50 cs (500 ms), using the integer midpoint truncated toward zero for
even counts. Neutral otherwise. No optimizer, model artifact or network.

Same-origin Web Locks serialize mutations, with exact stored-byte CAS
and current project/saved-revision checks. Cross-tab storage events
invalidate open previews; stale writes and blocked storage fail closed.
Browsers without Web Locks may inspect neutral state but cannot mutate.
Ordinary Save/export is independent of profile failures.

## Timing safety

Never mutate the source or re-time absolute karaoke unit clocks. Compute
a fresh copy from A (reject applying to B). Clamp line-start/end to
media boundaries, unit coverage and each original inter-line gap's
midpoint, preventing two expansions from overlapping. Skip existing
overlapping/unsorted neighbors, CHECK, out-of-media, locked/unsupported
or inverted rows. Preserve text, statuses, rests, row ordering and
absolute unit boundaries exactly. Repeat Apply is idempotent; changed
profile/source invalidates a copy. Output is not loaded into the editor.

This is an interpretable display profile, not a learned adapter.
A future local adapter (#137) requires separate reviewed evidence,
independent recording groups, synthetic/offline controls and reproducible
preference-workload improvement over this median baseline without timing
regression. No recognition or acoustic accuracy benefit is claimed.
