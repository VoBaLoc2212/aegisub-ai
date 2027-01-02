# ADR 0247: Recover recognition caches without destructive invalidation

- Status: accepted for engineering implementation; hosted CI pending
- Related issue: #247 (Phase 4)

## Context

The local `train_batch.py` path calls `batch.prepare` for every source
pair. The existing cache lookup assumes every JSON entry is usable.
A truncated JSON document throws instead of regenerating, and the
existing timing validator does not validate the structure or all
fields consumed by phrase grouping and profile learning. A malformed
entry can therefore cause repeated skips or downstream failures.

The existing `batch.dump` writes one predictable, shared `.part` path.
Concurrent workers for the same cache key can collide, truncate one
another's file, or attempt to publish a disappearing temporary file.
The function is also used for local batch reports and profile output.

## Decision

Keep the `batch-1` cache key and existing compatible `aegisub-words-1`
format. Validate a nonempty list of word dictionaries, positive integer
duration, real integer timestamps and segment IDs, boolean plain flags,
string text, numeric probability/dip, and existing timing ordering and
bounds. Reject malformed UTF-8/JSON, duplicate keys, nonstandard JSON
constants, impossible consumed fields and unpaired Unicode surrogates.
Allow legacy cache entries without language metadata and unknown extra
metadata; validate language when provided.

A missing or invalid cache entry is a miss. Do not rename, unlink,
truncate or copy the corrupt cache path: a competing worker may already
have published a valid replacement. Logical isolation means invalid
content is never returned or passed to training. Call recognition once
in that operation and validate its result. Re-read the path before
publication and use an already-visible valid replacement where possible.
If recognition fails, leave the path intact and report the failure.
The next explicit operation may attempt recovery again.

Serialize complete JSON to an exclusively created temporary sibling with
a unique name, close it, then atomically replace the destination. Clean
up only the temporary path owned by this call, including after write
or replace failures. Reject non-finite numbers at serialization. Never
delete the destination as part of recovery. If simultaneous complete
validated writes race after the recheck, either one is valid and the
last successful atomic replace wins. Readers do not observe a partially
published document on filesystems supporting atomic same-directory
replace.

On Windows, simultaneous native replacements can fail with access denied
(WinError 5), as reproduced by the two-writer synthetic test. Bound
publication to four attempts only for native access-denied, sharing or
lock violations (5, 32, 33), with delays of 10, 20 and 30 ms. Persistent
contention and all unrelated I/O failures are surfaced; ordinary read
failures are not mistaken for corruption. Recognition is never retried
by this publication mechanism.

## Consequences

No new dependency, cache migration, model change, or dataset access is
required. Compatible cache hits still avoid recognition. A recovered
entry counts as uncached because the operation performed recognition,
even when a competing valid replacement is reused. Two independent
workers may perform redundant recognition on simultaneous misses; this
is not a distributed single-flight lock. Atomic visibility is not a
guarantee of durability against sudden machine power loss or protection
against an administrator racing arbitrary filesystem changes. Hard
process termination may leave its uniquely named orphan `.part`;
no automatic sweep can safely identify other active writers, and
subsequent operations ignore those files.

Regression coverage: valid/legacy hits, 30 malformed encoding/JSON
and invalid-schema variants, recognition failures, wrong file type
and genuine read errors, valid competing publication, isolated failed
writers, interrupted writes, persistent native publication error,
simultaneous threaded writers and independent spawned processes.
Existing synthetic train/test separation remains covered.

Local Windows verification uses Python 3.12.16 and existing workspace
dependencies. The 15-case focused batch suite passed with no skips,
including 13 new cache tests. The simultaneous-thread and independent-
process tests were repeated 20 times (40/40 successful). The original
nine-test baseline experiment demonstrated failures before the fix;
the first concurrent test against the initial atomic implementation
then exposed native WinError 5, which the bounded publication fix
addresses. Hosted Windows, Ubuntu, and CodeQL results are tracked in
the corresponding PR. No production checkpoint, recognition engine,
media collection, or frozen-test data was accessed.
