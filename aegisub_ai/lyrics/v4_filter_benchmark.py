"""Fixed E2 candidate filter ablation (#40); original validation only.

This development entry point never changes production filters, ranks, checkpoints,
or historical output, and never uses reference text in generation or replay.
"""
import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import platform
import random
import subprocess
import time

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import save_json, sha256
from ..workspace_guard import PROJECT, inside
from ..v2.units import latin
from . import v4_decode as dec
from . import v4_diagnostics_replay as p0
from . import v4_eval as ev
from . import v4_nbest_benchmark as nb
from .v4_nbest import SEARCH_POLICIES
from .v4_coverage import PhraseWindow, classify_coverage
from .v4_oracle import aggregate_reports, score_trace, cer_distance


OUT = p0.BASE / "phase1-filters"
PRIOR = {
    "control": {
        "protocol.json": "0656fbad42295340506ffbc90b94a9fb419bc6420690984960e9bc83aaa4f7c9",
        "private.json": "b6530d26b1369ebf35589b3a2b2786d0e0e283abe37353afd0d37de335d6b778",
        "aggregate.json": "e0951c9cc7bdd7ee738342153ba0aead2c6a2e1d57357f0b63b09cf1b51d516a",
    },
    "expanded": {
        "protocol.json": "0053c4a66347b83cee894066d429f5166f9fe5d266c78a9c6dff4cc021503e0a",
        "private.json": "7845871b21cacd4020a78cbdc2dd1caf29822f4de4e7cce33d02b407a8928ca7",
        "aggregate.json": "2fe331e0e6265ac784b6b762e62c0242408247f8e189ae72bc6aebe4d1c7fb42",
    },
}
# Keep only one gate variable different in each experiment. The timing
# variant is a conservative additional guard, not a permission to move
# a word outside its existing line or relax either rewrite algorithm.
@dataclass(frozen=True)
class FilterPolicy:
    lower: float = .70
    upper: float = 1.12
    edit: float = .45
    min_view: float = -.025
    require_timing: bool = False


POLICIES = {
    "F0": FilterPolicy(),
    "F1a": FilterPolicy(lower=.60),
    "F1b": FilterPolicy(upper=1.20),
    "F2": FilterPolicy(edit=.55),
    "F3": FilterPolicy(min_view=-.05),
    "F4": FilterPolicy(require_timing=True),
}
VARIED = {"F1a": "length_ratio", "F1b": "length_ratio",
          "F2": "edit_distance", "F3": "paired_view_delta",
          "F4": "timing_eligibility"}
IMMUTABLE = {"empty_text", "same_as_baseline", "nonfinite_baseline"}
SHORT = 10
THRESHOLD = .32
GIB = 1024 ** 3
SEED = 931


def output_path(arm):
    if arm not in PRIOR:
        raise ValueError("Unknown validation arm")
    path = inside(PROJECT, OUT / arm)
    if path.exists():
        raise FileExistsError("Filter benchmark requires new private destination")
    return path


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def digest_bytes(value):
    return hashlib.sha256(value).hexdigest()


def verify_nbest_source_receipt(receipt):
    current = nb.current_sources()
    if set(receipt) != set(current):
        raise ValueError("N-best source receipt schema differs")
    newline_only = []
    for name, expected in receipt.items():
        if current[name] == expected:
            continue
        data = Path(__file__).with_name(name).read_bytes()
        lf = data.replace(b"\r\n", b"\n")
        if expected not in (digest_bytes(lf), digest_bytes(lf.replace(b"\n", b"\r\n"))):
            raise ValueError("N-best source receipt mismatch")
        newline_only.append(name)
    return newline_only


def load_prior(arm):
    root = inside(PROJECT, nb.OUT / arm)
    for name, expected in PRIOR[arm].items():
        p0._require_hash(root / name, expected)
    protocol, aggregate = read_json(root/"protocol.json"), read_json(root/"aggregate.json")
    if (aggregate["arm"] != arm or aggregate["split"] != "validation"
            or aggregate["test_scored"] or aggregate["production_changed"]
            or not aggregate["E0_parity"] or aggregate["protocol"] != protocol
            or protocol["arm"] != arm or protocol["split"] != "validation"
            or protocol["policies"]["E2"] != {"width": 5, "n": 3, "bypass_agreement": False}
            or set(aggregate["runs"]) != set(nb.RUNS)):
        raise ValueError("N-best prior lineage/configuration mismatch")
    newline_only = verify_nbest_source_receipt(protocol["source_hashes"])
    private = read_json(root/"private.json")["runs"]["E2"]
    if len(private) != 12:
        raise ValueError("Expected 12 frozen E2 validation songs")
    return aggregate, private, newline_only


def policy_dict(policy):
    return {name: getattr(policy, name) for name in
            ("lower", "upper", "edit", "min_view", "require_timing")}


def filter_reason(item, policy):
    """Production-ordered first failure, plus the optional safe timing guard."""
    if item.get("immutable"):
        return item["immutable"]
    if not policy.lower <= item["ratio"] <= policy.upper:
        return "length_ratio"
    if item["edit"] > policy.edit:
        return "edit_distance"
    deltas = item["deltas"]
    if not all(math.isfinite(d) for d in deltas):
        return "nonfinite_view_delta"
    if min(deltas) < policy.min_view:
        return "paired_view_delta"
    if item["proposal"] is None:
        return "segmentation"
    if policy.require_timing and not any(item["timing"].values()):
        return "timing_eligibility"
    return None


def valid_rewrite(original, result, text, index):
    """Local rewrite validity; full pipeline still calls dec.verify_result."""
    if result is None or original.get("recovered"):
        return False
    if not original["start"] <= result["start"] < result["end"] <= original["end"]:
        return False
    last = result["start"]
    if not result["words"]:
        return False
    if "".join(latin(w["text"]) for w in result["words"]) != text:
        return False
    for w in result["words"]:
        if not last <= w["start"] < w["end"] <= result["end"] or w["segment"] != index:
            return False
        last = w["end"]
    return True


def timing_eligibility(line, proposal, lex, index):
    text = "".join(proposal["units"])
    result = {}
    for mode in ("sparse", "aligned"):
        got = dec.new_line(line, proposal, mode, lex, index)
        result[mode] = valid_rewrite(line, got, text, index)
    return result


def ordered_ids(row):
    """Preserve exact legacy set construction and tie precedence.

    Greedy order is raw, foreground, mixed; then beam insertion order.
    IDs are deterministic integer tuples, not hashed hypothesis strings.
    """
    records = {tuple(dec.ids_of(c["text"])): c for c in row["candidates"]}
    if len(records) != len(row["candidates"]):
        raise ValueError("Duplicate frozen hypothesis")
    greedy = []
    for source in ("raw_greedy", "foreground_greedy", "mixed_greedy"):
        vals = [q for q,c in records.items() if source in c["sources"]]
        if len(vals) != 1:
            if not records:
                return []
            raise ValueError("Missing or duplicated frozen greedy attribution")
        greedy.append(vals[0])
    ids = {q for q in greedy}
    beams = sorted((c["beam_rank"], q) for q,c in records.items() if "mixed_beam" in c["sources"])
    for _, q in beams:
        ids.add(q)
    if ids != records.keys():
        raise ValueError("Frozen candidate provenance differs")
    return [records[q] for q in ids]


def materialize(line, row, raw, foreground, local, lex, index):
    """Complete previously short-circuited candidate evidence once per phrase.

    Only frozen hypotheses, existing acoustic outputs, incumbent and lexicon
    enter this function. No reference or oracle outcome is read.
    """
    if row["phrase_index"] != index:
        raise ValueError("Unexpected frozen phrase index")
    records = ordered_ids(row)
    if not records:
        return {}
    old = "".join(latin(w["text"]) for w in line["words"])
    if old != row["baseline_text"]:
        raise ValueError("Frozen incumbent differs")
    if all(c["reason"] in IMMUTABLE for c in records):
        return {c["candidate_id"]: {"immutable": c["reason"]} for c in records}
    a,b = row["window"]
    r,f = (raw["char"][a:b], foreground["char"][a:b]) if local is None else local
    if r.shape != (b-a,dec.BLANK+1) or f.shape != r.shape:
        raise ValueError("Frozen local acoustic clocks differ")
    mix = dec.mixed_logp(r,f)
    rv,fv = [torch.from_numpy(v.copy()) for v in (r,f)]
    base = [dec.ctc_score(v, dec.ids_of(old), dec.BLANK) for v in (rv,fv)]
    if [dec._trace_number(x) for x in base] != row["baseline_scores"]:
        raise ValueError("Recomputed baseline score differs")
    result = {}
    for c in records:
        text = c["text"]
        if c["reason"] in IMMUTABLE:
            result[c["candidate_id"]] = {"immutable": c["reason"]}
            continue
        q = dec.ids_of(text)
        ratio, edit = len(text)/len(old), dec.cer_distance(old,text)/len(old)
        d = [dec.ctc_score(v,q,dec.BLANK)-k for v,k in zip((rv,fv),base)]
        p = None
        proposal = None
        eligibility = {"sparse": False, "aligned": False}
        if all(math.isfinite(x) for x in d):
            p = dec.viterbi_probability(mix,q)
            units = dec.segment_units(text,lex,line["words"])
            if units and "".join(units) == text:
                spans = dec.unit_spans(mix,q)
                proposal = dict(units=units,delta=float(sum(d)/2),min_delta=float(min(d)),
                                prob=p,edit=edit,ratio=ratio,flag=line["review"],
                                clip=a,spans=spans)
                eligibility = timing_eligibility(line,proposal,lex,index)
        result[c["candidate_id"]] = dict(ratio=ratio,edit=edit,deltas=d,
                                         proposal=proposal,timing=eligibility)
    return result


def replay_filter(frozen, full, policy):
    """Replay only generation gate outcome; keep candidate IDs and texts."""
    rows = deepcopy(frozen["phrases"])
    trace = dec.DecoderTrace()
    items = []
    for row, values in zip(rows,full,strict=True):
        survivors = []
        for c in ordered_ids(row):
            cid = c["candidate_id"]
            item = values[cid]
            c.pop("rank",None)
            reason = filter_reason(item,policy)
            dec._trace_outcome(c,"rejected" if reason else "survived",reason)
            if reason is None:
                e = deepcopy(item["proposal"])
                c.update(ratio=e["ratio"],edit=e["edit"],
                         view_deltas=[dec._trace_number(x) for x in item["deltas"]],
                         prob=dec._trace_number(e["prob"]), units=list(e["units"]),
                         delta=e["delta"],min_delta=e["min_delta"],clip=e["clip"],
                         spans=None if e["spans"] is None else [list(z) for z in e["spans"]])
                survivors.append((c,e))
        survivors.sort(key=lambda ce:(ce[1]["delta"],ce[1]["prob"],-ce[1]["edit"]), reverse=True)
        for rank,(c,_) in enumerate(survivors,1):
            c["rank"] = rank
        items.append([e for _,e in survivors])
        trace._phrases[row["phrase_index"]] = row
    return items,trace


def frozen_identity(trace):
    return [(p["phrase_id"],p["start"],p["end"],p["baseline_text"],
             [(c["candidate_id"],c["text"],c["sources"]) for c in p["candidates"]])
            for p in trace["phrases"]]


def check_baseline_filter(actual, expected):
    if frozen_identity(actual) != frozen_identity(expected):
        raise ValueError("Frozen E2 candidate identities differ")
    for a,b in zip(actual["phrases"],expected["phrases"],strict=True):
        states = lambda p: [(c["candidate_id"],c["outcome"],c["reason"],c.get("rank"))
                             for c in p["candidates"]]
        if states(a) != states(b):
            raise ValueError("F0 rejection outcome/rank differs from frozen E2")


def short_count(rows, score, variant):
    """Keep the short incumbent stratum distinct from reference character count."""
    by_id = {p["phrase_id"]: p for p in rows}
    c = Counter()
    for r in score["private"]["phrases"]:
        if len(by_id[r["phrase_id"]]["baseline_text"]) > SHORT:
            continue
        for k in ("reference_chars","incumbent_edits","generated_min_edits",
                  "surviving_min_edits","applied_edits"):
            c[k] += r[k]
        c.update(matched=1, erroneous=int(r["incumbent_edits"]>0),
                 generated_exact=int(r["incumbent_edits"]>0 and r["generated_candidate_exact_hit"]),
                 surviving_exact=int(r["incumbent_edits"]>0 and r["surviving_candidate_exact_hit"]),
                 changed=int(r["changed"]), harmed=int(r["harmed"]))
    return dict(c)


def filter_effect(before, after, full, score, variant):
    """Attribution on immutable candidate IDs, before offline reference scoring."""
    if frozen_identity(before) != frozen_identity(after):
        raise ValueError("Filter variant changed candidate identities")
    c=Counter(); rerejection=Counter(); first_exact_loss=Counter()
    timing=Counter()
    matched = {p["phrase_id"]:p for p in score["private"]["phrases"]}
    for a,b,material in zip(before["phrases"],after["phrases"],full,strict=True):
        scored=matched.get(a["phrase_id"])
        exact=set()
        if scored and scored["incumbent_edits"]>0:
            exact={x["candidate_id"] for x in scored["candidates"] if x["edits"]==0}
        lost_exact=bool(exact and not scored["surviving_candidate_exact_hit"])
        for x,y in zip(a["candidates"],b["candidates"],strict=True):
            cid=x["candidate_id"]
            old=x["outcome"]=="survived"
            new=y["outcome"]=="survived"
            tag=material[cid]
            c.update(candidates=1,before_survivors=int(old),after_survivors=int(new),
                     rescued=int(new and not old),newly_rejected=int(old and not new))
            if cid in exact:
                c.update(exact_erroneous_candidates=1,exact_rescued=int(new and not old),
                         exact_newly_rejected=int(old and not new))
                if lost_exact:
                    first_exact_loss[x["reason"]]+=1
            if variant!="F0" and not old and x["reason"]==VARIED[variant] and x["reason"]!=y["reason"]:
                c["passed_varied_gate"]+=1
                if not new:
                    c["rejected_again_later"]+=1
                    rerejection[y["reason"]]+=1
            if old:
                e=tag["timing"]
                timing.update(survivors=1,sparse=int(e["sparse"]),aligned=int(e["aligned"]),
                              either=int(any(e.values())),neither=int(not any(e.values())))
    return dict(counts=dict(c),rerejection_reasons=dict(rerejection),
                first_rejected_exact_reasons=dict(first_exact_loss),baseline_timing=dict(timing))


def sum_maps(rows):
    result=Counter()
    for row in rows:
        result.update(row)
    return dict(result)


def merge_effects(rows):
    return {k:sum_maps([row[k] for row in rows]) for k in
            ("counts","rerejection_reasons","first_rejected_exact_reasons","baseline_timing")}


def part(result,matrix,ref):
    misses,sizes=ev.outcomes(result,ref)
    return dict(matrix=matrix,misses=misses,sizes=sizes,
                protected=np.array([dec.mandatory(l) for l in result["lines"]]),
                counts=ev.assessment(result,ref),operations=ev.decode_counts(result))


def fold_models(parts):
    """Fit other-song baseline outcomes ONCE, then freeze across variants.

    This historical validation-only cross-fit evaluates CHECK, not candidate
    generation or ranking. No held-out song is in its own fit.
    """
    if len(parts)!=12:
        raise ValueError("Expected 12 validation folds")
    models={}
    for sid in parts:
        rest=[p for other,p in parts.items() if other!=sid]
        x,m,n=[np.concatenate([p[key] for p in rest]) for key in ("matrix","misses","sizes")]
        models[sid]=ev.fit(x,m,n)
    return models


def calibrated_counts(parts,models):
    counts=Counter()
    for sid,p in parts.items():
        risks=ev.risk(models[sid],p["matrix"])
        flags=p["protected"]|(risks>=THRESHOLD)
        counts.update(ev.counts_for_flags(p["counts"],p["misses"],p["sizes"],flags))
        counts.update(p["operations"])
    return dict(counts)


def nonregression(base,new):
    gates,_=ev.eligibility(base,new)
    return {k:v for k,v in gates.items() if k!="meaningful"}


def applied_paired(old,new):
    """Compare actual errors with F0 at fixed matched IDs, not oracle optimism."""
    c=Counter()
    for sid,rows in old.items():
        current=new[sid]
        nb.verify_matches(current,rows)
        by_id={r["phrase_id"]:r for r in rows}
        for r in current:
            prev=by_id[r["phrase_id"]]
            d=prev["applied_edits"]-r["applied_edits"]
            c.update(improved=int(d>0),unchanged=int(d==0),worsened=int(d<0),
                     net_edits_saved=d,new_damage_to_f0_exact=int(prev["applied_edits"]==0 and d<0),
                     gross_saved=max(0,d),gross_lost=max(0,-d),
                     changed_choice=int(prev["applied_candidate_id"]!=r["applied_candidate_id"]))
    return dict(c)


def source_hashes():
    return {**nb.current_sources(),Path(__file__).name:sha256(Path(__file__))}


def verify_selected_counts(total, historical):
    for k,v in historical.items():
        if total.get(k)!=v:
            raise ValueError("F0 selected whole-song validation count differs: "+k)


def benchmark(arm):
    start=time.monotonic()
    dest=output_path(arm)
    spec=p0.ARMS[arm]
    run,rows,snapshot,_,lock,historical,current=p0.verify_history(spec)
    _,p0_private=nb.verify_phase0(arm,lock,current)
    prior,frozen,newline_only=load_prior(arm)
    if (prior["historical_lock_sha256"]!=spec["lock_hash"]
            or prior["baseline_counts"]!=historical["baseline"]
            or prior["phase0_aggregate_sha256"]!=nb.PHASE0[arm][0]):
        raise ValueError("N-best lineage differs from original validation")
    selected=ev.CONFIGS[lock["selection"]["config_index"]]
    if (selected!=prior["selected_config"] or selected["mode"]!="none"
            or lock["selection"]["threshold"]!=THRESHOLD):
        raise ValueError("Expected fixed historical mode-none comparator")
    # Active modes are fixed, historical diagnostics; neither is selected,
    # nor are their design thresholds adjusted when a filter is varied.
    modes={"selected_none":selected,"sparse_diagnostic":ev.CONFIGS[3],
           "aligned_diagnostic":ev.CONFIGS[6]}
    if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0]<4*GIB:
        raise RuntimeError("CUDA unavailable or less than 4 GiB free")
    random.seed(SEED); np.random.seed(SEED);torch.manual_seed(SEED);torch.cuda.manual_seed_all(SEED)
    protocol=dict(schema_version=1,arm=arm,split="validation",seed=SEED,
        commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=PROJECT,text=True).strip(),
        hardware=torch.cuda.get_device_name(),python=platform.python_version(),torch=str(torch.__version__),
        source_hashes=source_hashes(),prior_receipts=PRIOR[arm],newline_only_sources=newline_only,
        search="E2 fixed",policies={k:policy_dict(v) for k,v in POLICIES.items()},
        modes=modes,threshold=THRESHOLD,short_incumbent_max_chars=SHORT,
        calibration="leave-one-song-out fitted on F0 per mode, model frozen across filters",
        decision="nonregressive active diagnostics and net oracle benefit; oracle-only not applied safety")
    dest.mkdir(parents=True,exist_ok=False)
    save_json(protocol,dest/"protocol.json")
    net,_,lex=ev.load(run,"cuda")
    timing,bundle,_=ev.load_v3()
    baseline_lock=ev.baseline_lock()
    lookup={str(r["id"]).zfill(3):r for r in rows}
    if set(lookup)!=set(frozen) or set(lookup)!=set(p0_private):
        raise ValueError("Frozen validation cohort changed")
    scores={v:{m:{} for m in modes} for v in POLICIES}
    parts={v:{m:{} for m in modes} for v in POLICIES}
    short={v:{m:[] for m in modes} for v in POLICIES}
    effects={v:[] for v in POLICIES}
    private={v:{m:{} for m in modes} for v in POLICIES}
    baseline=Counter()
    seen=set()
    for sid,singing,raw,ref in ev.validation_stream(bundle,rows):
        if sid in seen or sid not in lookup:
            raise ValueError("Unexpected validation stream row")
        seen.add(sid)
        row=lookup[sid]
        if ref!=ev.make_reference(row,snapshot):
            raise ValueError("Validation reference identity changed")
        base=ev.v3_apply(singing,raw,timing,bundle,baseline_lock)
        baseline.update(ev.assessment(base,ref))
        fg=torch.from_numpy(np.load(ev.cache_path(row,ev.CACHE)))
        a,b,local=nb.extract(net,raw,fg,base)
        nb.freeze_evidence((a,b,local))
        old=frozen[sid]["trace"]
        # Reproduce actual E2 end-to-end before using its pre-filter set.
        t=dec.DecoderTrace()
        actual=[dec.proposals(dec.pre_calibration(line),a,b,lex,local=local[i],
                 trace=t,phrase_index=i,search_policy=SEARCH_POLICIES["E2"])
                for i,line in enumerate(base["lines"])]
        dec.design(base,a,b,actual,selected,lex,trace=t)
        reproduced=t.to_dict()
        if reproduced!=old:
            raise ValueError("E2 full trace parity failed")
        full=[materialize(dec.pre_calibration(line),p,a,b,local[i],lex,i)
              for i,(line,p) in enumerate(zip(base["lines"],old["phrases"],strict=True))]
        gold_windows,texts=p0.reference_windows(row,snapshot)
        predictions=[PhraseWindow(p["phrase_id"],p["start"],p["end"]) for p in old["phrases"]]
        matches=classify_coverage(gold_windows,predictions).matched_pairs()
        old_score=frozen[sid]["score"]
        for variant,policy in POLICIES.items():
            # F0 and every variant use the identical materialized evidence.
            proposals,filtered=replay_filter(old,full,policy)
            if variant=="F0":
                check_baseline_filter(filtered.to_dict(),old)
                if proposals!=actual:
                    raise ValueError("F0 proposal evidence/ranking differs")
            for mode,cfg in modes.items():
                got=deepcopy(filtered)
                result,matrix=dec.design(base,a,b,proposals,cfg,lex,trace=got)
                trace=got.to_dict()
                if frozen_identity(trace)!=frozen_identity(old):
                    raise ValueError("Candidate set changed")
                scored=score_trace(trace,split="validation",matches=matches,references=texts)
                nb.verify_matches(scored["private"]["phrases"],old_score["private"]["phrases"])
                if variant=="F0" and mode=="selected_none" and scored!=old_score:
                    raise ValueError("F0 oracle parity failed")
                scores[variant][mode][sid]=scored
                parts[variant][mode][sid]=part(result,matrix,ref)
                short[variant][mode].append(short_count(trace["phrases"],scored,variant))
                private[variant][mode][sid]=dict(trace=trace,score=scored)
                if mode=="selected_none":
                    effects[variant].append(filter_effect(old,trace,full,old_score,variant))
        del raw,fg,a,b,local,full
    if seen!=set(lookup) or dict(baseline)!=historical["baseline"]:
        raise ValueError("Validation replay incomplete or baseline differs")
    # Calibrate only after all generations/design decisions have completed.
    # Same per-mode F0 other-song fits and threshold used for every variant.
    models={mode:fold_models(parts["F0"][mode]) for mode in modes}
    result={}
    for variant in POLICIES:
        result[variant]={"filter_effect":merge_effects(effects[variant]),"modes":{}}
        for mode in modes:
            by_song=scores[variant][mode]
            oracle=aggregate_reports(by_song.values(),split="validation")
            cnt=oracle["aggregate"]["counts"]
            nb.require_counts(cnt,nb.FIXED)
            if cnt["generated_min_edits"]!=prior["runs"]["E2"]["oracle"]["aggregate"]["counts"]["generated_min_edits"]:
                raise ValueError("Generated oracle changed across filter replay")
            counts=calibrated_counts(parts[variant][mode],models[mode])
            gates,eligible=ev.eligibility(baseline,counts)
            out=dict(oracle=oracle,counts=counts,metrics=ev.metrics(counts),
                     stable_gates=gates,stable_eligible=eligible,
                     short_incumbent=sum_maps(short[variant][mode]))
            if variant=="F0" and mode=="selected_none":
                verify_selected_counts(counts,lock["selection"]["counts"])
                if oracle["aggregate"]!=prior["runs"]["E2"]["oracle"]["aggregate"]:
                    raise ValueError("F0 aggregate E2 oracle differs")
            result[variant]["modes"][mode]=out
    for variant in list(POLICIES)[1:]:
        for mode in modes:
            out=result[variant]["modes"][mode]
            previous=result["F0"]["modes"][mode]
            old={sid:s["private"]["phrases"] for sid,s in scores["F0"][mode].items()}
            new={sid:s["private"]["phrases"] for sid,s in scores[variant][mode].items()}
            paired,_=nb.paired_summary(old,new,"surviving")
            changes=applied_paired(old,new)
            c,oldc=out["oracle"]["aggregate"]["counts"],previous["oracle"]["aggregate"]["counts"]
            gates=nonregression(previous["counts"],out["counts"])
            out.update(paired_surviving=paired,paired_applied=changes,
                       f0_nonregression=gates,
                       correct_incumbent_harm_nonregression=
                           c["correct_incumbent_harmed_phrases"]<=oldc["correct_incumbent_harmed_phrases"])
        oracle=result[variant]["modes"]["selected_none"]["paired_surviving"]
        active=[result[variant]["modes"][m] for m in modes if m!="selected_none"]
        useful=(oracle["counts"]["net_edits_saved"]>0 or oracle["counts"]["newly_exact"]>oracle["counts"]["lost_exact"])
        safe=all(all(o["f0_nonregression"].values()) and o["correct_incumbent_harm_nonregression"]
                 and o["paired_applied"]["new_damage_to_f0_exact"]==0
                 and o["paired_applied"]["gross_lost"]==0 for o in active)
        benefit=any(o["paired_applied"]["net_edits_saved"]>0 for o in active)
        result[variant]["decision"]=dict(oracle_useful=useful,
            active_nonregression=safe,active_actual_gain=benefit,
            eligible_for_followup=useful and safe and benefit,
            oracle_only=useful and not benefit)
    # Recheck published historical inputs and every source hash before export.
    _,_,_,_,_,_,verified=p0.verify_history(spec)
    nb.verify_phase0(arm,lock,verified)
    load_prior(arm)
    if current!=verified or protocol["source_hashes"]!=source_hashes():
        raise ValueError("Input or source identity changed during replay")
    aggregate=dict(schema_version=1,arm=arm,split="validation",protocol=protocol,
                   baseline_counts=dict(baseline),E2_candidate_and_F0_parity=True,
                   variants=result,test_scored=False,production_changed=False,
                   elapsed_seconds=time.monotonic()-start)
    save_json(aggregate,dest/"aggregate.json")
    save_json(private,dest/"private.json")
    print(json.dumps(dict(arm=arm,E2_candidate_and_F0_parity=True,
                          variants=list(POLICIES),modes=list(modes),test_scored=False)))
    return aggregate


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arm",required=True,choices=tuple(PRIOR))
    args=p.parse_args(argv)
    with ComputeLock():
        torch.set_num_threads(4)
        benchmark(args.arm)


if __name__=="__main__":
    main()
