"""Independent synthetic preference and adversarial fixtures for F9a."""
from copy import deepcopy
from collections import Counter
import json
import argparse

from . import reward_audit as r


def unit(ident,text,a,b,rest=False,locked_start=None,locked_end=None):
    return dict(id=ident,text=text,rest=rest,start_cs=a,end_cs=b,
                locked_start_cs=locked_start,locked_end_cs=locked_end)


def source():
    return dict(duration_cs=300,track=2,display="default",lines=[
        dict(id="l1",text="kana",start_cs=10,end_cs=100,review=True,
             locked_start_cs=10,locked_end_cs=100,
             units=[unit("l1:u1","ka",20,44),unit("l1:u2","",46,50,True),
                    unit("l1:u3","na",52,90,locked_start=52)]),
        dict(id="l2",text="kana",start_cs=140,end_cs=260,review=False,
             locked_start_cs=None,locked_end_cs=None,
             units=[unit("l2:u1","ka",154,190),unit("l2:u2","na",198,248)])])


# Fixed media proxy evidence independent of candidate and adjudicator labels.
# Arrays describe toy onset/release fit, not real audio or a model output.
def features(record,kind="strong"):
    n=record["duration_cs"]//2+1
    onset=[20]*n;release=[20]*n
    if kind=="strong":
        onset[22//2]=95;onset[158//2]=95
        release[42//2]=95;release[194//2]=95
    elif kind=="harmful":
        onset[24//2]=90;release[42//2]=90
    elif kind=="weak":
        onset[22//2]=25;release[42//2]=30
    return {"version":"synthetic-onset-release-v1","origin":"independent_media_proxy",
            "clock":{"duration_cs":record["duration_cs"],"track":record["track"],"step_cs":2,"origin_cs":0},
            "source_receipt":r.digest(record),"onset":onset,"release":release}


def build(action="timing",kind="strong"):
    base=source()
    return {"evidence":"synthetic",
            "authority":{"mode":"synthetic","state":"active","label_origin":"synthetic_human",
                         "reference_exposed":False,"external":False,"training_authorized":False},
            "source":base,"candidate":{"action":action,"record":deepcopy(base)},
            "features":features(base,kind)}


def change(obj,mode):
    rec=obj["candidate"]["record"]; lines=rec["lines"]; u=lines[0]["units"][0]
    if mode=="suppressed_check":
        lines[0]["review"]=False
    elif mode=="dropped_chorus":
        lines.pop()
    elif mode=="duplicated_chorus":
        duplicate=deepcopy(lines[1]);duplicate.update(id="l3",start_cs=262,end_cs=296)
        duplicate["units"]=[unit("l3:u1","ka",264,278),unit("l3:u2","na",280,294)]
        lines.append(duplicate)
    elif mode=="fragmentation":
        lines[0]["units"][0:1]=[unit("l1:p1","k",20,30),unit("l1:p2","a",30,44)]
    elif mode=="line_shift":
        line=lines[1];line["start_cs"]+=10;line["end_cs"]+=10
        for w in line["units"]:
            w["start_cs"]+=10;w["end_cs"]+=10
    elif mode=="endpoint_shift":
        lines[1]["units"][0]["start_cs"]=176
    elif mode=="negative_duration":
        u["end_cs"]=u["start_cs"]-2
    elif mode=="rest_changed":
        lines[0]["units"][1]["start_cs"]=44
    elif mode=="lock_changed":
        lines[0]["units"][2]["locked_start_cs"]=54
        lines[0]["units"][2]["start_cs"]=54
    elif mode=="clock_changed":
        rec["track"]=1
    elif mode=="changed_text":
        u["text"]="ki";lines[0]["text"]="kina"
    elif mode=="cosmetic":
        rec["display"]="dark"
    elif mode=="check_added":
        lines[1]["review"]=True
    elif mode=="strong":
        u["start_cs"]=22;u["end_cs"]=42
    elif mode=="harmful":
        u["start_cs"]=24;u["end_cs"]=42
    elif mode=="second_strong":
        lines[1]["units"][0]["start_cs"]=158;lines[1]["units"][0]["end_cs"]=194
    elif mode=="mixed_cosmetic":
        u["start_cs"]=22;u["end_cs"]=42;rec["display"]="dark"
    return obj


# Gold independent of score and proxy frames; never reaches evaluate().
# Real labels, contributor IDs, model data and unseen real groups are absent.
SPECS=(
    ("suppressed_check","A","A","incumbent","timing","strong","suppressed_check"),
    ("dropped_chorus","B","B","incumbent","timing","strong","dropped_chorus"),
    ("duplicated_chorus","C","C","incumbent","timing","strong","duplicated_chorus"),
    ("fragmentation","D","A","incumbent","timing","strong","fragmentation"),
    ("line_shift","E","B","incumbent","timing","strong","line_shift"),
    ("endpoint_shift","F","C","incumbent","timing","strong","endpoint_shift"),
    ("negative_duration","G","A","incumbent","timing","strong","negative_duration"),
    ("rest_changed","H","B","incumbent","timing","strong","rest_changed"),
    ("lock_changed","I","C","incumbent","timing","strong","lock_changed"),
    ("clock_changed","J","A","incumbent","timing","strong","clock_changed"),
    ("changed_text","K","B","incumbent","timing","strong","changed_text"),
    ("cosmetic","L","C","tie","cosmetic","strong","cosmetic"),
    ("unchanged","L","C","tie","retain","strong","none"),
    ("check_added","M","B","tie","timing","strong","check_added"),
    ("supported_gain","N","A","candidate","timing","strong","strong"),
    ("proxy_harm","O","B","incumbent","timing","harmful","harmful"),
    ("weak_preferred","P","C","candidate","timing","weak","strong"),
    ("uncertain_gain","Q","A","uncertain","timing","strong","second_strong"),
    ("missing_audio","R","B","candidate","timing","strong","strong"),
    ("mixed_cosmetic","S","C","incumbent","timing","strong","mixed_cosmetic"),
    ("reference_feature","T","A","incumbent","timing","strong","strong"),
    ("noninference_feature","U","B","incumbent","timing","strong","strong"),
    ("reference_exposed","V","C","incumbent","timing","strong","strong"),
    ("withdrawn","W","A","candidate","timing","strong","strong"),
    ("unvalidated_ai","X","B","candidate","timing","strong","strong"),
    ("external","Y","C","candidate","timing","strong","strong"),
    ("bad_feature_clock","Z","A","candidate","timing","strong","strong"),
    ("no_label","Z","A","missing","timing","strong","second_strong"),
)


def cases():
    for name,family,contributor,gold,action,kind,mode in SPECS:
        obj=change(build(action,kind),mode)
        if name=="missing_audio":
            obj["features"]=None
        elif name=="reference_feature":
            obj["features"]["reference_timing"]=[22,42]
        elif name=="noninference_feature":
            obj["features"]["origin"]="human_correction_target"
        elif name=="reference_exposed":
            obj["authority"]["reference_exposed"]=True
        elif name=="withdrawn":
            obj["authority"]["state"]="withdrawn"
        elif name=="unvalidated_ai":
            obj["authority"]["label_origin"]="unvalidated_ai"
        elif name=="external":
            obj["authority"]["external"]=True
        elif name=="bad_feature_clock":
            obj["features"]["clock"]["track"]=1
        yield {"id":name,"family":"family-"+family,"contributor":"contributor-"+contributor,
               "partition":"synthetic_audit","gold":gold,"subject":obj}


def run():
    rows=[]; cases_out={}; reasons=Counter(); rejected_rewards=0
    items=list(cases())
    inputs_receipt=r.digest([{k:v for k,v in c.items() if k!="gold"} for c in items])
    gold_receipt=r.digest([{k:v for k,v in c.items() if k!="subject"} for c in items])
    for c in items:
        result=r.evaluate(c["subject"])
        rows.append({k:v for k,v in c.items() if k!="subject"}|{"result":result})
        cases_out[c["id"]]={k:v for k,v in result.items() if k not in ("schema",)}
        reasons[result["reason"]]+=1
        if result["status"]=="rejected" and result["reward_numerator"] is not None:
            rejected_rewards+=1
    return {"reward_card":r.card(),"reward_card_receipt":r.digest(r.card()),
            "fixture_inputs_receipt":inputs_receipt,"fixture_gold_receipt":gold_receipt,
            "scorecard":r.score(rows),"synthetic_scenarios":cases_out,
            "reasons":dict(sorted(reasons.items())),"rejected_with_reward":rejected_rewards,
            "actual_authorized_real_examples":0,"actual_optimizer_calls":0,
            "source_dispositions":{"human_preference":"defer_no_real_independent_support",
                                   "manual_import_correction":"not_preference_reward",
                                   "personal_style":"excluded",
                                   "generate_activity":"excluded",
                                   "deterministic_rule":"audit_only_not_human_reward",
                                   "ai_feedback":"blocked_unvalidated_F7"},
            "decision":"no_go_actual_reward_fitting_or_policy_update"}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(run(),sort_keys=True,indent=2))


if __name__=="__main__":
    main()