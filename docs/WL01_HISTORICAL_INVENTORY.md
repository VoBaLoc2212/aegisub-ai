# WL01 — Historical With Lyrics metadata inventory (#179)

**Disposition:** Metadata audit completed; operational reference extraction,
real import measurement, media reselection, fitting and feedback admission
remain blocked on selected-track/clock evidence or additional task-specific rights.
This is a metadata census, not a benchmark or a real-data training decision.

## Scope and evidence lineage

The approved historical corpus has 108 slots, not 108 independently
consented feedback examples. Reuse #45's verified counts and #62's protected
identity receipts without expanding or searching the source archive.
The exact allowlist is the existing expanded lineage, timing manifest,
recognition-only manifest, verified pair-index CSV, and corpus summary, all
inside the local workspace's staged data-expansion-v3 metadata. The
canonical lineage digest, child metadata byte digests and source identity
digest are verified; the independent legacy snapshot in the pinned lineage
must match both protected partitions exactly. The original pair-index is
132 rows: 108 train, 12 validation and 12 frozen identities. Only the train
projection is written to the private inventory. No audio, ASS, labels,
feature arrays, checkpoint bytes or protected payload are opened, hashed
or resolved. A referenced path is metadata, not proof that a file can be
opened, that its clock/stream matches, or that the use is authorized.

The workspace CLI uses five fixed metadata filenames, rejects paths escaping
its workspace, never follows source paths in the manifests, and requires the
108/104 slot/group census. Unknown or inconsistent receipt lineage fails the
audit before it writes a new inventory. The load path shares the pure
partition verification from the earlier boundary-label audit, not its
payload verification or extraction functions.

## Per-task primary dispositions

The versioned WL01 local inventory records one state and reason for each
recording slot and task. Duplicate ID, path or receipt claims are counted as
duplicate; all colliding slots fail closed. Conflicting identity or permission
is quarantined, missing receipt/reference is missing, and unconfirmed or
denied task rights are restricted. The weak recognition-only pair cannot
enter timing supervision. Selected-track/clock evidence is an independent
requirement, not inferred from historical lag or duration. Group counts are
distinct within each disposition; a mixed family may occur in more than one
disposition, so only recording counts must sum to the exact slot denominator.

On January 2 the owner confirmed rights and approved local real baseline
measurement on the existing 107 verified timed train pairs, including
read-only reference extraction. The bounded owner scope receipt permits
only those two operations; no new media copy, fit, frozen access or
external transfer. The CLI records this generic scope receipt but cannot
establish selected track/timebase from the existing metadata. Historical
pairing does not establish current rights for other tasks, new corrections,
or verified acoustic labels.
The pure synthetic classifier can test granted scopes independently without
pretending that those fixtures are actual owner permissions. #105 remains
the separate authority and admission gate for real feedback; #132 requires
a verified positional unit relation in addition to F5.

| Task | Eligible slots / families | Restricted slots / families | Missing slots / families |
|---|---:|---:|---:|
| Metadata inventory | 108 / 104 | 0 / 0 | 0 / 0 |
| Historical timing preflight (metadata-only) | 107 / 103 | 1 / 1 | 0 / 0 |
| Reference extraction (WL02) | 0 / 0 | 1 / 1 | 107 / 103 |
| Baseline measurement (WL06) | 0 / 0 | 1 / 1 | 107 / 103 |
| Real ASS import measurement (WL04) | 0 / 0 | 108 / 104 | 0 / 0 |
| Media reselection (WL05) | 0 / 0 | 108 / 104 | 0 / 0 |
| Timing supervision | 0 / 0 | 108 / 104 | 0 / 0 |
| Acoustic supervision | 0 / 0 | 108 / 104 | 0 / 0 |
| Newly confirmed owner feedback | 0 / 0 | 108 / 104 | 0 / 0 |

Every task has exactly 108 dispositions. Duplicate and quarantined counts are zero in this verified metadata census.
The 107 timed rows have bounded reference/baseline rights but remain
missing selected-track/clock receipts for those uses. Other operational
tasks have unknown rights and are restricted; one weak-only row is
timing-ineligible. Zero track/clock receipts verified for new use. All 108 historical rows are
restricted as new owner feedback. Actual newly admitted feedback: zero.
This preserves declared identity receipts only, not an assertion of fresh
frozen payload verification.

The public [aggregate](../examples/feedback/wl01-historical-inventory-aggregate.json)
contains no row IDs, families, filenames, paths, media, label contents or
private receipt hashes. Zero media copies, payload reads, fits, and release
actions. The private detail ledger contains only train slot/family IDs,
supervision type and reason codes; it does not contain raw media paths or
lyrics. Both versioned local output files remain inside ignored workspace
outputs. No cleanup, external upload, model change or protected scoring.

## Reproduction

Run from the approved workspace root, after merging the implementation:

~~~powershell
.\workspace.bat -- -B -m unittest tests.test_wl01_inventory -v
.\workspace.bat -- -B -m aegisub_ai.v2.wl01_inventory --record-owner-baseline-scope
~~~

The first command is synthetic; the second is explicitly the metadata-only
census, not a real inference command. The optional flag records the dated owner scope in the census receipt; it
is not an authority check or execution permission, and defaults to absent.
The historical census was run in the
isolated issue worktree against the pinned workspace metadata. Repeated
builds with identical metadata generate identical details and aggregate.
Synthetic tests cover missing receipts, rights conflicts, duplicate paths
and digest claims, weak-only rows, protected inputs, exact denominator
conservation and order independence.

## Handoff

The owner-scoped verification population is **107 recordings / 103
families**, not zero candidates. WL02/WL05 may verify the authorized
read-only inputs and clock/track evidence for these candidates before an
operational admission decision; this avoids circularly requiring admission
before verification. The load_historical(workspace, record_owner_scope=True)
API returns the in-memory train-only metadata projection with slot scope,
family, receipt strings and three original path references in WAV, label,
ASS order. Treat those paths as untrusted metadata: independently bind the
permitted local artifact and reject any source outside the approved workspace.
Do not publish or log the returned rows or path references. The inventory
does not authorize distinct media-reselection experiments, feedback
collection or fitting by itself.


- **WL02:** implement synthetic text/reference separation and invariance now;
  actual ASS extraction has bounded owner rights but requires verified
  selected track and reference clock, plus existing verified labels; no
  reference timestamps/separators may enter primary predictor inputs.
- **WL03:** lock partitions and exposure using identity receipts only;
  this census is not independent evidence, and historical training exposure
  cannot become unseen validation.
- **WL04:** exercise synthetic importer and transactional preservation; actual
  selected-track ASS import coverage requires the same per-task evidence.
- **WL05:** test reselection without retention synthetically; measured use
  requires source identity, selected stream, clock/offset and revision
  verification and explicit local operation scope.

Unknown evidence is recorded as unavailable; downstream independent synthetic
work can proceed, but no positive actual training or performance claim.
