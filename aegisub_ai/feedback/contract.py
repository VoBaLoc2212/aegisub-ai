"""Offline, versioned feedback record contract. No I/O or training side effects."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import hashlib
import json
import re
import uuid
from collections.abc import Mapping

SCHEMA_VERSION = 1
CONSENT_VERSION = 1
MAX_CS = 3_599_999
MAX_LINES = 64
MAX_UNITS = 512
MAX_RECORD_BYTES = 131_072
SAFE_INTEGER = 2**53 - 1
SCOPES = frozenset({"statistics", "timing", "text", "features", "audio"})
PURPOSES = frozenset({"local_review", "aggregate_statistics", "model_research"})
PROVENANCE_KEYS = frozenset({
    "pairing", "job_id", "retry_parent_job_id", "recording_family", "audio_track",
    "time_base", "model_receipt", "decoder_receipt", "source_revision", "edited_revision",
})
OPERATIONS = frozenset({
    "timing", "text", "split", "merge", "rest", "status_only", "unchanged", "insert",
    "remove", "preference", "assessment", "style",
})
DECISIONS = {
    "human_edit": frozenset({"unconfirmed"}),
    "explicit_confirmation": frozenset({
        "corrected_timing", "corrected_text", "confirmed_unchanged", "uncertain", "skip",
    }),
    "preference": frozenset({"preferred_a", "preferred_b", "tie", "uncertain", "skip"}),
    "ai_assessment": frozenset({"assessment_pass", "assessment_fail", "uncertain", "skip"}),
    "personal_style": frozenset({"intentional_style", "uncertain", "skip"}),
}
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_ID = re.compile(r"[0-9a-f]{32}\Z")
_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z\Z")


class FeedbackValidationError(ValueError):
    """Bounded, field-only failure; never includes submitted values."""


def _fail(field):
    raise FeedbackValidationError("Invalid feedback field: " + field)


def _object(value, keys, field):
    if type(value) is not dict or set(value) != set(keys):
        _fail(field)
    return value


def _choice(value, choices, field):
    if type(value) is not str or value not in choices:
        _fail(field)


def _integer(value, lo, hi, field):
    if type(value) is not int or not lo <= value <= hi:
        _fail(field)


def _bool(value, field):
    if type(value) is not bool:
        _fail(field)


def _string(value, max_chars, field):
    if type(value) is not str or len(value) > max_chars:
        _fail(field)
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeError:
        _fail(field)


def _sha(value, field, nullable=False):
    if nullable and value is None:
        return
    if type(value) is not str or not _HEX.fullmatch(value):
        _fail(field)


def _id(value, field, nullable=False):
    if nullable and value is None:
        return
    if type(value) is not str or not _ID.fullmatch(value):
        _fail(field)
    # Existing Studio job IDs are UUID hex; event keys must be opaque v4 UUIDs.
    parsed = uuid.UUID(hex=value)
    if parsed.version != 4 or parsed.variant != uuid.RFC_4122:
        _fail(field)


def _timestamp(value, field, nullable=False):
    if nullable and value is None:
        return
    if type(value) is not str or not _TIME.fullmatch(value):
        _fail(field)
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ")
    except ValueError:
        _fail(field)


def _choices(values, choices, field, *, nonempty=False):
    if type(values) is not list or len(values) > len(choices) or (nonempty and not values):
        _fail(field)
    for value in values:
        _choice(value, choices, field)
    if len(set(values)) != len(values):
        _fail(field)


def _canonical(value, depth=0):
    if depth > 64:
        _fail("canonical_json")
    if value is None or type(value) is bool:
        return
    if type(value) is int:
        _integer(value, -SAFE_INTEGER, SAFE_INTEGER, "canonical_json")
    elif type(value) is str:
        _string(value, MAX_RECORD_BYTES, "canonical_json")
    elif type(value) is list:
        for child in value:
            _canonical(child, depth + 1)
    elif type(value) is dict:
        # ASCII object keys make Python sorting agree with JS code-unit order.
        for key, child in value.items():
            if type(key) is not str or not key.isascii():
                _fail("canonical_json.keys")
            _canonical(child, depth + 1)
    else:
        _fail("canonical_json")


def canonical_bytes(value):
    """Canonical UTF-8 JSON: ASCII keys, sorted, no spaces, JS-safe integer values."""
    _canonical(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def canonical_digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _provenance(p):
    _object(p, PROVENANCE_KEYS, "provenance")
    _choice(p["pairing"], {"paired", "unpaired"}, "provenance.pairing")
    nullable = p["pairing"] == "unpaired"
    _id(p["job_id"], "provenance.job_id", nullable=nullable)
    _id(p["retry_parent_job_id"], "provenance.retry_parent_job_id", nullable=True)
    if p["retry_parent_job_id"] is not None and (
        p["job_id"] is None or p["retry_parent_job_id"] == p["job_id"]
    ):
        _fail("provenance.retry_parent_job_id")
    _choice(p["time_base"], {"cs"}, "provenance.time_base")
    if p["audio_track"] is not None or not nullable:
        _integer(p["audio_track"], 0, 255, "provenance.audio_track")
    for k in ("recording_family", "model_receipt", "decoder_receipt", "source_revision"):
        _sha(p[k], "provenance." + k, nullable=nullable)
    _sha(p["edited_revision"], "provenance.edited_revision")


def _consent(c, created_at):
    if c is None:
        return frozenset()
    _object(c, {"version", "destination", "scopes", "purposes", "granted_at",
                "withdrawn_at", "rights_confirmed"}, "consent")
    _integer(c["version"], CONSENT_VERSION, CONSENT_VERSION, "consent.version")
    _choice(c["destination"], {"local_only", "authorized_share"}, "consent.destination")
    _choices(c["scopes"], SCOPES, "consent.scopes", nonempty=True)
    _choices(c["purposes"], PURPOSES, "consent.purposes", nonempty=True)
    _timestamp(c["granted_at"], "consent.granted_at")
    _timestamp(c["withdrawn_at"], "consent.withdrawn_at", nullable=True)
    _bool(c["rights_confirmed"], "consent.rights_confirmed")
    if c["granted_at"] > created_at:
        _fail("consent.granted_at")
    if c["withdrawn_at"] is not None and c["withdrawn_at"] < c["granted_at"]:
        _fail("consent.withdrawn_at")
    if c["destination"] == "authorized_share" and not c["rights_confirmed"]:
        _fail("consent.rights_confirmed")
    if "model_research" in c["purposes"] and not c["rights_confirmed"]:
        _fail("consent.rights_confirmed")
    if "aggregate_statistics" in c["purposes"] and "statistics" not in c["scopes"]:
        _fail("consent.scopes")
    return frozenset(c["scopes"])


def _interval(start, end, field):
    _integer(start, 0, MAX_CS, field + ".start_cs")
    _integer(end, 0, MAX_CS, field + ".end_cs")
    if end <= start:
        _fail(field)


def _timing_rows(rows, field):
    if type(rows) is not list or len(rows) > MAX_LINES:
        _fail(field)
    counts = []
    for row in rows:
        _object(row, {"start_cs", "end_cs", "units"}, field + ".line")
        _interval(row["start_cs"], row["end_cs"], field + ".line")
        units = row["units"]
        if type(units) is not list or len(units) > MAX_UNITS:
            _fail(field + ".units")
        cursor = row["start_cs"]
        rests = []
        for u in units:
            _object(u, {"start_cs", "end_cs", "rest"}, field + ".unit")
            _interval(u["start_cs"], u["end_cs"], field + ".unit")
            _bool(u["rest"], field + ".unit.rest")
            if cursor > u["start_cs"] or u["end_cs"] > row["end_cs"]:
                _fail(field + ".unit")
            cursor = u["end_cs"]
            rests.append(u["rest"])
        counts.append(tuple(rests))
    return counts


def _text_rows(rows, field):
    if type(rows) is not list or len(rows) > MAX_LINES:
        _fail(field)
    counts = []
    for row in rows:
        _object(row, {"text", "units"}, field + ".line")
        _string(row["text"], 16_384, field + ".line.text")
        if not row["text"].strip():
            _fail(field + ".line.text")
        units = row["units"]
        if type(units) is not list or len(units) > MAX_UNITS:
            _fail(field + ".units")
        rests = []
        for u in units:
            _object(u, {"text", "rest"}, field + ".unit")
            _string(u["text"], 16_384, field + ".unit.text")
            _bool(u["rest"], field + ".unit.rest")
            # Explicit whitespace rests are non-lyric; empty text is a timed gap.
            if u["rest"] and u["text"].strip():
                _fail(field + ".unit.rest")
            if not u["rest"] and not u["text"].strip():
                _fail(field + ".unit.text")
            rests.append(u["rest"])
        if units and "".join(u["text"] for u in units) != row["text"]:
            _fail(field + ".unit.text")
        counts.append(tuple(rests))
    return counts


def _operation_shape(operation, before, after):
    expected = {
        "timing": before == after == 1,
        "text": before == after == 1,
        "rest": before == after == 1,
        "status_only": before == after == 1,
        "unchanged": before == after == 1,
        "split": before == 1 and after >= 2,
        "merge": before >= 2 and after == 1,
        "insert": before == 0 and after >= 1,
        "remove": before >= 1 and after == 0,
        "preference": before >= 1 and after >= 1,
        "assessment": before >= 1 and after >= 1,
        "style": before >= 1 and after >= 1,
    }
    if not expected[operation]:
        _fail("payload.relation_shape")


def _payload(p, record, scopes):
    if type(p) is not dict or not set(p) <= SCOPES | {"preference", "assessment"}:
        _fail("payload")
    if set(p) & SCOPES != scopes:
        _fail("payload.scope")
    kind, operation, decision = record["event_kind"], record["operation"], record["decision"]
    if "preference" in p:
        if kind != "preference":
            _fail("payload.preference")
        v = _object(p["preference"], {"task", "candidate_a", "candidate_b"}, "payload.preference")
        _choice(v["task"], {"timing", "text"}, "payload.preference.task")
        if v["task"] not in scopes:
            _fail("payload.preference.task")
        for key in ("candidate_a", "candidate_b"):
            _sha(v[key], "payload.preference." + key)
        if v["candidate_a"] == v["candidate_b"]:
            _fail("payload.preference.candidate_b")
    elif kind == "preference" and decision in {"preferred_a", "preferred_b", "tie"}:
        _fail("payload.preference")
    if "assessment" in p:
        if kind != "ai_assessment":
            _fail("payload.assessment")
        v = _object(p["assessment"], {"task", "reviewer_receipt"}, "payload.assessment")
        _choice(v["task"], {"timing", "text"}, "payload.assessment.task")
        if v["task"] not in scopes:
            _fail("payload.assessment.task")
        _sha(v["reviewer_receipt"], "payload.assessment.reviewer_receipt")
    elif kind == "ai_assessment" and decision in {"assessment_pass", "assessment_fail"}:
        _fail("payload.assessment")
    shapes = {}
    for name, validator in (("timing", _timing_rows), ("text", _text_rows)):
        if name in p:
            v = _object(p[name], {"before", "after"}, "payload." + name)
            before, after = (validator(v[side], "payload." + name + "." + side)
                             for side in ("before", "after"))
            _operation_shape(operation, len(before), len(after))
            shapes[name] = (before, after)
    if len(shapes) == 2 and shapes["timing"] != shapes["text"]:
        _fail("payload.timing_text_alignment")
    if "statistics" in p:
        v = _object(p["statistics"], {"before_lines", "after_lines", "before_units", "after_units"},
                    "payload.statistics")
        for key in ("before_lines", "after_lines"):
            _integer(v[key], 0, MAX_LINES, "payload.statistics." + key)
        for key in ("before_units", "after_units"):
            _integer(v[key], 0, MAX_LINES * MAX_UNITS, "payload.statistics." + key)
        _operation_shape(operation, v["before_lines"], v["after_lines"])
        if (v["before_units"] > MAX_UNITS * v["before_lines"] or
                v["after_units"] > MAX_UNITS * v["after_lines"]):
            _fail("payload.statistics.units")
        for before, after in shapes.values():
            if (len(before), len(after), sum(map(len, before)), sum(map(len, after))) != (
                    v["before_lines"], v["after_lines"], v["before_units"], v["after_units"]):
                _fail("payload.statistics.alignment")
    for name in ("features", "audio"):
        if name in p:
            v = _object(p[name], {"sha256"}, "payload." + name)
            _sha(v["sha256"], "payload." + name + ".sha256")
    if record["consent"] is None and p:
        _fail("payload.consent")
    if decision == "corrected_timing" and ("timing" not in p or p["timing"]["before"] == p["timing"]["after"]):
        _fail("payload.timing")
    if decision == "corrected_text" and ("text" not in p or p["text"]["before"] == p["text"]["after"]):
        _fail("payload.text")


def validate_record(record, *, expected_provenance=None, parent_records=None):
    """Validate structure and optional trusted source/parent binding; return a copy.

    No externally supplied receipt proves authority by itself. Callers must bind the
    expected provenance against immutable job state before allowing model admission.
    """
    _object(record, {"schema_version", "event_id", "idempotency_key", "created_at",
                     "parent_event_ids", "supersedes_event_id", "provenance", "event_kind",
                     "operation", "decision", "relation_status", "consent", "payload"}, "record")
    _integer(record["schema_version"], SCHEMA_VERSION, SCHEMA_VERSION, "schema_version")
    _id(record["event_id"], "event_id")
    _id(record["idempotency_key"], "idempotency_key")
    _timestamp(record["created_at"], "created_at")
    parents = record["parent_event_ids"]
    if type(parents) is not list or len(parents) > MAX_LINES:
        _fail("parent_event_ids")
    for parent in parents:
        _id(parent, "parent_event_ids")
    if len(set(parents)) != len(parents) or record["event_id"] in parents:
        _fail("parent_event_ids")
    supersedes = record["supersedes_event_id"]
    _id(supersedes, "supersedes_event_id", nullable=True)
    if supersedes is not None and supersedes not in parents:
        _fail("supersedes_event_id")
    p = record["provenance"]
    _provenance(p)
    if expected_provenance is not None:
        _provenance(expected_provenance)
        if p != expected_provenance:
            _fail("provenance.expected")
    kind, operation, decision = record["event_kind"], record["operation"], record["decision"]
    _choice(kind, DECISIONS, "event_kind")
    _choice(operation, OPERATIONS, "operation")
    _choice(decision, DECISIONS[kind], "decision")
    _choice(record["relation_status"], {"certain", "ambiguous", "unpaired"}, "relation_status")
    if (p["pairing"] == "unpaired") != (record["relation_status"] == "unpaired"):
        _fail("relation_status")
    kinds = {"preference": "preference", "ai_assessment": "assessment", "personal_style": "style"}
    if kind in kinds and operation != kinds[kind] or kind not in kinds and operation in kinds.values():
        _fail("operation")
    if decision == "confirmed_unchanged" and operation != "unchanged":
        _fail("decision")
    if operation == "unchanged" and decision not in {"confirmed_unchanged", "unconfirmed", "uncertain", "skip"}:
        _fail("decision")
    if operation == "status_only" and decision in {"corrected_timing", "corrected_text"}:
        _fail("decision")
    if (p["pairing"] == "paired" and operation in {"timing", "text", "split", "merge", "rest",
                                                  "insert", "remove", "style"}
            and p["source_revision"] == p["edited_revision"]):
        _fail("provenance.edited_revision")
    scopes = _consent(record["consent"], record["created_at"])
    if decision not in {"unconfirmed", "uncertain", "skip"} and not scopes:
        _fail("consent")
    if kind == "personal_style" and record["consent"] is not None and (
            record["consent"]["destination"] != "local_only" or
            set(record["consent"]["purposes"]) != {"local_review"}):
        _fail("consent.personal_style")
    _payload(record["payload"], record, scopes)
    if parent_records is not None:
        if not isinstance(parent_records, Mapping):
            _fail("parent_records")
        for parent_id in parents:
            if parent_id not in parent_records:
                _fail("parent_records")
            other = validate_record(parent_records[parent_id])
            if other["event_id"] != parent_id or other["created_at"] > record["created_at"]:
                _fail("parent_records")
            # Parent revisions may change, but they must refer to the same immutable source.
            if any(other["provenance"][key] != p[key] for key in PROVENANCE_KEYS - {"edited_revision"}):
                _fail("parent_records.provenance")
    if len(canonical_bytes(record)) > MAX_RECORD_BYTES:
        _fail("record.size")
    return deepcopy(record)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _fail("json.duplicate_key")
        result[key] = value
    return result


def load_record_json(raw):
    """Parse strict UTF-8 JSON, rejecting duplicate keys and non-integer numbers."""
    if type(raw) is bytes:
        if len(raw) > MAX_RECORD_BYTES:
            _fail("record.size")
        try:
            raw = raw.decode("utf-8")
        except UnicodeError:
            _fail("json")
    if type(raw) is not str:
        _fail("json")
    try:
        if len(raw.encode("utf-8")) > MAX_RECORD_BYTES:
            _fail("record.size")
        decoded = json.loads(raw, object_pairs_hook=_pairs,
                             parse_float=lambda _: _fail("json.number"),
                             parse_constant=lambda _: _fail("json.number"))
    except (UnicodeError, ValueError, RecursionError):
        _fail("json")
    return validate_record(decoded)


def statistics_projection(record):
    """Minimal allowlist; not anonymous by itself and not permission to transmit."""
    v = validate_record(record)
    c = v["consent"]
    if c is None or c["withdrawn_at"] is not None or "statistics" not in c["scopes"]:
        _fail("consent.statistics")
    return {"schema_version": SCHEMA_VERSION, "event_kind": v["event_kind"],
            "operation": v["operation"], "relation_status": v["relation_status"],
            "decision": v["decision"], "counts": dict(v["payload"]["statistics"])}


def admission_eligible(record, *, expected_provenance=None, parent_records=None,
                       withdrawn=True, research_authorized=False):
    """Preliminary offline correction gate, default deny without trusted state.

    True is NOT consent to execute training or a final dataset admission. External
    authority, lineage splits, rights, evidence completeness and quality gates remain.
    'withdrawn' must explicitly be False from the authoritative local store.
    Research authorization is separate from record consent.
    """
    try:
        v = validate_record(record, expected_provenance=expected_provenance,
                            parent_records=parent_records)
    except FeedbackValidationError:
        return False
    c = v["consent"]
    if (research_authorized is not True or withdrawn is not False or expected_provenance is None or c is None or
            c["withdrawn_at"] is not None or not c["rights_confirmed"] or
            "model_research" not in c["purposes"] or v["provenance"]["pairing"] != "paired" or
            v["relation_status"] != "certain" or (v["parent_event_ids"] and parent_records is None) or
            v["event_kind"] != "explicit_confirmation"):
        return False
    if v["decision"] == "corrected_timing":
        return v["operation"] in {"timing", "rest", "split", "merge"} and "timing" in c["scopes"]
    if v["decision"] == "corrected_text":
        return v["operation"] in {"text", "split", "merge", "insert", "remove"} and "text" in c["scopes"]
    return False
