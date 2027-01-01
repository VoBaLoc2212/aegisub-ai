"""KA06 synthetic-only pause suggestions and fixed-ID diagnostic comparison.

No audio/media access, model, feature extraction, fitting or serving hook.
The candidate is disabled by default and never changes supplied text,
authored rests, explicit anchors, existing gaps, line clock or unit onset.
"""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import json
import re

from . import ka09_protocol as ka09

VERSION = "ka06-pause-v1"
FRAME_CS = 2
MIN_GAP_CS = 12
MIN_SPOKEN_CS = 8  # KA04, current Timing V2 minimum 4 x 20 ms
MAX_PAUSE_CS = 150
LOW_ENERGY_Q = 180
MAX_VOCAL_Q = 200
MIN_PAUSE_Q = 800
MIN_CUT_Q = 800
MAX_FRAMES = 10000
MAX_UNITS = 512
MATCH_TOLERANCE_CS = 5
ID = re.compile(r"[A-Za-z0-9_:-]{1,100}\Z")


class PauseError(ValueError):
    """Fixed error/reason codes only."""


def thresholds():
    """Immutable preregistered policy; not fitted or adjusted after scoring."""
    return {"version": VERSION, "frame_cs": FRAME_CS, "min_gap_cs": MIN_GAP_CS,
            "max_pause_cs": MAX_PAUSE_CS, "min_spoken_cs": MIN_SPOKEN_CS,
            "low_energy_q_max": LOW_ENERGY_Q, "vocal_evidence_q_max": MAX_VOCAL_Q,
            "pause_support_q_min": MIN_PAUSE_Q, "boundary_support_q_min": MIN_CUT_Q,
            "match_tolerance_cs": MATCH_TOLERANCE_CS, "sustain_enabled": False}


def _require(ok, code):
    if not ok:
        raise PauseError(code)


def _span(row):
    a, b = row.get("start_cs"), row.get("end_cs")
    _require(type(a) is int and type(b) is int and 0 <= a < b <= ka09.MAX_CS, "invalid_span")
    return a, b


def _lock(row):
    for side in ("start", "end"):
        key = "locked_" + side + "_cs"
        if key in row:
            _require(type(row[key]) is int and row[key] == row[side + "_cs"], "invalid_anchor")


def validate_line(line):
    """Strict line copy; source text concatenation is exact and never normalized."""
    _require(type(line) is dict and set(line) <= {"id","text","start_cs","end_cs","units","review",
                "locked_start_cs","locked_end_cs"} and type(line.get("id")) is str
             and ID.fullmatch(line["id"]), "invalid_line")
    start, end = _span(line)
    _lock(line)
    text, units = line.get("text"), line.get("units")
    _require(type(text) is str and text.strip() and len(text) <= ka09.MAX_TEXT
             and type(units) is list and 0 < len(units) <= MAX_UNITS
             and type(line.get("review")) is bool, "invalid_line")
    seen, cursor = set(), start
    for unit in units:
        _require(type(unit) is dict and set(unit) <= {"id","text","rest","start_cs","end_cs",
                    "locked_start_cs","locked_end_cs"} and type(unit.get("id")) is str
                 and ID.fullmatch(unit["id"]) and unit["id"] not in seen, "invalid_unit")
        a, b = _span(unit)
        _lock(unit)
        value, rest = unit.get("text"), unit.get("rest")
        _require(cursor <= a < b <= end and type(value) is str and len(value) <= ka09.MAX_TEXT
                 and type(rest) is bool and bool(value.strip()) != rest, "invalid_unit")
        cursor = b
        seen.add(unit["id"])
    _require("".join(u["text"] for u in units) == text, "source_text_mismatch")
    return deepcopy(line)


def rest_inventory(line):
    """Positive authored rests and existing implicit gaps are distinct spans."""
    line = validate_line(line)
    units = line["units"]
    authored = [{"start_cs": u["start_cs"], "end_cs": u["end_cs"], "kind": "authored",
                 "unit_id": u["id"]} for u in units if u["rest"]]
    # Internal gaps between any adjacent units are physically disjoint from
    # authored rest spans. Leading/trailing unassigned time is not an internal pause.
    gaps = [{"start_cs": a["end_cs"], "end_cs": b["start_cs"], "kind": "implicit",
             "left_id": a["id"], "right_id": b["id"]}
            for a, b in zip(units, units[1:]) if a["end_cs"] < b["start_cs"]]
    return {"authored": authored, "implicit": gaps}


def inspect_supplied_rest_syntax(lyrics):
    """Prototype warning only; do not modify KA01 parse or accept new syntax."""
    _require(type(lyrics) is str and len(lyrics) <= ka09.MAX_TEXT, "invalid_supplied_lyrics")
    warnings = []
    for number, raw in enumerate(lyrics.splitlines(), 1):
        row = raw.strip()
        if not row:
            continue
        if "-->" in row:
            fields = row.split(maxsplit=3)
            row = fields[3] if len(fields) == 4 else row
        if "|" in row and any(not token.strip() for token in row.split("|")):
            warnings.append({"line": number, "code": "explicit_empty_pipe_rest_unsupported"})
    return {"supported_rest_encoding": not warnings, "warnings": warnings,
            "converted": False, "lyrics_changed": False}


def editor_projection(line):
    """Studio preview rows only; fail before an unsupported lossy round trip.

    Authored whitespace rests are supported. An explicit zero-lexical-width
    rest is valid KA02 evidence but cannot round-trip as a distinct editable
    ASS word: empty karaoke tags become implicit gaps. Never convert it.
    """
    line = validate_line(line)
    units = line["units"]
    if any(u["rest"] and not u["text"] for u in units):
        raise PauseError("empty_authored_rest_not_editor_roundtrip_supported")
    # The existing exporter replaces override characters/control whitespace;
    # the backend renderer additionally trims the first word. Avoid claiming
    # exact text round-trip for inputs crossing either behavior.
    if (re.search(r"[{}\\]", line["text"])
            or any(ord(c)<32 or ord(c)==127 for c in line["text"])
            or units[0]["text"].lstrip() != units[0]["text"]):
        raise PauseError("lossy_ass_text_encoding_unsupported")
    return {"start": line["start_cs"], "end": line["end_cs"], "text": line["text"],
            "review": line["review"],
            "words": [{"start": u["start_cs"], "end": u["end_cs"], "text": u["text"],
                       **({"rest": True} if u["rest"] else {})} for u in units]}


def _frames(line, frames):
    """Complete fixed clock; missing or overlapping support abstains safely."""
    start, end = line["start_cs"], line["end_cs"]
    fields = {"start_cs", "end_cs", "energy_q", "vocal_q", "pause_q", "cut_q"}
    _require(type(frames) is list and 0 < len(frames) <= MAX_FRAMES, "incomplete_evidence")
    cursor = start
    for frame in frames:
        _require(type(frame) is dict and set(frame) == fields, "invalid_evidence")
        a, b = _span(frame)
        _require(a == cursor and b-a == FRAME_CS and b <= end, "incomplete_or_overlapping_evidence")
        _require(all(type(frame[k]) is int and 0 <= frame[k] <= 1000
                     for k in ("energy_q", "vocal_q", "pause_q", "cut_q")), "invalid_evidence")
        cursor = b
    _require(cursor == end, "incomplete_evidence")
    return frames


def _quiet_runs(frames):
    run = []
    for frame in frames:
        if frame["energy_q"] <= LOW_ENERGY_Q:
            run.append(frame)
        elif run:
            yield run
            run = []
    if run:
        yield run


def _overlap(a,b,c,d):
    return max(a,c) < min(b,d)


def _plan_body(line, frames, *, enabled, sustain_enabled):
    plan = {"schema": VERSION, "source_receipt": ka09.digest(line),
            "threshold_receipt": ka09.digest(thresholds()), "evidence_receipt": None,
            "enabled": enabled, "sustain_enabled": False, "suggestions": [],
            "review_only": [], "ignored": []}
    _require(type(enabled) is bool and type(sustain_enabled) is bool, "invalid_switch")
    if sustain_enabled:
        plan["status"] = "abstain"
        plan["review_only"].append({"code": "sustain_must_be_disabled"})
        return plan
    if not enabled:
        plan["status"] = "off"
        return plan
    try:
        frames = _frames(line, frames)
    except PauseError as exc:
        plan["status"] = "abstain"
        plan["review_only"].append({"code": str(exc)})
        return plan
    plan["evidence_receipt"] = ka09.digest(frames)
    units = line["units"]
    inventory = rest_inventory(line)
    existing = [*inventory["authored"], *inventory["implicit"]]
    # Only adjacent, touching, spoken units can supply a new internal gap.
    # A run must end exactly at the next onset; no rounding or onset shifts.
    touching = {b["start_cs"]: (a,b) for a,b in zip(units, units[1:])
                if not a["rest"] and not b["rest"] and a["end_cs"] == b["start_cs"]}
    for run in _quiet_runs(frames):
        start, end = run[0]["start_cs"], run[-1]["end_cs"]
        item = {"start_cs": start, "end_cs": end, "support_frames": len(run)}
        duration = end-start
        if duration < MIN_GAP_CS:
            plan["ignored"].append({**item, "code": "below_minimum_gap"})
            continue
        if not units or end <= units[0]["start_cs"] or start >= units[-1]["end_cs"] or end == line["end_cs"]:
            plan["ignored"].append({**item, "code": "line_edge_not_internal"})
            continue
        overlaps = [span for span in existing if _overlap(start,end,span["start_cs"],span["end_cs"])]
        if overlaps:
            # If a run is already covered by disjoint existing authored/gap
            # intervals, do not duplicate it. If it also covers spoken time,
            # the competing evidence is review-only, not a silent extension.
            covered = sum(min(end,s["end_cs"])-max(start,s["start_cs"]) for s in overlaps)
            target = plan["ignored"] if covered == duration else plan["review_only"]
            target.append({**item, "code": "already_represented" if covered == duration else "existing_rest_or_gap_overlap"})
            continue
        if duration > MAX_PAUSE_CS:
            plan["review_only"].append({**item,"code":"pause_exceeds_bound"})
            continue
        if (any(f["vocal_q"] > MAX_VOCAL_Q or f["pause_q"] < MIN_PAUSE_Q for f in run)
                or run[0]["cut_q"] < MIN_CUT_Q or run[-1]["cut_q"] < MIN_CUT_Q):
            plan["review_only"].append({**item, "code":"insufficient_pause_or_cut_evidence"})
            continue
        pair = touching.get(end)
        if pair is None or start < pair[0]["start_cs"] or start >= pair[0]["end_cs"]:
            plan["review_only"].append({**item,"code":"not_exact_touching_internal_boundary"})
            continue
        left, right = pair
        if "locked_end_cs" in left:
            plan["review_only"].append({**item,"code":"locked_endpoint"})
            continue
        if start-left["start_cs"] < MIN_SPOKEN_CS:
            plan["review_only"].append({**item,"code":"minimum_spoken_duration"})
            continue
        # Source IDs, unit onsets, text, locks and exact line bounds stay fixed.
        # A gap sidecar is not a new source unit or an authored rest.
        plan["suggestions"].append({**item,"id":f"gap-{len(plan['suggestions'])+1}",
            "left_id":left["id"],"right_id":right["id"],"kind":"detected_implicit_gap",
            "action":"trim_flexible_left_end", "confidence_floor_q": min(
                min(f["pause_q"] for f in run), run[0]["cut_q"], run[-1]["cut_q"])})
    plan["status"] = "suggested" if plan["suggestions"] else "abstain" if plan["review_only"] else "unchanged"
    return plan


def propose_line(line, frames, *, enabled=False, sustain_enabled=False):
    """Return suggestion/review metadata only, never mutate the supplied line."""
    line = validate_line(line)
    plan = _plan_body(line, frames, enabled=enabled, sustain_enabled=sustain_enabled)
    plan["plan_receipt"] = ka09.digest(plan)
    return plan


def preview(line, frames, plan, selected_ids, *, confirmed=False):
    """Explicit reversible candidate copy; recheck exact source/evidence/plan.

    This function never writes a timeline. Editing/Save/undo remains the
    existing owner's separate operation. Review-only candidates cannot be
    materialized. Existing rest unit IDs and gaps are unchanged.
    """
    source = validate_line(line)
    _require(confirmed is True, "explicit_preview_confirmation_required")
    fresh = propose_line(source, frames, enabled=True, sustain_enabled=False)
    _require(plan == fresh, "stale_or_changed_plan")
    _require(type(selected_ids) is list and all(type(x) is str for x in selected_ids)
             and len(selected_ids) == len(set(selected_ids)), "invalid_selection")
    proposals = {s["id"]: s for s in fresh["suggestions"]}
    _require(set(selected_ids) <= set(proposals), "unsupported_selection")
    by_id = {u["id"]:u for u in source["units"]}
    for ident in selected_ids:
        p = proposals[ident]
        left, right = by_id[p["left_id"]], by_id[p["right_id"]]
        _require(left["end_cs"] == right["start_cs"] == p["end_cs"], "stale_gap_boundary")
        left["end_cs"] = p["start_cs"]
    return validate_line(source)


def assert_preserved(before, after):
    """Verify exact source identity and all anchors/rests/onsets/old gaps."""
    before, after = validate_line(before), validate_line(after)
    _require({k:v for k,v in before.items() if k!="units"} ==
             {k:v for k,v in after.items() if k!="units"}, "line_changed")
    _require(len(before["units"]) == len(after["units"]), "unit_count_changed")
    for old,new in zip(before["units"],after["units"]):
        _require({k:v for k,v in old.items() if k!="end_cs"} ==
                 {k:v for k,v in new.items() if k!="end_cs"}, "unit_identity_or_onset_changed")
        _require(new["end_cs"] <= old["end_cs"], "unit_extended")
        if old["rest"] or "locked_end_cs" in old:
            _require(new["end_cs"] == old["end_cs"], "authored_rest_or_lock_changed")
        elif new["end_cs"] != old["end_cs"]:
            _require(new["end_cs"]-new["start_cs"] >= MIN_SPOKEN_CS, "unit_minimum_changed")
    before_gaps = rest_inventory(before)["implicit"]
    after_gaps = rest_inventory(after)["implicit"]
    _require(all(g in after_gaps for g in before_gaps), "existing_gap_changed")
    return True


def _line(spans, *, texts=None, end=None, locked=False, review=False):
    texts = texts if texts is not None else (["ka","na"] if len(spans)==2 else ["ka","na","mi"])
    units = [{"id":f"l1:u{i+1}","text":text,"rest":not text.strip(),"start_cs":a,"end_cs":b}
             for i,(text,(a,b)) in enumerate(zip(texts,spans,strict=True))]
    if locked:
        units[0]["locked_end_cs"] = units[0]["end_cs"]
    line = {"id":"l1","text":"".join(texts),"start_cs":20,"end_cs":end or spans[-1][1],
            "units":units,"review":review,"locked_start_cs":20,
            "locked_end_cs":end or spans[-1][1]}
    return validate_line(line)


def _evidence(line, windows, *, missing=False):
    rows=[]
    for start in range(line["start_cs"],line["end_cs"],FRAME_CS):
        row={"start_cs":start,"end_cs":start+FRAME_CS,"energy_q":700,
             "vocal_q":800,"pause_q":50,"cut_q":100}
        for a,b,kind in windows:
            if a <= start and start+FRAME_CS <= b:
                # These are independent synthetic observation values; the
                # detector receives no reference labels or target timestamps.
                row.update(energy_q=100,vocal_q=50,pause_q=950,cut_q=900)
                if kind=="consonant":row.update(vocal_q=650,pause_q=350)
                elif kind=="breath":row.update(vocal_q=150,pause_q=550)
                elif kind=="weak_cut":row.update(cut_q=500)
        rows.append(row)
    if missing and rows:
        rows.pop(len(rows)//2)
    return rows


def fixture_cases():
    """Fixed synthetic challenges, including the actual KA02 empty-rest layout.

    Baseline spans, independent target spans, labeled meaningful internal
    pauses and synthetic observation windows are deliberately separate.
    Nothing reads real files or music, and no candidate receives target rows.
    """
    cases=[]
    def add(name,base,ref,truth,windows,*,missing=False):
        cases.append({"category":name,"baseline":base,"reference":ref,
                      "truth":[list(x) for x in truth],"frames":_evidence(base,windows,missing=missing)})
    add("touching_continuous",_line([(20,60),(60,100)]),_line([(20,60),(60,100)]),[],[])
    add("micro_gap",_line([(20,58),(60,100)]),_line([(20,58),(60,100)]),[],[(58,60,"strong")])
    add("authored_whitespace",_line([(20,50),(50,66),(66,100)],texts=["ka"," ","na"]),
        _line([(20,50),(50,66),(66,100)],texts=["ka"," ","na"]),[],[(50,66,"strong")])
    add("existing_gap",_line([(20,44),(60,100)]),_line([(20,44),(60,100)]),[(44,60)],[(44,60,"strong")])
    add("instrumental_break",_line([(20,70),(70,120)]),_line([(20,44),(70,120)]),[(44,70)],[(44,70,"strong")])
    add("quiet_consonant",_line([(20,70),(70,120)]),_line([(20,70),(70,120)]),[],[(56,70,"consonant")])
    add("breath",_line([(20,70),(70,120)]),_line([(20,70),(70,120)]),[],[(56,70,"breath")])
    add("overlap_existing_gap",_line([(20,50),(70,120)]),_line([(20,44),(70,120)]),[(44,70)],[(44,70,"strong")])
    # The independent pause label can disagree with a locked timing target.
    # The candidate must abstain, even though this counts as missed detection.
    add("locked_endpoint",_line([(20,70),(70,120)],locked=True),
        _line([(20,70),(70,120)],locked=True),[(44,70)],[(44,70,"strong")])
    add("line_end_silence",_line([(20,60),(60,120)]),_line([(20,60),(60,120)]),[],[(100,120,"strong")])
    add("weak_cut_true_pause",_line([(20,70),(70,120)]),_line([(20,44),(70,120)]),[(44,70)],[(44,70,"weak_cut")])
    add("minimum_spoken",_line([(20,34),(34,80)]),_line([(20,34),(34,80)]),[(22,34)],[(22,34,"strong")])
    add("confident_quiet_vocal_false_positive",_line([(20,70),(70,120)]),
        _line([(20,70),(70,120)]),[],[(44,70,"strong")])
    add("multiple_internal_pauses",_line([(20,60),(60,100),(100,140)]),
        _line([(20,44),(60,88),(100,140)]),[(44,60),(88,100)],[(44,60,"strong"),(88,100,"strong")])
    add("missing_frame_support",_line([(20,60),(60,100)]),_line([(20,44),(60,100)]),[(44,60)],
        [(44,60,"strong")],missing=True)
    # Reuse the immutable zero-width authored rest from the shared KA02
    # synthetic reference registry. It is valid numeric evidence but not an
    # exact distinct editable word through the existing ASS round trip.
    from .ka02_fixtures import fixture_inputs, sha
    shared = deepcopy(fixture_inputs()["references"][sha(5)]["lines"][0])
    shared["review"] = False
    shared = validate_line(shared)
    rest = next(u for u in shared["units"] if u["rest"])
    add("ka02_authored_empty_rest",shared,deepcopy(shared),[],
        [(rest["start_cs"],rest["end_cs"],"strong")])
    return cases


def _intervals(line):
    return [[s["start_cs"],s["end_cs"]] for s in rest_inventory(line)["implicit"]
            if s["end_cs"]-s["start_cs"] >= MIN_GAP_CS]


def _match_gaps(truth, predicted):
    # Ordered one-to-one endpoint matching, tolerance frozen before scores.
    # Exact interval identities are not needed for this sidecar metric.
    i=j=0
    pairs=[]
    while i<len(truth) and j<len(predicted):
        a,b=truth[i],predicted[j]
        if (abs(a[0]-b[0]) <= MATCH_TOLERANCE_CS and abs(a[1]-b[1]) <= MATCH_TOLERANCE_CS
                and _overlap(a[0],a[1],b[0],b[1])):
            pairs.append((a,b));i+=1;j+=1
        elif (a[0],a[1]) <= (b[0],b[1]):i+=1
        else:j+=1
    truth_cs=sum(b-a for a,b in truth)
    pred_cs=sum(b-a for a,b in predicted)
    return {"tp":len(pairs),"fp":len(predicted)-len(pairs),"fn":len(truth)-len(pairs),
            "truth_gap_cs":truth_cs,"predicted_gap_cs":pred_cs,
            "absolute_total_gap_error_cs":abs(truth_cs-pred_cs),
            "matched_duration_error_cs":sum(abs((a[1]-a[0])-(b[1]-b[0])) for a,b in pairs)}


def _fraction(n,d):
    return None if not d else {"numerator":n,"denominator":d,"value":float(Fraction(n,d))}


def _record(category,line,*,reference=False):
    item={"recording_id":"synthetic-ka06-"+category,"family_id":"synthetic-ka06-family-"+category,
          "duration_cs":400,"lines":[deepcopy(line)]}
    if not reference:
        item.update(effective_path="default",effective_fusion="applied",fallback=False,runtime_ms=1)
    return item


def run_experiment(candidate_commit=None):
    """Return aggregate diagnostic evidence only, always retain stable.

    The toy registration below exercises the exact KA09 gates on this
    challenge. It is explicitly *not* the KA01 comparator cohort or a
    measured runtime/model receipt; real KA01 audit remains blocked.
    """
    if candidate_commit is not None:
        _require(type(candidate_commit) is str and ka09.HEX40.fullmatch(candidate_commit),
                 "invalid_declared_candidate_commit")
    cases=fixture_cases()
    policy=thresholds()
    # Lock all fixture manifests and thresholds before computing proposals.
    locked_receipt=ka09.digest({"rules":policy,"cases":cases,"comparison":"ka06_challenge_only"})
    refs=[_record(c["category"],c["reference"],reference=True) for c in cases]
    baseline=[_record(c["category"],c["baseline"]) for c in cases]
    model=ka09.digest({"synthetic_fixture":"ka06_challenge_no_model"})
    audit={"expected":len(refs)+1,"scored_reference_cases":len(refs),
           "expected_rejected":1,"unscorable_invalid":0,"missing_input":0,
           "unexpected_rejection":0,"asr_calls":0,
           "reference_receipt":ka09.digest(sorted(refs,key=lambda r:r["recording_id"])),
           "case_manifest_receipt":locked_receipt}
    registration=ka09.register(refs,model_receipt=model,normalization_id="ka06_challenge_only",
        input_receipt=locked_receipt,family_splits={r["family_id"]:"synthetic_development" for r in refs},
        effective_fusion_by_recording={r["recording_id"]:"applied" for r in refs},
        registered_variants={136:"ka06_pause_only_v1"},input_audit=audit)
    arms={k:Counter() for k in ("no_new","current","pause_only")}
    category_rows=[]
    predictions=[]
    explicit_probe=None
    for case in cases:
        base,ref,truth=case["baseline"],case["reference"],case["truth"]
        no_new=propose_line(base,case["frames"])  # off-by-default
        plan=propose_line(base,case["frames"],enabled=True,sustain_enabled=False)
        after=preview(base,case["frames"],plan,[p["id"] for p in plan["suggestions"]],confirmed=True)
        assert_preserved(base,after)
        # KA09 CHECK effort is a conservative hypothetical proxy for sidecar
        # review suggestions. The reversible editor preview itself does not
        # alter status. Never clear an existing CHECK.
        scored=deepcopy(after)
        scored["review"]=base["review"] or bool(plan["review_only"])
        predictions.append(_record(case["category"],scored))
        row={"category":case["category"],"suggestions":len(plan["suggestions"]),
             "review_only":len(plan["review_only"]),
             "review_reasons":dict(Counter(x["code"] for x in plan["review_only"])),
             "ignored_reasons":dict(Counter(x["code"] for x in plan["ignored"])),
             "authored_preserved":len(rest_inventory(base)["authored"]),
             "existing_gaps_preserved":len(rest_inventory(base)["implicit"]),
             "adjacent_onset_drift_cs":max(abs(a["start_cs"]-b["start_cs"])
                                           for a,b in zip(base["units"],after["units"])),
             "metrics":{}}
        for arm,line in (("no_new",base),("current",base),("pause_only",after)):
            m=_match_gaps(truth,_intervals(line))
            arms[arm].update(m)
            row["metrics"][arm]=m
        if no_new["status"] != "off":
            raise AssertionError("off_switch_changed")
        if case["category"]=="instrumental_break":
            # A new explicit empty rest ID would be a different source
            # structure. Show that the locked scorer refuses it even though
            # its span is correct; never use this representation as candidate.
            invented=deepcopy(scored)
            p=plan["suggestions"][0]
            invented["units"].insert(1,{"id":"l1:proposal-rest","text":"","rest":True,
                "start_cs":p["start_cs"],"end_cs":p["end_cs"]})
            explicit_probe=ka09.score_recording(_record(case["category"],ref,reference=True),
                                               _record(case["category"],invented))
        try:
            editor_projection(after)
            row["editor_encoding"]="supported"
        except PauseError as exc:
            row["editor_encoding"]=str(exc)
        category_rows.append(row)
    for arm,x in arms.items():
        x["precision"]=_fraction(x["tp"],x["tp"]+x["fp"])
        x["recall"]=_fraction(x["tp"],x["tp"]+x["fn"])
        x["mean_matched_duration_error_cs"]=_fraction(x["matched_duration_error_cs"],x["tp"])
    common={"evidence":"synthetic","protocol_receipt":registration["protocol_receipt"],
            "input_receipt":locked_receipt,"model_receipt":model,"uses_reference_timing":False,
            "asr_calls":0,"old_skill":{}}  # not fabricated as measured support
    b={**common,"role":"comparator","variant":"ka01_default","source_commit":ka09.BASE_COMMIT,"outputs":baseline}
    n={**common,"role":"candidate","variant":"ka06_pause_only_v1","issue":136,
       "source_commit":candidate_commit or "0"*40,"outputs":predictions}
    contrast=ka09.compare(refs,registration,b,n)
    return {"schema":"ka06-synthetic-report-v1","evidence":"synthetic_challenge_only",
            "actual_ka01_comparator":False,"actual_ka01_audit":"blocked_existing_japanese_pipe_failure",
            "comparator_kind":"fixed_fixture_no_detector_not_ka01",
            "runtime_kind":"synthetic_bookkeeping_not_measured",
            "candidate_source_revision_declared":candidate_commit is not None,
            "real_data_access":False,"training":False,"production_activated":False,
            "thresholds":policy,"threshold_receipt":ka09.digest(policy),
            "fixture_receipt":locked_receipt,"cases":len(cases),
            "sustain_enabled":False,"unsupported_input":inspect_supplied_rest_syntax("ka||na"),
            "arms":{k:dict(v) for k,v in arms.items()},"categories":category_rows,
            "additional_review_advice":sum(r["review_only"] for r in category_rows),
            "additional_check_proxy_lines":sum(bool(r["review_only"]) for r in category_rows),
            "max_adjacent_onset_drift_cs":max(r["adjacent_onset_drift_cs"] for r in category_rows),
            "authored_rests_preserved":sum(r["authored_preserved"] for r in category_rows),
            "existing_implicit_gaps_preserved":sum(r["existing_gaps_preserved"] for r in category_rows),
            "explicit_new_id_probe":{"extra_predictions":explicit_probe["units"]["extra_predictions"],
                                     "problems":explicit_probe["problems"]},
            "ka09_toy_contrast":contrast,"disposition":"retain_stable_no_promotion"}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-commit",help="optional declared source revision; not attestation")
    args=parser.parse_args()
    print(json.dumps(run_experiment(args.candidate_commit),ensure_ascii=True,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
