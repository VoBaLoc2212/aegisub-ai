"""KA08 invented personal confirmation and evaluation fixtures, no source reader."""
from copy import deepcopy
from .ka02_fixtures import uid, sha, _after, _timing
from .ka02_unit_dataset import source_layout, unit_mapping, build_unit_manifest, TASKS
from .ka09_protocol import digest
from ..feedback.contract import canonical_digest, validate_record
from ..feedback import admission


def line(i, start, end, specs, *, review=False, lock=False, cut=False):
    ident=f"l{i}"
    row={"id":ident,"text":"".join(x[0] for x in specs),"start_cs":start,"end_cs":end,"review":review,
         "units":[{"id":f"{ident}:u{j}","text":text,"rest":not text.strip(),"start_cs":a,"end_cs":b}
                  for j,(text,a,b) in enumerate(specs,1)]}
    if lock:
        row.update(locked_start_cs=start,locked_end_cs=end)
    if cut:
        row["units"][0]["locked_end_cs"]=row["units"][0]["end_cs"]
        row["units"][1]["locked_start_cs"]=row["units"][1]["start_cs"]
    return row


def record(tag, family, rows):
    return {"recording_id":f"synthetic-ka08-{tag}-{family}","family_id":f"synthetic-ka08-{tag}-family-{family}",
            "duration_cs":1000,"lines":rows}


def fit_inputs():
    """Six disjoint invented families; consent and independent authority are fixtures."""
    authority={"schema":"f5-authority-v1","mode":"synthetic","research_authorized":False,
               "personal_authorized":True,"producers":{"manual_save":sha(21),"imported_replacement":sha(22),
               "generate_history":sha(23)},"family_splits":{},"extractors":{},"events":{}}
    submissions,mappings,layouts,refs,projected=[],{},[],[],{}
    seq=0
    for family in range(1,7):
        # Context labels depend only on the currently available baseline lengths.
        ref=record("fit",family,[
            line(1,100,200,[("ka",110,130),("na",130,190)]),
            line(2,250,350,[("ta",260,320),("ra",320,340)]),
            line(3,400,500,[("mi",410,440),("ra",440,490)])])
        source=source_layout(ref,family=sha(8000+family),decoder_receipt=sha(91))
        layouts.append(source);refs.append(ref);authority["family_splits"][source["family"]]="train"
        # One dissenting family and small variation, locked before target evaluation.
        delta=[6,6,7,5,6,-10][family-1]
        for i,before_raw in enumerate(ref["lines"]):
            seq+=1
            before=source["lines"][i]
            after=_after(before)
            after_raw=deepcopy(before_raw)
            if i<2:
                move=delta if i==0 else -delta
                after["units"][0]["end_cs"]+=move;after["units"][1]["start_cs"]+=move
                after_raw["units"][0]["end_cs"]+=move;after_raw["units"][1]["start_cs"]+=move
            else:
                # Actual #106 learns only immutable-unit line-edge preferences.
                after["start_cs"]-=10;after["end_cs"]+=10
                after_raw["start_cs"]-=10;after_raw["end_cs"]+=10
            map_=unit_mapping(source,before["id"],after,"one_to_one",status="certain")
            provenance={"pairing":"paired","job_id":uid(2000+seq),"retry_parent_job_id":None,
                        "recording_family":source["family"],"audio_track":0,"time_base":"cs","model_receipt":sha(93),
                        "decoder_receipt":source["clock"]["decoder_receipt"],"source_revision":source["source_revision"],
                        "edited_revision":canonical_digest({"fixture":seq,"mapping":map_})}
            event=validate_record({"schema_version":1,"event_id":uid(3000+seq),"idempotency_key":uid(4000+seq),
                "created_at":"2027-01-01T00:00:01.000Z","parent_event_ids":[],"supersedes_event_id":None,
                "provenance":provenance,"event_kind":"personal_style","operation":"style","decision":"intentional_style",
                "relation_status":"certain","consent":{"version":1,"destination":"local_only","scopes":["timing"],
                "purposes":["local_review"],"granted_at":"2027-01-01T00:00:00.000Z","withdrawn_at":None,
                "rights_confirmed":False},"payload":{"timing":{"before":[_timing(before)],"after":[_timing(after)]}}})
            clock=deepcopy(source["clock"])
            binding={"source":"manual_save","producer_receipt":authority["producers"]["manual_save"],"provenance":deepcopy(provenance),
                "family_lyric_receipt":source["family_lyric_receipt"],"span_start":before["source_span"][0],"span_end":before["source_span"][1],
                "language":"romaji","normalization_receipt":source["normalization_receipt"],"unit_alignment_receipt":canonical_digest(map_),
                "text_invariant":True,"source_clock":clock,"reference_clock":deepcopy(clock),"target_window_cs":[0,1000],
                "acoustic":None,"preference_candidates":None}
            authority["events"][event["event_id"]]={"record":deepcopy(event),"body_receipt":canonical_digest(event),"state":"confirmed-local",
                "active":True,"superseded_by":None,"moderation":{"decision":"approved","receipt":sha(95)},"binding":binding}
            inp=uid(5000+seq)
            submissions.append({"input_id":inp,"event_id":event["event_id"],"source":"manual_save","kind":"event",
                                "producer_receipt":authority["producers"]["manual_save"],"record":event})
            mappings[inp]=map_
            projected[inp]={"unit":i<2,"before":before_raw,"after":after_raw,"provenance":provenance,
                            "key":canonical_digest({"purpose":"ka08-personal-boundary-v1","family":source["family"],"line":before["id"],
                                                    "left":before["units"][0]["id"],"right":before["units"][1]["id"]})}
    # Explicit negative observations have no event, body or vote.
    for offset,source,kind in [(1,"generate_history","activity"),(2,"manual_save","draft"),(3,"generate_history","ai_original")]:
        submissions.append({"input_id":uid(9000+offset),"event_id":None,"source":source,"kind":kind,"producer_receipt":None,"record":None})
    return submissions,authority,mappings,layouts,refs,projected


def confirmed_examples():
    sub,authority,maps,layouts,refs,projected=fit_inputs()
    f5=admission.build_manifest(sub,authority)
    ka02=build_unit_manifest(sub,authority,maps,layouts)
    ka02_rows={r["input_id"]:r for r in ka02["manifest"]["entries"]}
    unit,display=[],[]
    for entry in f5["manifest"]["entries"]:
        inp=entry["input_id"]
        if entry["eligible_tasks"]!=["personal_style"]:
            continue
        if inp not in projected or any(ka02_rows[inp]["tasks"][task]["disposition"]!="excluded" or
          ka02_rows[inp]["tasks"][task]["reason"]!="profile_only" for task in TASKS):
            raise AssertionError("personal style mixed with shared task")
        p=projected[inp];prov=p["provenance"]
        if p["unit"]:
            unit.append({"evidence":"synthetic_only","classification":"personal_style","source_kind":"confirmed_personal",
                         "decision":"intentional_style","profile_generated":False,"family":prov["recording_family"],
                         "source_revision":prov["source_revision"],"revision":prov["edited_revision"],
                         "admission_receipt":entry["evidence_receipt"],"key":p["key"],"before":p["before"],"after":p["after"]})
        else:
            # Actual #106 candidate extraction sees an invented exact 1:1
            # snapshot, not a manually precomputed line-offset parameter.
            def projected_line(r):
                return {"start_cs":r["start_cs"],"end_cs":r["end_cs"],"text":r["text"],
                        "units":[{k:u[k] for k in ("start_cs","end_cs","text","rest")} for u in r["units"]]}
            display.append({"provenance":{"job_id":prov["job_id"],"pairing":"paired","source_revision":prov["source_revision"],
                            "edited_revision":prov["edited_revision"]},
                            "source":{"format":"studio-subtitle-v1","lines":[projected_line(p["before"])]},
                            "edited":{"format":"studio-subtitle-v1","lines":[projected_line(p["after"])]},
                            "source_status":[{"status":"OK","reason_codes":[]}],
                            "edited_status":[{"status":"OK","reason_codes":[]}]})
    if (len(unit),len(display))!=(12,6):
        raise AssertionError("unexpected confirmed fixture coverage")
    return {"unit_confirmations":unit,"line_snapshots":display,"fit_families":[r["family_id"] for r in refs],
            "fit_family_digests":[r["family"] for r in layouts],"input_count":len(sub),
            "personal_count":len(unit)+len(display),"ka02_excluded_personal":len(unit)+len(display),
            "shared_examples":0,"history_draft_ai_excluded":len(sub)-len(unit)-len(display),
            "f5_receipt":f5["manifest_receipt"],"ka02_receipt":ka02["manifest_receipt"]}


def evaluation_fixtures():
    """Four separate invented recording groups and fixed personal targets.

    The Node candidate receives only baseline records, never references.
    Three families agree with fit; the fourth explicitly disagrees.
    """
    refs,bases=[],[]
    for family in range(1,5):
        base=record("eval",family,[
            line(1,100,200,[("ka",110,130),("na",130,190)]),
            line(2,250,350,[("ta",260,320),("ra",320,340)]),
            line(3,400,500,[("yo",410,435),(" ",435,450),("na",450,490)],review=True,lock=True),
            line(4,550,650,[("mi",560,590),("ra",590,640)],cut=True),
            line(5,700,800,[("nu",710,750),("ma",750,790)])])
        # Synthetic fixed timing input, not a measured KA01 run. Runtime/fusion
        # are declared fixture metadata only; no actual model was executed.
        base.update(effective_path="default",effective_fusion="applied",fallback=False,runtime_ms=100)
        ref=deepcopy(base)
        for i,row in enumerate(ref["lines"]):
            if i!=2:
                row["start_cs"]-=10;row["end_cs"]+=10
            if i<2:
                delta=(6 if family<4 else -6)*(1 if i==0 else -1)
                row["units"][0]["end_cs"]+=delta;row["units"][1]["start_cs"]+=delta
        refs.append(ref);bases.append(base)
    return refs,bases