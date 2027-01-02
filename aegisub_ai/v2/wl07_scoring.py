"""WL07 target-blind reference scoring. Pure functions; no file/media/model IO."""
from collections import defaultdict
from fractions import Fraction
from array import array
import unicodedata

from .ka09_protocol import digest

LEVELS=("lines","units","spoken_units","rests")
STATUSES=("ok","missing","invalid","failed","timeout","cancelled")
EXPOSURES=("in_sample","out_of_fold","independent","unknown","synthetic")
MAX_CELLS=2_000_000


def rules():
    return {"schema":"wl07-scoring-v1","normalization":"NFC only, preserve whitespace/punctuation",
            "line_match":"exact normalized text; pairs forced in every maximal monotonic LCS",
            "unit_match":"within forced line only; exact canonical character interval, text and rest; unique keys",
            "split_merge":"different spans unmatched; no timing interpolation or reference-derived prediction ids",
            "timing":"integer centiseconds; inclusive 5 and 10 cs; joint both endpoints",
            "denominators":"all eligible references, including missing/invalid/abstained; extras separate; spoken/rest strata",
            "quantiles":"linear interpolation, matched absolute endpoint errors; support explicit",
            "primary_mae":"pooled matched absolute start/end errors at each level; coverage independently mandatory",
            "family_summary":"unweighted family means of all supported hit rates and matched MAE, overall and by exposure",
            "registration":"private canonical sorted-reference and exposure/constraint digest; fixed conditions",
            "integrity":"ordered normalized lines; user-input locks separate from annotation boundaries/rests; no invalid spans",
            "result_adapter":"saved words and actual within-line gaps rendered as empty tags; no reference input",
            "budget":{"max_lcs_cells":MAX_CELLS},
            "scope":"offline annotation comparison only; no independent/acoustic or release claim"}


def norm(text):
    if not isinstance(text,str): raise ValueError("invalid_text")
    return unicodedata.normalize("NFC",text)


def _int(v):
    return type(v) is int


def _validate(lines,duration):
    if not isinstance(lines,list) or not _int(duration) or duration<=0:
        raise ValueError("invalid_record")
    last=0
    for line in lines:
        a,b=line["start_cs"],line["end_cs"]
        if not (_int(a) and _int(b) and last<=a<b<=duration and norm(line["text"]).strip()):
            raise ValueError("invalid_line")
        last=b
        chars=[]; end=a
        if not isinstance(line["units"],list) or not line["units"]:
            raise ValueError("invalid_units")
        for unit in line["units"]:
            x,y=unit["start_cs"],unit["end_cs"]
            t=norm(unit["text"]); rest=unit["rest"]
            if not (_int(x) and _int(y) and type(rest) is bool and end<=x<=y<=b and
                    (x<y or rest) and rest==(not t.strip())):
                raise ValueError("invalid_unit")
            end=y; chars.append(t)
        if "".join(chars)!=norm(line["text"]):
            raise ValueError("unit_text_mismatch")


def forced_lcs(left,right):
    """Find only pairs forced at their rank in every maximal monotone LCS."""
    n,m=len(left),len(right)
    if (n+1)*(m+1)>MAX_CELLS: raise ValueError("matching_budget")
    p=[array("I",[0])*(m+1) for _ in range(n+1)]
    s=[array("I",[0])*(m+1) for _ in range(n+1)]
    for i in range(n):
        for j in range(m):
            p[i+1][j+1]=(p[i][j]+1 if left[i]==right[j] else max(p[i][j+1],p[i+1][j]))
    for i in reversed(range(n)):
        for j in reversed(range(m)):
            s[i][j]=(s[i+1][j+1]+1 if left[i]==right[j] else max(s[i+1][j],s[i][j+1]))
    best=p[n][m]; ranks=defaultdict(list)
    for i in range(n):
        for j in range(m):
            if left[i]==right[j] and p[i][j]+1+s[i+1][j+1]==best:
                ranks[p[i][j]+1].append((i,j))
    matches=[ranks[k][0] for k in sorted(ranks) if len(ranks[k])==1]
    return matches,best-len(matches)


def _unit_keys(units):
    keys=defaultdict(list); pos=0
    for i,u in enumerate(units):
        t=norm(u["text"]); nxt=pos+len(t)
        keys[(pos,nxt,t,u["rest"])].append(i); pos=nxt
    return keys


def _unit_pairs(a,b):
    x,y=_unit_keys(a),_unit_keys(b)
    keys=x.keys() & y.keys()
    return sorted((x[k][0],y[k][0]) for k in keys if len(x[k])==len(y[k])==1),sum(
           min(len(x[k]),len(y[k])) for k in keys if len(x[k])!=1 or len(y[k])!=1)


def _items(lines,level):
    if level=="lines":return lines
    return [u for l in lines for u in l["units"] if level=="units" or u["rest"]==(level=="rests")]


def _ratio(n,d):
    return {"numerator":n,"denominator":d,"value":n/d if d else None}


def _fraction(f):
    return {"numerator":f.numerator,"denominator":f.denominator,"value":float(f)} if f is not None else None


def _quantile(values,q):
    if not values:return None
    a=sorted(values); t=Fraction(len(a)-1)*q; k=t.numerator//t.denominator
    return Fraction(a[k])+(a[min(k+1,len(a)-1)]-a[k])*(t-k)


def _metrics(reference,predicted,pairs,ambiguity=0,invalid=0):
    start=[]; end=[]
    hits={k:0 for k in ("start50","end50","joint50","start100","end100","joint100")}
    for a,b in pairs:
        x=abs(a["start_cs"]-b["start_cs"])*10;y=abs(a["end_cs"]-b["end_cs"])*10
        start.append(x);end.append(y)
        for t in (50,100):
            hits[f"start{t}"]+=x<=t;hits[f"end{t}"]+=y<=t;hits[f"joint{t}"]+=x<=t and y<=t
    return _summarize(reference,predicted,len(pairs),ambiguity,invalid,hits,start,end)


def _summarize(reference,predicted,matched,ambiguity,invalid,hits,start,end):
    errors=start+end
    return {"reference":reference,"predicted":predicted,"matched":matched,
            "unmatched_reference":reference-matched,"extra_predictions":predicted-matched,
            "invalid_predictions":invalid,"raw_predictions":predicted+invalid,"ambiguous_matches":ambiguity,
            "hits":{k:_ratio(v,reference) for k,v in hits.items()},
            "matched_errors_ms":{"support":matched,"endpoint_support":len(errors),
                "start_q50":_fraction(_quantile(start,Fraction(1,2))),
                "start_q90":_fraction(_quantile(start,Fraction(9,10))),
                "end_q50":_fraction(_quantile(end,Fraction(1,2))),
                "end_q90":_fraction(_quantile(end,Fraction(9,10))),
                "mae":_fraction(Fraction(sum(errors),len(errors)) if errors else None)},
            "coverage":_ratio(matched,reference)}


def _constraint_results(expected,pred_lines):
    # Constraint keys are positions in declared source input, never annotation row IDs.
    results={"lines":0,"passed":0}
    for c in expected:
        results["lines"]+=1
        i=c["line_index"]
        ok=_int(i) and 0<=i<len(pred_lines)
        if ok:
            l=pred_lines[i]
            if "start_cs" in c:ok=ok and l["start_cs"]==c["start_cs"]
            if "end_cs" in c:ok=ok and l["end_cs"]==c["end_cs"]
            if "units" in c:
                ok=ok and [(norm(u["text"]),u["rest"]) for u in l["units"]]==[
                    (norm(u["text"]),u["rest"]) for u in c["units"]]
                if ok:
                    for a,b in zip(c["units"],l["units"]):
                        for k in ("start_cs","end_cs"):
                            if k in a:ok=ok and a[k]==b[k]
        results["passed"]+=bool(ok)
    return results


def prediction_from_result(recording_id, result):
    """Adapt saved serving result only (centiseconds); no reference input.
    Empty temporal gaps correspond to rendered empty karaoke tags, not an
    inferred lexical split or ground truth. Keep explicit whitespace units.
    """
    lines=[]
    for row in result["lines"]:
        units=[];cursor=row["start"]
        for word in row["words"]:
            if word.get("plain",False):
                raise ValueError("plain_prediction")
            a,b=word["start"],word["end"]
            if not (_int(a) and _int(b)) or a<cursor or b<a:
                raise ValueError("invalid_word")
            if cursor<a:
                units.append({"text":"","start_cs":cursor,"end_cs":a,"rest":True,"derived_gap":True})
            t=word["text"]
            units.append({"text":t,"start_cs":a,"end_cs":b,"rest":not norm(t).strip(),"derived_gap":False})
            cursor=b
        if cursor<row["end"]:
            units.append({"text":"","start_cs":cursor,"end_cs":row["end"],"rest":True,"derived_gap":True})
        lines.append({"text":row["text"],"start_cs":row["start"],"end_cs":row["end"],
                      "units":units,"review":row.get("review")})
    result={"id":recording_id,"duration_cs":result["duration"],"lines":lines}
    _validate(lines,result["duration_cs"])
    return result


def match_recording(reference,prediction):
    """Private index-only ledger. Use the identical validated scorer matching.
    Ref/pred indices are positional, never fabricated identity or timing-based.
    """
    ref=reference["lines"];duration=reference["duration_cs"]
    _validate(ref,duration)
    pred=[];status="missing";raw_counts=dict.fromkeys(LEVELS,0)
    if prediction is not None:
        try:
            raw=prediction["lines"]
            raw_counts["lines"]=len(raw) if isinstance(raw,list) else 0
            raw_units=[u for l in raw if isinstance(l,dict) and isinstance(l.get("units"),list) for u in l["units"]] if isinstance(raw,list) else []
            raw_counts["units"]=len(raw_units)
            raw_counts["rests"]=sum(isinstance(u,dict) and u.get("rest") is True for u in raw_units)
            raw_counts["spoken_units"]=sum(isinstance(u,dict) and u.get("rest") is False for u in raw_units)
            if prediction["id"]!=reference["id"] or prediction["duration_cs"]!=duration:
                raise ValueError("recording_mismatch")
            attempt=prediction.get("status","ok")
            if attempt not in STATUSES:raise ValueError("invalid_status")
            if attempt=="ok":
                _validate(raw,duration);pred=raw;status="ok"
            else:status=attempt
        except (ValueError,KeyError,TypeError):status="invalid";pred=[]
    line_pairs=[];unit_pairs=[];ambiguity=dict.fromkeys(LEVELS,0)
    if status=="ok":
        try:
            line_pairs,ambiguity["lines"]=forced_lcs(
                [norm(l["text"]) for l in ref],[norm(l["text"]) for l in pred])
            for i,j in line_pairs:
                up,amb=_unit_pairs(ref[i]["units"],pred[j]["units"])
                ambiguity["units"]+=amb
                unit_pairs.extend((i,u,j,v) for u,v in up)
        except ValueError:
            status="invalid";line_pairs=[];unit_pairs=[]
    return {"status":status,"line_pairs":line_pairs,"unit_pairs":unit_pairs,
            "raw_counts":raw_counts,"ambiguity":ambiguity}


def score_recording(reference,prediction,*,exposure="unknown",constraints=()):
    """reference = WL02 private row; prediction bound by runner, not reference IDs.
    Prediction schema: id, duration_cs, lines [{text,start_cs,end_cs,units:[...]}].
    Returns only aggregate counts, plus private internal error samples for cohort pooling.
    """
    if exposure not in EXPOSURES:raise ValueError("invalid_exposure")
    ledger=match_recording(reference,prediction)
    ref=reference["lines"]
    status=ledger["status"];raw_counts=ledger["raw_counts"];ambiguity=ledger["ambiguity"]
    pred=prediction["lines"] if status=="ok" else []
    pairs={k:[] for k in LEVELS}
    pairs["lines"]=[(ref[i],pred[j]) for i,j in ledger["line_pairs"]]
    pairs["units"]=[(ref[i]["units"][u],pred[j]["units"][v]) for i,u,j,v in ledger["unit_pairs"]]
    pairs["spoken_units"]=[(a,b) for a,b in pairs["units"] if not a["rest"]]
    pairs["rests"]=[(a,b) for a,b in pairs["units"] if a["rest"]]
    levels={};samples={}
    for k in LEVELS:
        levels[k]=_metrics(len(_items(ref,k)),len(_items(pred,k)),pairs[k],ambiguity[k],
                           raw_counts[k] if status!="ok" else 0)
        samples[k]=[[abs(a[f"{side}_cs"]-b[f"{side}_cs"])*10 for a,b in pairs[k]] for side in ("start","end")]
    integrity={"normalized_text_preserved":status=="ok" and [norm(l["text"]) for l in ref]==[norm(l["text"]) for l in pred],
               "valid_spans":status=="ok","source_constraints":_constraint_results(constraints,pred)}
    integrity["pass"]=integrity["normalized_text_preserved"] and integrity["valid_spans"] and integrity["source_constraints"]["passed"]==integrity["source_constraints"]["lines"]
    return {"status":status,"exposure":exposure,"levels":levels,"integrity":integrity,"_samples":samples}


def score_cohort(references,predictions,*,exposures,constraints=None):
    """Consume exact registered recording population; no private IDs in aggregate output."""
    ids=[r["id"] for r in references]
    if len(set(ids))!=len(ids) or set(ids)!=set(exposures):raise ValueError("cohort_identity")
    if not set(predictions)<=set(ids):raise ValueError("unexpected_recording")
    constraints=constraints or {}
    if not set(constraints)<=set(ids):raise ValueError("unexpected_constraints")
    rows=[(r["family"],score_recording(r,predictions.get(r["id"]),exposure=exposures[r["id"]],constraints=constraints.get(r["id"],()))) for r in references]
    def aggregate(rs):
        levels={}
        for k in LEVELS:
            vals=[r["levels"][k] for r in rs]
            totals=[sum(v[f] for v in vals) for f in ("reference","predicted","matched","ambiguous_matches","invalid_predictions")]
            hits={name:sum(v["hits"][name]["numerator"] for v in vals) for name in ("start50","end50","joint50","start100","end100","joint100")}
            st,en=([v for r in rs for v in r["_samples"][k][i]] for i in (0,1))
            levels[k]=_summarize(*totals,hits,st,en)
        return {"recordings":len(rs),"attempts":{s:sum(r["status"]==s for r in rs) for s in STATUSES},
                "integrity_pass":sum(r["integrity"]["pass"] for r in rs),"levels":levels}
    families=defaultdict(list)
    for f,r in rows:families[f].append(r)
    result=aggregate([r for _,r in rows]);result["families"]=len(families)
    def family_summary(rs,out):
        groups=defaultdict(list)
        for f,r in rs:groups[f].append(r)
        out["families"]=len(groups)
        for k in LEVELS:
            summaries=[aggregate(g)["levels"][k] for g in groups.values()]
            by_hit={}
            for name in ("start50","end50","joint50","start100","end100","joint100"):
                values=[Fraction(v["hits"][name]["numerator"],v["reference"]) for v in summaries if v["reference"]]
                by_hit[name]={"mean":_fraction(sum(values,Fraction())/len(values) if values else None),
                              "support":len(values)}
            maes=[Fraction(v["matched_errors_ms"]["mae"]["numerator"],v["matched_errors_ms"]["mae"]["denominator"])
                  for v in summaries if v["matched_errors_ms"]["mae"] is not None]
            out["levels"][k]["family_hits"]=by_hit
            out["levels"][k]["family_joint100_mean"]=by_hit["joint100"]["mean"]
            out["levels"][k]["family_joint100_support"]=by_hit["joint100"]["support"]
            out["levels"][k]["family_mae_mean_ms"]={"mean":_fraction(sum(maes,Fraction())/len(maes) if maes else None),"support":len(maes)}
        return out
    result=family_summary(rows,result)
    result["exposure"]={}
    for e in EXPOSURES:
        sub=[(f,r) for f,r in rows if r["exposure"]==e]
        result["exposure"][e]=family_summary(sub,aggregate([r for _,r in sub]))
    result["rules_digest"]=digest(rules());return result



def register(references,*,exposures,constraints=None,conditions):
    """Private lock: never publish this digest for actual source data."""
    ids=[r["id"] for r in references]
    constraints=constraints or {}
    if (len(set(ids))!=len(ids) or set(ids)!=set(exposures) or not set(constraints)<=set(ids)
            or not conditions or len(set(conditions))!=len(conditions)
            or not all(isinstance(c,str) and c for c in conditions)):
        raise ValueError("invalid_registration")
    for r in references:
        _validate(r["lines"],r["duration_cs"])
        if exposures[r["id"]] not in EXPOSURES:raise ValueError("invalid_exposure")
    value={"rules_digest":digest(rules()),"references_digest":digest(sorted(references,key=lambda r:r["id"])),
           "exposures_digest":digest(exposures),"constraints_digest":digest(constraints),
           "conditions":sorted(conditions),"recordings":len(ids)}
    return {"lock":value,"receipt":digest(value)}


def score_registered(registration,references,predictions,*,exposures,constraints=None,condition):
    lock=registration["lock"]
    if (condition not in lock["conditions"] or registration!=register(references,exposures=exposures,
            constraints=constraints,conditions=lock["conditions"])):
        raise ValueError("registration_changed")
    aggregate=score_cohort(references,predictions,exposures=exposures,constraints=constraints)
    aggregate["condition"]=condition
    return aggregate
