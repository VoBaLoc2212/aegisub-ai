"""WL18 (#196): synthetic screening-to-confirmation join, never a trainer."""
from collections import Counter, defaultdict

from . import admission as f5
from .contract import canonical_digest, canonical_bytes
from .supervised_protocol import TASK_MINIMA, SPLITS

POLICY = "wl18-admission-v1"
TASKS = tuple(TASK_MINIMA)
CANDIDATE_FIELDS = {"schema", "observation", "task", "scope_receipt", "target_receipt",
                    "judgment", "admission"}
SCREEN_TASKS = ("line-timing", "unit-timing", "segmentation-rest", "acoustic-timing",
                "personal-offset")
SOURCES = ("screened_inbox", "historical_wl01", "browser_activity",
           "legacy_fixture", "unverified_real")
MAX_ROWS = 1000


def _candidate(value):
    return (f5._exact(value, CANDIDATE_FIELDS) and
            value["schema"] == "wl23-review-candidate-v1" and
            value["task"] in SCREEN_TASKS and value["judgment"] == "missing" and
            value["admission"] == "not-evaluated" and
            all(f5._sha(value[k]) for k in ("observation", "scope_receipt", "target_receipt")))


def _binding(candidate, evidence, legacy, authority, now):
    """Exact independently supplied synthetic confirmation, not receiver receipt."""
    fields = {"candidate_digest", "input_id", "body_receipt", "source_revision", "edited_revision",
              "family", "track", "screen_track", "screen_target", "clock", "contributor", "recording", "split", "purpose",
              "issued_at", "expires_at", "revoked", "tasks", "lyric_reference", "acoustic_receipt"}
    if not f5._exact(evidence, fields):
        return "missing_confirmation"
    if (not _candidate(candidate) or evidence["candidate_digest"] != canonical_digest(candidate) or
            candidate["task"] == "personal-offset"):
        return "screen_binding_invalid"
    if evidence["purpose"] != "model_research" or evidence["revoked"] is not False:
        return "purpose_or_revocation_invalid"
    if not (type(evidence["issued_at"]) is int and type(evidence["expires_at"]) is int and
            0 <= evidence["issued_at"] <= now < evidence["expires_at"]):
        return "expired_or_unknown_time"
    if (not all(f5._sha(evidence[k]) for k in ("body_receipt", "source_revision", "edited_revision",
                                               "family", "screen_track", "clock", "contributor", "recording")) or
            evidence["source_revision"] == evidence["edited_revision"] or
            type(evidence["track"]) is not int or evidence["track"] < 0 or
            evidence["split"] not in SPLITS or
            type(evidence["tasks"]) is not list or
            not all(type(t) is str and t in TASKS for t in evidence["tasks"]) or
            len(set(evidence["tasks"])) != len(evidence["tasks"])):
        return "confirmation_schema_invalid"
    if legacy is None or legacy["primary"] != "admitted":
        return "f5_authority_blocked"
    state = authority["events"].get(legacy["event_id"])
    record = state["record"]
    p, binding = record["provenance"], state["binding"]
    if (evidence["body_receipt"] != legacy["body_receipt"] or
            evidence["family"] != p["recording_family"] or
            evidence["source_revision"] != p["source_revision"] or
            evidence["edited_revision"] != p["edited_revision"] or
            evidence["track"] != p["audio_track"] or
            evidence["clock"] != canonical_digest(binding["source_clock"]) or
            evidence["recording"] != binding["source_clock"]["recording_receipt"]):
        return "lineage_or_clock_mismatch"
    # WL23 uses an opaque track receipt; the synthetic confirmation authority
    # explicitly binds it to the independently verified F5 numeric track and clock.
    scope = canonical_digest([evidence["family"], evidence["screen_track"],
                              evidence["source_revision"], binding["span_start"], binding["span_end"]])
    if candidate["scope_receipt"] != scope:
        return "screen_scope_mismatch"
    screen_target = evidence["screen_target"]
    if (type(screen_target) is not list or len(screen_target) != 3 or
            type(screen_target[0]) is not int or screen_target[0] < 0 or
            type(screen_target[1]) is not int or screen_target[1] <= 0 or
            type(screen_target[2]) is not list or len(screen_target[2]) > 128):
        return "screen_target_invalid"
    start, duration, units = screen_target
    prev = 0
    for unit in units:
        if (type(unit) is not list or len(unit) != 3 or
                not all(type(x) is int for x in unit) or unit[0] != prev or
                not prev < unit[1] <= duration or unit[2] not in (0, 1)):
            return "screen_target_invalid"
        prev = unit[1]
    if (units and prev != duration) or candidate["target_receipt"] != canonical_digest(screen_target):
        return "screen_target_mismatch"
    if record["decision"] == "corrected_timing":
        after = record["payload"]["timing"]["after"]
        if len(after) != 1:
            return "screen_single_target_required"
        line = after[0]
        relative_units = [[u["start_cs"] - line["start_cs"], u["end_cs"] - line["start_cs"], int(u["rest"])]
                          for u in line["units"]]
        if screen_target != [line["start_cs"], line["end_cs"] - line["start_cs"], relative_units]:
            return "screen_confirmed_target_mismatch"
    # Scope from the independently confirmed provenance; no search for unrelated labels.
    if evidence["family"] not in authority["family_splits"] or authority["family_splits"][evidence["family"]] != "train":
        return "protected_or_unknown_family"
    return None


def build_manifest(observations, confirmations, submissions, authority, now):
    """Bounded in-memory synthetic fixtures only; no real records or private I/O.

    confirmations is a separate authority mapping, keyed by candidate digest.
    Legacy F5 review/admission must succeed before any candidate can join.
    """
    if (type(now) is not int or now < 0 or type(observations) is not list or
            len(observations) > MAX_ROWS or type(confirmations) is not dict or
            len(confirmations) > MAX_ROWS or not all(f5._sha(k) for k in confirmations)):
        raise f5.AdmissionError("wl18_input_budget_or_clock")
    # Refuse noncanonical authority material before parsing candidate bodies.
    try:
        confirmations_digest = canonical_digest(confirmations)
    except (ValueError, TypeError, RecursionError):
        raise f5.AdmissionError("wl18_confirmation_not_canonical") from None
    legacy = f5.build_manifest(submissions, authority)
    by_id = {r["input_id"]: r for r in legacy["manifest"]["entries"] if r["input_id"]}
    entries = []
    contenders = defaultdict(list)
    for observation in observations:
        tasks = dict.fromkeys(TASKS, "activity_only")
        source = observation.get("source") if type(observation) is dict else None
        if type(source) is not str or source not in SOURCES:
            source = "unknown"
        row = {"source": source, "tasks": tasks}
        entries.append(row)
        if source != "screened_inbox":
            continue
        candidate = observation.get("candidate")
        if not _candidate(candidate):
            row["tasks"] = dict.fromkeys(TASKS, "screen_binding_invalid")
            continue
        digest = canonical_digest(candidate)
        evidence = confirmations.get(digest)
        old = by_id.get(evidence.get("input_id")) if isinstance(evidence, dict) and isinstance(evidence.get("input_id"), str) else None
        reason = _binding(candidate, evidence, old, authority, now)
        if reason:
            row["tasks"] = dict.fromkeys(TASKS, reason)
            continue
        row["candidate_digest"] = digest
        row["revision_digest"] = canonical_digest([evidence["source_revision"], evidence["edited_revision"]])
        state = authority["events"][old["event_id"]]
        binding = state["binding"]
        for task in TASKS:
            if task not in evidence["tasks"] or task not in old["eligible_tasks"]:
                tasks[task] = "task_not_authorized_or_eligible"
                continue
            if task.endswith("text") or task == "text_only":
                if (not f5._sha(evidence["lyric_reference"]) or
                        evidence["lyric_reference"] != binding["family_lyric_receipt"] or
                        evidence["lyric_reference"] in (candidate["target_receipt"], evidence["body_receipt"])):
                    tasks[task] = "distinct_lyric_reference_missing"
                    continue
            if task.startswith("acoustic"):
                acoustic = binding["acoustic"]
                if (not isinstance(acoustic, dict) or
                        not f5._sha(evidence["acoustic_receipt"]) or
                        evidence["acoustic_receipt"] != acoustic["receipt"]):
                    tasks[task] = "verified_acoustic_evidence_missing"
                    continue
            target = old["tasks"][task]
            member = {"task": task, "target": target["target_receipt"], "label": target["label_receipt"],
                      "family": evidence["family"], "contributor": evidence["contributor"],
                      "recording": evidence["recording"], "split": evidence["split"],
                      "confirmation_digest": canonical_digest(evidence), "candidate_digest": digest,
                      "legacy_evidence_digest": old["evidence_receipt"], "expires_at": evidence["expires_at"]}
            contenders[(task, member["target"])].append((row, member))
            tasks[task] = "candidate"
    members = []
    for (task, _), choices in sorted(contenders.items()):
        # Same target (including revisions and alternate imports) contributes once.
        # Conflicting labels, split/contributor, recording evidence fail closed.
        values = {(m["label"], m["family"], m["split"], m["contributor"], m["recording"])
                  for _, m in choices}
        if len(values) != 1:
            for row, _ in choices:
                row["tasks"][task] = "target_conflict"
            continue
        ordered = sorted(choices, key=lambda item: canonical_bytes(item[1]))
        members.append(ordered[0][1])
        ordered[0][0]["tasks"][task] = "fixture_eligible"
        for row, _ in ordered[1:]:
            row["tasks"][task] = "duplicate"
    members.sort(key=canonical_bytes)
    # Expose membership only in a private return value, never in public aggregate.
    manifest = {"schema": "wl18-private-membership-v1", "evidence": "synthetic_only",
                "members": members, "exclusions": sorted(entries, key=canonical_bytes),
                "legacy_authority_digest": legacy["manifest_receipt"]}
    receipt = {"schema": "wl18-eligibility-v1", "evidence": "synthetic_only", "policy": POLICY,
               "membership_digest": canonical_digest(manifest),
               "family_split_digest": canonical_digest([list(pair) for pair in sorted({(m["family"], m["split"]) for m in members})]),
               "revocation_digest": confirmations_digest,
               "expires_at": min((m["expires_at"] for m in members), default=0),
               "permitted_tasks": sorted({m["task"] for m in members}), "training_allowed": False}
    receipt["receipt_digest"] = canonical_digest(receipt)
    report = {"source_observations": dict(sorted(Counter(r["source"] for r in entries).items())),
              "observations": len(entries),
              "unique_confirmed_revisions": len({r["revision_digest"] for r in entries if "revision_digest" in r}),
              "actual_real_labels": 0, "fit_authorized": False, "tasks": {}}
    for task, minima in TASK_MINIMA.items():
        selected = [m for m in members if m["task"] == task]
        statuses = Counter(r["tasks"][task] for r in entries)
        families = {s: set() for s in SPLITS}
        contributors = {s: set() for s in SPLITS}
        for m in selected:
            families[m["split"]].add(m["family"])
            contributors[m["split"]].add(m["contributor"])
        isolated = all(not (groups[a] & groups[b]) for groups in (families, contributors)
                       for i, a in enumerate(SPLITS) for b in SPLITS[i+1:])
        fixture_ready = isolated and all(len(families[s]) >= n for s, n in zip(SPLITS, minima))
        report["tasks"][task] = {"dispositions": dict(sorted(statuses.items())),
            "reconciles": sum(statuses.values()) == len(entries), "unique_fixture_targets": len(selected),
            "distinct_fixture_recordings": len({m["recording"] for m in selected}),
            "fixture_groups": len({m["family"] for m in selected}),
            "groups_by_split": {s: len(v) for s, v in families.items()},
            "required_groups": sum(minima), "contributor_isolation": isolated,
            "fixture_support_ready": fixture_ready, "actual_verified_groups": 0,
            "decision": "blocked", "reason": "synthetic_only_no_actual_authority"}
    return {"private_manifest": manifest, "receipt": receipt, "aggregate": report}


def recheck_before_use(previous, observations, confirmations, submissions, authority, now):
    """Exact new membership, not equal counts, determines invalidation."""
    current = build_manifest(observations, confirmations, submissions, authority, now)
    expected = current["receipt"]
    old = previous.get("receipt") if isinstance(previous, dict) else None
    try:
        old_valid = isinstance(old, dict) and canonical_digest({k: v for k, v in old.items() if k != "receipt_digest"}) == old.get("receipt_digest")
        manifest_valid = old_valid and canonical_digest(previous.get("private_manifest")) == old.get("membership_digest")
    except (ValueError, TypeError, RecursionError):
        manifest_valid = False
    return {"stale": not (manifest_valid and old == expected and now < expected["expires_at"]),
            "current_receipt": expected, "training_allowed": False}
