"""Synthetic examples and independent assessor labels. No data/model paths."""
import argparse
from copy import deepcopy
import hashlib
import json

from . import reviewers as r

# Independent fixture labels denote hypothetical human assessment, not
# actual humans or the model's own decisions. Gold never enters review().
# Some gold conflicts and ambiguous references are retained, not imputed.
def lineage(**overrides):
    return {"producer":"fixture-candidate","producer_ancestry":["fixture-base"],
            "reviewer":"fixture-independent-rules","reviewer_ancestry":[],
            "reference_exposed":False,"external":False,"teacher_student_cycle":False,**overrides}


def subject(task,payload,**overrides):
    receipt=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    return {"task":task,"evidence":"synthetic","subject_receipt":receipt,
            "payload":deepcopy(payload),"lineage":lineage(),**overrides}


def ass(text=r"{\k30}ka{\kf30}na",start="0:00:00.20",end="0:00:00.80"):
    return {"format":"generated-single-track-v4+",
            "dialogue":f"Dialogue: 0,{start},{end},Lyrics,,0,0,0,,{text}"}


def timing(**overrides):
    return {"clock":{"time_base":"cs","duration_cs":200,"track":2,"verified":True},
            "line_span":[20,100],"units":[{"id":"u1","span":[30,60],"rest":False},
                                         {"id":"u2","span":[70,95],"rest":False}],
            "anchors":[{"id":"line","span":[20,100]}],"audio_evidence":False,**overrides}


def lyrics(source="kana",provided="kana",alternate=(),stable=True):
    return {"source":source,"provided":provided,"alternate_sources":list(alternate),"stable_identity":stable}


def segmentation(units=("ka","na"),proposed=("ka","na"),explicit=True,stable=True):
    def structure(texts):
        return [{"text":t,"rest":not bool(t.strip())} for t in texts]
    return {"source_units":structure(units),"proposed_units":structure(proposed),
            "explicit":explicit,"stable_identity":stable}


# Each task-specific gold pair is declared independently, including damage
# invisible to the syntactic deterministic checker. Family repeats cannot
# increase independent support. Only synthetic fixtures are accepted.
SPECS=(
    ("ass_validity","normal","A",ass(),"valid","valid",{}),
    ("ass_validity","intentional-lead-in","A",ass(r"{\k10}{\k20}ka{\kf30}na"),"valid","valid",{}),
    ("ass_validity","wrong-field-count","B",dict(ass(),dialogue="Dialogue: 0,foo"),"damaged","damaged",{}),
    ("ass_validity","bad-timestamp","C",ass(start="bad"),"damaged","damaged",{}),
    ("ass_validity","bad-tag","D",ass(r"{\k-4}ka"),"damaged","damaged",{}),
    ("ass_validity","nonpositive-span","E",ass(end="0:00:00.10"),"damaged","damaged",{}),
    ("ass_validity","unsupported-effects","F",ass(r"{\pos(2,3)}ka"),"valid","valid",{}),
    ("ass_validity","missing-dialogue","G",dict(ass(),dialogue=None),"unknown","unknown",{}),
    ("ass_validity","unknown-intent","H",ass("kana"),"valid","damaged",{}),
    ("timing_consistency","valid-lead-in","A",timing(),"valid","valid",{}),
    ("timing_consistency","wrong-vocal-onset-missing-audio","B",timing(),"damaged","damaged",{}),
    ("timing_consistency","damaged-overlap","C",timing(units=[{"id":"u1","span":[20,70],"rest":False},
                                                  {"id":"u2","span":[60,90],"rest":False}]),"damaged","damaged",{}),
    ("timing_consistency","explicit-anchor-mismatch","D",timing(anchors=[{"id":"u1","span":[30,62]}]),"damaged","damaged",{}),
    ("timing_consistency","valid-explicit-rest","E",timing(units=[{"id":"u1","span":[30,60],"rest":False},
                            {"id":"r","span":[60,70],"rest":True},{"id":"u2","span":[70,95],"rest":False}]),"valid","valid",{}),
    ("timing_consistency","pseudo-audio-present","F",timing(audio_evidence=True),"valid","valid",{}),
    ("timing_consistency","clock-missing","G",timing(clock=None),"unknown","unknown",{}),
    ("timing_consistency","uncertain-entry","H",timing(audio_evidence=True),"valid","damaged",{}),
    ("lyric_agreement","exact-text","A",lyrics(),"valid","valid",{}),
    ("lyric_agreement","accepted-alternate","B",lyrics("ou","oo",["oo"]),"valid","valid",{}),
    ("lyric_agreement","unlisted-alternate","C",lyrics("ou","oo"),"valid","valid",{}),
    ("lyric_agreement","wrong-text","D",lyrics("kana","kama"),"damaged","damaged",{}),
    ("lyric_agreement","omitted-text","E",lyrics("kana","ka"),"damaged","damaged",{}),
    ("lyric_agreement","repeated-phrase-no-id","F",lyrics(stable=False),"damaged","damaged",{}),
    ("lyric_agreement","missing-source","G",lyrics(source=None),"unknown","unknown",{}),
    ("lyric_agreement","reference-leakage","H",lyrics(),"valid","valid",{"reference_exposed":True}),
    ("lyric_agreement","self-endorsement","I",lyrics(),"valid","valid",{"reviewer":"fixture-candidate"}),
    ("segmentation","explicit-split","A",segmentation(),"valid","valid",{}),
    ("segmentation","implicit-uncertain-split","B",segmentation(explicit=False),"unknown","unknown",{}),
    ("segmentation","split-conflict","C",segmentation(proposed=("k","ana")),"damaged","damaged",{}),
    ("segmentation","rest-preserved","D",segmentation(("ka","","na"),("ka","","na")),"valid","valid",{}),
    ("segmentation","rest-removed","E",segmentation(("ka","","na"),("ka","na")),"damaged","damaged",{}),
    ("segmentation","repeated-without-identity","F",segmentation(("ka","ka"),("ka","ka"),stable=False),"damaged","damaged",{}),
    ("segmentation","circular-teacher-student","G",segmentation(),"valid","valid",{"teacher_student_cycle":True}),
    ("segmentation","shared-ancestry","H",segmentation(),"valid","valid",{"reviewer_ancestry":["fixture-base"]}),
    ("segmentation","external-disabled","I",segmentation(),"valid","valid",{"external":True}),
    ("segmentation","assessor-dispute","J",segmentation(explicit=False),"valid","damaged",{}),
)


def cases():
    """Fresh synthetic projections with isolated assessor records."""
    for task,name,family,payload,a,b,l in SPECS:
        yield {"name":name,"family":"fixture-family-"+family,"task":task,
               "gold_a":a,"gold_b":b,"input":subject(task,payload,lineage=lineage(**l))}


def run():
    rows=[]
    reasons={}
    dispositions={}
    for c in cases():
        det=r.review(c["input"])
        learned=r.review(c["input"],kind="learned")
        rows.append({"task":c["task"],"case_id":c["name"],"family":c["family"],"gold_a":c["gold_a"],"gold_b":c["gold_b"],
                     "deterministic":det,"learned":learned})
        for v in (det,learned):
            key=v["task"]+":"+v["reviewer_kind"]+":"+v["reason"]
            reasons[key]=reasons.get(key,0)+1
        route=r.route([det,learned])
        # Disagreement or abstention never supplies automatic feedback.
        dispositions[route["reason"]]=dispositions.get(route["reason"],0)+1
    result=r.score(rows)
    result["review_reasons"]=dict(sorted(reasons.items()))
    result["routing"]=dict(sorted(dispositions.items()))
    result["fixture_cases"]=len(rows)
    result["source"]="independently_authored_synthetic_assessor_labels"
    return result


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(run(),sort_keys=True,indent=2))


if __name__=="__main__":
    main()