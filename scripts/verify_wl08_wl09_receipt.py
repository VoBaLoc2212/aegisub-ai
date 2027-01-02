"""Recompute aggregate WL08/WL09 receipts only from the registered WL06 saved run.
No inference, model, media, owner feedback, or frozen payload access.
Run inside the authorized primary workspace with the original run/receipts present.
"""
from pathlib import Path
import json,hashlib,sys
from collections import Counter
root=Path.cwd().resolve()
source=Path(__file__).resolve().parents[1]
if sys.argv[1:]!=["--owner-approved"] or not source.is_relative_to(root):
    raise SystemExit("explicit authorized historical receipt scope required")
sys.path.insert(0,str(source))
from aegisub_ai.v2 import wl07_scoring as score,wl08_attribution as attr,wl09_workload as workload,wl09_inbox_effort,wl10_resources
from aegisub_ai.v2.wl02_historical import cohort_receipt
run=root/"outputs/roadmap177/wl06/run-v1"
refpath=root/"outputs/roadmap177/wl02/annotation-v1"
def read(p):return json.loads(p.read_text(encoding="utf8"))
def require(ok):
    if not ok:raise RuntimeError("receipt mismatch")
def main():
    lock=read(run/"private-plan.json")
    reg=read(run/"private-score-registration.json")
    attempts=read(run/"private-attempts.json")
    original=read(run/"aggregate.json")
    refs=read(refpath/"private-references.json")
    require(lock["cohort"]==cohort_receipt(refpath))
    require(lock["source"]["sha"]=="26d5d514f5424f49908262b603532301ca459085")
    protocols={m.__name__:hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (score,attr,workload,wl09_inbox_effort,wl10_resources)}
    require(protocols==lock["protocols"])
    conditions=list(original["conditions"])
    exposures={r["id"]:"unknown" for r in refs}
    require(reg==score.register(refs,exposures=exposures,conditions=list(reg["lock"]["conditions"])))
    require(len(attempts)==15 and len(refs)==5 and len({r["family"] for r in refs})==5)
    require(all(all(a[k]==b[k] for k in ("id","phase","condition")) for a,b in zip(attempts,lock["plan"])))
    attributions={}; workloads={}; a_summary={}
    for c in conditions:
        assigned=[e for e in attempts if e["condition"]==c]
        require(len(assigned)==5 and {a["id"] for a in assigned}==set(exposures))
        pred={}
        for e in assigned:
            if e["status"]=="ok":
                data=read(run/e["result"])
                require(data["branch_match"] is True)
                pred[e["id"]]=score.prediction_from_result(e["id"],data["result"])
            else:
                r=next(r for r in refs if r["id"]==e["id"])
                pred[e["id"]]={"id":e["id"],"duration_cs":r["duration_cs"],"status":e["status"],"lines":[]}
        require(score.score_registered(reg,refs,pred,exposures=exposures,condition=c)==original["conditions"][c]["scores"])
        attributions[c]=[attr.from_wl07(r,pred[r["id"]]) for r in refs]
        a_summary[c]=attr.summarize(attributions[c])
        workloads[c]=workload.aggregate([workload.score_recording(r,pred[r["id"]]) for r in refs])
    default=next(c for c in conditions if "default" in c)
    pair={c:attr.paired(attributions[default],attributions[c]) for c in conditions if c!=default}
    gates={c:workload.workload_gate(workloads[default],workloads[c]) for c in conditions if c!=default}
    receipt={"schema":"wl08-09-aggregate-receipt-v1","source_sha":lock["source"]["sha"],"protocols":protocols,"planned_attempts":15,"recordings":5,"families":5,
        "attribution":a_summary,"paired":pair,"workload":workloads,"workload_gate":gates,"actual_owner_effort":None,"actual_owner_labels":0}
    target=source/"docs/WL08_WL09_BASELINE_AGGREGATE.json"
    require(target.is_file() and json.loads(target.read_text(encoding="utf8"))==receipt)
    for arm in a_summary.values():
        for level in arm.values():
            for view in [level,*level["strata"].values()]:
                require(sum(view["primary"].values())==view["reference"])
    print("aggregate receipt and primary conservation verified")
try:main()
except Exception as e:
    import traceback
    print("audit blocked:",type(e).__name__,[(Path(x.filename).name,x.lineno) for x in traceback.extract_tb(e.__traceback__)])
    sys.exit(1)
