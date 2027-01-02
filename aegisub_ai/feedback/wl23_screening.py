"""WL23 v1: pure synthetic screening, never admission or training."""
from collections import Counter, defaultdict
import hashlib
import json
import re

SCHEMA = "wl23-screening-v1"
TASKS = ("line-timing", "unit-timing", "segmentation-rest", "acoustic-timing", "personal-offset")
DISPOSITIONS = ("quarantined", "excluded", "activity-only", "superseded", "duplicate", "candidate-for-review")
KINDS = ("generate", "save", "import", "retry", "regeneration", "export")
MAX_CS = 8640000
LIFETIME = 30 * 86400
RULES = {
    "schema": SCHEMA, "tasks": TASKS, "dispositions": DISPOSITIONS,
    "precedence": ("malformed", "terminal-or-metadata-exclusion", "activity",
                   "missing-or-inconsistent-binding", "lineage", "task-scope",
                   "conflicting-target", "duplicate", "review"),
    "identity": "verified family/track/source revision/span; exact absolute target",
    "review": "synthetic candidate only; WL18 sole admission gate",
    "limits": {"observations": 1000, "line_cs": MAX_CS, "retention_seconds": LIFETIME,
               "units": 128, "change_rows": 64, "change_json_chars": 48000,
               "adapter_comparison_count": 60000, "revisions": 64},
    "timing": "WL22 permits ordered positive relative units; review requires contiguous exact budget, independently verified neighbor bounds and preserved rests",
    "lineage": "exact event receipt, verified half-open span, rooted acyclic unique-head chain, before/after target receipts, no competing revisions or reverted source",
    "consent": "current active scope and consent before observation; independent expiry and scope tombstone; heldout metadata excludes",
    "tasks_policy": "line endpoints; nonstructural unit timing; splits/merges/rest structure; acoustic requires matched clock/evidence; personal-only rigid shift",
    "passive": "generate/retry/regeneration/export, unchanged and not-compared save/import never positive; incomplete abstains",
    "secondary": "holdout and terminal reasons separate; one disposition per task",
}

def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()

RULES_DIGEST = _digest(RULES)

def _keys(x, keys):
    return type(x) is dict and set(x) == set(keys.split())

def _int(x, low, high):
    return type(x) is int and low <= x <= high

def _hex(x):
    return type(x) is str and re.fullmatch("[0-9a-f]{64}", x) is not None

def _units(rows, duration, *, contiguous=False):
    if type(rows) is not list or len(rows) > 128:
        return False
    pos = 0
    for row in rows:
        if type(row) is not list or len(row) != 3:
            return False
        start, end, rest = row
        if not (_int(start, pos, pos if contiguous else duration) and _int(end, start+1, duration)
                and _int(rest, 0, 1)):
            return False
        pos = end
    return not contiguous or not rows or pos == duration

def _event(event):
    if not _keys(event, "schema kind lines checks evidence"):
        return False
    if event["schema"] != "karaoke-activity-v1" or event["kind"] not in KINDS:
        return False
    n, c = event["lines"], event["checks"]
    if not (_int(n, 1, 30000) and _int(c, 0, n)):
        return False
    e = event["evidence"]
    if not _keys(e, "status compared unchanged skipped truncated changes"):
        return False
    if e["status"] not in ("not-compared", "complete", "incomplete"):
        return False
    if any(not _int(e[k], 0, 60000) for k in ("compared", "unchanged", "skipped", "truncated")):
        return False
    changes = e["changes"]
    if type(changes) is not list or len(changes) > min(64, n):
        return False
    if e["compared"] != e["unchanged"] + len(changes) + e["truncated"]:
        return False
    if e["status"] == "not-compared" and any((e["compared"], e["skipped"], changes)):
        return False
    if e["compared"] > n:
        return False
    if e["status"] == "complete" and (e["skipped"] or e["truncated"] or e["compared"] != n):
        return False
    if e["status"] == "incomplete" and (not (e["skipped"] or e["truncated"]) or e["compared"] + e["skipped"] < n):
        return False
    if event["kind"] not in ("save", "import") and (e["status"] != "not-compared" or changes):
        return False
    for change in changes:
        if type(change) is not list or len(change) != 5:
            return False
        old, offset, new, before, after = change
        if not (_int(old, 1, MAX_CS) and _int(offset, -MAX_CS, MAX_CS)
                and _int(new, 1, MAX_CS) and _units(before, old) and _units(after, new)):
            return False
    return len(json.dumps(changes, separators=(",", ":"), allow_nan=False)) <= 48000

def _scope(binding):
    return tuple(binding[k] for k in ("family", "track", "source_revision")) + tuple(binding["span"])

def scope_receipt(binding):
    return _digest(_scope(binding))

def target_receipt(start, duration, units):
    return _digest([start, duration, units])

def _binding(b, event, now):
    if not _keys(b, "event_receipt change family track source_revision span revision parent "
                    "source_start allowed_start allowed_end anchors recording clock acoustic_evidence source_available family_split scope "
                    "consent consent_at expires_at observed_at personal"):
        return "binding_missing_or_invalid"
    if not all(_hex(b[k]) for k in ("event_receipt", "family", "track", "source_revision", "revision", "parent")):
        return "binding_missing_or_invalid"
    if b["event_receipt"] != _digest(event):
        return "event_receipt_mismatch"
    span = b["span"]
    if not (type(span) is list and len(span) == 2 and _int(span[0], 0, 30000000)
            and _int(span[1], span[0]+1, 30000000)):
        return "invalid_span"
    if not (_int(b["source_start"], 0, MAX_CS) and _int(b["allowed_start"], 0, MAX_CS)
            and _int(b["allowed_end"], b["allowed_start"]+1, MAX_CS)):
        return "invalid_anchor"
    if any(type(b[k]) is not bool for k in ("anchors", "recording", "clock", "source_available", "personal")):
        return "binding_missing_or_invalid"
    if b["acoustic_evidence"] is not None and not _hex(b["acoustic_evidence"]):
        return "invalid_acoustic_evidence"
    if b["family_split"] in ("validation", "frozen_test", "collision"):
        return "heldout_metadata"
    if b["family_split"] != "train":
        return "unknown_family"
    if b["consent"] in ("withdrawn", "deleted"):
        return "terminal_consent"
    if b["consent"] != "active" or b["scope"] not in ("timing-only-local-v1", "personal-only-local-v1"):
        return "missing_current_consent"
    if b["personal"] != (b["scope"] == "personal-only-local-v1"):
        return "scope_mismatch"
    if not all(_int(b[k], 0, 2**53-1) for k in ("consent_at", "expires_at", "observed_at")):
        return "invalid_consent_clock"
    if b["observed_at"] < b["consent_at"]:
        return "preconsent"
    if b["observed_at"] > now or b["expires_at"] <= now or now - b["observed_at"] >= LIFETIME:
        return "expired_or_future"
    if not b["source_available"]:
        return "source_unavailable"
    if not b["anchors"] or not b["recording"]:
        return "unverified_anchor_or_recording"
    if not _int(b["change"], 0, len(event["evidence"]["changes"])-1):
        return "change_locator_invalid"
    return None

def _lineage(graph, b, before, after):
    if not _keys(graph, "root head revisions consent") or not _hex(graph["root"]) or not _hex(graph["head"]):
        return "lineage_unknown"
    if graph["consent"] in ("withdrawn", "deleted"):
        return "terminal_consent"
    if graph["consent"] != "active":
        return "missing_current_consent"
    rows = graph["revisions"]
    if type(rows) is not list or not 1 <= len(rows) <= 64:
        return "lineage_unknown"
    nodes = {}
    for row in rows:
        if not _keys(row, "revision parent target") or not _hex(row["revision"]) or not _hex(row["target"]):
            return "lineage_unknown"
        revision, parent = row["revision"], row["parent"]
        if revision in nodes or (parent is not None and not _hex(parent)):
            return "lineage_unknown"
        nodes[revision] = row
    if graph["root"] != b["source_revision"] or graph["root"] not in nodes or graph["head"] not in nodes:
        return "lineage_unknown"
    root = graph["root"]
    if nodes[root]["parent"] is not None:
        return "lineage_unknown"
    for revision in nodes:
        seen = set()
        while revision != root:
            if revision in seen or revision not in nodes:
                return "lineage_unknown"
            seen.add(revision)
            revision = nodes[revision]["parent"]
    if b["revision"] not in nodes or b["parent"] not in nodes:
        return "stale_retry"
    if nodes[b["revision"]]["parent"] != b["parent"] or nodes[b["revision"]]["target"] != after or nodes[b["parent"]]["target"] != before:
        return "revision_target_mismatch"
    path = set()
    cur = graph["head"]
    while cur != root:
        path.add(cur)
        cur = nodes[cur]["parent"]
    # Competing divergent revisions require independent resolution, never pick a winner.
    if set(nodes) - path - {root}:
        return "conflicting_revision"
    if b["revision"] != graph["head"]:
        return "superseded_revision"
    if after == nodes[root]["target"]:
        return "reverted_to_source"
    return None

def _primary(obs, b, graphs, now, repeated):
    if not _keys(obs, "observation event") or not _hex(obs["observation"]) or not _event(obs["event"]):
        return "quarantined", "malformed_observation", None
    if repeated:
        return "quarantined", "repeated_observation_id", None
    event = obs["event"]
    e = event["evidence"]
    # Known terminal authority excludes regardless of behavior. Never inspect source media.
    if type(b) is dict and b.get("consent") in ("withdrawn", "deleted"):
        return "excluded", "terminal_consent", None
    if type(b) is dict and b.get("family_split") in ("validation", "frozen_test", "collision"):
        return "excluded", "heldout_metadata", None
    if event["kind"] not in ("save", "import"):
        return "activity-only", "passive_workflow", None
    if e["status"] == "not-compared":
        return "activity-only", "comparison_unavailable", None
    if e["status"] == "complete" and not e["changes"]:
        return "activity-only", "unchanged_save_or_import", None
    if e["status"] != "complete":
        return "quarantined", "incomplete_comparison", None
    reason = _binding(b, event, now)
    if reason:
        excluded = {"preconsent", "expired_or_future", "terminal_consent", "heldout_metadata", "missing_current_consent"}
        return ("excluded" if reason in excluded else "quarantined"), reason, None
    old, offset, new, before, after = e["changes"][b["change"]]
    if not (_units(before, old, contiguous=True) and _units(after, new, contiguous=True)):
        return "quarantined", "noncontiguous_unit_budget", None
    source_start = b["source_start"]
    target_start = source_start + offset
    if not (0 <= target_start < target_start+new <= MAX_CS and source_start+old <= MAX_CS):
        return "quarantined", "invalid_absolute_interval", None
    if not (b["allowed_start"] <= source_start and source_start+old <= b["allowed_end"]
            and b["allowed_start"] <= target_start and target_start+new <= b["allowed_end"]):
        return "quarantined", "illegal_neighbor_overlap", None
    if sum(r[2] for r in after) < sum(r[2] for r in before):
        return "quarantined", "lost_explicit_rest", None
    if bool(before) != bool(after):
        return "quarantined", "karaoke_anchor_loss", None
    if old == new and offset == 0 and before == after:
        return "activity-only", "unchanged_delta", None
    before_key, target = target_receipt(source_start, old, before), target_receipt(target_start, new, after)
    scope = scope_receipt(b)
    reason = _lineage(graphs.get(scope), b, before_key, target)
    if reason:
        disposition = "superseded" if reason == "superseded_revision" else "excluded" if reason in ("reverted_to_source", "terminal_consent", "missing_current_consent") else "quarantined"
        return disposition, reason, None
    structural = len(before) != len(after) or [r[2] for r in before] != [r[2] for r in after]
    line = offset != 0 or old != new
    unit = bool(before) and (line or before != after)
    personal_only = offset != 0 and old == new and before == after
    tasks = {"line-timing": line, "unit-timing": unit and not structural,
             "segmentation-rest": structural, "acoustic-timing": line or unit,
             "personal-offset": personal_only}
    return "candidate-for-review", "review_only", (scope, target, tasks, b["personal"], b["clock"] and b["acoustic_evidence"] is not None, b["family"])

def screen(observations, authority):
    """In-memory synthetic authority only; no receiver, real records or admission."""
    if (not _keys(authority, "schema mode now bindings scopes") or authority["schema"] != SCHEMA
            or authority["mode"] != "synthetic" or not _int(authority["now"], 0, 2**53-1)
            or type(authority["bindings"]) is not dict or len(authority["bindings"]) > 1000
            or type(authority["scopes"]) is not dict or len(authority["scopes"]) > 1000):
        raise ValueError("synthetic_authority_required")
    if type(observations) is not list or len(observations) > 1000:
        raise ValueError("bounded_observations_required")
    bindings, scopes = authority["bindings"], authority["scopes"]
    ids = Counter(o["observation"] for o in observations if type(o) is dict and _hex(o.get("observation")))
    decisions = []
    for obs in observations:
        oid = obs.get("observation") if type(obs) is dict and _hex(obs.get("observation")) else None
        source = obs["event"]["kind"] if type(obs) is dict and _event(obs.get("event")) else "invalid"
        disposition, reason, info = _primary(obs, bindings.get(oid), scopes, authority["now"], ids[oid] > 1)
        for task in TASKS:
            d, r = disposition, reason
            scope = target = family = None
            if info:
                scope, target, applicable, personal, clock, family = info
                if personal != (task == "personal-offset"):
                    d, r = "excluded", "personal_scope" if personal else "not_personal_scope"
                elif not applicable[task]:
                    d, r = "activity-only", "no_task_target"
                elif task == "acoustic-timing" and not clock:
                    d, r = "quarantined", "unmatched_acoustic_clock"
            decisions.append({"observation": oid, "source": source, "task": task,
                              "disposition": d, "reason": r, "scope": scope if d == "candidate-for-review" else None,
                              "target": target if d == "candidate-for-review" else None,
                              "family": family if d == "candidate-for-review" else None,
                              "secondary_reasons": [x for x in ("heldout_metadata", "terminal_consent")
                                  if x != r and type(bindings.get(oid)) is dict and
                                  ((x == "heldout_metadata" and bindings[oid].get("family_split") in ("validation", "frozen_test", "collision")) or
                                   (x == "terminal_consent" and bindings[oid].get("consent") in ("withdrawn", "deleted")))]})
    # Deterministic dedup only after all independent authority checks; bad/missing
    # bindings cannot displace valid candidates. No title/index/approximate matching.
    groups = defaultdict(list)
    for row in decisions:
        if row["disposition"] == "candidate-for-review":
            groups[(row["task"], row["scope"])].append(row)
    for rows in groups.values():
        if len({r["target"] for r in rows}) > 1:
            for row in rows:
                row.update(disposition="quarantined", reason="conflicting_target", scope=None, target=None, family=None)
        else:
            for row in sorted(rows, key=lambda x:x["observation"])[1:]:
                row.update(disposition="duplicate", reason="repeated_verified_target", scope=None, target=None, family=None)
    decisions.sort(key=lambda x: json.dumps(x, sort_keys=True))
    aggregate = {}
    for task in TASKS:
        rows = [r for r in decisions if r["task"] == task]
        aggregate[task] = {"ingress": len(observations),
                           "dispositions": {d: sum(r["disposition"] == d for r in rows) for d in DISPOSITIONS},
                           "distinct_review_families": len({r["family"] for r in rows if r["disposition"] == "candidate-for-review"}),
                           "reasons": dict(sorted(Counter(r["reason"] for r in rows).items())),
                           "by_source": {s: {d: sum(r["source"] == s and r["disposition"] == d for r in rows)
                                             for d in DISPOSITIONS} for s in (*KINDS, "invalid")}}
    return {"schema": SCHEMA, "rules_digest": RULES_DIGEST, "decision_digest": _digest(decisions),
            "aggregate": aggregate, "private_decisions": decisions,
            "private_review_candidates": [{"schema": "wl23-review-candidate-v1",
                "observation": r["observation"], "task": r["task"], "scope_receipt": r["scope"],
                "target_receipt": r["target"], "judgment": "missing", "admission": "not-evaluated"}
                for r in decisions if r["disposition"] == "candidate-for-review"],
            "confirmed_labels": 0, "training_eligible": False}
