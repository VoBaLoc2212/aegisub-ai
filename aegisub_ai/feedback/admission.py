"""F5/CL09 deterministic admission mechanics for explicitly synthetic feedback.

No I/O, queue reads, publication, feature extraction, fitting or serving. An
authority is separate from a submission; its fixture declarations simulate
verified producers, lifecycle, consent and source evidence, not real approval.
"""
from collections import Counter, defaultdict
import re
import uuid

from .contract import (FeedbackValidationError, MAX_CS, canonical_bytes,
                       canonical_digest, validate_record, admission_eligible)

VERSION = 1
MAX_INPUTS = 1000
MAX_AUTHORITY_EVENTS = 4096
MAX_ANCESTRY = 64
SOURCES = ("manual_save", "imported_replacement", "generate_history")
TASKS = ("timing_only", "text_only", "acoustic_timing", "acoustic_text",
         "human_preference", "personal_style")
PRIMARY = ("admitted", "duplicate", "quarantined", "excluded", "ai_only")
TERMINAL = ("withdrawn", "deleted", "quarantined")
AUTHORITY_KEYS = {"schema", "mode", "research_authorized", "personal_authorized",
                  "producers", "family_splits", "extractors", "events"}
SUBMISSION_KEYS = {"input_id", "event_id", "source", "kind", "producer_receipt", "record"}
EVENT_KEYS = {"record", "body_receipt", "state", "active", "superseded_by",
              "moderation", "binding"}
BINDING_KEYS = {"source", "producer_receipt", "provenance", "family_lyric_receipt",
                "span_start", "span_end", "language", "normalization_receipt",
                "unit_alignment_receipt", "text_invariant", "source_clock",
                "reference_clock", "target_window_cs", "acoustic", "preference_candidates"}
CLOCK_KEYS = {"recording_receipt", "duration_cs", "audio_track", "time_base",
              "offset_cs", "decoder_receipt"}
ACOUSTIC_KEYS = {"kind", "receipt", "authorized", "clock", "extractor_receipt",
                 "frame_origin_cs", "frame_step_cs", "frames"}
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_UID = re.compile(r"[0-9a-f]{32}\Z")


class AdmissionError(ValueError):
    """Field/reason only, never raw submitted data."""


def _require(ok, reason):
    if not ok:
        raise AdmissionError(reason)


def _exact(value, keys):
    return type(value) is dict and set(value) == keys


def _sha(value):
    return type(value) is str and _SHA.fullmatch(value) is not None


def _id(value):
    if type(value) is not str or _UID.fullmatch(value) is None:
        return False
    parsed = uuid.UUID(hex=value)
    return parsed.version == 4 and parsed.variant == uuid.RFC_4122


def _int(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def _split_memberships(value):
    allowed = ("train", "validation", "frozen_test", "unknown")
    if type(value) is str and value in allowed:
        return (value,)
    if (type(value) is list and 0 < len(value) <= len(allowed) and
            all(type(x) is str and x in allowed for x in value) and
            len(value) == len(set(value))):
        return tuple(value)
    return None


def _authority(authority):
    _require(type(authority) is dict and authority.get("mode") == "synthetic",
             "non_synthetic_authority_forbidden")
    _require(_exact(authority, AUTHORITY_KEYS) and authority["schema"] == "f5-authority-v1",
             "authority_schema")
    _require(type(authority["research_authorized"]) is bool and
             type(authority["personal_authorized"]) is bool, "authority_permissions")
    producers = authority["producers"]
    _require(type(producers) is dict and set(producers) == set(SOURCES) and
             all(v is None or _sha(v) for v in producers.values()), "authority_producers")
    splits, extractors, events = (authority[k] for k in ("family_splits", "extractors", "events"))
    _require(type(splits) is dict and len(splits) <= MAX_AUTHORITY_EVENTS and
             all(_sha(k) and _split_memberships(v) is not None
                 for k, v in splits.items()), "authority_family_splits")
    _require(type(extractors) is dict and len(extractors) <= 32 and
             all(_sha(k) and _exact(v, {"frame_step_cs"}) and
                 _int(v["frame_step_cs"], 1, 100) for k, v in extractors.items()),
             "authority_extractors")
    _require(type(events) is dict and len(events) <= MAX_AUTHORITY_EVENTS and
             all(_id(k) for k in events), "authority_events")
    try:
        return canonical_digest(authority)
    except (FeedbackValidationError, ValueError, TypeError, RecursionError):
        raise AdmissionError("authority_not_canonical") from None


def _state(authority, event_id):
    state = authority["events"].get(event_id)
    _require(_exact(state, EVENT_KEYS), "lifecycle_unavailable")
    _require(state["state"] in ("confirmed-local", "pending", *TERMINAL)
             and type(state["active"]) is bool and
             (state["superseded_by"] is None or _id(state["superseded_by"])),
             "lifecycle_invalid")
    _require(state["superseded_by"] != event_id, "lineage_self_supersession")
    expected_active = state["state"] == "confirmed-local" and state["superseded_by"] is None
    _require(state["active"] is expected_active, "lifecycle_inconsistent")
    return state


def _trusted_record(authority, event_id):
    state = _state(authority, event_id)
    _require(state["state"] not in TERMINAL, "ancestor_revoked")
    _require(state["state"] == "confirmed-local", "ancestor_unconfirmed")
    try:
        record = validate_record(state["record"])
        _require(record["event_id"] == event_id and
                 _sha(state["body_receipt"]) and
                 state["body_receipt"] == canonical_digest(record), "authority_body_mismatch")
    except FeedbackValidationError:
        raise AdmissionError("authority_record_invalid") from None
    consent = record["consent"]
    _require(consent is not None and consent["withdrawn_at"] is None, "ancestor_revoked")
    return record, state


def _lineage(record, authority):
    """Verify every ancestor, exact direct provenance, active supersession and no cycles."""
    visited, stack = set(), set()

    def visit(node, depth):
        event_id = node["event_id"]
        _require(depth <= MAX_ANCESTRY, "lineage_budget")
        _require(event_id not in stack, "lineage_cycle")
        if event_id in visited:
            return
        stack.add(event_id)
        parents = {}
        for parent_id in node["parent_event_ids"]:
            parent, state = _trusted_record(authority, parent_id)
            if node["supersedes_event_id"] == parent_id:
                _require(state["superseded_by"] == event_id and not state["active"],
                         "supersession_unverified")
            elif state["superseded_by"] is not None:
                _require(state["superseded_by"] == event_id, "lineage_conflict")
            parents[parent_id] = parent
            visit(parent, depth+1)
        try:
            validate_record(node, parent_records=parents)
        except FeedbackValidationError:
            raise AdmissionError("lineage_provenance") from None
        stack.remove(event_id)
        visited.add(event_id)

    visit(record, 0)


def _clock(clock):
    return (_exact(clock, CLOCK_KEYS) and _sha(clock["recording_receipt"]) and
            _sha(clock["decoder_receipt"]) and _int(clock["duration_cs"], 1, MAX_CS) and
            _int(clock["audio_track"], 0, 255) and clock["time_base"] == "cs" and
            type(clock["offset_cs"]) is int and clock["offset_cs"] == 0)


def _monotonic(record, duration):
    timing = record["payload"].get("timing")
    if timing is None:
        return True
    for rows in timing.values():
        end = 0
        for row in rows:
            if row["start_cs"] < end or row["end_cs"] > duration:
                return False
            # F0 already validates positive ordered units within line bounds.
            end = row["end_cs"]
    return True


def _binding(record, source, producer_receipt, authority, state):
    b = state["binding"]
    _require(_exact(b, BINDING_KEYS), "provenance_binding_unavailable")
    _require(b["source"] == source and
             _sha(producer_receipt) and producer_receipt == authority["producers"][source]
             and producer_receipt == b["producer_receipt"], "producer_unverified")
    p = record["provenance"]
    _require(p["pairing"] == "paired" and record["relation_status"] == "certain",
             "unpaired_or_ambiguous")
    try:
        validate_record(record, expected_provenance=b["provenance"])
    except FeedbackValidationError:
        raise AdmissionError("provenance_mismatch") from None
    # None must not bypass F0's optional expected provenance check.
    _require(type(b["provenance"]) is dict and b["provenance"] == p, "provenance_mismatch")
    family = p["recording_family"]
    memberships = _split_memberships(authority["family_splits"].get(family)) or ()
    _require(not any(s in ("validation", "frozen_test") for s in memberships), "heldout_family_overlap")
    _require(memberships == ("train",), "family_split_unverified")
    _require(_sha(b["family_lyric_receipt"]) and _sha(b["normalization_receipt"]) and
             _sha(b["unit_alignment_receipt"]) and b["language"] in ("romaji", "japanese") and
             _int(b["span_start"], 0, 1000000) and
             _int(b["span_end"], b["span_start"]+1, 1000000) and
             type(b["text_invariant"]) is bool, "lyric_span_unverified")
    clock, reference = b["source_clock"], b["reference_clock"]
    _require(_clock(clock) and _clock(reference) and clock == reference,
             "recording_or_clock_mismatch")
    _require(clock["audio_track"] == p["audio_track"] and
             clock["decoder_receipt"] == p["decoder_receipt"] and
             clock["time_base"] == p["time_base"], "recording_or_clock_mismatch")
    _require(_monotonic(record, clock["duration_cs"]), "nonmonotonic_timing")
    mod = state["moderation"]
    _require(_exact(mod, {"decision", "receipt"}) and
             mod["decision"] in ("approved", "rejected", "pending"),
             "moderation_required")
    if mod["decision"] == "rejected":
        raise AdmissionError("moderator_rejected")
    _require(mod["decision"] == "approved" and _sha(mod["receipt"]),
             "moderation_required")
    return b


def _acoustic(record, binding, authority):
    """Task-local acoustic evidence reason; no audio/feature bytes are read."""
    acoustic = binding["acoustic"]
    if acoustic is None:
        return "acoustic_evidence_missing"
    if not _exact(acoustic, ACOUSTIC_KEYS):
        return "acoustic_evidence_invalid"
    kind = acoustic["kind"]
    if kind == "waveform_preview":
        return "waveform_not_acoustic_evidence"
    if kind not in ("audio", "features"):
        return "acoustic_evidence_invalid"
    consent = record["consent"]
    payload = record["payload"].get(kind)
    if (acoustic["authorized"] is not True or kind not in consent["scopes"] or
            not _sha(acoustic["receipt"]) or payload != {"sha256": acoustic["receipt"]}):
        return "acoustic_scope_or_receipt_missing"
    if not _clock(acoustic["clock"]) or acoustic["clock"] != binding["source_clock"]:
        return "acoustic_clock_mismatch"
    # The independently verified target window may be known locally without
    # storing its timings in a text-only manifest. Never infer it from a filename.
    window = binding["target_window_cs"]
    duration = acoustic["clock"]["duration_cs"]
    if (type(window) is not list or len(window) != 2 or
            not _int(window[0], 0, duration-1) or not _int(window[1], window[0]+1, duration)):
        return "acoustic_target_window_unverified"
    timing = record["payload"].get("timing")
    if timing is not None and any(row["start_cs"] < window[0] or row["end_cs"] > window[1]
                                  for side in timing.values() for row in side):
        return "acoustic_target_window_unverified"
    if kind == "audio":
        if any(acoustic[k] is not None for k in
               ("extractor_receipt", "frame_origin_cs", "frame_step_cs", "frames")):
            return "audio_clock_fields_invalid"
        return None
    extractor = acoustic["extractor_receipt"]
    spec = authority["extractors"].get(extractor) if _sha(extractor) else None
    step, origin, frames = (acoustic[k] for k in ("frame_step_cs", "frame_origin_cs", "frames"))
    if (spec is None or not _int(step, 1, 100) or step != spec["frame_step_cs"] or
            not _int(origin, 0, duration-1) or origin % step or
            not _int(frames, 1, MAX_CS) or origin + step*(frames-1) >= duration):
        return "feature_clock_incompatible"
    coverage_end = min(duration, origin+step*frames)
    if origin > window[0] or coverage_end < window[1]:
        return "feature_coverage_insufficient"
    return None


def _row(submission):
    source = submission.get("source") if type(submission) is dict else None
    input_id = submission.get("input_id") if type(submission) is dict else None
    event_id = submission.get("event_id") if type(submission) is dict else None
    return {
        "input_id": input_id if _id(input_id) else None,
        "source": source if source in SOURCES else "unknown",
        "event_id": event_id if _id(event_id) else None,
        "primary": "quarantined",
        "reason": "invalid_submission",
        "tasks": {task: {"status": "not_applicable", "reason": "no_target"} for task in TASKS},
        "eligible_tasks": [],
        "body_receipt": None,
        "family": None,
        "evidence_receipt": None,
    }


def _end(row, primary, reason):
    row["primary"], row["reason"] = primary, reason
    row["body_receipt"] = row["family"] = row["evidence_receipt"] = None
    return row, {}


def _task(row, task, status, reason):
    row["tasks"][task] = {"status": status, "reason": reason}


def _unchanged_lyric_text(payload):
    text = payload.get("text")
    if text is None:
        return True
    # Compare exact supplied graphemes, not row/unit segmentation. A trusted
    # normalization/invariance receipt is also required by the caller.
    return "".join(r["text"] for r in text["before"]) == "".join(r["text"] for r in text["after"])


def _target(row, task, binding, record, label):
    # Same family/span across source/retry/revision/language-track workflows.
    # Do not incorporate edited revision, job, name or acoustic feature digest in
    # the dedup key; repeated saves and alternate media versions aren't votes.
    target = {"family": row["family"], "start": binding["span_start"],
              "end": binding["span_end"], "task": task}
    key = canonical_digest(target)
    after_receipt = canonical_digest(label)
    _task(row, task, "candidate", "verified_target")
    return {"key": key, "label": after_receipt, "start": target["start"],
            "end": target["end"], "family": target["family"],
            "family_lyric_receipt": binding["family_lyric_receipt"],
            "clock": (canonical_digest(binding["source_clock"])
                      if task not in ("text_only", "acoustic_text", "human_preference") else None),
            "event_id": record["event_id"], "idempotency_key": record["idempotency_key"]}


def _prepare(submission, authority, input_counts):
    row = _row(submission)
    if not _exact(submission, SUBMISSION_KEYS) or row["input_id"] is None or row["source"] == "unknown":
        return _end(row, "quarantined", "invalid_submission")
    if input_counts[row["input_id"]] > 1:
        return _end(row, "quarantined", "duplicate_input_id")
    kind, source = submission["kind"], row["source"]
    if kind in ("draft", "activity", "ai_original"):
        return _end(row, "excluded", {"draft": "unreviewed_draft",
                                      "activity": "implicit_activity",
                                      "ai_original": "original_ai_not_target"}[kind])
    if kind != "event":
        return _end(row, "quarantined", "invalid_input_kind")
    if source == "generate_history":
        # CL03 supplies review prioritization, never a direct correctness target.
        return _end(row, "excluded", "history_not_label")
    if row["event_id"] is None:
        return _end(row, "quarantined", "event_identity_missing")
    try:
        state = _state(authority, row["event_id"])
        # Revoked or superseded inputs can be represented by opaque tombstones
        # with record=None. Do not parse or hash any old submitted body.
        if state["state"] in TERMINAL:
            return _end(row, "excluded", state["state"])
        if state["state"] != "confirmed-local":
            return _end(row, "excluded", "pending_feedback")
        if not state["active"]:
            return _end(row, "excluded", "superseded")
    except AdmissionError as exc:
        return _end(row, "quarantined", str(exc))
    try:
        record = validate_record(submission["record"])
    except (FeedbackValidationError, TypeError, ValueError, RecursionError):
        return _end(row, "quarantined", "invalid_f0_record")
    if record["event_id"] != row["event_id"]:
        return _end(row, "quarantined", "event_identity_mismatch")
    consent = record["consent"]
    body_receipt = canonical_digest(record)
    try:
        trusted, _ = _trusted_record(authority, record["event_id"])
        _require(trusted == record and state["body_receipt"] == body_receipt,
                 "authority_body_mismatch")
        if consent is None or consent["withdrawn_at"] is not None:
            return _end(row, "excluded", "consent_missing_or_withdrawn")
        if record["event_kind"] == "human_edit" or record["decision"] in ("unconfirmed", "uncertain", "skip"):
            return _end(row, "excluded", "unconfirmed_or_uncertain")
        # Even a correctly authenticated AI assessment has zero human-label
        # weight. Its calibration/independent evidence is a separate project.
        if record["event_kind"] == "ai_assessment":
            return _end(row, "ai_only", "agent_label_separate")
        if record["decision"] == "confirmed_unchanged" or record["operation"] in ("unchanged", "status_only"):
            return _end(row, "excluded", "unchanged_or_status_only")
        producer = authority["producers"][source]
        _require(producer is not None, "producer_unavailable")
        _lineage(record, authority)
        binding = _binding(record, source, submission["producer_receipt"], authority, state)
    except AdmissionError as exc:
        return _end(row, "excluded" if str(exc) in ("moderator_rejected", "ancestor_revoked")
                    else "quarantined", str(exc))

    row["body_receipt"] = body_receipt
    row["family"] = record["provenance"]["recording_family"]
    row["evidence_receipt"] = canonical_digest({"binding": binding, "moderation": state["moderation"]})
    targets = {}
    payload, event_kind = record["payload"], record["event_kind"]
    if event_kind == "personal_style":
        if authority["personal_authorized"] is not True:
            return _end(row, "excluded", "personal_authorization_missing")
        # F0 restricts style to local_only/local_review; no shared or research
        # routing. A style with no changed measured timing supplies no profile.
        timing = payload.get("timing")
        if (timing is None or timing["before"] == timing["after"] or not timing["after"]
                or not binding["text_invariant"] or
                not _unchanged_lyric_text(payload)):
            return _end(row, "excluded", "personal_timing_missing")
        targets["personal_style"] = _target(row, "personal_style", binding, record, timing["after"])
        return row, targets

    if authority["research_authorized"] is not True:
        return _end(row, "excluded", "research_authorization_missing")
    if consent["withdrawn_at"] is not None or not consent["rights_confirmed"] or "model_research" not in consent["purposes"]:
        return _end(row, "excluded", "research_consent_missing")
    if event_kind == "preference":
        pref = payload.get("preference")
        expected = binding["preference_candidates"]
        if (not _exact(expected, {"task", "candidate_a", "candidate_b"}) or
                pref != expected or record["decision"] not in ("preferred_a", "preferred_b", "tie")):
            return _end(row, "quarantined", "preference_candidates_unverified")
        # Normalize A/B order to the actual chosen candidate receipt.
        winner = {"preferred_a": pref["candidate_a"], "preferred_b": pref["candidate_b"],
                  "tie": "tie"}[record["decision"]]
        label = {"task": pref["task"], "pair": sorted((pref["candidate_a"], pref["candidate_b"])),
                 "winner": winner}
        targets["human_preference"] = _target(row, "human_preference", binding, record, label)
        return row, targets

    # Reuse F0 preliminary gate, not a substitute for independent F5 binding.
    parents = {p: authority["events"][p]["record"] for p in record["parent_event_ids"]}
    if not admission_eligible(record, expected_provenance=binding["provenance"],
                              parent_records=parents, withdrawn=False, research_authorized=True):
        return _end(row, "excluded", "not_explicit_research_correction")
    if record["decision"] == "corrected_timing":
        correction = payload["timing"]
        # Independently verified normalized content must be conserved; text
        # changes under a timing-only decision cannot become timing labels.
        if (not correction["after"] or not binding["text_invariant"] or
                not _unchanged_lyric_text(payload)):
            return _end(row, "quarantined", "timing_text_invariant_unverified")
        base, paired = "timing_only", "acoustic_timing"
    elif record["decision"] == "corrected_text":
        correction = payload["text"]
        if not correction["after"] and record["operation"] != "remove":
            return _end(row, "quarantined", "text_target_missing")
        base, paired = "text_only", "acoustic_text"
    else:
        return _end(row, "excluded", "not_explicit_research_correction")
    targets[base] = _target(row, base, binding, record, correction["after"])
    acoustic_reason = _acoustic(record, binding, authority)
    if acoustic_reason is None:
        targets[paired] = _target(row, paired, binding, record, correction["after"])
        # Acoustic targets must agree on actual recording, decoder and clock.
        targets[paired]["clock"] = canonical_digest(binding["source_clock"])
    else:
        _task(row, paired, "blocked", acoustic_reason)
    return row, targets


def _resolve(rows, candidates, authority):
    """Resolve each task independently, with deterministic agreement/conflict groups."""
    # An immutable idempotency key is unique to one event. Competing active
    # event identities cannot be treated as alternative votes.
    by_key = defaultdict(set)
    for item in candidates:
        by_key[item["idempotency_key"]].add(item["event_id"])
    for event_id, state in authority["events"].items():
        if (type(state) is dict and state.get("state") == "confirmed-local" and
                state.get("active") is True and type(state.get("record")) is dict):
            key = state["record"].get("idempotency_key")
            if _id(key):
                by_key[key].add(event_id)
    bad_keys = {key for key, events in by_key.items() if len(events) > 1}
    active = []
    for item in candidates:
        row, task = rows[item["index"]], item["task"]
        if item["idempotency_key"] in bad_keys:
            _task(row, task, "quarantined", "idempotency_conflict")
        else:
            active.append(item)

    # All intervals with an overlapping source-unit span in the same
    # family/task form a connected component. Exact span agreement is necessary
    # for dedup; partial overlap, independent family text maps, or differing
    # target labels/clocks are conflicts, not extra votes.
    family_maps = defaultdict(set)
    for item in active:
        family_maps[item["family"]].add(item["family_lyric_receipt"])
    groups = defaultdict(list)
    for item in active:
        groups[(item["family"], item["task"])].append(item)
    agreement = Counter()
    conflicts = Counter()
    for (family, task), items in sorted(groups.items(), key=lambda x: (TASKS.index(x[0][1]), x[0][0])):
        base = {"acoustic_timing": "timing_only", "acoustic_text": "text_only"}.get(task)
        if base is not None:
            remaining = []
            for item in items:
                if rows[item["index"]]["tasks"][base]["status"] == "quarantined":
                    _task(rows[item["index"]], task, "quarantined", "base_target_conflict")
                else:
                    remaining.append(item)
            items = remaining
        if not items:
            continue
        # Conflicting family text maps can falsely claim disjoint offsets.
        if len(family_maps[family]) != 1:
            conflicts[task] += 1
            for item in items:
                _task(rows[item["index"]], task, "quarantined", "conflicting_family_lyric_map")
            continue
        items.sort(key=lambda x: (x["start"], x["end"], x["event_id"],
                                  rows[x["index"]]["input_id"]))
        components = []
        for item in items:
            if components and item["start"] < components[-1][0]:
                prev_end, members = components[-1]
                components[-1] = (max(prev_end, item["end"]), members + [item])
            else:
                components.append((item["end"], [item]))
        for _, members in components:
            spans = {(m["start"], m["end"], m["family_lyric_receipt"]) for m in members}
            labels = {(m["label"], m["clock"]) for m in members}
            if len(spans) != 1 or len(labels) != 1:
                conflicts[task] += 1
                for m in members:
                    _task(rows[m["index"]], task, "quarantined", "conflicting_or_overlapping_target")
                continue
            chosen = members[0]
            if len({m["event_id"] for m in members}) > 1:
                agreement[task] += 1
            for m in members:
                row = rows[m["index"]]
                if m is chosen:
                    row["tasks"][task] = {"status": "eligible", "reason": "synthetic_verified_target",
                                          "target_receipt": m["key"], "label_receipt": m["label"]}
                    row["eligible_tasks"].append(task)
                else:
                    _task(row, task, "duplicate", "same_approved_target")
    for row in rows:
        statuses = {v["status"] for v in row["tasks"].values()}
        if row["eligible_tasks"]:
            row["eligible_tasks"].sort()
            row["primary"], row["reason"] = "admitted", "synthetic_task_eligible"
        elif "quarantined" in statuses:
            row["primary"], row["reason"] = "quarantined", "target_conflict"
        elif "duplicate" in statuses:
            row["primary"], row["reason"] = "duplicate", "same_approved_target"
    return agreement, conflicts


def _aggregate(rows, agreement, conflicts):
    primary = Counter(dict.fromkeys(PRIMARY, 0))
    sources = {s: Counter(dict.fromkeys(PRIMARY, 0)) for s in (*SOURCES, "unknown")}
    reasons = Counter()
    for row in rows:
        primary[row["primary"]] += 1
        sources[row["source"]][row["primary"]] += 1
        reasons[row["reason"]] += 1
    tasks = {}
    for task in TASKS:
        statuses = Counter(row["tasks"][task]["status"] for row in rows)
        task_reasons = Counter(row["tasks"][task]["reason"] for row in rows)
        eligible = [row for row in rows if task in row["eligible_tasks"]]
        groups = len({row["family"] for row in eligible})
        tasks[task] = {
            "eligible_examples": len(eligible), "eligible_recording_groups": groups,
            "agreement_groups": agreement[task], "conflict_groups": conflicts[task],
            "dispositions": dict(sorted(statuses.items())),
            "reasons": dict(sorted(task_reasons.items())),
            "evidence": "synthetic_only" if eligible else "insufficient_evidence",
            # Research/fit is never enabled by this fixture even with samples.
            "downstream_go": False,
            "downstream_reason": "synthetic_only_no_measured_authorization" if eligible
                                 else "no_admitted_examples",
        }
    return {"inputs": len(rows), "primary_dispositions": dict(primary),
            "source_by_disposition": {s: dict(c) for s, c in sources.items()},
            "reasons": dict(sorted(reasons.items())), "tasks": tasks,
            "reconciles": len(rows) == sum(primary.values()) ==
                          sum(sum(c.values()) for c in sources.values()),
            "training_allowed": False, "external_transfer_allowed": False}


def build_manifest(submissions, authority):
    """Build a deterministic private receipt + public aggregate; synthetic only.

    The separately supplied authority represents independent trusted reads in
    future integrations. It is a fixture, never a signature, consent grant or
    permission to use actual records. Input order is irrelevant.
    """
    authority_receipt = _authority(authority)
    _require(type(submissions) is list and len(submissions) <= MAX_INPUTS,
             "input_budget")
    input_counts = Counter(s.get("input_id") for s in submissions
                           if type(s) is dict and _id(s.get("input_id")))
    rows, candidates = [], []
    for submission in submissions:
        row, targets = _prepare(submission, authority, input_counts)
        index = len(rows)
        rows.append(row)
        candidates.extend(dict(target, task=task, index=index)
                          for task, target in targets.items())
    agreement, conflicts = _resolve(rows, candidates, authority)
    rows.sort(key=canonical_bytes)
    manifest = {"schema": "f5-private-manifest-v1", "evidence": "synthetic",
                "authority_receipt": authority_receipt, "entries": rows}
    report = _aggregate(rows, agreement, conflicts)
    return {"manifest": manifest, "manifest_receipt": canonical_digest(manifest),
            "report": report}


def _admitted_keys(manifest):
    keys = set()
    for row in manifest["entries"]:
        for task in row["eligible_tasks"]:
            keys.add((row["event_id"], task, row["tasks"][task]["target_receipt"],
                      row["tasks"][task]["label_receipt"], row["body_receipt"], row["evidence_receipt"]))
    return keys


def recheck_before_use(previous, submissions, current_authority):
    """Rebuild from fresh authority, reject changed/tampered receipt, show impact.

    Never permits fitting. Withdrawals, ancestor tombstones, moderation changes,
    supersession, and consent/evidence changes may invalidate a prior manifest.
    The caller must discard it rather than use stale approvals.
    """
    _require(type(previous) is dict and type(previous.get("manifest")) is dict and
             _sha(previous.get("manifest_receipt")), "manifest_unavailable")
    old = previous["manifest"]
    try:
        _require(old.get("schema") == "f5-private-manifest-v1" and old.get("evidence") == "synthetic" and
                 canonical_digest(old) == previous["manifest_receipt"], "manifest_receipt_mismatch")
        old_keys = _admitted_keys(old)
    except (FeedbackValidationError, KeyError, TypeError, ValueError, RecursionError):
        raise AdmissionError("manifest_receipt_mismatch") from None
    now = build_manifest(submissions, current_authority)
    new_keys = _admitted_keys(now["manifest"])
    removed, added = old_keys-new_keys, new_keys-old_keys
    changed = now["manifest_receipt"] != previous["manifest_receipt"]
    return {
        "status": "changed_rebuild_required" if changed else "unchanged_synthetic_receipt",
        "manifest_stale": changed,
        "removed_task_targets": len(removed),
        "added_task_targets": len(added),
        "affected_tasks": dict(sorted(Counter(key[1] for key in removed | added).items())),
        "previous_manifest_receipt": previous["manifest_receipt"],
        "current_manifest_receipt": now["manifest_receipt"],
        "training_allowed": False, "use_authorized": False,
        "current_report": now["report"],
    }
