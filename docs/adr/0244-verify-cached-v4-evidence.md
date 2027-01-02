# ADR 0244: Verify cached V4 eligibility evidence

## Context

Issue #244 identified a coordinator-only gap: an existing test report was
accepted without verifying its lock digest, candidate identity or aggregate
release decision. A changed candidate could raise before revoking an earlier
positive registry flag. An absent report could also cause an automatic test
invocation after a prior attempt.

## Decision

Before accepting cached reports, bind the exact bytes of the validation
report and lock to the current evaluator source fingerprints (including the
candidate and manifest identities), verify validation selection/calibration and
flags, validate the recorded test lock digest and recompute only the release
gate from existing aggregate counters. Preserve previously recorded artifact
digests. A legacy summary filename is acceptable only with the same proof;
if both filenames exist they must contain equivalent valid reports. Revoke
registry release eligibility before verification; publish it again only on
verified evidence. A new validation completed in the same fresh invocation
may retain the existing first-test flow, but any existing lock lacking valid
test evidence fails closed without automatic test recovery. Explicit dataset
contexts and failed-gate diagnostics retain their existing restrictions.

## Consequences

Historical reports remain immutable; their raw flags do not authorize release.
Unprovable or stale evidence fails closed and requires separate operator
review. Verification hashes the existing source manifest and candidate
artifacts; it does not load model weights, enumerate holdout rows, open test
audio/features or rerun scoring. This is consistency verification, not a
cryptographic signature or independent remeasurement. It does not protect
against an actor that can rewrite every local artifact and its registry
together. Production checkpoints and datasets are unchanged.
