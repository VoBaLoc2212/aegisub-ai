"""Post-hoc, aggregate-only diagnosis of the registered WL06 saved run.

No inference, media/model file access, new data, revised protocol or export of
per-recording evidence. Execute only with explicit historical receipt scope.
"""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys

SOURCE_SHA = "26d5d514f5424f49908262b603532301ca459085"
AGGREGATE_SHA = "9ba9ca0d17534253092a7459d69dba6048a4b4d7cca33df361bf6619d7864398"
ARM_NAMES = ("default", "fusion_off", "enhancement_unavailable")
STAGES = ("runner_status", "adapter_shape", "adapter_geometry_or_text",
          "identity_or_clock", "validated_prediction_geometry_or_text",
          "matching_budget", "matching_other_unavailable", "valid")
GEOMETRY = {"invalid_record", "invalid_line", "invalid_units", "invalid_unit",
            "unit_text_mismatch", "invalid_word"}
SHAPE = {"plain_prediction", "invalid_text"}


def require(condition):
    if not condition:
        raise RuntimeError("receipt_mismatch")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def classify_exception(exc, known):
    # Never print arbitrary exception text (e.g. private input keys).
    reason = str(exc) if type(exc) is ValueError else None
    return reason if reason in known else "unavailable_exception_detail"


def classify(score, ref, attempt, result):
    """Exactly the preregistered stages, keeping original terminal status."""
    if attempt["status"] != "ok":
        return "runner_status", "runner_not_ok", None, None
    try:
        pred = score.prediction_from_result(attempt["id"], result)
    except (ValueError, KeyError, TypeError) as exc:
        reason = classify_exception(exc, GEOMETRY | SHAPE)
        stage = ("adapter_geometry_or_text" if reason in GEOMETRY
                 else "adapter_shape")
        return stage, reason, None, None
    # Same equality check used by match_recording, not a correction.
    if pred["id"] != ref["id"] or pred["duration_cs"] != ref["duration_cs"]:
        reason = "recording_identity_mismatch" if pred["id"] != ref["id"] else "duration_clock_mismatch"
        # Derive only relative differences, never absolute durations or IDs.
        delta = (pred["duration_cs"] - ref["duration_cs"]
                 if type(pred["duration_cs"]) is int and type(ref["duration_cs"]) is int else None)
        return "identity_or_clock", reason, pred, delta
    try:
        score._validate(pred["lines"], ref["duration_cs"])
    except (ValueError, KeyError, TypeError) as exc:
        return ("validated_prediction_geometry_or_text",
                classify_exception(exc, GEOMETRY | SHAPE), pred, None)
    match = score.match_recording(ref, pred)
    if match["status"] != "ok":
        if (len(ref["lines"])+1) * (len(pred["lines"])+1) > score.MAX_CELLS:
            return "matching_budget", "matching_budget", pred, None
        return "matching_other_unavailable", "matching_detail_unavailable", pred, None
    return "valid", "ok", pred, None


def main():
    root = Path.cwd().resolve()
    script = Path(__file__).resolve()
    # Fixed scope; no supplied arbitrary data paths, no following a symlink
    # outside the authorized workspace.
    require(sys.argv[1:] == ["--owner-approved"] and script.is_relative_to(root))
    run = (root / "outputs/roadmap177/wl06/run-v1").resolve()
    refpath = (root / "outputs/roadmap177/wl02/annotation-v1/private-references.json").resolve()
    require(run == root / "outputs/roadmap177/wl06/run-v1"
            and refpath == root / "outputs/roadmap177/wl02/annotation-v1/private-references.json")
    def local_file(name):
        path = (run / name).resolve()
        require(path.parent == run and path.is_file())
        return path
    require(digest(local_file("aggregate.json")) == AGGREGATE_SHA)
    original = read(local_file("aggregate.json"))
    lock = read(local_file("private-plan.json"))
    registration = read(local_file("private-score-registration.json"))
    attempts = read(local_file("private-attempts.json"))
    source = Path(lock["source"]["root"]).resolve()
    require(source.is_relative_to(root/"outputs/roadmap177") and source.is_dir()
            and lock["source"]["sha"] == SOURCE_SHA)
    head = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"],
                                   text=True, stderr=subprocess.DEVNULL).strip()
    require(head == SOURCE_SHA)
    verified_files = ("aegisub_ai/v2/wl07_scoring.py", "aegisub_ai/v2/ka09_protocol.py")
    for rel in verified_files:
        wanted = subprocess.check_output(["git", "-C", str(source), "show", f"{SOURCE_SHA}:{rel}"],
                                         stderr=subprocess.DEVNULL)
        # Git checkout may use CRLF; compare normalized file bytes to Git blob.
        require((source/rel).read_bytes().replace(b"\r\n", b"\n") == wanted.replace(b"\r\n", b"\n"))
    sys.path.insert(0, str(source))
    from aegisub_ai.v2 import wl07_scoring as score
    require(Path(score.__file__).resolve() == (source/verified_files[0]).resolve())
    require(digest(Path(score.__file__)) == lock["protocols"][score.__name__])
    refs = read(refpath)
    by_id = {r["id"]: r for r in refs}
    exposures = {k: "unknown" for k in by_id}
    require(len(refs) == len(by_id) == 5 and len({r["family"] for r in refs}) == 5)
    require(registration == score.register(refs, exposures=exposures,
                conditions=list(registration["lock"]["conditions"])))
    require(set(original["conditions"]) == set(ARM_NAMES) == set(registration["lock"]["conditions"]))
    require(len(attempts) == len(lock["plan"]) == 15)
    require(all(all(a[k] == b[k] for k in ("id", "phase", "condition"))
                for a,b in zip(attempts, lock["plan"])))
    summary = {}
    invalid_families = set()
    stage_families = defaultdict(set)
    delta_hist = Counter()
    for arm in ARM_NAMES:
        assigned = [e for e in attempts if e["condition"] == arm]
        require(len(assigned) == 5 and {a["id"] for a in assigned} == set(by_id))
        counters = dict.fromkeys(STAGES, 0)
        family_sets = defaultdict(set)
        reason_counts = Counter()
        drift = Counter()
        pred_all = {}
        for attempt in assigned:
            ref = by_id[attempt["id"]]
            result = None
            if attempt["status"] == "ok":
                # Exact registered result filenames only, no payload printing.
                n = attempts.index(attempt)
                require(attempt["result"] == f"result-{n}.json")
                data = read(local_file(attempt["result"]))
                require(data["branch_match"] is True)
                result = data["result"]
            stage, reason, pred, delta = classify(score, ref, attempt, result)
            counters[stage] += 1
            reason_counts[reason] += 1
            family_sets[stage].add(ref["family"])
            stage_families[stage].add(ref["family"])
            if stage != "valid":
                invalid_families.add(ref["family"])
            if delta is not None:
                drift[str(delta)] += 1
                delta_hist[str(delta)] += 1
            if pred is None:
                # Same runner fallback representation; do not rewrite saved
                # payload or alter the scoring result.
                pred = {"id": attempt["id"], "duration_cs": ref["duration_cs"],
                        "status": "invalid" if attempt["status"] == "ok" else attempt["status"],
                        "lines": []}
            pred_all[attempt["id"]] = pred
            actual_status = score.match_recording(ref, pred)["status"]
            require((stage == "valid") == (actual_status == "ok"))
        # Reconcile every metric against the immutable original aggregate.
        recomputed = score.score_registered(registration, refs, pred_all, exposures=exposures, condition=arm)
        require(recomputed == original["conditions"][arm]["scores"])
        require(sum(counters.values()) == 5)
        require(counters["valid"] == recomputed["attempts"]["ok"])
        summary[arm] = {"attempts": 5, "stages": counters,
                        "affected_families_by_stage": {k: len(family_sets[k]) for k in STAGES},
                        "reasons": dict(sorted(reason_counts.items())),
                        "duration_delta_cs_histogram": dict(sorted(drift.items()))}
    # Never print payloads, per-record IDs, absolute clocks or private paths.
    receipt = {"schema": "wl06-invalid-stage-diagnostic-v1",
               "post_hoc": True, "source_sha": SOURCE_SHA, "exposure": "unknown",
               "planned": 15, "families": 5, "invalid_distinct_families": len(invalid_families),
               "distinct_families_by_stage": {k: len(stage_families[k]) for k in STAGES},
               "conditions": summary, "duration_delta_cs_histogram": dict(sorted(delta_hist.items())),
               "original_score_unchanged": True, "aggregate_sha_unchanged": digest(local_file("aggregate.json")) == AGGREGATE_SHA}
    require(receipt["aggregate_sha_unchanged"])
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Fixed message only; do not include private filenames, values, IDs or traceback.
        print("diagnostic blocked: receipt or scope validation unavailable", file=sys.stderr)
        sys.exit(1)
