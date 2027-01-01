"""Offline time-only V4 phrase coverage and validation window diagnostic.

This module never performs inference, reads files or changes live predictions.
A caller owns the frozen search and must keep reference text outside it.
"""
from dataclasses import dataclass
from typing import Callable, Iterable, Mapping

from ..v2.units import latin
from .v4_oracle import cer_distance


CATEGORIES = ("matched", "uncovered", "split", "merged", "ambiguous")


@dataclass(frozen=True)
class PhraseWindow:
    phrase_id: str
    start_cs: int
    end_cs: int

    def __post_init__(self):
        if not isinstance(self.phrase_id, str) or not self.phrase_id.strip():
            raise ValueError("Phrase ID must be a nonempty string")
        if (type(self.start_cs) is not int or type(self.end_cs) is not int
                or self.start_cs < 0 or self.end_cs <= self.start_cs):
            raise ValueError("Invalid half-open centisecond interval")


@dataclass(frozen=True)
class CoverageRow:
    reference: PhraseWindow
    category: str
    # Component membership, not just direct neighbors.
    prediction_ids: tuple[str, ...]
    reference_ids: tuple[str, ...]


@dataclass(frozen=True)
class CoverageReport:
    """Private row-level details; publish only aggregate() output."""
    references: tuple[CoverageRow, ...]
    predictions: tuple[PhraseWindow, ...]
    unmatched_prediction_ids: tuple[str, ...]

    def matched_pairs(self):
        """One-to-one IDs in the format required by v4_oracle.score_trace."""
        return tuple(dict(phrase_id=row.prediction_ids[0],
                          reference_id=row.reference.phrase_id)
                     for row in self.references if row.category == "matched")

    def aggregate(self):
        counts = {name: 0 for name in CATEGORIES}
        for row in self.references:
            counts[row.category] += 1
        return dict(counts, reference_total=len(self.references),
                    prediction_total=len(self.predictions),
                    unmatched_predictions=len(self.unmatched_prediction_ids),
                    overlapping_predictions=len(self.predictions)-len(self.unmatched_prediction_ids))


def _indexed(windows):
    indexed = {}
    for window in windows:
        if not isinstance(window, PhraseWindow):
            raise ValueError("Expected PhraseWindow")
        if window.phrase_id in indexed:
            raise ValueError("Duplicate phrase ID")
        indexed[window.phrase_id] = window
    return indexed


def classify_coverage(references: Iterable[PhraseWindow],
                      predictions: Iterable[PhraseWindow]) -> CoverageReport:
    """Build connected components of the positive temporal-overlap graph.

    Touching boundaries are not overlapping. Every positive intersection
    is an edge; no threshold, candidate text or nearest-neighbor tie-break.
    Equal overlaps retain all edges. IDs are sorted for deterministic output.
    IDs are unique within each side; the two namespaces may share IDs.
    """
    refs, preds = _indexed(references), _indexed(predictions)
    r_edges = {r: set() for r in refs}
    p_edges = {p: set() for p in preds}
    for rid, ref in refs.items():
        for pid, pred in preds.items():
            if max(ref.start_cs, pred.start_cs) < min(ref.end_cs, pred.end_cs):
                r_edges[rid].add(pid)
                p_edges[pid].add(rid)

    rows, visited = [], set()
    for rid in sorted(refs):
        if rid in visited:
            continue
        cr, cp, pending = set(), set(), [rid]
        while pending:
            ref_id = pending.pop()
            if ref_id in cr:
                continue
            cr.add(ref_id)
            for pred_id in r_edges[ref_id] - cp:
                cp.add(pred_id)
                pending.extend(p_edges[pred_id] - cr)
        visited.update(cr)
        if not cp:
            category = "uncovered"
        elif len(cr) == len(cp) == 1:
            category = "matched"
        elif len(cr) == 1:
            category = "split"
        elif len(cp) == 1:
            category = "merged"
        else:
            category = "ambiguous"
        rids, pids = tuple(sorted(cr)), tuple(sorted(cp))
        rows.extend(CoverageRow(refs[r], category, pids, rids) for r in rids)
    return CoverageReport(tuple(sorted(rows, key=lambda row: row.reference.phrase_id)),
                          tuple(preds[p] for p in sorted(preds)),
                          tuple(p for p in sorted(preds) if not p_edges[p]))


@dataclass(frozen=True)
class BoundaryRow:
    reference: PhraseWindow
    prediction: PhraseWindow
    chars: int
    live_edits: int
    reference_edits: int
    live_exact: bool
    reference_exact: bool
    outcome: str


@dataclass(frozen=True)
class BoundaryReport:
    """Paired validation subset only; not a whole-song score."""
    rows: tuple[BoundaryRow, ...]

    def aggregate(self):
        return dict(
            pairs=len(self.rows),
            chars=sum(r.chars for r in self.rows),
            live_edits=sum(r.live_edits for r in self.rows),
            reference_edits=sum(r.reference_edits for r in self.rows),
            live_exact=sum(r.live_exact for r in self.rows),
            reference_exact=sum(r.reference_exact for r in self.rows),
            recovered=sum(r.outcome == "recovered" for r in self.rows),
            unchanged=sum(r.outcome == "unchanged" for r in self.rows),
            worsened=sum(r.outcome == "worsened" for r in self.rows),
            exact_recovered=sum(not r.live_exact and r.reference_exact for r in self.rows),
            exact_lost=sum(r.live_exact and not r.reference_exact for r in self.rows))


def _candidates(values):
    if isinstance(values, (str, bytes)):
        raise ValueError("Search must return an iterable of candidate strings")
    try:
        result = tuple(values)
    except TypeError as exc:
        raise ValueError("Search must return an iterable of candidate strings") from exc
    if any(not isinstance(value, str) for value in result):
        raise ValueError("Invalid candidate text")
    return result


def _oracle(ref, values):
    # No generated candidates (and no incumbent fallback): full deletion.
    # When the caller supplies candidates, score actual candidates only.
    return min((cer_distance(ref, latin(v)) for v in values), default=len(ref))


def paired_boundary_diagnostic(*, split: str, coverage: CoverageReport,
                               reference_text: Mapping[str, str],
                               search: Callable[[str, int, int], Iterable[str]],
                               unresolved_reference_ids: Iterable[str]) -> BoundaryReport:
    """Replay only caller-identified unresolved one-to-one misses offline.

    The same frozen search callback gets the same live phrase ID, with only
    interval endpoints changed. It receives neither reference ID nor text.
    Search both windows before reading reference texts. Include the same
    incumbent fallback in BOTH searches if upstream oracle includes it.
    A caller must guarantee callback settings and incumbent are frozen;
    this pure function cannot enforce external model/closure state.
    """
    if split != "validation":
        raise ValueError("Reference-window replay requires validation split")
    if not isinstance(coverage, CoverageReport):
        raise ValueError("Expected CoverageReport")
    if not callable(search):
        raise ValueError("Expected search callback")
    # Validate supplied report by regenerating the time-only mapping before
    # any search; prevents malformed or forged one-to-one row membership.
    rebuilt = classify_coverage((r.reference for r in coverage.references),
                                coverage.predictions)
    if rebuilt != coverage:
        raise ValueError("Inconsistent coverage report")

    ids = tuple(unresolved_reference_ids)
    if any(not isinstance(i, str) for i in ids) or len(ids) != len(set(ids)):
        raise ValueError("Invalid or duplicate unresolved reference IDs")
    rows = {r.reference.phrase_id: r for r in coverage.references}
    preds = _indexed(coverage.predictions)
    text_ids = set(reference_text)
    for rid in ids:
        if rid not in rows or rows[rid].category != "matched" or rid not in text_ids:
            raise ValueError("Unresolved ID must identify a matched reference with text")
    generated = []
    for rid in sorted(ids):
        ref = rows[rid].reference
        pred = preds[rows[rid].prediction_ids[0]]
        live = _candidates(search(pred.phrase_id, pred.start_cs, pred.end_cs))
        alternate = _candidates(search(pred.phrase_id, ref.start_cs, ref.end_cs))
        generated.append((ref, pred, live, alternate))
    scored = []
    for ref, pred, live, alternate in generated:
        raw = reference_text[ref.phrase_id]
        if not isinstance(raw, str) or not latin(raw):
            raise ValueError("Reference text must contain Latin characters")
        normalized = latin(raw)
        a, b = _oracle(normalized, live), _oracle(normalized, alternate)
        if a == 0:
            raise ValueError("Paired replay must contain unresolved live oracle misses only")
        scored.append(BoundaryRow(
            ref, pred, len(normalized), a, b, a == 0, b == 0,
            "recovered" if b < a else "worsened" if b > a else "unchanged"))
    return BoundaryReport(tuple(scored))
