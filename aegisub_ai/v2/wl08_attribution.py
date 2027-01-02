"""WL08 pre-outcome error attribution from annotation-only matched ledgers."""
from collections import Counter, defaultdict
from fractions import Fraction
from .ka09_protocol import digest

THRESHOLD=5
CAUSES=("within_50ms","early_start","late_start","early_end","late_end",
        "early_shift","late_shift","duration_distortion","unmatched_reference")
MIN_FAMILIES=3
MIN_ITEMS=10


def rules():
    return {"schema":"wl08-attribution-v1","clock":"integer centiseconds; predicted minus reference",
            "primary":{"tolerance_cs":5,"priority":["unmatched_reference","both endpoints within",
                     "one endpoint outside tolerance (signed)","both outside and same sign with duration residual <= tolerance (signed shift)","duration_distortion"]},
            "drift":"matched unit start/end bias minus matched line start bias; no acoustic interpretation",
            "descriptors":["late_start","early_start","late_end","early_end","duration_error","drift"],
            "strata":{"tempo_bpm":"independently provided; <=90, 91..139, >=140, unknown",
                      "line_duration_cs":"<=200, 201..500, >500",
                      "line_length":"spoken unit count <=8, 9..16, >16",
                      "repeated":"exact reference text occurrence >1 within recording",
                      "rests":"annotation explicit/implicit rest present or none",
                      "annotation_duration_cs":"unit duration >=100 is long annotation, not sustained vocal",
                      "sustain":"independently adjudicated labels only, else unknown"},
            "sparse":{"families":MIN_FAMILIES,"reference_items":MIN_ITEMS},
            "comparison":"paired family by fixed intersection of matched reference identities and rematched per-arm supports; missing predictions remain misses; equal family weight; no line/unit timing rematch",
            "quantiles":"linear interpolation, nearest fractional positions; empty null; support explicit",
            "claim":"descriptive annotation errors only; no causal, acoustic, actual workload, independence or promotion claim"}


def _band(value,limits,labels):
    if value is None:return "unknown"
    return next((label for cap,label in zip(limits,labels) if value<=cap),labels[-1])


def _stats(vals):
    if not vals:return {"n":0,"mean":None,"q50":None,"q90":None}
    a=sorted(vals)
    def q(p):
        t=Fraction(len(a)-1)*p;k=t.numerator//t.denominator
        return float(a[k]+(a[min(k+1,len(a)-1)]-a[k])*(t-k))
    return {"n":len(a),"mean":sum(a)/len(a),"q50":q(Fraction(1,2)),"q90":q(Fraction(9,10))}


def classify(a,b):
    if b is None:return {"cause":"unmatched_reference","descriptors":[],"errors":None}
    x=b["start_cs"]-a["start_cs"];y=b["end_cs"]-a["end_cs"];d=y-x
    if type(x) is not int or type(y) is not int:raise ValueError("clock")
    sx,sy=abs(x)>THRESHOLD,abs(y)>THRESHOLD
    desc=[]
    if sx:desc.append("early_start" if x<0 else "late_start")
    if sy:desc.append("early_end" if y<0 else "late_end")
    if abs(d)>THRESHOLD:desc.append("duration_error")
    if not sx and not sy:c="within_50ms"
    elif sx and not sy:c="early_start" if x<0 else "late_start"
    elif sy and not sx:c="early_end" if y<0 else "late_end"
    elif (x<0)==(y<0) and abs(d)<=THRESHOLD:c="early_shift" if x<0 else "late_shift"
    else:c="duration_distortion"
    return {"cause":c,"descriptors":desc,"errors":{"start_cs":x,"end_cs":y,"duration_cs":d}}


def _strata(line,unit,repeat,tempo,sustain):
    s={"tempo":_band(tempo,(90,139),("slow","medium","fast")),
       "line_duration":_band(line["end_cs"]-line["start_cs"],(200,500),("short","medium","long")),
       "line_length":_band(sum(not u["rest"] for u in line["units"]),(8,16),("short","medium","long")),
       "repeated":"yes" if repeat else "no",
       "rest_present":"yes" if any(u["rest"] for u in line["units"]) else "no"}
    if unit is not None:
        s["unit_kind"]="rest" if unit["rest"] else "spoken"
        s["annotation_duration"]="long" if unit["end_cs"]-unit["start_cs"]>=100 else "ordinary"
        s["sustain"]=sustain if sustain in ("held","not_held","uncertain") else "unknown"
    return s


def attribute(reference,prediction,match,*,tempo_bpm=None,sustain_labels=None):
    """Private per-reference rows; consume only scorer match indices, not rematch."""
    ref=reference["lines"];pred=prediction["lines"] if match["status"]=="ok" else []
    lp=dict(tuple(x) for x in match["line_pairs"])
    up={(i,u):(j,v) for i,u,j,v in match["unit_pairs"]}
    if (len(lp)!=len(match["line_pairs"]) or len(set(lp.values()))!=len(lp) or
        len(up)!=len(match["unit_pairs"]) or len(set(up.values()))!=len(up)):
        raise ValueError("duplicate_match")
    if any(not(0<=i<len(ref) and 0<=j<len(pred)) for i,j in lp.items()):raise ValueError("line_index")
    if any(i not in lp or lp[i]!=j or not(0<=u<len(ref[i]["units"]) and 0<=v<len(pred[j]["units"])) for (i,u),(j,v) in up.items()):
        raise ValueError("unit_index")
    if tempo_bpm is not None and (type(tempo_bpm) is not int or tempo_bpm<=0):raise ValueError("tempo")
    sustain_labels=sustain_labels or {}
    repeats=Counter(l["text"] for l in ref);out={"lines":[],"units":[],"status":match["status"]}
    for i,l in enumerate(ref):
        q=pred[lp[i]] if i in lp else None
        def row(a,b,key,strata):
            return {"key":key,"family":reference["family"],"strata":strata,**classify(a,b)}
        line=row(l,q,(reference["id"],i),_strata(l,None,repeats[l["text"]]>1,tempo_bpm,None))
        out["lines"].append(line)
        for u,a in enumerate(l["units"]):
            b=pred[up[i,u][0]]["units"][up[i,u][1]] if (i,u) in up else None
            v=row(a,b,(reference["id"],i,u),_strata(l,a,repeats[l["text"]]>1,tempo_bpm,sustain_labels.get((i,u))))
            if v["errors"] is not None:
                e=v["errors"]; offset=line["errors"]["start_cs"]
                e["drift_start_cs"]=e["start_cs"]-offset;e["drift_end_cs"]=e["end_cs"]-offset
                if max(abs(e[k]) for k in ("drift_start_cs","drift_end_cs"))>THRESHOLD:
                    v["descriptors"].append("drift")
            out["units"].append(v)
    out["extras"]={"lines":len(pred)-len(lp),"units":sum(len(l["units"]) for l in pred)-len(up)}
    return out


def aggregate(rows):
    n=len(rows);matched=[r for r in rows if r["errors"] is not None];f=len({r["family"] for r in rows})
    causes=dict.fromkeys(CAUSES,0);desc=Counter()
    for r in rows:causes[r["cause"]]+=1;desc.update(r["descriptors"])
    errors={k:_stats([r["errors"][k]*10 for r in matched if k in r["errors"]])
            for k in ("start_cs","end_cs","duration_cs","drift_start_cs","drift_end_cs")}
    endpoints=[abs(r["errors"][k])*10 for r in matched for k in ("start_cs","end_cs")]
    return {"reference":n,"matched":len(matched),"unmatched":n-len(matched),"families":f,
            "primary":causes,"descriptors":dict(sorted(desc.items())),"signed_ms":errors,
            "absolute_endpoint_ms":_stats(endpoints),
            "absolute_start_ms":_stats([abs(r["errors"]["start_cs"])*10 for r in matched]),
            "absolute_end_ms":_stats([abs(r["errors"]["end_cs"])*10 for r in matched]),
            "outside_50ms_or_unmatched":n-causes["within_50ms"],
            "sparse":n<MIN_ITEMS or f<MIN_FAMILIES}


def summarize(records):
    out={}
    for level in ("lines","units"):
        rows=[r for rec in records for r in rec[level]]
        strata=defaultdict(list)
        bins={"tempo":("slow","medium","fast","unknown"),
              "line_duration":("short","medium","long"),
              "line_length":("short","medium","long"),
              "repeated":("yes","no"),"rest_present":("yes","no")}
        if level=="units":bins.update(unit_kind=("rest","spoken"),
              annotation_duration=("long","ordinary"),
              sustain=("held","not_held","uncertain","unknown"))
        for k,vs in bins.items():
            for v in vs:strata[k,v]=[]
        for r in rows:
            for k,v in r["strata"].items():strata[k,v].append(r)
        result=aggregate(rows);result["extra_predictions"]=sum(rec["extras"][level] for rec in records)
        result["valid_predicted"]=result["matched"]+result["extra_predictions"]
        result["attempt_status"]=dict(sorted(Counter(rec["status"] for rec in records).items()))
        result["strata"]={k+":"+v:aggregate(rs) for (k,v),rs in sorted(strata.items())}
        out[level]=result
    return out


def paired(stable,other):
    """Exact paired reference keys; fixed common-matched MAE and separate rematched support."""
    out={}
    for level in ("lines","units"):
        a={tuple(r["key"]):r for rec in stable for r in rec[level]}
        b={tuple(r["key"]):r for rec in other for r in rec[level]}
        if len(a)!=sum(len(rec[level]) for rec in stable) or len(b)!=sum(len(rec[level]) for rec in other):
            raise ValueError("duplicate_reference")
        if set(a)!=set(b) or any(a[k]["family"]!=b[k]["family"] or a[k]["strata"]!=b[k]["strata"] for k in a):raise ValueError("cohort_mismatch")
        families=defaultdict(list)
        for k,r in a.items():families[r["family"]].append(k)
        def mae(rows):
            vals=[abs(r["errors"][k])*10 for r in rows if r["errors"] is not None for k in ("start_cs","end_cs")]
            return Fraction(sum(vals),len(vals)) if vals else None
        fixed=[];rematched=[];support=0
        for keys in families.values():
            common=[k for k in keys if a[k]["errors"] is not None and b[k]["errors"] is not None]
            support+=len(common)
            for sample,target in ((common,fixed),(keys,rematched)):
                x=mae([a[k] for k in sample]);y=mae([b[k] for k in sample])
                if x is not None and y is not None:target.append(float(y-x))
        out[level]={"reference":len(a),"families":len(families),
                    "stable_matched":sum(r["errors"] is not None for r in a.values()),
                    "other_matched":sum(r["errors"] is not None for r in b.values()),
                    "fixed_common_matched":support,
                    "fixed_family_mae_delta_ms":_stats(fixed),"fixed_worst_family_delta_ms":max(fixed,default=None),
                    "rematched_family_mae_delta_ms":_stats(rematched),"rematched_worst_family_delta_ms":max(rematched,default=None),
                    "sparse":len(a)<MIN_ITEMS or len(families)<MIN_FAMILIES,
                    "warning":"rematched MAE can change support; never compare without coverage"}
    return out


def from_wl07(reference,prediction,**metadata):
    """Local downstream adapter; WL07 remains the authority on matching."""
    from .wl07_scoring import match_recording
    return attribute(reference,prediction,match_recording(reference,prediction),**metadata)


def protocol_digest():
    return digest(rules())
