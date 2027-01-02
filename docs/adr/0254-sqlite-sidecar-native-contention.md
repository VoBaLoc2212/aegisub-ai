# ADR 0254: Retry native contention only during SQLite sidecar resolution

- Status: accepted for implementation; hosted verification pending
- Related: #254, #248, and ADR 0241

## Context

The four implementation PRs and integrated regression PR passed their
required checks and merged. The first integrated main push at
`cb23c0d3ee9a457b39c9fea9d43f2f5dc28f9dc2` then failed one of 1173
Windows Python tests, `test_worker_success_and_download` (Tests run
53287192441, Windows job 165023222590). The traceback identifies
`sqlite_sidecar` at strict resolution of the fixed SHM leaf, with native
WinError 5. The Ubuntu and CodeQL jobs passed. This is a different
failure branch from the absent/replaced-leaf handling in ADR 0241.
The precise native scheduling interleaving is not known.

## Decision

Within the existing four-attempt sidecar loop only, retry a
PermissionError from strict leaf resolution when its native Windows
code is 5, 32 or 33. Delays are 10, 20 and 30 ms (at most 60 ms in
one call). Revalidate the canonical root and all leaf metadata on each
attempt, including after an observed denial. A fourth denial or an
unrelated error propagates unchanged. The code never returns a leaf on
the basis of the error alone, never accepts previously inconsistent
spelling, and never disables alias, hardlink, reparse or kind checks.
The generic exact_path and owned_path guards, fixed sidecar names,
persistent database guard, and user-controlled paths are unchanged.

This is a bounded recovery for an ordinary SQLite lifecycle transition,
not a guarantee against malicious concurrent filesystem mutation or
persistent OS access failure. A durable permission denial remains an
error. No broad retries of database operations, ASR, or user I/O.

## Consequences

Synthetic regression against the original code reproduced 3 subtest
failures and 4 errors across the initial three methods. The final
four new test methods exercise transient native codes, persistent and
unrelated denial, canonical alias, wrong-type replacement and renewed
root/leaf reparse checks. Existing path-boundary and worker tests remain
enabled. Exact local focused Windows run: 40 tests, 39 pass, 1 host
symlink skip, no failures. The affected real synthetic worker test passed 40/40 repeated executions.
Fresh hosted Windows/Ubuntu/ADR/CodeQL are tracked in the PR receipt.
The original failing main run remains historical evidence. All tests
use disposable synthetic files; no actual model or data/frozen split.
