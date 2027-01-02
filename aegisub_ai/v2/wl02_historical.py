"""WL02 historical annotation-clock bridge; train-only, explicit local run."""
import hashlib
import json
from collections import Counter
from pathlib import Path
import wave

from .wl01_inventory import load_historical
from .wl02_reference import _line
from ..lyrics.v4_boundary_labels import audit_pair, _event_rows

ROOT = Path(__file__).resolve().parents[2]


def _sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def _path(root, raw):
    p=Path(raw)
    p=p if p.is_absolute() else root/p
    if not p.is_relative_to(root) or '..' in p.parts:
        raise ValueError("external_artifact")
    p=p.resolve()
    if not p.is_relative_to(root) or not p.is_file():
        raise ValueError("missing_or_external_artifact")
    return p


def packet_from_audit(audited, ass_text, labels):
    """Only full staged-label cohorts; no selected hard line silently dropped."""
    kept=[r for r in audited["events"] if r["disposition"]=="retained"]
    if len(kept)!=len(labels):
        raise ValueError("staged_label_not_retained")
    fields={n:f for n,kind,f in _event_rows(ass_text) if kind in ("dialogue","comment")}
    ordered=sorted(kept,key=lambda r:r["staged_label_indices"][0])
    output=[]
    for r in ordered:
        if "clean_karaoke_tags" not in r["flags"]:
            raise ValueError("noncanonical_caption")
        f=fields[r["source_line"]]
        try:
            row=_line(dict(start=f[1],end=f[2],effect=f[8],text=f[9].strip()),r["source_line"])
        except ValueError as e:
            detail=str(e) if str(e) in {"invalid_line_time","event_effect","unsupported_caption","invalid_karaoke_duration","unit_budget","empty_text","predictor_grammar_conflict"} else "invalid_line_time"
            raise ValueError("unsupported_bound_caption:"+detail) from None
        row["source_kind"]=r["kind"]
        output.append(row)
    if not output or any(a["end_cs"]>b["start_cs"] for a,b in zip(output,output[1:])):
        raise ValueError("overlapping_or_unordered_reference")
    if len({(r["kind"],r["style"],r["layer"]) for r in ordered})!=1:
        raise ValueError("multiple_bound_tracks")
    return "\n".join(r["text"] for r in output),output


def staged_label_support(labels):
    """Counts source-bound staged labels, not extracted reference rest units."""
    units = [u for label in labels for u in label["units"]]
    if any(u["kind"] not in ("text", "gap", "zero") for u in units):
        raise ValueError("invalid_staged_unit_kind")
    return len(labels), sum(u["kind"] == "text" for u in units)


def summarize_support(observations):
    """Unknown counts never masquerade as zero support in a disposition."""
    totals = {}
    for reason, support in observations:
        row = totals.setdefault(reason, {"recordings": 0, "staged_lines": 0,
                                         "staged_units": 0})
        row["recordings"] += 1
        if support is None:
            row["staged_lines"] = row["staged_units"] = None
            row["unknown_recordings"] = row.get("unknown_recordings", 0) + 1
        elif row["staged_lines"] is not None:
            row["staged_lines"] += support[0]
            row["staged_units"] += support[1]
    return dict(sorted(totals.items()))


def predictor_text(records, pair_id):
    """Return only plain text, never a reference packet, path, or join ID."""
    if not isinstance(records, list) or any(not isinstance(r,dict) or set(r)!={"id","text"}
                                            for r in records):
        raise ValueError("invalid_predictor_packet")
    hits=[r["text"] for r in records if r["id"]==pair_id]
    if len(hits)!=1 or not isinstance(hits[0],str) or not hits[0].strip() or "|" in hits[0] or "-->" in hits[0]:
        raise ValueError("invalid_primary_text")
    return hits[0]


def cohort_receipt(directory):
    """Hash exact private baseline packets; caller keeps receipt local."""
    directory = Path(directory)
    names = ("private-inputs.json", "private-references.json",
             "private-ledger.json", "aggregate.json")
    return {"schema": "wl02-frozen-cohort-receipt-v1",
            "evidence": "historical_train_annotation_only",
            "selection": "full predeclared 107, strict complete-recording gate before model outcomes",
            "files": {name: _sha(directory/name) for name in names}}


def run(root, out, *, record_owner_scope=False):
    if record_owner_scope is not True:
        raise ValueError("owner_scope_receipt_required")
    root=Path(root).resolve()
    out=Path(out).resolve() if out is not None else None
    if out is not None and (not out.is_relative_to(root/"outputs/roadmap177/wl02") or out.exists()):
        raise ValueError("exclusive_local_output")
    rows,_=load_historical(root,record_owner_scope=True)
    timed=[r for r in rows if r["scope"]=="timing_and_recognition"]
    if len(timed)!=107:
        raise ValueError("census_changed")
    # Candidate identities pinned before examination; all attempts counted.
    counts=Counter(); unsupported_details=Counter(); support_observations=[]
    ready_families=set()
    inputs, refs, ledger=[],[],[]
    for r in sorted(timed,key=lambda x:x["id"]):
        staged_support=None
        try:
            if not r.get("identity_verified") or r["permissions"].get("reference_extraction")!="allowed":
                raise ValueError("authorization_or_identity")
            wav,label,ass=(_path(root,p) for p in r["paths"])
            if [_sha(p) for p in (wav,label,ass)]!=r["receipts"]:
                raise ValueError("artifact_digest_mismatch")
            with wave.open(str(wav),"rb") as f:
                if (f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getcomptype())!=(1,2,16000,"NONE"):
                    raise ValueError("wav_clock")
                cs=f.getnframes()//160
            label_bytes=label.read_bytes(); ass_bytes=ass.read_bytes()
            if [hashlib.sha256(x).hexdigest() for x in (label_bytes,ass_bytes)]!=r["receipts"][1:]:
                raise ValueError("changed_after_hash")
            labels=[json.loads(x) for x in label_bytes.decode("utf-8-sig").splitlines() if x.strip()]
            staged_support=staged_label_support(labels)
            ass_text=ass_bytes.decode("utf-8-sig")
            a=audit_pair(split="train",pair_id=r["id"],group=r["family"],scope=r["scope"],
                         source_sha256=r["receipts"][2],ass_text=ass_text,audio_cs=cs,staged_labels=labels)
            text,reference=packet_from_audit(a,ass_text,labels)
        except (ValueError,OSError,UnicodeError,wave.Error,KeyError,TypeError) as e:
            reason=str(e)
            if reason.startswith("unsupported_bound_caption:"):
                unsupported_details[reason.split(":",1)[1]]+=1; reason="unsupported_bound_caption"
            if reason not in {"authorization_or_identity","external_artifact","missing_or_external_artifact",
                    "artifact_digest_mismatch","wav_clock","changed_after_hash","staged_label_not_retained",
                    "unsupported_bound_caption","noncanonical_caption","overlapping_or_unordered_reference",
                    "multiple_bound_tracks"}:
                reason="invalid_historical_artifact"
            counts[reason]+=1; support_observations.append((reason, staged_support)); ledger.append({"id":r["id"],"family":r["family"],"reason":reason})
            continue
        counts["eligible_annotation_only"]+=1
        support_observations.append(("eligible_annotation_only", staged_support))
        ready_families.add(r["family"])
        inputs.append(dict(id=r["id"],text=text))
        refs.append(dict(id=r["id"],family=r["family"],duration_cs=cs,lines=reference,
                         source_receipts=r["receipts"]))
        ledger.append({"id":r["id"],"family":r["family"],"reason":"eligible_annotation_only"})
    if out is not None: out.mkdir(parents=True)
    def save(name,obj):
        if out is not None: (out/name).write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n",encoding="utf8")
    save("private-inputs.json",inputs);save("private-references.json",refs);save("private-ledger.json",ledger)
    agg=dict(schema="wl02-annotation-clock-v1",evidence="historical_train_annotation_only",attempted=107,
        unsupported_caption_first_failure=dict(sorted(unsupported_details.items())),eligible=len(inputs),eligible_families=len(ready_families),dispositions=dict(sorted(counts.items())),
        staged_support=summarize_support(support_observations),
        lines=sum(len(x["lines"]) for x in refs),units=sum(len(l["units"]) for x in refs for l in x["lines"]),
        explicit_rests=sum(u["rest"] and not u["implicit"] for x in refs for l in x["lines"] for u in l["units"]),
        implicit_rests=sum(u["implicit"] for x in refs for l in x["lines"] for u in l["units"]),
        media_copies=0,fits=0,frozen_payload_reads=0,acoustic_gold=False,original_stream_verified=False)
    save("aggregate.json",agg)
    if out is not None: save("private-cohort-receipt.json",cohort_receipt(out))
    print(json.dumps(agg,sort_keys=True))
    return agg


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace",type=Path,default=Path.cwd())
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--record-owner-baseline-scope",action="store_true")
    a=p.parse_args()
    run(a.workspace,a.out,record_owner_scope=a.record_owner_baseline_scope)


if __name__=="__main__":
    main()