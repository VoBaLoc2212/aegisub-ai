"""WL03 metadata-only family partition and conservative exposure contract."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from ..lyrics.v43_protocol import grouped_manifest, MODEL_RECEIPTS
from .wl01_inventory import CORPUS, LINEAGE, _json, load_historical

SCHEMA = "wl03-exposure-v1"
SEED = 931
FOLDS = 5
PILOT_FAMILIES = 2
V43 = Path("outputs/training-v4/phase4-v43-protocol/run1")
V43_PROTOCOL_DIGEST = "e16c469044c11ecf54edbf5671038209185fe2aa739eabeed73eba617923eec6"
BINDINGS = {"timing_v2": "romaji-v2.pt", "onset": "romaji-onset.pt",
            "duration": "romaji-duration.json"}
# Component/corpus exposure is not inferred from a checkpoint filename.
# Public setup/KA01 assets identify intended binding, not actual installed bytes.
SERVING = ("timing_v2", "onset", "duration", "base_encoder", "small_encoder")
CONDITIONS = {"default": SERVING, "fusion_off": ("timing_v2", "base_encoder"),
              "enhancement_unavailable": ("timing_v2", "base_encoder")}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def _need(condition, reason):
    if not condition:
        raise ValueError(reason)


def validate_aliases(rows, aliases=()):
    """Reject cross-partition identities and alias/descendant families.
    Alias edges must already have independent metadata evidence; never infer by title.
    Distinct named families connected within train are rejected until reconciled.
    """
    ids, groups, audio = {}, {}, set()
    for r in rows:
        key, group, split = str(r["id"]), str(r["group"]), r["split"]
        _need(key and group and key not in ids and r["audio"] not in audio
              and split in ("train", "validation", "test"), "duplicate_or_invalid_identity")
        _need(groups.setdefault(group, split) == split, "cross_split_family")
        ids[key] = r
        audio.add(r["audio"])
    for first, second in aliases:
        _need(first in ids and second in ids, "unknown_alias")
        a, b = ids[first], ids[second]
        _need(a["split"] == b["split"], "cross_split_alias")
        _need(a["group"] == b["group"], "unreconciled_alias_family")
    return True


def exposure(group, component, graph, visited=()):
    """Conservative transitive exposure, without claiming independence.
    A positive known ancestor overrides missing evidence; missing/ambiguous
    parents, cycles, and known disjoint direct sets are never 'unseen'.
    """
    if component in visited or component not in graph:
        return "unknown"
    node = graph[component]
    if group in node.get("families", ()):
        return "in_sample"
    if any(exposure(group, parent, graph, (*visited, component)) == "in_sample"
           for parent in node.get("parents", ())):
        return "in_sample"
    return "unknown"


def build_population(rows, graph, *, seed=SEED, folds=FOLDS, aliases=()):
    validate_aliases(rows, aliases)
    locked = grouped_manifest(rows, seed=seed, folds=folds)
    fold_for = {p["id"]: f["fold"] for f in locked["folds"]
                for group in f["groups"] for p in group["pairs"]}
    candidates = [r for r in rows if r["split"] == "train"
                  and r["scope"] == "timing_and_recognition"]
    families = sorted({r["group"] for r in candidates},
                      key=lambda x: (hashlib.sha256(f"{seed}\0{x}".encode()).hexdigest(), x))
    rank = {g: i for i, g in enumerate(families)}
    candidates.sort(key=lambda r: (rank[r["group"]], r["id"]))
    pilot = set(families[:PILOT_FAMILIES])
    result = []
    for r in candidates:
        group = r["group"]
        components = {c: exposure(group, c, graph) for c in sorted(graph)}
        conditions = {name: ("in_sample" if any(components.get(c) == "in_sample"
                                                for c in used) else "unknown")
                      for name, used in CONDITIONS.items()}
        result.append({"id": r["id"], "family": group, "fold": fold_for[r["id"]],
                       "pilot_family": group in pilot, "component_exposure": components,
                       "condition_exposure": conditions,
                       "admission": "requires_wl02_wl05_receipts"})
    return {"schema": SCHEMA, "seed": seed, "fold_count": folds,
            "private_folds": locked, "candidates": result,
            "pilot_policy": "first_two_families_hash_order_all_members_no_replacement",
            "independence_claim_allowed": False, "fit_allowed": False}


def select_attempts(population, admitted_ids):
    """Freeze eligible IDs before inference; no replacement after a result.

    The candidate rank is metadata-only. A failed eligibility gate is not a
    measured attempt. Select first two admitted families for parity, then
    preserve the remaining admitted order for expansion. Do not silently
    substitute a failed measured pilot.
    """
    admitted = list(admitted_ids)
    rows = population["candidates"]
    known = {r["id"] for r in rows}
    _need(len(set(admitted)) == len(admitted) and set(admitted) <= known,
          "unregistered_or_duplicate_admission")
    active = [r for r in rows if r["id"] in set(admitted)]
    families = list(dict.fromkeys(r["family"] for r in active))
    pilot = set(families[:PILOT_FAMILIES])
    return {"pilot_ids": [r["id"] for r in active if r["family"] in pilot],
            "expansion_ids": [r["id"] for r in active if r["family"] not in pilot],
            "excluded_ids": [r["id"] for r in rows if r["id"] not in set(admitted)]}


def audit(workspace):
    root = Path(workspace).resolve()
    train, receipt = load_historical(root, record_owner_scope=True)
    lineage = _json(root, CORPUS / "lineage.json")
    _need(lineage["lineage_sha256"] == LINEAGE and
          digest({k: v for k, v in lineage.items() if k != "lineage_sha256"}) == LINEAGE,
          "lineage_mismatch")
    snapshots = lineage["expanded_snapshot"]["splits"]
    _need(all(snapshots[s] == lineage["legacy_snapshot"]["splits"][s]
              for s in ("validation", "test")), "protected_identity_drift")
    rows = [dict(id=r["id"], group=r["family"], audio=r["receipts"][0],
                 labels=r["receipts"][1], scope=r["scope"], split="train") for r in train]
    for split in ("validation", "test"):
        rows.extend(dict(r, split=split, scope="timing_and_recognition")
                    for r in snapshots[split])
    # Existing #62 historical metadata: these research checkpoints were fitted
    # on those family pools. They are NOT the active With Lyrics comparator.
    timed_groups = sorted({r["group"] for r in rows if r["split"] == "train"
                           and r["scope"] == "timing_and_recognition"})
    all_groups = sorted({r["group"] for r in rows if r["split"] == "train"})
    legacy_groups = sorted({r["group"] for r in lineage["legacy_snapshot"]["splits"]["train"]})
    graph = {c: {"families": [], "parents": ["unknown_training_parent"]}
             for c in SERVING}
    graph.update({"historical_v3": {"families": [], "parents": ["unknown_training_parent"]},
                  "historical_control100": {"families": legacy_groups, "parents": ["historical_v3"]},
                  "historical_expanded108": {"families": all_groups, "parents": ["historical_v3"]},
                  "historical_boundary43": {"families": timed_groups, "parents": []}})
    assets = _json(root, Path("setup-assets.json"))
    from .manual_fusion import BINDINGS as declared
    for component, asset in BINDINGS.items():
        k = "timing" if component == "timing_v2" else component
        _need(assets["models"][asset]["sha256"] == declared[k], "declared_binding_mismatch")
    population = build_population(rows, graph)
    prior = _json(root, V43 / "protocol.json")
    registration = _json(root, V43 / "registration-receipt.json")
    _need(digest(prior) == V43_PROTOCOL_DIGEST == registration["protocol_sha256"]
          and prior["fold_manifest_sha256"] == registration["fold_manifest_sha256"]
          == digest(population["private_folds"])
          and prior["model_receipts_from_historical_metadata"] == MODEL_RECEIPTS,
          "historical_registration_mismatch")
    candidates = population["candidates"]
    _need(len(candidates) == 107 and len(timed_groups) == 103, "timed_population_drift")
    # Private digest pins membership/order and exposure definitions; never in public aggregate.
    private = dict(population, lineage_sha256=receipt["lineage_sha256"],
                   historical_model_receipts=MODEL_RECEIPTS,
                   historical_registration_sha256=V43_PROTOCOL_DIGEST,
                   graph=graph, declared_serving_bindings=declared)
    private["lock_sha256"] = digest(private)
    aggregate = {"schema": SCHEMA, "evidence": "metadata_only", "train_pairs": 108,
                 "train_families": 104, "timed_candidates": 107, "timed_families": 103,
                 "recognition_only_excluded": 1, "validation_identities": 12,
                 "frozen_identities": 12, "protected_identity_receipts_verified": True,
                 "fold_counts": [{k: f[k] for k in ("fold","pairs","group_count",
                                 "timing_pairs","recognition_only_pairs")}
                                for f in population["private_folds"]["folds"]],
                 "component_exposure_counts": {c: dict(Counter(r["component_exposure"][c]
                                                               for r in candidates))
                                               for c in sorted(graph)},
                 "condition_exposure_counts": {c: dict(Counter(r["condition_exposure"][c]
                                                               for r in candidates))
                                               for c in CONDITIONS},
                 "pilot_families": PILOT_FAMILIES,
                 "pilot_candidate_rows": sum(r["pilot_family"] for r in candidates),
                 "operational_admitted": 0, "independent_rows": 0,
                 "historical_registration_verified": True,
                 "declared_binding_match": True, "installed_bytes_checked": False,
                 "payload_reads": 0, "fits": 0, "frozen_scores": 0}
    return private, aggregate


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", type=Path, default=Path.cwd())
    args = p.parse_args()
    root = args.workspace.resolve()
    private, aggregate = audit(root)
    out = (root / "outputs/roadmap177/wl03/lock-v1").resolve()
    _need(out.is_relative_to(root), "external_output")
    out.mkdir(parents=True, exist_ok=True)
    for name, value in (("private-lock.json", private), ("aggregate.json", aggregate)):
        path = (out / name).resolve()
        _need(path.is_relative_to(root), "external_output")
        body = json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
        if path.exists():
            _need(path.read_text(encoding="utf-8") == body, "lock_already_exists_different")
        else:
            path.write_text(body, encoding="utf-8", newline="\n")
    print(json.dumps(aggregate, sort_keys=True))


if __name__ == "__main__":
    main()
