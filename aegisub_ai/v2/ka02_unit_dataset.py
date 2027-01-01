"""KA02 task-scoped synthetic unit-correction projection, not training data.

F5 is the independent consent/authority/lineage/conflict gate. This module
adds exact source-position/unit-map integrity and task-specific projection.
No file/media/model/network reads. Future producer and measured use are blocked.
"""
from collections import Counter, defaultdict
from copy import deepcopy
import re

from ..feedback.contract import canonical_digest
from .ka09_protocol import MAX_CS

SCHEMA = "ka02-unit-manifest-v1"
SOURCE_SCHEMA = "ka02-source-layout-v1"
MAPPING_SCHEMA = "ka02-unit-mapping-v1"
TASKS = ("alignment", "duration", "sustain", "pause", "segmentation")
GATES = {task: ("text_only" if task == "segmentation" else "acoustic_timing") for task in TASKS}
RELATIONS = frozenset({"one_to_one", "unit_split", "unit_merge", "unit_recut", "rest_change",
                       "repeat_ambiguous", "omission", "insertion", "unmatched", "line_split", "line_merge"})
UNRESOLVED = frozenset({"repeat_ambiguous", "omission", "insertion", "unmatched", "line_split", "line_merge"})
DISPOSITIONS = ("eligible", "duplicate", "quarantined", "blocked", "excluded", "not_applicable")
MAX_INPUTS = 256
MAX_LINES = 128
MAX_UNITS = 512
ID = re.compile(r"[A-Za-z0-9_:-]{1,100}\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")


class UnitDatasetError(ValueError):
    """Stable field/reason only; never include submitted values."""


def _req(ok, reason):
    if not ok:
        raise UnitDatasetError(reason)


def _keys(obj, keys):
    return type(obj) is dict and set(obj) == set(keys)


def _int(value, lo=0, hi=MAX_CS):
    return type(value) is int and lo <= value <= hi


def _id(value):
    return type(value) is str and ID.fullmatch(value) is not None


def _sha(value):
    return type(value) is str and SHA.fullmatch(value) is not None


def _range(value, *, allow_empty=False, hi=MAX_CS):
    return (type(value) is list and len(value) == 2 and all(_int(x,0,hi) for x in value)
            and (value[0] <= value[1] if allow_empty else value[0] < value[1]))


def _admission():
    # Never substitute a caller-supplied "approved" boolean or mock gate.
    try:
        from ..feedback import admission
    except ImportError:
        raise UnitDatasetError("f5_admission_unavailable") from None
    return admission


def _timing_line(line):
    return {"start_cs": line["start_cs"], "end_cs": line["end_cs"],
            "units": [{k: u[k] for k in ("start_cs","end_cs","rest")} for u in line["units"]]}


def _unit_structure(line):
    return [{k:u[k] for k in ("id","span","rest")} for u in line["units"]]


def _cuts(line):
    units = [u for u in line["units"] if not u["rest"]]
    return [u["span"][1] for u in units[:-1]]


def _layout_revisions(layout):
    normalized = [{"id":l["id"],"source_span":l["source_span"],"char_count":l["char_count"],
                   "normalized_text_receipt":l["normalized_text_receipt"],"locked_cuts":l["locked_cuts"],
                   "units":_unit_structure(l)} for l in layout["lines"]]
    family_map = canonical_digest({"family":layout["family"],"layout":normalized})
    norm = canonical_digest({"normalization":"ka01-exact-source-v1","layout":normalized})
    source_rev = canonical_digest({"recording_id":layout["recording_id"],"clock":layout["clock"],
                                   "lines":layout["lines"]})
    return family_map,norm,source_rev


def source_layout(reference, *, family, track=0, decoder_receipt, locked_cuts=None):
    """Construct numeric-only synthetic source layout from KA01/KA09 IDs.

    Reference is a deliberately generated fixture, never a data-source reader.
    The original normalized string is kept outside the projection; only a
    fixture receipt and positional spans are stored.
    """
    from .ka09_protocol import _validate_record
    _req(type(reference) is dict and isinstance(reference.get("recording_id"),str) and
         reference["recording_id"].startswith("synthetic-") and
         isinstance(reference.get("family_id"),str) and reference["family_id"].startswith("synthetic-"),
         "synthetic_source_required")
    _req(_sha(family) and _sha(decoder_receipt) and _int(track,0,100),"source_binding")
    try:
        _validate_record(reference, reference=True)
    except ValueError:
        raise UnitDatasetError("invalid_ka01_reference") from None
    _req(len(reference["lines"])<=MAX_LINES,"source_line_budget")
    locks=deepcopy(locked_cuts) if locked_cuts is not None else {}
    _req(type(locks) is dict and set(locks)<={l["id"] for l in reference["lines"]},"source_lock_ids")
    lines=[]; ordinal=0
    for row in reference["lines"]:
        _req(len(row["units"])<=MAX_UNITS and row["text"]=="".join(u["text"] for u in row["units"]),
             "source_text_not_exact")
        units=[];cursor=0
        for u in row["units"]:
            n=len(u["text"])
            units.append({"id":u["id"],"span":[cursor,cursor+n],"rest":u["rest"],
                          "start_cs":u["start_cs"],"end_cs":u["end_cs"],
                          "locked_start_cs":u.get("locked_start_cs"),"locked_end_cs":u.get("locked_end_cs")})
            cursor+=n
        line={"id":row["id"],"source_span":[ordinal,ordinal+len(units)],
              "char_count":cursor,"normalized_text_receipt":canonical_digest({"text":row["text"]}),
              "locked_cuts":locks.get(row["id"],[]),
              "start_cs":row["start_cs"],"end_cs":row["end_cs"],
              "locked_start_cs":row.get("locked_start_cs"),"locked_end_cs":row.get("locked_end_cs"),
              "units":units}
        lines.append(line);ordinal+=len(units)
    layout={"schema":SOURCE_SCHEMA,"evidence":"synthetic","recording_id":reference["recording_id"],
            "family":family,"clock":{"recording_receipt":canonical_digest({"recording":reference["recording_id"]}),
                       "duration_cs":reference["duration_cs"],"audio_track":track,"time_base":"cs",
                       "offset_cs":0,"decoder_receipt":decoder_receipt},"lines":lines}
    f,n,s=_layout_revisions(layout)
    layout.update(family_lyric_receipt=f,normalization_receipt=n,source_revision=s)
    _validate_source(layout)
    return layout


def _validate_unit_line(row, *, char_count, duration, timed, source=False):
    required={"start_cs","end_cs","units"} if not source else {
        "id","source_span","char_count","normalized_text_receipt","locked_cuts",
        "start_cs","end_cs","locked_start_cs","locked_end_cs","units"}
    _req(_keys(row,required),"unit_map_shape")
    if timed:
        _req(_int(row["start_cs"]) and _int(row["end_cs"]) and
             0<=row["start_cs"]<row["end_cs"]<=duration,"line_span")
    else:
        _req(row["start_cs"] is None and row["end_cs"] is None,"unscope_timing")
    units=row["units"];_req(type(units) is list and 0<len(units)<=MAX_UNITS,"unit_budget")
    seen=set();cursor=0;time=row["start_cs"]
    for u in units:
        keys={"id","span","rest","start_cs","end_cs"}
        if source:keys|={"locked_start_cs","locked_end_cs"}
        _req(_keys(u,keys) and _id(u["id"]) and u["id"] not in seen and type(u["rest"]) is bool,
             "unit_map_identity")
        seen.add(u["id"])
        _req(_range(u["span"],allow_empty=u["rest"],hi=char_count) and u["span"][0]==cursor,
             "normalized_span_gap_or_overlap")
        cursor=u["span"][1]
        if timed:
            _req(_int(u["start_cs"]) and _int(u["end_cs"]) and
                 time<=u["start_cs"]<u["end_cs"]<=row["end_cs"],"unit_span")
            time=u["end_cs"]
        else:
            _req(u["start_cs"] is None and u["end_cs"] is None,"unscope_timing")
        if source:
            for edge in ("start","end"):
                locked=u["locked_"+edge+"_cs"]
                _req(locked is None or locked==u[edge+"_cs"],"source_unit_anchor")
    _req(cursor==char_count and any(not u["rest"] for u in units),"normalized_span_lost")
    if source:
        _req(type(row["locked_cuts"]) is list and sorted(set(row["locked_cuts"]))==row["locked_cuts"] and
             all(type(x) is int and x in _cuts(row) for x in row["locked_cuts"]),"source_cut_lock")
        for edge in ("start","end"):
            locked=row["locked_"+edge+"_cs"]
            _req(locked is None or locked==row[edge+"_cs"],"source_line_anchor")


def _validate_source(layout):
    _req(_keys(layout,{"schema","evidence","recording_id","family","clock","lines",
                       "family_lyric_receipt","normalization_receipt","source_revision"}) and
         layout["schema"]==SOURCE_SCHEMA and layout["evidence"]=="synthetic" and
         _id(layout["recording_id"]) and layout["recording_id"].startswith("synthetic-") and
         all(_sha(layout[k]) for k in ("family","family_lyric_receipt","normalization_receipt","source_revision")),
         "source_layout_identity")
    c=layout["clock"]
    _req(_keys(c,{"recording_receipt","duration_cs","audio_track","time_base","offset_cs","decoder_receipt"})
         and _sha(c["recording_receipt"]) and _sha(c["decoder_receipt"]) and
         _int(c["duration_cs"],1) and _int(c["audio_track"],0,100) and
         c["time_base"]=="cs" and type(c["offset_cs"]) is int and c["offset_cs"]==0,
         "source_clock")
    _req(type(layout["lines"]) is list and 0<len(layout["lines"])<=MAX_LINES,"source_line_budget")
    lid=set();uid=set();ordinal=0;time=0
    for i,line in enumerate(layout["lines"],1):
        _req(type(line) is dict and _id(line.get("id")) and line["id"] not in lid and
             _int(line.get("char_count"),1,30000) and _sha(line.get("normalized_text_receipt")) and
             _range(line.get("source_span")) and line["source_span"][0]==ordinal,"source_line_identity")
        _req(line["id"]==f"l{i}","source_line_positional_id")
        lid.add(line["id"])
        _validate_unit_line(line,char_count=line["char_count"],duration=c["duration_cs"],timed=True,source=True)
        _req(line["source_span"][1]-ordinal==len(line["units"]) and time<=line["start_cs"],"source_order")
        ordinal=line["source_span"][1];time=line["end_cs"]
        for j,unit in enumerate(line["units"],1):
            _req(unit["id"]==f"l{i}:u{j}" and unit["id"] not in uid,"source_unit_positional_id")
            uid.add(unit["id"])
    _req(_layout_revisions(layout)==tuple(layout[k] for k in ("family_lyric_receipt","normalization_receipt","source_revision")),
         "source_layout_receipt")


def unit_mapping(layout,line_id,after,relation="one_to_one",*,status="certain",sustain=None):
    """Build a numeric-only mapping for explicit synthetic fixture authority."""
    before=next(l for l in layout["lines"] if l["id"]==line_id)
    return {"schema":MAPPING_SCHEMA,"evidence":"synthetic","recording_id":layout["recording_id"],
            "family":layout["family"],"source_revision":layout["source_revision"],"line_id":line_id,
            "source_span":list(before["source_span"]),"normalized_span":[0,before["char_count"]],
            "relation":relation,"status":status,"after":deepcopy(after),"sustain":deepcopy(sustain)}


def _mapping_source(mapping, sources):
    keys={"schema","evidence","recording_id","family","source_revision","line_id","source_span",
          "normalized_span","relation","status","after","sustain"}
    _req(_keys(mapping,keys) and mapping["schema"]==MAPPING_SCHEMA and mapping["evidence"]=="synthetic"
         and mapping["relation"] in RELATIONS and mapping["status"] in ("certain","ambiguous","unpaired"),
         "unit_mapping_shape")
    layout=sources.get(mapping["family"])
    _req(layout is not None and mapping["recording_id"]==layout["recording_id"] and
         mapping["source_revision"]==layout["source_revision"],"source_mapping_unverified")
    line=next((l for l in layout["lines"] if l["id"]==mapping["line_id"]),None)
    _req(line is not None and mapping["source_span"]==line["source_span"] and
         mapping["normalized_span"]==[0,line["char_count"]],"source_mapping_range")
    return layout,line


def _anchors(before,after,timed):
    _req(set(before["locked_cuts"])<=set(_cuts(after)),"locked_cut_violation")
    if not timed:
        return
    for edge in ("start","end"):
        t=before["locked_"+edge+"_cs"]
        _req(t is None or after[edge+"_cs"]==t,"locked_line_anchor_violation")
    for old in before["units"]:
        for edge in ("start","end"):
            t=old["locked_"+edge+"_cs"]
            if t is not None:
                # A changed segmentation cannot discard a locked identity.
                same=next((u for u in after["units"] if u["id"]==old["id"]),None)
                _req(same is not None and same[edge+"_cs"]==t,"locked_unit_anchor_violation")


def _verify_mapping(mapping,layout,before,submission,authority,entry):
    event=submission["record"]; state=authority["events"][submission["event_id"]]
    binding=state["binding"];p=event["provenance"];consent=event["consent"];payload=event["payload"]
    _req(entry["body_receipt"]==canonical_digest(event) and mapping["status"]=="certain" and
         event["relation_status"]=="certain" and p["pairing"]=="paired","unverified_unit_relation")
    _req(binding["unit_alignment_receipt"]==canonical_digest(mapping) and
         binding["family_lyric_receipt"]==layout["family_lyric_receipt"] and
         binding["normalization_receipt"]==layout["normalization_receipt"] and
         binding["span_start"]==before["source_span"][0] and binding["span_end"]==before["source_span"][1] and
         p["recording_family"]==layout["family"] and p["source_revision"]==layout["source_revision"],
         "unit_mapping_receipt_mismatch")
    _req(binding["source_clock"]==binding["reference_clock"]==layout["clock"] and
         p["audio_track"]==layout["clock"]["audio_track"] and p["decoder_receipt"]==layout["clock"]["decoder_receipt"],
         "unit_mapping_clock_mismatch")
    kind=mapping["relation"]
    _req(kind not in UNRESOLVED,"unresolved_unit_relation")
    timed="timing" in consent["scopes"]
    after=mapping["after"]
    _validate_unit_line(after,char_count=before["char_count"],duration=layout["clock"]["duration_cs"],timed=timed)
    if timed:
        _req(payload["timing"]=={"before":[_timing_line(before)],"after":[_timing_line(after)]},
             "timing_projection_mismatch")
        j=layout["lines"].index(before)
        left=layout["lines"][j-1]["end_cs"] if j else 0
        right=layout["lines"][j+1]["start_cs"] if j+1<len(layout["lines"]) else layout["clock"]["duration_cs"]
        _req(left<=after["start_cs"]<after["end_cs"]<=right,"adjacent_source_line_overlap")
    if "text" in consent["scopes"]:
        text=payload["text"]
        _req(len(text["before"])==len(text["after"])==1 and
             canonical_digest({"text":text["before"][0]["text"]})==before["normalized_text_receipt"] and
             text["before"][0]["text"]==text["after"][0]["text"],
             "normalized_text_changed")
        for mapped,side in ((before,"before"),(after,"after")):
            row=text[side][0]
            _req(len(row["units"])==len(mapped["units"]),"text_projection_shape")
            for u,v in zip(mapped["units"],row["units"],strict=True):
                a,b=u["span"]
                _req(v["text"]==row["text"][a:b] and u["rest"]==v["rest"],"text_projection_mismatch")
    old_cuts,new_cuts=set(_cuts(before)),set(_cuts(after))
    old_struct,new_struct=_unit_structure(before),_unit_structure(after)
    old_ids={u["id"]:u for u in old_struct}
    for u in new_struct:
        _req((u["id"] in old_ids and u==old_ids[u["id"]]) or
             (u["id"] not in old_ids and u["id"].startswith(before["id"]+":p")),
             "changed_unit_reused_source_identity")
    if kind=="one_to_one":
        _req(old_struct==new_struct,"fixed_unit_identity_changed")
    elif kind=="unit_split":
        _req(old_cuts<new_cuts,"split_not_supported")
    elif kind=="unit_merge":
        _req(new_cuts<old_cuts,"merge_not_supported")
    elif kind=="unit_recut":
        _req(bool(old_cuts-new_cuts) and bool(new_cuts-old_cuts),"recut_not_supported")
    elif kind=="rest_change":
        _req(old_cuts==new_cuts and [u for u in old_struct if not u["rest"]]==
             [u for u in new_struct if not u["rest"]] and old_struct!=new_struct,"rest_relation_mismatch")
    _anchors(before,after,timed)
    label=mapping["sustain"]
    if label is not None:
        _req(_keys(label,{"kind","unit_id"}) and label["kind"] in ("held","repeated","silence","uncertain")
             and kind=="one_to_one" and any(u["id"]==label["unit_id"] and not u["rest"] for u in before["units"]),
             "sustain_label_unverified")
    return after,timed


def _status(status,reason,example=None):
    return {"disposition":status,"reason":reason,"example":example}


def _gate_status(entry,task):
    gate=entry["tasks"][GATES[task]]
    status=gate["status"]
    if status=="eligible":
        return None
    if entry["primary"] in ("excluded","ai_only"):
        return _status("excluded",entry["reason"])
    if status=="duplicate":
        return _status("duplicate",gate["reason"])
    if status=="quarantined" or entry["primary"]=="quarantined":
        return _status("quarantined",gate["reason"] if status=="quarantined" else entry["reason"])
    if status=="blocked":
        return _status("blocked",gate["reason"])
    if entry["eligible_tasks"]==["personal_style"]:
        return _status("excluded","profile_only")
    return _status("not_applicable",gate["reason"])


def _project(task,mapping,layout,before,after,timed,entry,binding,record):
    kind=mapping["relation"]
    if task=="segmentation":
        if kind not in ("unit_split","unit_merge","unit_recut"):
            return _status("not_applicable","no_cut_change")
        if any(u["rest"] for u in before["units"]+after["units"]):
            return _status("blocked","rest_segmentation_separate")
    elif task=="pause":
        if kind not in ("one_to_one","rest_change") or not any(u["rest"] for u in before["units"]+after["units"]):
            return _status("not_applicable","no_explicit_rest_label")
        if _timing_line(before)==_timing_line(after):
            return _status("not_applicable","no_timing_change")
    elif task in ("alignment","duration","sustain"):
        if kind!="one_to_one":
            return _status("not_applicable","fixed_ids_required")
        if task=="duration" and ([before["start_cs"],before["end_cs"]]!=[after["start_cs"],after["end_cs"]] or
              any(a["rest"] and (a["start_cs"],a["end_cs"])!=(b["start_cs"],b["end_cs"])
                  for a,b in zip(before["units"],after["units"],strict=True))):
            return _status("blocked","fixed_bounds_or_rest_changed")
        if task=="sustain":
            if not mapping["sustain"] or mapping["sustain"]["kind"]=="uncertain":
                return _status("blocked","explicit_sustain_label_missing")
    # Only scope-authorized values leave the projection. Segmentation rows
    # expose positions/structure but do not copy timing, text, or acoustic data.
    gate=entry["tasks"][GATES[task]]
    result={"task":task,"evidence":"synthetic","training_authorized":False,
            "evidence_status":"synthetic_verified","recording_id":layout["recording_id"],"family":layout["family"],"line_id":before["id"],
            "source_revision":layout["source_revision"],"edited_revision":record["provenance"]["edited_revision"],
            "source_track":layout["clock"]["audio_track"],"time_base":"cs",
            "source_span":list(before["source_span"]),"normalized_span":list(mapping["normalized_span"]),
            "relation":kind,"source_unit_ids":[u["id"] for u in before["units"]],
            "before_structure":_unit_structure(before),"after_structure":_unit_structure(after),
            "locked_cuts":list(before["locked_cuts"]),"scopes":["text"] if task=="segmentation" else ["timing",binding["acoustic"]["kind"]],
            "f5_target_receipt":gate["target_receipt"],"f5_label_receipt":gate["label_receipt"],
            "f5_evidence_receipt":entry["evidence_receipt"],"mapping_receipt":canonical_digest(mapping)}
    if task=="segmentation":
        result.update(before_cuts=_cuts(before),after_cuts=_cuts(after),suggestion_only=True)
    else:
        result.update(before_timing=_timing_line(before),after_timing=_timing_line(after),
                      source_clock=deepcopy(layout["clock"]),acoustic_descriptor=deepcopy(binding["acoustic"]),
                      locked_line_start_cs=before["locked_start_cs"],locked_line_end_cs=before["locked_end_cs"],
                      locked_units=[{"id":u["id"],"start_cs":u["locked_start_cs"],"end_cs":u["locked_end_cs"]}
                                    for u in before["units"] if u["locked_start_cs"] is not None or u["locked_end_cs"] is not None],
                      suggestion_only=(task=="pause" and kind=="rest_change"))
        if task=="sustain":
            result["sustain"]=deepcopy(mapping["sustain"])
    return _status("eligible","synthetic_mechanics_only",result)


def _aggregate(rows):
    tasks={}
    for task in TASKS:
        by=Counter();reasons=Counter();lines=Counter();units=Counter();families=defaultdict(set)
        missing=0
        for row in rows:
            value=row["tasks"][task];d=value["disposition"];by[d]+=1;reasons[value["reason"]]+=1
            lines[d]+=row["source_lines"];units[d]+=row["source_units"]
            if row["family"] is not None:families[row["family"]].add(d)
            else:missing+=1
        # A family with eligible and excluded records is one eligible group,
        # not two. Disposition precedence is explicit and only for reporting.
        precedence=("eligible","quarantined","blocked","duplicate","excluded","not_applicable")
        family_primary=Counter(next(d for d in precedence if d in ds) for ds in families.values())
        eligible=[r for r in rows if r["tasks"][task]["disposition"]=="eligible"]
        examples=[r["tasks"][task]["example"] for r in eligible]
        def labels(e):
            if task=="sustain":return 1
            if task=="segmentation":return len(set(e["before_cuts"])^set(e["after_cuts"]))
            if task=="pause":return max(sum(u["rest"] for u in e["before_structure"]),sum(u["rest"] for u in e["after_structure"]))
            if task=="duration":return sum(not u["rest"] for u in e["before_structure"])
            return len(e["before_structure"])
        label_kind={"alignment":"unit_intervals","duration":"spoken_unit_intervals","sustain":"explicit_annotations","pause":"rest_targets","segmentation":"changed_cut_positions"}[task]
        tasks[task]={"dispositions":{d:by[d] for d in DISPOSITIONS},
                     "reasons":dict(sorted(reasons.items())),
                     "line_references_by_disposition":{d:lines[d] for d in DISPOSITIONS},
                     "unit_references_by_disposition":{d:units[d] for d in DISPOSITIONS},
                     "family_primary_dispositions":{d:family_primary[d] for d in DISPOSITIONS},
                     "unattributed_input_records":missing,
                     "eligible_examples":len(eligible),
                     "eligible_recording_groups":len({r["family"] for r in eligible}),
                     "eligible_line_references":sum(r["source_lines"] for r in eligible),
                     "eligible_unit_references":sum(r["source_units"] for r in eligible),
                     "eligible_label_targets":sum(labels(e) for e in examples),"label_target_kind":label_kind,
                     "reconciles":(sum(by.values())==len(rows) and sum(lines.values())==sum(r["source_lines"] for r in rows)
                                   and sum(units.values())==sum(r["source_units"] for r in rows)
                                   and sum(family_primary.values())==len(families)),
                     "training_allowed":False}
    return {"evidence":"synthetic_only","training_allowed":False,"external_transfer_allowed":False,
            "inputs":len(rows),"mapped_line_references":sum(r["source_lines"] for r in rows),
            "mapped_unit_references":sum(r["source_units"] for r in rows),
            "known_recording_groups":len({r["family"] for r in rows if r["family"] is not None}),
            "relations":dict(sorted(Counter(r["relation"] for r in rows).items())),
            "tasks":tasks,"reconciles":all(t["reconciles"] for t in tasks.values())}


def build_unit_manifest(submissions,authority,mappings,source_layouts):
    """Rebuild F5 from supplied synthetic authority, then validate unit maps.

    One record gets one disposition per task; no arbitrary matching by text or
    time. Missing F5 or unavailable producer/mapping always fails closed.
    """
    admission=_admission()
    _req(type(submissions) is list and 0<len(submissions)<=MAX_INPUTS and type(mappings) is dict and
         len(mappings)<=MAX_INPUTS and type(source_layouts) is list and len(source_layouts)<=MAX_INPUTS,
         "unit_dataset_budget")
    # Use F5's real gate, including revocation, conflict/dedup and holdout.
    f5=admission.build_manifest(submissions,authority)
    sources={};recording_ids=set();clocks=set()
    for layout in source_layouts:
        try:_validate_source(layout)
        except (TypeError,KeyError,ValueError) as exc:
            if isinstance(exc,UnitDatasetError):raise
            raise UnitDatasetError("invalid_source_layout") from None
        _req(layout["family"] not in sources,"duplicate_source_family")
        _req(layout["recording_id"] not in recording_ids and layout["clock"]["recording_receipt"] not in clocks,
             "duplicate_recording_identity")
        recording_ids.add(layout["recording_id"]);clocks.add(layout["clock"]["recording_receipt"])
        sources[layout["family"]]=layout
    # Unique fixture input IDs are needed for mapping; malformed IDs remain
    # visible in F5 but cannot be resolved to source references.
    by_input=defaultdict(list)
    for s in submissions:
        if type(s) is dict and _id(s.get("input_id")):by_input[s["input_id"]].append(s)
    _req(set(mappings)<=set(by_input),"mapping_input_missing")
    rows=[];duplicate_groups=defaultdict(list)
    for entry in f5["manifest"]["entries"]:
        ident=entry["input_id"];m=mappings.get(ident)
        relation=m.get("relation") if type(m) is dict else None
        row={"input_id":ident,"event_id":entry["event_id"],"source":entry["source"],
             "f5_primary":entry["primary"],"relation":relation if type(relation) is str and relation in RELATIONS else "unknown",
             "family":None,"source_lines":0,"source_units":0,"tasks":{}}
        layout=before=None;problem=None
        if m is not None and len(by_input[ident])==1:
            try:
                layout,before=_mapping_source(m,sources)
                row.update(family=layout["family"],source_lines=1,source_units=len(before["units"]))
            except (UnitDatasetError,TypeError,KeyError):
                problem="unit_mapping_source_invalid"
        elif m is None:
            problem="unit_mapping_missing"
        else:
            problem="duplicate_input_id"
        gated={t:_gate_status(entry,t) for t in TASKS}
        # F5 deduplicates generic timing/text corrections. Verify duplicate
        # unit mappings too, to identify conflicting task-only annotations
        # (e.g. equal timing but contradictory held/silence labels).
        candidates=[t for t in TASKS if gated[t] is None or gated[t]["disposition"]=="duplicate"]
        if candidates:
            if problem is None:
                try:
                    s=by_input[ident][0]
                    after,timed=_verify_mapping(m,layout,before,s,authority,entry)
                except UnitDatasetError as exc:
                    problem=str(exc)
                except (TypeError,KeyError,ValueError):
                    problem="unit_mapping_invalid"
            for t in candidates:
                duplicate=gated[t] is not None
                if problem is not None:
                    d="blocked" if problem=="unit_mapping_missing" else "quarantined"
                    gated[t]=_status(d,problem)
                    continue
                binding=authority["events"][entry["event_id"]]["binding"]
                # F5 does not emit target receipts on duplicates; use only
                # independently verified same family/range to group and then
                # keep F5's selected canonical representative, never promote.
                group=(layout["family"],tuple(before["source_span"]),t)
                duplicate_groups[group].append((row,t,duplicate,m.get("sustain")))
                if not duplicate:
                    gated[t]=_project(t,m,layout,before,after,timed,entry,binding,s["record"])
        row["tasks"]=gated
        rows.append(row)
    for (_,_,task),members in duplicate_groups.items():
        leaders=[r for r,t,dup,label in members if not dup]
        if len(leaders)!=1:
            # Missing/invalid F5 leader mapping cannot be replaced by a duplicate.
            for row,t,dup,label in members:
                if dup: row["tasks"][t]=_status("blocked","canonical_unit_mapping_missing")
            continue
        leader=leaders[0]["tasks"][task]
        if task=="sustain":
            labels={(label["kind"],label["unit_id"]) for _,_,_,label in members
                    if label is not None and label["kind"]!="uncertain"}
            if len(labels)>1:
                for row,t,dup,label in members:
                    row["tasks"][t]=_status("quarantined","conflicting_sustain_annotations")
                continue
        for row,t,dup,label in members:
            if dup and leader["disposition"]!="eligible":
                row["tasks"][t]=_status(leader["disposition"],leader["reason"])
    rows.sort(key=canonical_digest)
    manifest={"schema":SCHEMA,"evidence":"synthetic_only","training_allowed":False,
              "f5_manifest_receipt":f5["manifest_receipt"],
              "source_registry_receipt":canonical_digest(sorted(source_layouts,key=lambda x:x["family"])),
              "mapping_registry_receipt":canonical_digest(mappings),"entries":rows}
    return {"manifest":manifest,"manifest_receipt":canonical_digest(manifest),"report":_aggregate(rows)}


def read_task(previous,task,submissions,current_authority,mappings,source_layouts):
    """Read-only copy after *fresh* rebuild; reject stale/tampered receipt.

    Never permits fitting; any authority, withdrawal or mapped input change
    requires an explicit new manifest review. No producer/file lookup here.
    """
    _req(task in TASKS,"unknown_unit_task")
    try:
        _req(type(previous) is dict and type(previous.get("manifest")) is dict and
             _sha(previous.get("manifest_receipt")) and canonical_digest(previous["manifest"])==previous["manifest_receipt"],
             "unit_manifest_receipt_mismatch")
    except (TypeError,KeyError,ValueError,RecursionError):
        raise UnitDatasetError("unit_manifest_receipt_mismatch") from None
    current=build_unit_manifest(submissions,current_authority,mappings,source_layouts)
    _req(current["manifest_receipt"]==previous["manifest_receipt"],"changed_rebuild_required")
    return {"schema":"ka02-task-view-v1","task":task,"evidence":"synthetic_only",
            "training_allowed":False,"manifest_receipt":current["manifest_receipt"],
            "examples":[deepcopy(r["tasks"][task]["example"]) for r in current["manifest"]["entries"]
                        if r["tasks"][task]["disposition"]=="eligible"]}
