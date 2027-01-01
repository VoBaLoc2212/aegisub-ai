# Singing V5 feedback contract (v1)

Roadmap #96 / F0 #97. The authoritative offline validator is
`aegisub_ai.feedback.contract`. This is a schema for explicit decisions,
not a collection mechanism, a server route, or permission to run training.

## Safety and meaning

A subtitle save, CHECK clearance, EDITED flag, playback, export, import,
or a model prediction does not grant contribution permission. No record
is created by any of those operations. The local MVP must show a review
action, ask the user what to include, then store only that approved
projection. This contract neither records nor transmits anything itself.

**Local-only is a destination boundary, not a data scope.** It allows
someone to explicitly retain selected timing or text locally for review
without uploading it. Content scope and purpose are independent.
Default consent is null (no approved payload). The current roadmap
authorizes synthetic local testing only. The `authorized_share`
destination describes a possible future permission; no remote service,
upload, real data collection, or model fitting is enabled by this issue.

A source row number, filename, browser draft key, media digest by itself,
or CHECK flag is not a recording-family identity. Real Studio results can
lack a decoder receipt or verified recording-family identity; leave such
fields null and mark the record unpaired. Never invent a receipt to pass
a gate. Unpaired and ambiguous examples remain visible for explicit local
review, but are not positive training examples.

## JSON envelope (all fields required; unknown fields rejected)

| Field | Type / permitted value |
|---|---|
| schema_version | Integer 1 |
| event_id | Lower-case RFC 4122 v4 UUID hex, 32 characters, no hyphens |
| idempotency_key | Independently generated v4 UUID hex, same format |
| created_at | UTC RFC 3339 time, exactly milliseconds, e.g. 2027-01-01T00:00:01.000Z |
| parent_event_ids | Array of distinct event IDs, at most 64; no self-reference |
| supersedes_event_id | Null or one member of parent_event_ids |
| provenance | Object described below |
| event_kind | human_edit, explicit_confirmation, preference, ai_assessment, personal_style |
| operation | timing, text, split, merge, rest, status_only, unchanged, insert, remove, preference, assessment, style |
| decision | Enum constrained by event_kind and operation (see below) |
| relation_status | certain, ambiguous, unpaired; unpaired iff provenance.pairing is unpaired |
| consent | Null or exact object below |
| payload | Scope-filtered exact object below; {} when consent is null |

IDs are opaque, independently random, not derived from a name, path,
text or media. The validated record must be no larger than 128 KiB in
canonical UTF-8 JSON. Reject duplicate JSON object keys, noninteger
numbers, unsupported schema or consent versions, unexpected fields and
invalid Unicode. Error messages identify fields only, never echoes of
submitted values; do not log requests or exception tracebacks containing
submitted data.

### Provenance

| Field | Type |
|---|---|
| pairing | paired or unpaired |
| job_id | Existing immutable source job ID, UUID hex; null if unknown and unpaired |
| retry_parent_job_id | UUID hex of retry parent, or null; cannot equal job_id |
| recording_family | 64 lower-case hex digest of independently verified recording-family identity, or null if unpaired |
| audio_track | Integer 0–255, or null if unpaired |
| time_base | Literal cs (integer centiseconds) |
| model_receipt | 64 lower-case hex digest of immutable model receipt, or null if unpaired |
| decoder_receipt | 64 lower-case hex digest of immutable decoder receipt, or null if unpaired |
| source_revision | 64 lower-case hex digest of canonical AI original payload, or null if unpaired |
| edited_revision | 64 lower-case hex digest of canonical saved revision, always required |

The paired designation in a submitted object is only a declaration.
A caller must independently resolve the immutable source job, retry
parent, recording-family grouping, selected track and receipts. For
admission, pass that trusted independently recomputed binding as
`expected_provenance`; it must match every field. A raw job
object is not a record. Different retry jobs cannot use the same source
binding. Snapshot #98 defines the canonical subtitle payload independently
of UI flags; it should keep unverified provenance nullable. A paired
content/timing correction cannot have equal source and edited revision
digests. Status-only or confirmed unchanged may have equal digests.

Parent validation, when supplied a trusted map of ID to record, resolves
each direct parent, verifies identity and creation order and requires
all immutable source provenance fields to match. The edited digest may
change. The queue must enforce transitive lineage, no cycles, job ownership
and live active supersession/withdrawal state transactionally.

### Decision

| Kind | Decisions | Restrictions |
|---|---|---|
| human_edit | unconfirmed | Observation only, not approval |
| explicit_confirmation | corrected_timing, corrected_text, confirmed_unchanged, uncertain, skip | Actual changed timing/text needed for correction; unchanged operation only for confirmed_unchanged; status_only never a positive correction |
| preference | preferred_a, preferred_b, tie, uncertain, skip | preference operation; explicit candidate comparison, no inferred vote |
| ai_assessment | assessment_pass, assessment_fail, uncertain, skip | assessment operation; separate reviewer receipt, never human confirmation |
| personal_style | intentional_style, uncertain, skip | style operation; local_only and local_review only; not acoustic truth |

Any non-unconfirmed/uncertain/skip decision requires a consent scope.
Uncertain and skip may be local observations without an approved payload.
A preference or assessment with a positive/negative decision must include
the corresponding comparison or assessment payload. A human correction
is not measured accuracy, a reward score, or automatic training consent.

### Consent (fields exact)

| Field | Type / rule |
|---|---|
| version | Integer 1 |
| destination | local_only or authorized_share |
| scopes | Nonempty unique array of statistics, timing, text, features, audio |
| purposes | Nonempty unique array of local_review, aggregate_statistics, model_research |
| granted_at | UTC time, same format as created_at; no later than record creation |
| withdrawn_at | Null or a UTC time no earlier than grant; historical imported snapshot only |
| rights_confirmed | Boolean; must be true for authorized_share or model_research |

Each scope is explicitly selected: no implied hierarchy (audio does not
imply text or timing). Aggregate statistics purpose requires statistics
scope. Local review can retain a selected projection without asserting
rights to distribute or train on it. Model research purpose requires rights
confirmation but does not itself authorize an experiment. A destination
of authorized_share records consent only and does not authorize network
activity in this roadmap.

Withdrawal after append is a **separate durable lifecycle receipt**, not
an update to the immutable event. The `withdrawn_at` field represents
withdrawn imported data and always denies eligibility. The authoritative
queue must also externally apply withdrawal/tombstone state even when
the original field is null.

### Payload (all and only consented scope keys, plus conditional metadata)

| Key | Value |
|---|---|
| statistics | Exact integer counts: before_lines, after_lines, before_units, after_units |
| timing | Object with before/after arrays of lines: each {start_cs,end_cs,units:[{start_cs,end_cs,rest}]} |
| text | Object with before/after arrays of lines: each {text,units:[{text,rest}]} |
| features, audio | Exact object {sha256} referencing consented content only; 64 lower-case hex digest. No bytes, paths, URL, storage key or automatic access |
| preference | Only preference kind; {task,candidate_a,candidate_b}, timing/text task must be scoped; distinct candidate digests |
| assessment | Only ai_assessment kind; {task,reviewer_receipt}, timing/text task must be scoped; reviewer digest |

Use only selected before/after lines, not surrounding lyrics or raw jobs.
One relation per record. Line/timing arrays allow up to 64 lines per
side, at most 512 units per line. Text strings allow up to 16,384 Unicode
characters, preserving exact Unicode and spaces. No implicit trimming
or normalization in the digest. When units are present their exact
concatenation must equal the line text. A rest unit has only literal
whitespace or empty text and `rest:true`; non-rest text has nonblank
content. Bare timing gaps may be left implicit, without invented
syllables. Timing-only scope contains no lyric fields. Start/end are
strict integer centiseconds, 0 to 3,599,999 (ASS limit), end > start;
units are positive, ordered, nonoverlapping and within the line. Timing
and text projections, if both present, share line/unit/rest shape.
Statistics counts must match provided shapes. Split means 1 to multiple,
merge multiple to 1, insert empty before, remove empty after, timing/text/rest/
status_only/unchanged 1 to 1. Preference/assessment/style require nonempty
sides. A confirmed correction must change the matching projected payload.

## Statistics-only projection and risk

`statistics_projection(record)` first validates the record and active
statistics scope, then builds a fresh allowlist object containing only:
schema_version, event_kind, operation, relation_status, decision and
the four counts. No text, times, exact timestamps, event IDs, model
receipts, family digest, user/device identity, path, media or bytes.
This is a minimal local projection, **not proof of anonymity or permission
to transfer**. Rare operation/count combinations, repeated submissions,
small cohorts, network metadata and timing of release can re-identify
contributors. Future publication needs aggregation/minimum-group-size,
deduplication, rate and disclosure controls; no per-event public log.
A lifecycle withdrawal must also be checked by the store before using
a projection derived from the original unwithdrawn event.

## Canonical hashing and browser/Python compatibility

Canonical UTF-8 JSON uses recursively sorted ASCII object keys (lexicographic,
including integer-looking keys), compact separators, no BOM, no Unicode
normalization, JSON escaping of control characters, no floats/NaN/Infinity,
and only JavaScript-safe integers (absolute value <= 2^53-1). Reject lone
surrogates and non-JSON values; max depth 64. Sort keys in the encoded string,
not by inserting keys into a JavaScript object (integer keys would reorder).
The Python helper `canonical_bytes` and browser `canonicalJson` implement
this, with SHA-256 over the resulting UTF-8 bytes.

```python
from aegisub_ai.feedback.contract import canonical_digest, load_record_json
import json
from pathlib import Path
fixture = json.loads(Path("examples/feedback/v1-canonical.json").read_text("utf-8"))
assert canonical_digest(fixture) == "04436d903a8a20f2df308508d9069aa84d1aa919f5037c46872d76010935968e"
# validate a single consented record before storing it:
# validated = load_record_json(record_bytes)
```

```js
// Load frontend/feedback_contract.js before using the helper.
// Call from an explicit review action only, never on save.
const digest = await StudioFeedbackContract.canonicalDigest({
  z: [1, -2, true, null, "普通文 😀", "a\nb", "x\u0301"],
  a: {"10": "ten", "2": "two"}
});
console.assert(digest === "04436d903a8a20f2df308508d9069aa84d1aa919f5037c46872d76010935968e");
const eventId = crypto.randomUUID().replace(/-/g, "");
```

Neither helper reads media, storage or network. Web Crypto availability
must be checked; if unavailable, keep ordinary subtitle save functional
and disable feedback actions rather than inventing hashes.
F0 delivered the JS module; #98 loads it inertly in Studio with the
explicit [snapshot adapter](FEEDBACK_SNAPSHOT.md) and asset wiring. Python is the authoritative
validation boundary for untrusted inputs; parsing browser JSON would
otherwise lose duplicate keys.

## Lifecycle, idempotency and migration

- Append immutable event and canonical body digest under the opaque ID
  and idempotency key; repeat an identical ID/key/body returns original
  receipt, conflicting reuse is rejected. Keep receipt and active state
  separate from event contents. A saved timeline can change without
  mutating the old event.
- An explicit new approval can supersede a prior record, linking its
  parent ID; it is not an independent example. Never count superseded
  or withdrawn records toward a dataset. Keep only minimal
  lifecycle and anti-resurrection receipts when content is deleted.
- Revocation blocks queue, upload, projection use and admission while
  racing transfers are cancelled/handled; deletion of a local project
  must not silently erase separately approved shared-withdrawal obligations.
  #100 implements local transactions and state, #103/#104 future mock
  receipt flows. No transfer exists today.
- v1 is the only accepted version. Unknown versions are quarantined,
  not coerced; no automatic upgrade of consent or guessing missing fields.
  Legacy browser drafts remain editable without becoming feedback.
  Migration creates a new validated record only after deliberate review
  and correct versioned consent; old IDs and withdrawals remain protected.

## Validator API and admission

`validate_record(record, *, expected_provenance=None, parent_records=None)`
returns a validated deep copy or raises a field-only
`FeedbackValidationError`. `load_record_json(raw)` is the strict
UTF-8 parser for untrusted text/bytes (rejects duplicate keys and
noninteger numbers). `canonical_digest` and `statistics_projection`
are pure functions. They do not perform storage, submission or fitting.

`admission_eligible(record, *, expected_provenance=None,
parent_records=None, withdrawn=True, research_authorized=False)`
is only a conservative **preliminary offline gate**. It defaults to
false unless an independently authorized research decision is provided,
the authoritative store confirms not withdrawn, exact verified paired
provenance matches, all referenced parents resolve, relation is certain,
rights and model research purpose are explicit, and the human
confirmation contains a changed applicable timing/text projection.
Status-only, human observation, preference, assessment, personal style,
unpaired/ambiguous and confirmed unchanged are not positive corrections.
Local-only may pass this preliminary gate only for explicitly authorized
local research, never transmission. Ordinary MVP local_review
confirmation remains ineligible regardless of EDITED. Final F5 admission
also needs supersession/tombstone, evidence/recording-family split,
consent and authority, task-level quality and frozen-holdout gates.
The current roadmap authorizes no real fitting, no publication and no
serving model changes.

## Synthetic evidence

`examples/feedback/v1-valid.json` (13 entirely synthetic events) and
`v1-invalid.json` (9 invalid variants) cover timing, text, split, merge,
literal rest, CHECK-only, explicit preference/assessment, style, unchanged,
unpaired, unconfirmed and statistics-only cases. They contain no song,
real source, media or personal data. The shared canonical fixture is
`v1-canonical.json`. Tests are standard Python unittest and Node test
runner, offline, with no server or external dependency.

```powershell
python -m unittest discover -s tests -p test_feedback_contract.py -v
node --test tests/studio_feedback_contract.test.js
```

F0 does not implement a queue, browser review UI, data admission, provider
integration, or training. Those remain separate gated roadmap tasks.
