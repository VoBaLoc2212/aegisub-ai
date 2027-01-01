"""Fixed invented CL07 relation labels. No paths or actual lyrics."""
from collections import Counter
from copy import deepcopy
import json

from .contract import canonical_digest
from .pairing_fixtures import fixture, refresh_timing
from .reference_pairing import verify_pair
from .reference_alignment import review_reference


def unit(start,end,text):
    return {"start_cs":start,"end_cs":end,"text":text,"rest":not text.strip()}


def row(start,end,text,units=None):
    return {"start_cs":start,"end_cs":end,"text":text,"units":units or []}


def payload(rows):
    return {"format":"studio-subtitle-v1","lines":rows}


def pair(a,b):
    duration=max(400,max((r["end_cs"] for r in a["lines"]+b["lines"]),default=0)+100)
    req,auth=fixture(duration=duration)
    for key,p in (("source_revision",a),("edited_revision",b)):
        h=canonical_digest(p)
        req[key]=h
        for group in ("sources","media","associations","timing"):
            for record in auth[group].values():
                if key in record: record[key]=h
    refresh_timing(req,auth)
    return req,auth,verify_pair(req,auth)["pairing_receipt"],{"schema":"cl07-history-v1","mode":"synthetic","entries":[]}


def large():
    a=[row(i*100,i*100+90,f"zx{i:02d}",[unit(i*100,i*100+40,"zx"),unit(i*100+40,i*100+90,f"{i:02d}")])
       for i in range(85)]
    b=[];gold=[];i=0
    while i<85:
        j=len(b)
        if i in (1,11,21,31,41,51):
            x,y=a[i:i+2]
            b.append(row(x["start_cs"],y["end_cs"],x["text"]+y["text"],deepcopy(x["units"]+y["units"])))
            gold.append(((i,i+1),(j,)))
            i+=2
        elif i==70:
            x=a[i]
            for w in x["units"]: b.append(row(w["start_cs"],w["end_cs"],w["text"],[deepcopy(w)]))
            gold.append(((i,),(j,j+1)))
            i+=1
        else:
            b.append(deepcopy(a[i]));gold.append(((i,),(j,)));i+=1
    return payload(a),payload(b),set(gold)


def cases():
    # Gold is an independently hand-specified set of unambiguous positive
    # relations; unmatched/ambiguous material has no positive gold mapping.
    x=row(20,100,"mora",[unit(20,45,"mo"),unit(50,60,""),unit(60,100,"ra")])
    y=row(23,105,"mora",[unit(23,48,"mo"),unit(50,62,""),unit(62,105,"ra")])
    def case(name,a,b,gold):
        return name,payload(a),payload(b),set(gold)
    return [
        case("shift_and_rest",[x],[y],[((0,),(0,))]),
        case("split",[row(20,100,"abcd")],[row(20,55,"ab"),row(55,100,"cd")],[((0,),(0,1))]),
        case("merge",[row(20,55,"ab"),row(55,100,"cd")],[row(20,100,"abcd")],[((0,1),(0,))]),
        case("insert",[row(20,70,"a"),row(150,200,"b")],[row(20,70,"a"),row(90,130,"new"),row(150,200,"b")],[((0,),(0,)),((1,),(2,))]),
        case("omit",[row(20,70,"a"),row(90,130,"gone"),row(150,200,"b")],[row(20,70,"a"),row(150,200,"b")],[((0,),(0,)),((2,),(1,))]),
        case("repeated_near",[row(20,100,"re"),row(30,110,"re")],[row(25,105,"re")],[]),
        case("repeated_far",[row(20,70,"re"),row(200,260,"re")],[row(22,72,"re"),row(202,265,"re")],[((0,),(0,)),((1,),(1,))]),
        case("zero_overlap",[row(20,60,"ab")],[row(70,110,"ab")],[]),
        case("reordered",[row(20,60,"ab"),row(100,140,"cd")],[row(100,140,"cd"),row(20,60,"ab")],[]),
        case("many_to_many",[row(20,60,"abc"),row(60,100,"def")],[row(20,75,"abcd"),row(75,100,"ef")],[]),
        case("unrelated",[row(20,60,"ab")],[row(100,140,"cd")],[]),
        ("85_to_80",*large()),
    ]


def matches(review):
    return {(tuple(r["source_indices"]),tuple(r["reference_indices"])) for r in review["relations"]
            if r["review_reason"] in (None,"no_correction")}


def aggregate():
    totals=Counter()
    per=[]
    for name,a,b,gold in cases():
        result=review_reference(a,b,*pair(a,b))
        predicted=matches(result)
        baseline={((i,),(i,)) for i in range(min(len(a["lines"]),len(b["lines"])))}
        counts=result["counts"]
        c={"case":name,"source":len(a["lines"]),"reference":len(b["lines"]),
           "gold":len(gold),"matched":len(predicted),"correct":len(gold&predicted),
           "index_matched":len(baseline),"index_correct":len(gold&baseline),
           "source_mapped":sum(len(s) for s,r in predicted),"reference_mapped":sum(len(r) for s,r in predicted),
           "source_reconciled":counts["source_reconciled"],"reference_reconciled":counts["reference_reconciled"],
           "abstained_relations":counts["abstained"]-sum(r["review_reason"]=="no_correction" for r in result["relations"])}
        per.append(c);totals.update({k:v for k,v in c.items() if k!="case"})
    return {"schema":"cl07-synthetic-report-v1","cases":per,"totals":dict(totals),
            "training_allowed":False,"consent_granted":False}


if __name__=="__main__":
    print(json.dumps(aggregate(),sort_keys=True,indent=2))
