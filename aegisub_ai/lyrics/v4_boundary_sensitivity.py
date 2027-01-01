"""Read-only validation-window sensitivity audit; no model, media or inference."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
from pathlib import Path

from ..workspace_guard import PROJECT, inside
from .v4_coverage import CATEGORIES, PhraseWindow, classify_coverage

SOURCE = Path("outputs/training-v4/phase0-diagnostic")
DEST = Path("outputs/training-v4/phase2-boundary-audit/sensitivity")
AGGREGATE_SHA = {
    "control": "d72b36d242d6a12e2ee5c5c076c0d9dda6fa11474f8dbf7c8bc86d165bc66f67",
    "expanded": "598c27b89b19259f307d0524b62f54465f36c96b0707b404dd81b7e320e8f1bc",
}
EXPECTED = dict(matched=131, uncovered=2, split=92, merged=21, ambiguous=117,
                reference_total=363, prediction_total=507,
                unmatched_predictions=10, overlapping_predictions=497)
VARIANTS = {
    "B0": (1, None), "B1": (2, None), "B2": (5, None), "B3": (10, None),
    "B4_025": (1, Fraction(1, 4)), "B4_050": (1, Fraction(1, 2)),
    "B4_075": (1, Fraction(3, 4)),
}
DURATION_BINS = ("le200ms", "201_500ms", "501_1000ms", "gt1000ms")


def _validation_only(split):
    if split != "validation":
        raise ValueError("Boundary sensitivity accepts validation only")


def _index(windows):
    result = {}
    for window in windows:
        if not isinstance(window, PhraseWindow) or window.phrase_id in result:
            raise ValueError("Invalid or duplicate phrase window")
        result[window.phrase_id] = window
    return result


def intersection(a, b):
    return max(0, min(a.end_cs, b.end_cs) - max(a.start_cs, b.start_cs))


def iou(a, b):
    intr = intersection(a, b)
    return Fraction(intr, (a.end_cs-a.start_cs)+(b.end_cs-b.start_cs)-intr)


def overlap_edges(refs, preds, *, min_cs=1, min_iou=None):
    """Preserve all qualifying positive-overlap edges, exactly at thresholds."""
    if type(min_cs) is not int or min_cs < 1:
        raise ValueError("Require positive integer centisecond threshold")
    left, right = _index(refs), _index(preds)
    if min_iou is not None and not 0 < min_iou <= 1:
        raise ValueError("IoU threshold outside (0,1]")
    return {(r, p): iou(a, b) for r, a in left.items() for p, b in right.items()
            if intersection(a, b) >= min_cs and (min_iou is None or iou(a, b) >= min_iou)}


def _components(refs, preds, edges):
    r_edges = {w.phrase_id: set() for w in refs}
    p_edges = {w.phrase_id: set() for w in preds}
    for r, p in edges:
        r_edges[r].add(p)
        p_edges[p].add(r)
    cats, seen, sizes = {}, set(), Counter()
    for r in sorted(r_edges):
        if r in seen:
            continue
        left, right, stack = set(), set(), [r]
        while stack:
            x = stack.pop()
            if x in left:
                continue
            left.add(x)
            for y in r_edges[x] - right:
                right.add(y)
                stack.extend(p_edges[y] - left)
        seen.update(left)
        nr, np = len(left), len(right)
        cat = ("uncovered" if not np else "matched" if nr == np == 1 else
               "split" if nr == 1 else "merged" if np == 1 else "ambiguous")
        cats.update({i: cat for i in left})
        sizes[(nr, np)] += 1
    isolated = {p for p in p_edges if not p_edges[p]}
    if isolated:
        sizes[(0, 1)] += len(isolated)
    return cats, isolated, sizes


@dataclass
class _Edge:
    target: int
    reverse: int
    capacity: int
    cost: Fraction


def optimal_assignment(left_ids, right_ids, costs):
    """Maximum cardinality, then minimum exact total cost.

    Successive shortest residual paths (Bellman-Ford handles negative
    reverse costs). Sorted stable ID node and edge order, first equal-cost
    predecessor retained, gives deterministic ties. No text or floating
    rounding enters optimization. No unmatched penalty or greedy choice.
    """
    lhs, rhs = sorted(left_ids), sorted(right_ids)
    if len(set(lhs)) != len(lhs) or len(set(rhs)) != len(rhs):
        raise ValueError("Duplicate assignment ID")
    n, m = len(lhs), len(rhs)
    source, sink = 0, n+m+1
    graph = [[] for _ in range(sink+1)]

    def add(u, v, cost):
        a = _Edge(v, len(graph[v]), 1, Fraction(cost))
        b = _Edge(u, len(graph[u]), 0, -Fraction(cost))
        graph[u].append(a)
        graph[v].append(b)
        return a

    li = {r: i+1 for i, r in enumerate(lhs)}
    ri = {p: i+n+1 for i, p in enumerate(rhs)}
    for r in lhs:
        add(source, li[r], 0)
    for p in rhs:
        add(ri[p], sink, 0)
    tracked = {}
    for r, p in sorted(costs):
        if r not in li or p not in ri:
            raise ValueError("Unknown assignment ID")
        tracked[r, p] = add(li[r], ri[p], costs[r, p])
    while True:
        dist = [None] * len(graph)
        prev = [None] * len(graph)
        dist[source] = Fraction(0)
        for _ in range(len(graph)-1):
            changed = False
            for u, edges in enumerate(graph):
                if dist[u] is None or u == sink:
                    continue
                for j, edge in enumerate(edges):
                    if not edge.capacity or edge.target == source:
                        continue
                    cand = dist[u] + edge.cost
                    if dist[edge.target] is None or cand < dist[edge.target]:
                        dist[edge.target] = cand
                        prev[edge.target] = (u, j)
                        changed = True
            if not changed:
                break
        if prev[sink] is None:
            break
        node = sink
        steps = 0
        while node != source:
            u, j = prev[node]
            edge = graph[u][j]
            edge.capacity = 0
            graph[node][edge.reverse].capacity = 1
            node = u
            steps += 1
            if steps > len(graph):
                raise ValueError("Residual assignment path cycle")
    return tuple(pair for pair, edge in tracked.items() if edge.capacity == 0)


def _ratio(n, d):
    return n / d if d else None


def _distribution(values):
    """Nearest-rank p90/p95, conventional median; empty is unavailable."""
    values = sorted(float(x) for x in values)
    n = len(values)
    if not n:
        return dict(count=0, minimum=None, median=None, p90=None, p95=None,
                    maximum=None, mean=None)
    return dict(count=n, minimum=values[0], median=(values[(n-1)//2]+values[n//2])/2,
                p90=values[(90*n+99)//100-1], p95=values[(95*n+99)//100-1],
                maximum=values[-1], mean=sum(values)/n)


def _duration_bin(window):
    duration = window.end_cs-window.start_cs
    return DURATION_BINS[0 if duration <= 20 else 1 if duration <= 50 else
                         2 if duration <= 100 else 3]


def _char_coverage(ids, chars, total):
    known = set(ids) & chars.keys()
    numerator = sum(chars[r] for r in known)
    complete = len(known) == len(ids)
    return dict(matched_chars=numerator if complete else None,
                total_chars=total, ratio=_ratio(numerator, total) if complete and total is not None else None,
                matched_with_known_chars=len(known), matched_reference_count=len(ids),
                known_matched_chars=numerator)


def _event_matches(refs, preds, endpoint, tolerance_cs):
    left = {w.phrase_id: getattr(w, endpoint) for w in refs}
    right = {w.phrase_id: getattr(w, endpoint) for w in preds}
    costs = {(r, p): abs(b-a) for r, a in left.items() for p, b in right.items()
             if abs(b-a) <= tolerance_cs}
    pairs = optimal_assignment(left, right, costs)
    return [10*(right[p]-left[r]) for r, p in pairs]


def _event_summary(errors, nrefs, npreds):
    tp = len(errors)
    return dict(tp=tp, fp=npreds-tp, fn=nrefs-tp,
                precision=_ratio(tp, npreds), recall=_ratio(tp, nrefs),
                f1=_ratio(2*tp, nrefs+npreds),
                signed_error_ms=_distribution(errors),
                absolute_error_ms=_distribution(abs(x) for x in errors))


@dataclass(frozen=True)
class SongWindows:
    """Minimal internal projection; source identities never enter summaries."""
    references: tuple
    predictions: tuple
    chars: dict


def analyze(songs, *, split, total_reference_chars=None):
    """Analyze frozen per-song windows. No per-song assignment crosses songs."""
    _validation_only(split)
    graphs = {v: Counter() for v in VARIANTS}
    sizes = {v: Counter() for v in VARIANTS}
    transitions = {v: Counter() for v in VARIANTS}
    short = {v: {b: Counter() for b in DURATION_BINS} for v in VARIANTS}
    # Prefix IDs by anonymous in-memory index so known character counts
    # reconcile across songs with local phrase ID namespaces.
    global_chars, matched = {}, {v: set() for v in (*VARIANTS, "B5")}
    events = {(end, tol): [] for end in ("start_cs", "end_cs") for tol in (5, 10)}
    assigned_ious, per_song = [], []
    assignment = Counter(matched=0, unmatched_references=0, unmatched_predictions=0,
                         zero_overlap_references=0, zero_overlap_predictions=0,
                         unmatched_with_positive_overlap_references=0,
                         unmatched_with_positive_overlap_predictions=0)
    assignment_bins = {b: Counter() for b in DURATION_BINS}
    assignment_transitions = Counter()
    for song_idx, song in enumerate(songs, 1):
        refs, preds = song.references, song.predictions
        rmap, pmap = _index(refs), _index(preds)
        if not song.chars.keys() <= rmap.keys() or any(type(c) is not int or c < 0 for c in song.chars.values()):
            raise ValueError("Invalid per-reference character counts")
        global_chars.update({(song_idx, key): count for key, count in song.chars.items()})
        edges0 = overlap_edges(refs, preds)
        base, zero_p, _ = _components(refs, preds, edges0)
        zero_r = {r for r, c in base.items() if c == "uncovered"}
        row = dict(song_index=song_idx, reference_total=len(refs), prediction_total=len(preds), variants={})
        for variant, (min_cs, min_iou) in VARIANTS.items():
            edges = overlap_edges(refs, preds, min_cs=min_cs, min_iou=min_iou)
            cats, isolated, counts = _components(refs, preds, edges)
            if variant == "B0":
                official = classify_coverage(refs, preds)
                if cats != {r.reference.phrase_id: r.category for r in official.references} or isolated != set(official.unmatched_prediction_ids):
                    raise ValueError("B0 implementation differs from original coverage")
            cat_counts = Counter(cats.values())
            matched_ids = {r for r, c in cats.items() if c == "matched"}
            uncovered = {r for r, c in cats.items() if c == "uncovered"}
            values = dict((c, cat_counts[c]) for c in CATEGORIES)
            values.update(reference_total=len(refs), prediction_total=len(preds),
                          zero_overlap_references=len(zero_r), zero_overlap_predictions=len(zero_p),
                          predictions_without_qualifying_edge=len(isolated),
                          predictions_outside_one_to_one=len(preds)-len(matched_ids),
                          references_lost_to_threshold=len(uncovered-zero_r),
                          predictions_lost_to_threshold=len(isolated-zero_p),
                          qualifying_edges=len(edges))
            if sum(values[c] for c in CATEGORIES) != len(refs):
                raise ValueError("Coverage category reconciliation failure")
            graphs[variant].update(values)
            sizes[variant].update(counts)
            t = Counter((base[r], cats[r]) for r in rmap)
            transitions[variant].update(t)
            matched[variant].update((song_idx, r) for r in matched_ids)
            for rid, window in rmap.items():
                short[variant][_duration_bin(window)][cats[rid]] += 1
            row["variants"][variant] = dict(counts=values, transitions=_transitions(t),
                matched_change=len(matched_ids)-sum(c == "matched" for c in base.values()))
        pairs = optimal_assignment(rmap, pmap, {edge: -v for edge, v in edges0.items()})
        assigned_ious.extend(edges0[pair] for pair in pairs)
        matched["B5"].update((song_idx, r) for r, _ in pairs)
        b5 = dict(matched=len(pairs), unmatched_references=len(refs)-len(pairs),
                  unmatched_predictions=len(preds)-len(pairs),
                  zero_overlap_references=len(zero_r), zero_overlap_predictions=len(zero_p),
                  unmatched_with_positive_overlap_references=len(refs)-len(pairs)-len(zero_r),
                  unmatched_with_positive_overlap_predictions=len(preds)-len(pairs)-len(zero_p))
        assignment.update(b5)
        assigned_ids = {r for r, _ in pairs}
        b5_transitions = Counter((base[r], "assigned" if r in assigned_ids else "unassigned") for r in rmap)
        assignment_transitions.update(b5_transitions)
        row["B5"] = dict(b5, iou=_distribution(edges0[pair] for pair in pairs),
                         transitions={a: {b: b5_transitions[a,b] for b in ("assigned", "unassigned")} for a in CATEGORIES})
        for r, window in rmap.items():
            assignment_bins[_duration_bin(window)]["matched" if r in assigned_ids else "unmatched"] += 1
        row["events"] = {}
        for (end, tol), all_errors in events.items():
            errors = _event_matches(refs, preds, end, tol)
            all_errors.extend(errors)
            row["events"][f"{end}_{tol*10}ms"] = _event_summary(errors, len(refs), len(preds))
        per_song.append(row)
    nrefs = graphs["B0"]["reference_total"]
    npreds = graphs["B0"]["prediction_total"]
    report = dict(schema_version=1, split=split, song_count=len(per_song),
                  input_counts=dict(references=nrefs, predictions=npreds,
                                    known_character_rows=len(global_chars)),
                  variants={}, assignment=dict(assignment),
                  endpoint_events={})
    for variant in VARIANTS:
        deltas = [s["variants"][variant]["matched_change"] for s in per_song]
        report["variants"][variant] = dict(
            counts={key: graphs[variant][key] for key in (*CATEGORIES, "reference_total", "prediction_total",
                "zero_overlap_references", "zero_overlap_predictions", "predictions_without_qualifying_edge",
                "predictions_outside_one_to_one", "references_lost_to_threshold", "predictions_lost_to_threshold",
                "qualifying_edges")}, component_sizes=[dict(references=r, predictions=p, components=n)
                for (r, p), n in sorted(sizes[variant].items())],
            transitions=_transitions(transitions[variant]),
            short_reference_sensitivity={b: {**{c: counts[c] for c in CATEGORIES}, "total": sum(counts.values())}
                                         for b, counts in short[variant].items()},
            character_coverage=_char_coverage(matched[variant], global_chars, total_reference_chars),
            song_matched_change=dict(increased=sum(d>0 for d in deltas), unchanged=sum(d==0 for d in deltas),
                                    decreased=sum(d<0 for d in deltas), distribution=_distribution(deltas)))
    report["assignment"].update(matched_reference_ratio=_ratio(assignment["matched"], nrefs),
                                iou=_distribution(assigned_ious),
                                transitions={a: {b: assignment_transitions[a,b] for b in ("assigned", "unassigned")}
                                             for a in CATEGORIES},
                                short_reference_sensitivity={b: dict(matched=c["matched"], unmatched=c["unmatched"], total=sum(c.values()))
                                    for b, c in assignment_bins.items()},
                                character_coverage=_char_coverage(matched["B5"], global_chars, total_reference_chars))
    for (end, tol), errors in events.items():
        report["endpoint_events"][f"{end}_{tol*10}ms"] = _event_summary(errors, nrefs, npreds)
    return report, per_song


def _transitions(counts):
    return {a: {b: counts[a, b] for b in CATEGORIES} for a in CATEGORIES}


def _load(path):
    raw = path.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def _project_private(data):
    """Access only anonymous identities, coverage windows and known char counts.

    The existing JSON contains additional trace fields. Never access or
    serialize those fields, candidate strings, reference text or raw timings
    outside the explicitly authorized pre-refinement window projection.
    """
    songs = {}
    for item in data:
        sid = item["song_id"]
        if not isinstance(sid, str) or not sid or sid in songs:
            raise ValueError("Duplicate or invalid validation identity")
        cov = item["coverage"]
        refs = tuple(sorted((PhraseWindow(**r["reference"]) for r in cov["references"]),
                            key=lambda w: w.phrase_id))
        preds = tuple(sorted((PhraseWindow(**p) for p in cov["predictions"]),
                             key=lambda w: w.phrase_id))
        official = classify_coverage(refs, preds)
        expected_pairs = {(m["phrase_id"], m["reference_id"]) for m in official.matched_pairs()}
        # All configs share same matching and reference counts. Read only
        # one config's matched ID/count fields, not candidate text/scoring.
        score = item["score_reports"][0]
        if score["split"] != "validation" or score["run_index"] != 0:
            raise ValueError("Unexpected character count provenance")
        chars, got = {}, set()
        for r in score["private"]["phrases"]:
            pid, rid, n = r["phrase_id"], r["reference_id"], r["reference_chars"]
            if rid in chars or type(n) is not int or n < 0:
                raise ValueError("Invalid character count")
            chars[rid] = n
            got.add((pid, rid))
        if got != expected_pairs:
            raise ValueError("Character counts do not match B0 reference mapping")
        songs[sid] = SongWindows(refs, preds, chars)
    return songs


def verified_input():
    projected = {}
    digests = {}
    for arm, expected in AGGREGATE_SHA.items():
        base = inside(PROJECT, SOURCE/arm)
        aggregate, digest = _load(inside(PROJECT, base/"aggregate.json"))
        if (digest != expected or aggregate["schema_version"] != 1 or
                aggregate["arm"] != arm or aggregate["split"] != "validation" or
                aggregate["test_scored"] is not False or aggregate["production_changed"] is not False or
                aggregate["coverage"] != EXPECTED or aggregate["baseline_counts"]["chars"] != 11786 or
                aggregate["decision_inputs"]["matched_reference_chars"] != 3773):
            raise ValueError("Frozen Phase 0 aggregate receipt mismatch")
        raw, private_digest = _load(inside(PROJECT, base/"private.json"))
        projected[arm] = _project_private(raw)
        del raw
        digests[arm] = dict(aggregate_sha256=digest, private_sha256=private_digest)
    if len(projected["control"]) != 12 or projected["control"] != projected["expanded"]:
        raise ValueError("Incompatible Phase 0 window inputs; sensitivity audit blocked")
    songs = [projected["control"][key] for key in sorted(projected["control"])]
    original = Counter()
    for song in songs:
        original.update(classify_coverage(song.references, song.predictions).aggregate())
    if dict(original) != EXPECTED or sum(sum(s.chars.values()) for s in songs) != 3773:
        raise ValueError("B0 windows or character count receipt mismatch")
    return songs, digests


def _verify_b0(report):
    b0 = report["variants"]["B0"]
    counts = b0["counts"]
    if (any(counts[key] != EXPECTED[key] for key in (*CATEGORIES, "reference_total", "prediction_total")) or
        counts["zero_overlap_predictions"] != 10 or counts["predictions_outside_one_to_one"] != 376 or
        counts["zero_overlap_references"] != 2 or
        b0["character_coverage"]["matched_chars"] != 3773 or
        b0["character_coverage"]["total_chars"] != 11786):
        raise ValueError("B0 failed frozen Phase 0 reconciliation")


def run():
    dest = inside(PROJECT, DEST)
    if dest.exists():
        raise FileExistsError("Use a fresh boundary sensitivity output destination")
    songs, digests = verified_input()
    report, per_song = analyze(songs, split="validation", total_reference_chars=11786)
    _verify_b0(report)
    # Recheck both immutable sources after calculations; no partial output
    # on incompatible windows or source drift.
    after, after_digests = verified_input()
    if songs != after or digests != after_digests:
        raise ValueError("Phase 0 inputs changed during audit")
    report["source_aggregate_sha256"] = dict(AGGREGATE_SHA)
    report["arms_identical_windows_and_known_char_counts"] = True
    report["new_inference"] = False
    report["test_scored"] = False
    dest.mkdir(parents=True, exist_ok=False)
    (dest/"aggregate.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n", encoding="utf-8")
    (dest/"per-song.json").write_text(json.dumps(per_song, indent=2, sort_keys=True)+"\n", encoding="utf-8")
    (dest/"private-input-receipt.json").write_text(json.dumps(digests, indent=2, sort_keys=True)+"\n", encoding="utf-8")
    with (dest/"per-song-transitions.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["song_index", "variant", "b0_category", "alternative_category", "reference_count"])
        for row in per_song:
            for variant, result in row["variants"].items():
                for a in CATEGORIES:
                    for b in CATEGORIES:
                        writer.writerow([row["song_index"], variant, a, b, result["transitions"][a][b]])
            for a in CATEGORIES:
                for b in ("assigned", "unassigned"):
                    writer.writerow([row["song_index"], "B5", a, b, row["B5"]["transitions"][a][b]])
    print("Boundary sensitivity complete: both arms identical; B0 reconciled; aggregate and private summaries saved.")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("validation",), required=True)
    args = parser.parse_args()
    _validation_only(args.split)
    run()


if __name__ == "__main__":
    main()
