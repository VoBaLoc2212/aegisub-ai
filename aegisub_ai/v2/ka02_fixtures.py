"""KA02 fixed synthetic-only receipt generator; no file input or real inference."""
import argparse
from copy import deepcopy
import json

from ..feedback.contract import canonical_digest,validate_record
from .ka02_unit_dataset import source_layout,unit_mapping,build_unit_manifest,read_task,TASKS


def uid(n):
    return f"000000000000400080000000{n:08x}"


def sha(n):
    return f"{n:064x}"


def _reference(family, specs):
    rows=[]
    for i,(texts,start,end,spans) in enumerate(specs,1):
        ident=f"l{i}"
        units=[{"id":f"{ident}:u{j}","text":value,"rest":not value.strip(),"start_cs":a,"end_cs":b}
               for j,(value,(a,b)) in enumerate(zip(texts,spans,strict=True),1)]
        rows.append({"id":ident,"text":"".join(texts),"start_cs":start,"end_cs":end,"units":units})
    return {"recording_id":f"synthetic-ka02-recording-{family}",
            "family_id":f"synthetic-ka02-family-{family}","duration_cs":400,"lines":rows}


def _standard(family, *, repeat=False, whole=False, rest=False, line_anchor=False, locks=False):
    if whole:
        specs=[(["kana"],20,160,[(20,160)])]
    elif rest:
        specs=[(["ka","","na"],20,160,[(20,60),(60,80),(80,160)])]
    else:
        specs=[(["ka","na"],20,160,[(20,60),(60,160)])]
    if repeat:
        specs.append((["ka","na"],180,320,[(180,220),(220,320)]))
    ref=_reference(family,specs)
    if line_anchor:
        ref["lines"][0].update(locked_start_cs=20,locked_end_cs=160)
    lockmap={"l1":[2]} if locks else {}
    layout=source_layout(ref,family=sha(family),decoder_receipt=sha(52),locked_cuts=lockmap)
    return ref,layout


def _after(line, *, times=True, units=None, line_span=None):
    if units is None:
        units=[{k:u[k] for k in ("id","span","rest","start_cs","end_cs")} for u in line["units"]]
    else:
        units=deepcopy(units)
    a,b=line_span or (line["start_cs"],line["end_cs"])
    if not times:
        a=b=None
        for u in units:u["start_cs"]=u["end_cs"]=None
    return {"start_cs":a,"end_cs":b,"units":units}


def _unit(ident,a,b,s=None,t=None,rest=False):
    return {"id":ident,"span":[a,b],"start_cs":s,"end_cs":t,"rest":rest}


def _timing(line):
    return {"start_cs":line["start_cs"],"end_cs":line["end_cs"],
            "units":[{k:u[k] for k in ("start_cs","end_cs","rest")} for u in line["units"]]}


def _text(source_text,line):
    return {"text":source_text,"units":[{"text":source_text[u["span"][0]:u["span"][1]],"rest":u["rest"]}
                                           for u in line["units"]]}


def fixture_inputs():
    """Return explicit F5 submissions/authority and independent numeric maps.

    The whole universe is invented. Public callers cannot point this generator
    at real files, model outputs, user feedback or the frozen test.
    """
    authority={"schema":"f5-authority-v1","mode":"synthetic","research_authorized":True,
               "personal_authorized":True,"producers":{"manual_save":sha(21),
                 "imported_replacement":sha(22),"generate_history":sha(23)},
               "family_splits":{},"extractors":{sha(600):{"frame_step_cs":2}},"events":{}}
    submissions,mappings,sources,refs,cases=[],{},[],{},{}
    index=0

    def layout(family,**kwargs):
        ref,source=_standard(family,**kwargs)
        authority["family_splits"][source["family"]]="train"
        sources.append(source);refs[source["family"]]=ref
        return source

    def event(name,source,line_id="l1",after=None,relation="one_to_one",*,producer="manual_save",
              decision="timing",acoustic="features",sustain=None,status="certain",miss_mapping=False,
              missing_audio=False,bad_feature=False,shifted=False,withdrawn=False,unpaired=False,
              missing_producer=False):
        nonlocal index
        index+=1;n=index;before=next(l for l in source["lines"] if l["id"]==line_id)
        source_text=next(l["text"] for l in refs[source["family"]]["lines"] if l["id"]==line_id)
        if after is None and relation not in ("omission","unmatched","repeat_ambiguous"):
            after=_after(before)
            # A deterministic changed internal boundary for timing.
            s=after["units"][0];t=after["units"][1]
            s["end_cs"]+=10;t["start_cs"]+=10
        # Unresolved negative fixtures still have a valid scoped body where
        # possible, but the independent mapping is deliberately unresolved.
        mapped=unit_mapping(source,line_id,after,relation,status=status,sustain=sustain)
        if decision=="text":
            operation="remove" if relation=="omission" else "text"
            payload={"text":{"before":[_text(source_text,before)],
                             "after":[] if relation=="omission" else [_text(source_text,after)]}}
            event_kind,choice="explicit_confirmation","corrected_text"
        else:
            operation="style" if decision=="personal" else ("rest" if relation=="rest_change" else "timing")
            if after is None:
                temp=_after(before);temp["units"][0]["end_cs"]+=10;temp["units"][1]["start_cs"]+=10
            else:temp=after
            payload={"timing":{"before":[_timing(before)],"after":[_timing(temp)]}}
            event_kind,choice=("personal_style","intentional_style") if decision=="personal" else ("explicit_confirmation","corrected_timing")
        receipt=sha(800+int(source["family"],16))
        if acoustic in ("features","audio"):
            payload[acoustic]={"sha256":receipt}
        p={"pairing":"unpaired" if unpaired else "paired","job_id":uid(n+1000),
           "retry_parent_job_id":None,"recording_family":source["family"],"audio_track":source["clock"]["audio_track"],
           "time_base":"cs","model_receipt":sha(51),"decoder_receipt":source["clock"]["decoder_receipt"],
           "source_revision":source["source_revision"],"edited_revision":canonical_digest({"event":n,"mapping":mapped})}
        record=validate_record({"schema_version":1,"event_id":uid(n+100),"idempotency_key":uid(n+200),
          "created_at":"2027-01-01T00:00:01.000Z","parent_event_ids":[],"supersedes_event_id":None,
          "provenance":p,"event_kind":event_kind,"operation":operation,"decision":choice,
          "relation_status":"unpaired" if unpaired else status,
          "consent":{"version":1,"destination":"local_only","scopes":sorted(payload),
                     "purposes":["local_review"] if decision=="personal" else ["model_research"],
                     "granted_at":"2027-01-01T00:00:00.000Z","withdrawn_at":None,
                     "rights_confirmed":decision!="personal"},"payload":payload})
        desc=None;clock=deepcopy(source["clock"])
        if acoustic and not missing_audio:
            desc={"kind":acoustic,"receipt":receipt,"authorized":True,"clock":deepcopy(clock),
                  "extractor_receipt":sha(600) if acoustic=="features" else None,
                  "frame_origin_cs":0 if acoustic=="features" else None,
                  "frame_step_cs":(3 if bad_feature else 2) if acoustic=="features" else None,
                  "frames":200 if acoustic=="features" else None}
        binding={"source":producer,"producer_receipt":authority["producers"][producer],"provenance":deepcopy(p),
                 "family_lyric_receipt":source["family_lyric_receipt"],"span_start":before["source_span"][0],
                 "span_end":before["source_span"][1],"language":"romaji","normalization_receipt":source["normalization_receipt"],
                 "unit_alignment_receipt":canonical_digest(mapped),"text_invariant":True,
                 "source_clock":clock,"reference_clock":deepcopy(clock),"target_window_cs":[0,400],
                 "acoustic":desc,"preference_candidates":None}
        if shifted:binding["reference_clock"]["offset_cs"]=5
        if missing_producer:binding["producer_receipt"]=sha(999)
        state={"record":deepcopy(record),"body_receipt":canonical_digest(record),"state":"confirmed-local",
               "active":True,"superseded_by":None,"moderation":{"decision":"approved","receipt":sha(750)},
               "binding":binding}
        if withdrawn:state.update(record=None,body_receipt=None,state="withdrawn",active=False)
        authority["events"][record["event_id"]]=state
        inp=uid(n+10000);cases[name]=inp
        submissions.append({"input_id":inp,"event_id":record["event_id"],"source":producer,"kind":"event",
                            "producer_receipt":authority["producers"][producer],"record":None if withdrawn else record})
        if not miss_mapping:mappings[inp]=mapped
        return inp

    def observation(name,producer,kind):
        nonlocal index
        index+=1;inp=uid(index+10000);cases[name]=inp
        submissions.append({"input_id":inp,"event_id":None,"source":producer,"kind":kind,
                            "producer_receipt":None,"record":None})

    # Manual/import duplicate exact target, one vote. Annotation not inferred
    # from a long span: two explicit synthetic human reviewed classes.
    s=layout(1)
    event("held_manual",s,sustain={"kind":"held","unit_id":"l1:u1"})
    event("held_import_duplicate",s,producer="imported_replacement",sustain={"kind":"held","unit_id":"l1:u1"})
    s=layout(2,repeat=True)
    event("repeated_first",s,sustain={"kind":"repeated","unit_id":"l1:u1"})
    event("repeated_second_distinct_source",s,line_id="l2",sustain={"kind":"silence","unit_id":"l2:u1"})
    s=layout(3)
    event("line_end_changed",s,after=_after(s["lines"][0],line_span=(20,170),
          units=[_unit("l1:u1",0,2,20,70),_unit("l1:u2",2,4,70,170)]))
    s=layout(4)
    event("rest_insert",s,relation="rest_change",after=_after(s["lines"][0],
          units=[_unit("l1:u1",0,2,20,60),_unit("l1:p-rest",2,2,60,80,True),_unit("l1:u2",2,4,80,160)]))
    s=layout(5,rest=True)
    event("existing_rest_timing",s,after=_after(s["lines"][0],
          units=[_unit("l1:u1",0,2,20,64),_unit("l1:u2",2,2,64,86,True),_unit("l1:u3",2,4,86,160)]))
    s=layout(6,whole=True)
    event("text_split",s,decision="text",acoustic=None,relation="unit_split",after=_after(s["lines"][0],times=False,
          units=[_unit("l1:p1",0,2),_unit("l1:p2",2,4)]))
    s=layout(7)
    event("text_merge",s,decision="text",acoustic=None,relation="unit_merge",
          after=_after(s["lines"][0],times=False,units=[_unit("l1:p1",0,4)]))
    s=layout(8,whole=True)
    event("conflict_cut_a",s,decision="text",acoustic=None,relation="unit_split",after=_after(s["lines"][0],times=False,
          units=[_unit("l1:p1",0,1),_unit("l1:p2",1,4)]))
    event("conflict_cut_b",s,decision="text",acoustic=None,relation="unit_split",producer="imported_replacement",
          after=_after(s["lines"][0],times=False,units=[_unit("l1:p1",0,2),_unit("l1:p2",2,4)]))
    s=layout(9,locks=True)
    event("locked_pipe_merge",s,decision="text",acoustic=None,relation="unit_merge",
          after=_after(s["lines"][0],times=False,units=[_unit("l1:p1",0,4)]))
    s=layout(10)
    event("deleted_audio",s,missing_audio=True)
    s=layout(11)
    event("feature_clock_mismatch",s,bad_feature=True)
    s=layout(12)
    event("shifted_reference",s,producer="imported_replacement",shifted=True)
    s=layout(13);authority["family_splits"][s["family"]]=["train","frozen_test"]
    event("heldout_collision",s)
    s=layout(14)
    event("withdrawn",s,withdrawn=True)
    s=layout(15)
    event("profile_only",s,decision="personal",acoustic=None)
    s=layout(16)
    event("repeat_ambiguous",s,relation="repeat_ambiguous",status="ambiguous")
    s=layout(17)
    event("omission",s,decision="text",acoustic=None,relation="omission",producer="imported_replacement")
    s=layout(18)
    event("missing_mapping",s,producer="imported_replacement",miss_mapping=True)
    s=layout(19)
    event("conflict_timing_a",s)
    event("conflict_timing_b",s,producer="imported_replacement",after=_after(s["lines"][0],
          units=[_unit("l1:u1",0,2,20,80),_unit("l1:u2",2,4,80,160)]))
    s=layout(20)
    event("uncertain_sustain",s,sustain={"kind":"uncertain","unit_id":"l1:u1"})
    s=layout(21)
    event("synthetic_aligned_audio",s,acoustic="audio")
    s=layout(22,line_anchor=True)
    event("locked_anchor_shift",s,after=_after(s["lines"][0],line_span=(22,160),
          units=[_unit("l1:u1",0,2,22,70),_unit("l1:u2",2,4,70,160)]))
    s=layout(23)
    event("unpaired",s,unpaired=True)
    s=layout(24)
    event("missing_producer",s,producer="imported_replacement",missing_producer=True)
    s=layout(25)
    event("unmatched",s,producer="imported_replacement",relation="unmatched")
    s=layout(26)
    event("sustain_conflict_held",s,sustain={"kind":"held","unit_id":"l1:u1"})
    event("sustain_conflict_silent",s,producer="imported_replacement",sustain={"kind":"silence","unit_id":"l1:u1"})
    # These workflows are not labels; no mapping or invented source identity.
    observation("generate_history","generate_history","activity")
    observation("unconfirmed_draft","manual_save","draft")
    observation("original_ai","generate_history","ai_original")
    return {"submissions":submissions,"authority":authority,"mappings":mappings,"source_layouts":sources,
            "references":refs,"cases":cases}


def fixture_manifest():
    data=fixture_inputs()
    keys=("submissions","authority","mappings","source_layouts")
    return build_unit_manifest(*(data[k] for k in keys))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--view",choices=TASKS,help="return the selected synthetic-only task view")
    args=p.parse_args()
    fixture=fixture_inputs()
    keys=("submissions","authority","mappings","source_layouts")
    inputs=tuple(fixture[k] for k in keys);result=build_unit_manifest(*inputs)
    value=(read_task(result,args.view,*inputs) if args.view else
           {"schema":"ka02-fixture-report-v1","manifest_receipt":result["manifest_receipt"],"report":result["report"]})
    print(json.dumps(value,ensure_ascii=True,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
