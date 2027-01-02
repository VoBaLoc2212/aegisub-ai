"""WL10: locked resource protocol for approved, matched With Lyrics runs.

Pure accounting and explicit-path metadata only. No media/model loading, file
discovery, deletion, GPU probing or serving changes.
"""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import stat
import statistics
from time import perf_counter_ns

SCHEMA = "wl10-resource-v1"
PHASES = ("upload", "decode", "features", "alignment", "render")
MODES = ("cold", "warm")
STATUSES = ("ok", "failed", "cancelled", "timeout", "invalid")
TELEMETRY = ("process_peak_ram_bytes", "gpu_peak_allocated_bytes",
             "gpu_peak_reserved_bytes", "gpu_device_peak_used_bytes")
DISK = ("logical", "identity_unique", "unknown_identity", "file_count")
REPETITIONS = {"cold": 2, "warm": 3}
WARMUP = 1


def rules():
    return {
        "schema": SCHEMA, "unit": "integer_ns", "phases": list(PHASES),
        "warmup_count": WARMUP, "repetitions": REPETITIONS.copy(),
        "paired_statistic": "maximum of cold/warm medians of candidate/baseline wall ratios",
        "ratio_max": [5, 4], "p90": "nearest rank, ceil(0.9*n)",
        "failure_policy": "any non-ok or missing planned pair blocks",
        "retention_policy": "no unexplained unique-byte growth, no raw media retained",
    }


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def _integer(value, name, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("invalid " + name)
    return value


def _summary(values):
    if not values:
        return {"count": 0, "median": None, "p90": None, "min": None, "max": None}
    values = sorted(values)
    return {"count": len(values), "median": statistics.median(values),
            "p90": values[(9 * len(values) + 9) // 10 - 1],
            "min": values[0], "max": values[-1]}


def disk_snapshot(root, paths):
    """Count explicit owned paths only. Missing files count zero. No traversal.

    Unknown identity counts logical bytes separately, never as unique bytes.
    All path components must stay below root and not be symlinks/reparse points.
    """
    root = Path(root).absolute()
    if root.resolve() != root or root.is_symlink():
        raise ValueError("untrusted inventory root")
    logical = unknown = files = 0
    identities = {}
    seen = set()
    for item in paths:
        path = Path(item)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValueError("non-relative inventory path")
        path = root / path
        key = str(path).casefold()
        if key in seen:
            raise ValueError("duplicate inventory path")
        seen.add(key)
        try:
            components = [part for part in path.parents if part != root and root in part.parents]
            for component in [*reversed(components), path]:
                st = component.lstat()
                if (stat.S_ISLNK(st.st_mode) or
                        getattr(st, "st_file_attributes", 0) & 1024):
                    raise ValueError("linked inventory path")
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("not a regular inventory file")
        st = path.stat()
        files += 1
        logical += st.st_size
        ident = (st.st_dev, st.st_ino)
        if not st.st_ino:
            unknown += st.st_size
        elif ident in identities and identities[ident] != st.st_size:
            raise ValueError("file changed during snapshot")
        else:
            identities[ident] = st.st_size
    return {"logical": logical, "identity_unique": sum(identities.values()),
            "unknown_identity": unknown, "file_count": files}


def _disk_validate(snapshot):
    if not isinstance(snapshot, dict) or set(snapshot) != set(DISK):
        raise ValueError("invalid disk snapshot")
    for k in DISK:
        _integer(snapshot[k], k)
    if snapshot["identity_unique"] + snapshot["unknown_identity"] > snapshot["logical"]:
        raise ValueError("disk accounting inconsistent")


class TrialClock:
    """Sequential phase wall-clock sampler; abort preserves completed phases."""
    def __init__(self, now=perf_counter_ns):
        self.now = now
        self.start = now()
        self.phases = {}
        self.active = None

    def begin(self, name):
        if name not in PHASES or name in self.phases or self.active is not None:
            raise ValueError("invalid sequential phase")
        self.active = (name, self.now())

    def end(self):
        if self.active is None:
            raise ValueError("no active phase")
        name, since = self.active
        self.phases[name] = _integer(self.now() - since, "phase")
        self.active = None

    def receipt(self):
        return {"wall_ns": _integer(self.now() - self.start, "wall_ns", 1),
                "phase_ns": {name: self.phases.get(name) for name in PHASES}}


def register(environment, population, arm_artifacts):
    """Lock matched environment and private opaque paired trial keys.

    Population rows carry only a locally generated opaque track key and
    duration_ns. Public aggregates must never serialize the private manifest.
    """
    required = {"hardware", "os", "device", "precision", "software",
                "model_lineage", "settings", "sampling_interval_ms"}
    if not isinstance(environment, dict) or set(environment) != required:
        raise ValueError("invalid environment contract")
    for k in required - {"sampling_interval_ms"}:
        if not isinstance(environment[k], str) or not environment[k]:
            raise ValueError("missing environment value")
    _integer(environment["sampling_interval_ms"], "sampling interval", 1)
    tracks = {}
    for row in population:
        if set(row) != {"track", "duration_ns"} or not isinstance(row["track"], str) or not row["track"] or row["track"] in tracks:
            raise ValueError("invalid track membership")
        tracks[row["track"]] = _integer(row["duration_ns"], "duration", 1)
    if not tracks:
        raise ValueError("empty population")
    if set(arm_artifacts) != {"baseline", "candidate"} or any(
            not isinstance(v, str) or not v for v in arm_artifacts.values()):
        raise ValueError("invalid arm artifact receipt")
    manifest = {"rules_digest": digest(rules()), "environment": environment.copy(),
                "population": dict(sorted(tracks.items())), "arm_artifacts": arm_artifacts.copy()}
    return {**manifest, "manifest_digest": digest(manifest)}


def _validate_trial(row, manifest, arm):
    keys = {"track", "mode", "rep", "duration_ns", "environment_digest",
            "status", "wall_ns", "phase_ns", "telemetry", "disk", "raw_retained_bytes", "artifact_receipt"}
    if set(row) != keys or row["track"] not in manifest["population"]:
        raise ValueError("invalid trial identity")
    if row["artifact_receipt"] != manifest["arm_artifacts"][arm]:
        raise ValueError("arm artifact mismatch")
    duration = manifest["population"][row["track"]]
    if row["duration_ns"] != duration or row["environment_digest"] != digest(manifest["environment"]):
        raise ValueError("unmatched duration/environment")
    if row["mode"] not in MODES or type(row["rep"]) is not int or not 0 <= row["rep"] < REPETITIONS[row["mode"]]:
        raise ValueError("unregistered repetition")
    if row["status"] not in STATUSES:
        raise ValueError("invalid status")
    wall = row["wall_ns"]
    if wall is None:
        if row["status"] == "ok":
            raise ValueError("successful trial missing wall")
    else:
        _integer(wall, "wall", 1)
    phases = row["phase_ns"]
    if not isinstance(phases, dict) or set(phases) != set(PHASES):
        raise ValueError("invalid phase fields")
    for k, v in phases.items():
        if v is not None:
            _integer(v, k)
    if wall is not None and sum(v for v in phases.values() if v is not None) > wall:
        raise ValueError("phase wall exceeds total")
    if not isinstance(row["telemetry"], dict) or set(row["telemetry"]) != set(TELEMETRY):
        raise ValueError("invalid telemetry fields")
    for k, v in row["telemetry"].items():
        if v is not None:
            _integer(v, k)
    d = row["disk"]
    if set(d) != {"before", "peak", "after", "explained_retained_bytes"}:
        raise ValueError("invalid disk receipt")
    for stage in ("before", "peak", "after"):
        if d[stage] is not None:
            _disk_validate(d[stage])
    _integer(d["explained_retained_bytes"], "explained retained")
    if row["raw_retained_bytes"] is not None:
        _integer(row["raw_retained_bytes"], "raw retained")
    return row["track"], row["mode"], row["rep"]


def _arm(rows, manifest, expected, arm):
    result = {}
    for row in rows:
        key = _validate_trial(row, manifest, arm)
        if key in result or key not in expected:
            raise ValueError("duplicate/unregistered trial")
        result[key] = row
    return result


def _report(rows, expected):
    ok = [r for r in rows.values() if r["status"] == "ok"]
    reasons = []
    storage = {"known": 0, "unknown": 0, "violations": 0,
               "temporary_peak_unique_growth": [], "retained_unique_growth": []}
    for r in rows.values():
        d = r["disk"]
        if any(d[s] is None or d[s]["unknown_identity"] for s in ("before", "peak", "after")) or r["raw_retained_bytes"] is None:
            storage["unknown"] += 1
            continue
        before, peak, after = (d[s]["identity_unique"] for s in ("before", "peak", "after"))
        growth = max(0, after-before)
        if peak < max(before, after) or growth != d["explained_retained_bytes"] or r["raw_retained_bytes"]:
            storage["violations"] += 1
        storage["known"] += 1
        storage["temporary_peak_unique_growth"].append(max(0, peak-before))
        storage["retained_unique_growth"].append(growth)
    for k in ("temporary_peak_unique_growth", "retained_unique_growth"):
        storage[k] = _summary(storage[k])
    return {"planned": len(expected), "attempted": len(rows), "missing": len(expected)-len(rows),
            "statuses": {s: sum(r["status"] == s for r in rows.values()) for s in STATUSES},
            "wall_ns": {m: _summary([r["wall_ns"] for r in ok if r["mode"] == m]) for m in MODES},
            "real_time_factor": {m: _summary([r["wall_ns"]/r["duration_ns"] for r in ok if r["mode"] == m]) for m in MODES},
            "phases_ns": {p: _summary([r["phase_ns"][p] for r in ok if r["phase_ns"][p] is not None]) for p in PHASES},
            "telemetry": {p: _summary([r["telemetry"][p] for r in ok if r["telemetry"][p] is not None]) for p in TELEMETRY},
            "storage": storage}


def compare(manifest, baseline, candidate, *, synthetic=True):
    """Produce public aggregate only; rational gate avoids rounded comparisons."""
    if manifest["rules_digest"] != digest(rules()):
        raise ValueError("protocol drift")
    if manifest.get("manifest_digest") != digest({k: v for k,v in manifest.items() if k != "manifest_digest"}):
        raise ValueError("modified registration")
    expected = {(track, mode, rep) for track in manifest["population"] for mode in MODES
                for rep in range(REPETITIONS[mode])}
    b, c = (_arm(rows, manifest, expected, arm) for rows,arm in ((baseline,"baseline"),(candidate,"candidate")))
    br, cr = (_report(arm, expected) for arm in (b, c))
    pairs = {}
    complete = True
    for mode in MODES:
        ratios = [Fraction(c[k]["wall_ns"], b[k]["wall_ns"]) for k in expected
                  if k[1] == mode and k in b and k in c and b[k]["status"] == c[k]["status"] == "ok"]
        support = sum(k[1] == mode for k in expected)
        complete &= len(ratios) == support
        med = statistics.median(ratios) if ratios else None
        pairs[mode] = {"support": len(ratios), "planned": support,
                       "median_ratio": None if med is None else [med.numerator, med.denominator]}
    ratio_values = [Fraction(*p["median_ratio"]) for p in pairs.values() if p["median_ratio"] is not None]
    bounded = complete and len(ratio_values) == 2 and max(ratio_values) <= Fraction(5, 4)
    storage_pass = all(not a["storage"]["unknown"] and not a["storage"]["violations"] and
                       a["storage"]["known"] == len(expected) for a in (br, cr))
    return {"schema": SCHEMA, "rules_digest": digest(rules()),
            "evidence": "synthetic" if synthetic else "measured_local",
            "duration_ns": _summary(list(manifest["population"].values())),
            "baseline": br, "candidate": cr, "paired": pairs,
            "runtime_gate": "pass" if bounded else ("fail" if complete else "unavailable"),
            "storage_gate": "pass" if storage_pass else "blocked",
            "resource_recommendation_eligible": bool(not synthetic and bounded and storage_pass)}
