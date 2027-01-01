"""Issue #45 bounded source expansion feasibility audit (no media or feature creation)."""
import argparse
from collections import Counter
import csv
import json
import math
import os
from pathlib import Path, PureWindowsPath
import subprocess
import unicodedata

from ..checkpoints import sha256
from ..workspace_guard import PROJECT, inside
from . import v4_boundary_labels as audit
from .v4_expanded import verify_feature_index

ARCHIVE=Path("Aegisub Full Project")
OUT=Path("outputs/training-v4/phase3-expansion-audit")
# Historical receipts observed before this audit. No old JSON/CSV is rewritten.
RECEIPTS={
    "outputs/train100-v1/pairs-verified.csv":"a27ce88b91e064de2dbda32d7632f61df49afd0e35103b414b01c4e0711a2b1e",
    "outputs/ass-audit-306/files.csv":"9941ce482a3dfb94d482e91400767ebc3aad302259ce482b122b4c677e3d4b9e",
    "outputs/data-expansion-v1/capacity.json":"7b2af330c7935ed54c1ee70f28f895853f7840483e371af98ddcbd3afb83cbe8",
    "outputs/data-expansion-v2/name_matches.csv":"08f24269afeb42ef6df1ec3e04cc944b2e86818807cb9af0aeeffef775b99bf8",
    "outputs/data-expansion-v2/alias_leads.csv":"b175352a65336318331cc1b4dcbf8ab730b1d8434f7b2f8ee7c32f29fe9aa00c",
    "outputs/data-expansion-v2/header_leads.csv":"3b7bcc5a3a4d412aa733a0b902c739701f01432c17d02dbc9b64def6408d7c52",
    "outputs/data-expansion-v2/name_screen.json":"a6f8f1114c9bdb326b02132b1584ebdf2d71de61fd53698678fc8dbe386e22db",
    "outputs/data-expansion-v2/name_sync_screen.json":"4740c718615c6203329ff833eb66cfecca65ed3b0a41cfc0f80d1013b756859e",
    "outputs/data-expansion-v2/final_acoustic_review.json":"66031b1cb53888a08653e1a4560c0170e5fe198f11d85f212d49cf1aca5e72f8",
    "outputs/data-expansion-v2/ass-not-verified-all.csv":"4e7075598b36565a6e8f0de717d609a8c3668334320b6a79ca1c2126f552e885",
    "outputs/data-expansion-v3/owner-pairs.json":"29694e2ca75cab372d15988c4aa27a59ba6cca969ca0d13904f922ff4eb54dcc",
    "outputs/data-expansion-v3/owner_pair_locations.json":"9a3af50254579903509cbf00119d9373fa3613e32b7f14b174e7380ac40fe0d6",
    "outputs/data-expansion-v3/owner_pair_screen.json":"8399a07c4c90a1b1e91216c0a5a1271a7f22b2939f10ca5cdbbdad8799057f5c",
    "outputs/data-expansion-v3/corpus_summary.json":"6068942ca6923d70644953f8ce4700855ba7e2b8e225b017f581397095c1a5ea",
    "outputs/data-expansion-v3/corpus/lineage.json":"17a364f90d48a2f00951e1e7644706d4f9bd64ffa9e3e7afd203895c5ff95b6c",
    "outputs/data-expansion-v3/corpus/pairs-verified.csv":"2e424599b11ce20e7590517c01bdf40bb6036bb97c36ab5958810aa94cd35e6a",
    "outputs/data-expansion-v3/features-expanded.json":"71b21f3ed0b1f35d392e4d0ed521ecaf20c6530344147cee6f1b25aa5e89ac97",
}
V1=Path("outputs/data-expansion-v1")
V2=Path("outputs/data-expansion-v2")
V3=Path("outputs/data-expansion-v3")
FEATURE_INDEX=V3/"features-expanded.json"
ALLOWED_STATUSES={
    "no_direct_verified_media","timing_mismatch","annotation_insufficient_or_not_screened",
    "duplicate_recording","holdout_group_do_not_train","media_already_represented","not_verified_other",
}


def norm(value):
    return unicodedata.normalize("NFC",str(value)).casefold()


def basename(value):
    return norm(PureWindowsPath(value.replace("/","\\")).name)


def relmedia(value):
    """Check historical relative media key, never resolve or open a G: path."""
    p=PureWindowsPath(value.replace("/","\\"))
    if p.is_absolute() or p.drive or ".." in p.parts or not p.name:
        raise ValueError("Unsafe historical media alias")
    return norm(p.as_posix())


def pairkey(row):
    return basename(row["ass"]),relmedia(row["media"])


def unique(rows,key):
    output={}
    for row in rows:
        ident=key(row)
        if ident in output:
            raise ValueError("Duplicate normalized inventory row")
        output[ident]=row
    return output


def pins():
    for name,expected in RECEIPTS.items():
        if sha256(inside(PROJECT,name))!=expected:
            raise ValueError("Historical receipt changed")


def read_json(path):
    return json.loads(inside(PROJECT,path).read_text(encoding="utf-8-sig"))


def read_csv(path):
    with inside(PROJECT,path).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def archive_names():
    """Current metadata-only archive inventory, no source ASS contents."""
    root=inside(PROJECT,ARCHIVE)
    if not root.is_dir():
        raise ValueError("Source archive directory unavailable")
    files=[]
    for folder,dirs,names in os.walk(root,followlinks=False):
        # Stop rather than follow reparse points outside the allowed source.
        for d in dirs:
            q=Path(folder)/d
            if q.is_symlink() or q.is_junction():
                raise ValueError("Unexpected archive link")
            if not q.resolve().is_relative_to(root):
                raise ValueError("Archive traversal escaped root")
        for name in names:
            p=Path(folder)/name
            if p.suffix.casefold()!=".ass":
                continue
            if p.is_symlink() or not p.resolve().is_relative_to(root) or not p.is_file():
                raise ValueError("Unsafe archive metadata entry")
            files.append(basename(name))
    if len(files)!=len(set(files)):
        raise ValueError("Ambiguous ASS basename aliases")
    return set(files)


def prior_screen(first,second,final):
    """One mutually exclusive final disposition for every prior proposal."""
    a,b,c=(unique(rows,pairkey) for rows in (first,second,final))
    expected={k for k,v in a.items() if v["status"]=="distinct candidate needs independent sync"}
    if set(b)!=expected:
        raise ValueError("Independent sync screen incomplete")
    final_expected={k for k,v in b.items()
                    if v["status"]=="timing candidate passed sync; requires final provenance review"}
    if set(c)!=final_expected:
        raise ValueError("Final acoustic review incomplete")
    result=Counter()
    sync_lags=[]
    min_corr=[]
    spreads=[]
    for key,row in a.items():
        status=row["status"]
        if status=="near-duplicate recording":
            result["near_duplicate_first_screen"]+=1
        elif status=="heldout lyric-group collision":
            result["heldout_collision"]+=1
        elif status=="insufficient exact karaoke annotation":
            result["insufficient_annotation"]+=1
        elif status=="distinct candidate needs independent sync":
            later=b[key]
            status=later["status"]
            if status=="same recording across edit":
                result["duplicate_across_edits"]+=1
            elif status=="same candidate audio":
                result["repeated_candidate_pcm"]+=1
            elif status=="sync review; exclude timing":
                lags=[abs(later[k]["lag_ms"]) for k in ("sync_base","sync_small")]
                if max(lags)<=120:
                    raise ValueError("Unreconciled timing exclusion")
                sync_lags.extend(lags)
                result["timing_outside_gate"]+=1
            elif status=="timing candidate passed sync; requires final provenance review":
                comparisons=c[key]["comparisons"]
                evidence=[]
                for comp in comparisons:
                    windows=comp["windows"]
                    if len(windows)!=5:
                        raise ValueError("Wrong independent acoustic windows")
                    corr=min(w["corr"] for w in windows)
                    offs=[w["offset_s"] for w in windows]
                    spread=max(offs)-min(offs)
                    if corr>.90 and spread<=.02:
                        evidence.append((corr,spread))
                if not evidence:
                    raise ValueError("Duplicate recording not independently supported")
                corr,spread=max(evidence)
                min_corr.append(corr)
                spreads.append(spread)
                result["sync_pass_but_duplicate"]+=1
            else:
                raise ValueError("Unknown historical second-screen status")
        else:
            raise ValueError("Unknown historical first-screen status")
    if sum(result.values())!=len(a):
        raise ValueError("Proposal dispositions do not reconcile")
    return dict(proposals=len(a),dispositions=dict(result),verified_new_pairs=0,
                rejected_detector_abs_lag_max=max(sync_lags,default=None),
                rejected_max_of_two_lag_min=min((max(abs(v[k]["lag_ms"]) for k in ("sync_base","sync_small"))
                    for v in b.values() if v["status"]=="sync review; exclude timing"),default=None),
                final_duplicate_min_corr=min(min_corr,default=None),
                final_duplicate_max_offset_spread_seconds=max(spreads,default=None))


def timing_ok(row):
    """Recheck historical conservative timing screen; never fabricate a shift."""
    try:
        a,b=row["sync_base"],row["sync_small"]
        tracks=row["anchors"]
        numeric=[a["lag_ms"],b["lag_ms"],a["strength"],a["nearby"]]
        numeric.extend(w["lag_ms"] for track in tracks for w in track)
        return (len(tracks)==2 and all(len(track)==3 for track in tracks)
                and all(math.isfinite(v) for v in numeric)
                and abs(a["lag_ms"])<=120 and abs(b["lag_ms"])<=120
                and a["strength"]>=.48 and a["nearby"]>=.42
                and all(abs(w["lag_ms"])<=160 for track in tracks for w in track)
                and row["lines"]>=5 and row["units"]>=75)
    except (KeyError,TypeError,ValueError):
        return False


def owner_reconcile(mapping,locations,screens,staged,old):
    # Owner alias resolutions are historical; no external lookup or new matching.
    requested=unique(mapping,lambda v:basename(v[0]+".ass"))
    located=unique(locations,lambda r:basename(r["ass"]))
    screened=unique(screens,lambda r:basename(r["ass"]))
    if set(requested)!=set(located) or set(located)!=set(screened):
        raise ValueError("Owner alias coverage mismatch")
    groups={str(r["group"]):r["split"] for r in old}
    old_ids={str(r["id"]) for r in old}
    staged_new=unique([r for r in staged if str(r["id"]) not in old_ids],lambda r:basename(r["ass_source"]))
    accepted=set()
    new_groups=set()
    pcm=set()
    counts=Counter()
    maxlag=maxanchor=agree=0
    seconds=0.
    for key,requested_pair in requested.items():
        loc=located[key]
        row=screened[key]
        if (not loc["ass_exists"] or len(loc["matches"])!=1
                or norm(loc["requested_media"])!=norm(requested_pair[1])
                or relmedia(row["media"])!=relmedia(loc["matches"][0])
                or str(loc["group"])!=str(row["group"])):
            raise ValueError("Owner exact alias resolution differs")
        status=row["status"]
        if status=="existing exact media/group; do not add":
            if not loc["existing_refs"]:
                raise ValueError("Missing represented-media/group evidence")
            counts["existing_exact_media_or_group"]+=1
        elif status=="existing train lyric group overlap; exclude duplicate":
            counts["existing_train_lyric_group"]+=1
        elif status=="timing_and_recognition":
            # Bind previously accepted cases to the already staged 108 pool.
            if (not timing_ok(row) or loc["existing_refs"] or key not in staged_new
                    or str(row["group"]) in groups or str(row["group"]) in new_groups
                    or row["pcm_sha256"] in pcm):
                raise ValueError("Owner accepted case not independently verified")
            s=staged_new[key]
            if (str(s["id"])!=str(row["id"]) or str(s["group"])!=str(row["group"])
                    or s["split"]!="train" or s["scope"]!=status
                    or s["wav_sha256"]!=row["sha256"] or s["ass_sha256"]!=row["ass_sha256"]
                    or s["label_sha256"]!=row["label_sha256"]
                    or int(s["lines"])!=row["lines"] or int(s["units"])!=row["units"]
                    or basename(s["amv_basename"])!=basename(row["media"])):
                raise ValueError("Staged owner-accepted byte identity differs")
            if not math.isfinite(row["audio_seconds"]) or row["audio_seconds"]<=0:
                raise ValueError("Invalid recorded duration")
            accepted.add(key)
            new_groups.add(str(row["group"]))
            pcm.add(row["pcm_sha256"])
            counts["verified_timed_in_existing_pool"]+=1
            counts["verified_lines"]+=row["lines"]
            counts["verified_units"]+=row["units"]
            seconds+=row["audio_seconds"]
            a,b=row["sync_base"]["lag_ms"],row["sync_small"]["lag_ms"]
            maxlag=max(maxlag,abs(a),abs(b))
            agree+=int(a==b)
            maxanchor=max(maxanchor,max(abs(w["lag_ms"]) for track in row["anchors"] for w in track))
        else:
            raise ValueError("Unrecognized owner-screen disposition")
    if accepted!=set(staged_new):
        raise ValueError("Existing staged additions not fully reconciled")
    return accepted,dict(owner_aliases=len(requested),resolved=len(located),
                         dispositions={k:counts[k] for k in ("verified_timed_in_existing_pool",
                                       "existing_exact_media_or_group","existing_train_lyric_group")},
                         verified_new_now=0,accepted_groups=len(new_groups),
                         lines=counts["verified_lines"],units=counts["verified_units"],
                         audio_seconds=seconds,max_abs_lag_ms=maxlag,max_abs_anchor_ms=maxanchor,
                         agreeing_detectors=agree)


def remaining_archive(current,old_archive,old,present,unverified,accepted):
    historical=set(unique(old_archive,lambda r:basename(r["filename"])))
    if current!=historical:
        raise ValueError("ASS inventory changed; existing matching conclusions cannot be reused")
    prior=unique(old,lambda r:basename(r["ass_source"]))
    staged=unique(present,lambda r:basename(r["ass_source"]))
    old_unverified=unique(unverified,lambda r:basename(r["ass_file"]))
    if set(prior)|set(old_unverified)!=historical or set(prior)&set(old_unverified):
        raise ValueError("Historical ASS inventory not partitioned")
    if set(staged)!=set(prior)|accepted or set(prior)&accepted or not accepted<=set(old_unverified):
        raise ValueError("Current staged sources not exact historical union")
    private=[]
    counts=Counter()
    for key,row in old_unverified.items():
        if key in accepted:
            continue
        status=row["status"]
        if status not in ALLOWED_STATUSES:
            raise ValueError("Unknown historical unmatched classification")
        counts[status]+=1
        # A historical lead is not independently verified. Do not promote
        # any new aliases or look through the owner's excluded sources.
        private.append(dict(ass_file=row["ass_file"],prior_disposition=status,
                            current_disposition="not_admitted",group_status=row["group_status"]))
    if len(staged)+len(private)!=len(current):
        raise ValueError("Current source counts do not reconcile")
    return dict(archive_total=len(current),archive_names_unchanged=True,
                staged_ass=len(staged),remaining_ass=len(private),
                remaining_prior_reasons=dict(sorted(counts.items())),
                new_source_ass=0,additional_verified_pairs=0),private


def write_json(path,data):
    with path.open("x",encoding="utf-8") as f:
        json.dump(data,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")


def run(out):
    path=inside(PROJECT,out)
    root=inside(PROJECT,OUT)
    if path==root or not path.is_relative_to(root) or path.exists():
        raise ValueError("Use fresh private feasibility audit output")
    pins()
    before=archive_names()
    # Metadata-only lineage verification includes the frozen heldout identity
    # receipts without opening their raw audio, annotations or features.
    rows,weak,pairs,receipt=audit.verify_metadata(audit.CORPUS,audit.PARENT)
    staged=read_csv(audit.CORPUS/"pairs-verified.csv")
    old=read_csv(audit.LEGACY_CORPUS/"pairs-verified.csv")
    if len(staged)!=132 or len(old)!=124:
        raise ValueError("Unexpected verified pair inventory size")
    capacity=read_json(V1/"capacity.json")
    if (capacity["workspace_ass"]!=306 or capacity["source_media_names"]!=668
            or capacity["current_train"]!=100 or capacity["holdout_groups"]!=24):
        raise ValueError("Historical source inventory totals changed")
    prior=prior_screen(read_json(V2/"name_screen.json"),read_json(V2/"name_sync_screen.json"),
                       read_json(V2/"final_acoustic_review.json"))
    accepted,owner=owner_reconcile(read_json(V3/"owner-pairs.json"),
                       read_json(V3/"owner_pair_locations.json"),read_json(V3/"owner_pair_screen.json"),
                       staged,old)
    inventory,private=remaining_archive(before,read_csv("outputs/ass-audit-306/files.csv"),
                            old,staged,read_csv(V2/"ass-not-verified-all.csv"),accepted)
    if (prior["proposals"]!=27 or owner["owner_aliases"]!=11
            or inventory["archive_total"]!=306 or len(accepted)!=8
            or receipt["train_pairs"]!=108 or receipt["train_groups"]!=104):
        raise ValueError("Unexpected measured inventory totals")
    # Existing verifier checks actual non-test feature bytes and finite shape;
    # no optimiser, raw heldout source, test features, copy, or extraction.
    feature_sha=verify_feature_index(rows,weak,FEATURE_INDEX)
    if feature_sha!=RECEIPTS[FEATURE_INDEX.as_posix()]:
        raise ValueError("Feature receipt digest changed")
    feature_rows=read_json(FEATURE_INDEX)
    if len(feature_rows)!=120:
        raise ValueError("Unexpected verified non-test feature count")
    if archive_names()!=before:
        raise ValueError("Source archive changed during metadata audit")
    pins()
    result=dict(schema_version=1,commit=subprocess.check_output(["git","rev-parse","HEAD"],
                    cwd=PROJECT,text=True).strip(),source_sha256=sha256(Path(__file__)),
                input_receipt_sha256=RECEIPTS,inventory=inventory,
                historical_media_inventory=dict(distinct_basenames=capacity["source_media_names"],
                    current_media_rescanned=False,missing_referenced_ass=sum(
                        not v["source_present"] for v in capacity["missing_source_ass"])),
                historical_proposal_screen=prior,owner_alias_screen=owner,
                existing_corpus=receipt,verified_non_test_feature_rows=len(feature_rows),
                new_verified_train_pairs=0,target_minimum=151,pairs_short_of_target=151-receipt["train_pairs"],
                target_met=False,ready_for_matched_corpus_comparison=False,
                raw_heldout_opened=False,test_features_read=False,external_media_rescanned=False,
                source_material_copied=False,features_created=False,training_started=False,
                scope="read-only inventory and historical disposition reconciliation")
    path.mkdir(parents=True,exist_ok=False)
    write_json(path/"aggregate.json",result)
    write_json(path/"private-mapping.json",private)
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=OUT/"run1")
    args=parser.parse_args(argv)
    try:
        result=run(args.out)
    except Exception as exc:
        raise SystemExit("Expansion feasibility audit failed: "+type(exc).__name__) from None
    print(json.dumps(dict(archive=result["inventory"]["archive_total"],
                          remaining=result["inventory"]["remaining_ass"],
                          train=result["existing_corpus"]["train_pairs"],
                          verified_new=result["new_verified_train_pairs"],
                          target_gap=result["pairs_short_of_target"],ready=False),
                     sort_keys=True))


if __name__=="__main__":
    main()
