"""Training-only audit of verified ASS display and timed-lyric boundary proxies."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import wave

from ..ass import read_time
from ..checkpoints import sha256
from ..v2.dataset import KARAOKE
from ..v2.units import latin
from ..workspace_guard import PROJECT, inside

SCHEMA = 1
EXPECTED = (108, 104, 107, 1)
OUTPUT_ROOT = Path("outputs/training-v4/phase2-boundary-audit/labels")
CORPUS = Path("outputs/data-expansion-v3/corpus")
PARENT = Path("outputs/singing-v3/ctc.pt")
LEGACY_CORPUS = Path("outputs/train100-v1")
# Canonical hash of the already-approved expanded lineage receipt (aggregate).
EXPECTED_LINEAGE = "9d66ec061bf839ced46d89398677bf6f1f2b44966749718837b54a74044e441a"
# Same indexed-event override syntax as v2.fresh_holdout.parse_audited_ass.
INDEXED_TAG = re.compile(r"\{\\[kK](?:f|o)?(\d+)[^{}]*\}")
OVERRIDE = re.compile(r"\{[^{}]*\}")


def canonical_bytes(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canonical_bytes(obj)).hexdigest()


def _split_guard(split):
    if split != "train":
        raise ValueError("Boundary label audit accepts train only")


def verify_partition(rows, weak, snapshot, lineage, recorded):
    """Pure metadata guard; must precede train extraction."""
    if lineage != recorded:
        raise ValueError("Expanded lineage receipt changed")
    if lineage.get("expanded_snapshot") != snapshot:
        raise ValueError("Expanded snapshot mismatch")
    old = lineage["legacy_snapshot"]["splits"]
    current = snapshot["splits"]
    if any(current[s] != old[s] or len(current[s]) != 12 for s in ("validation", "test")):
        raise ValueError("Frozen holdout identities changed")
    expected = {str(r["id"]): (r["split"], str(r["group"]), r["audio"])
                for s in ("train", "validation", "test") for r in
                (dict(x, split=s) for x in current[s])}
    if len(expected) != sum(map(len,current.values())):
        raise ValueError("Duplicate snapshot ID")
    actual = {}
    for r in rows:
        key = str(r["id"])
        if key in actual:
            raise ValueError("Duplicate pair ID")
        actual[key] = (r["split"],str(r["group"]),r["sha256"])
    if actual != expected:
        raise ValueError("Expanded rows do not match snapshot")
    groups, hashes = {}, set()
    for sid, (split, group, audio) in actual.items():
        if not group or groups.setdefault(group, split) != split or audio in hashes:
            raise ValueError("Cross-split identity or group conflict")
        hashes.add(audio)
    for r in weak:
        if (r["split"] != "train" or r["scope"] != "recognition_only" or
                str(r["id"]) in actual or not str(r["group"]) or
                groups.setdefault(str(r["group"]), "train") != "train" or r["sha256"] in hashes):
            raise ValueError("Weak pair identity or group conflict")
        hashes.add(r["sha256"])
        actual[str(r["id"])] = ("train",str(r["group"]),r["sha256"])
    timed = sum(r["split"] == "train" for r in rows)
    count = (timed+len(weak), sum(s=="train" for s in groups.values()), timed, len(weak))
    if count != EXPECTED:
        raise ValueError("Expanded training pool count drift")
    return dict(train_pairs=count[0], train_groups=count[1], timing_pairs=count[2],
                recognition_only_pairs=count[3], validation_pairs=12, test_pairs=12,
                holdout_identity_sha256=digest({s:current[s] for s in ("validation","test")}),
                lineage_sha256=lineage["lineage_sha256"])


def _event_rows(text):
    # Scan only ASS event rows; comments may be the original karaoke layer.
    for n, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        kind, sep, body = line.partition(":")
        if sep and kind.casefold() in ("dialogue", "comment", "picture", "sound", "movie", "command"):
            yield n, kind.casefold(), body.split(",", 9)


def _parse_event(n, kind, fields, audio_cs):
    row = dict(source_line=n, kind=kind, layer=None, style=None, actor=None, effect=None,
               event_start_cs=None,event_end_cs=None,event_duration_cs=None,
               tag_sum_cs=None, tag_end_cs=None, tag_offset_cs=None,
               first_text_cs=None,last_text_cs=None,text_duration_cs=None,
               leading_nontext_cs=None,trailing_nontext_cs=None, units=[], flags=[],
               parse_error=None)
    if kind not in ("dialogue","comment"):
        row["parse_error"]="unsupported_event_kind"
        return row
    if len(fields) != 10:
        row["parse_error"]="malformed_event"
        return row
    layer,start,end,style,actor,_,_,_,effect,text = fields
    row.update(style=style.strip(), actor=actor.strip(), effect=effect.strip())
    if row["effect"]:
        row["flags"].append("effect_field")
    try:
        row["layer"]=int(layer.strip())
        if row["layer"] < 0 or not row["style"]:
            raise ValueError
        a,b=read_time(start),read_time(end)
    except (ValueError, TypeError):
        row["parse_error"]="malformed_event"
        return row
    row.update(event_start_cs=a,event_end_cs=b,event_duration_cs=b-a)
    if b<=a:
        row["parse_error"]="nonpositive_event_duration"
        return row
    if a<0 or b>audio_cs:
        row["parse_error"]="out_of_audio"
        return row

    body=text.strip()
    matches=list(KARAOKE.finditer(body))
    if matches and "".join(m[0] for m in matches)==body:
        parts=[(int(m[1]), m[2].strip()) for m in matches]
        row["flags"].append("clean_karaoke_tags")
    else:
        parts_raw=INDEXED_TAG.split(body)
        if len(parts_raw)<3:
            row["parse_error"]="missing_karaoke_tags"
            return row
        if parts_raw[0].strip():
            row["parse_error"]="unsupported_karaoke_tags"
            return row
        parts=[(int(d),OVERRIDE.sub("",tx).strip())
               for d,tx in zip(parts_raw[1::2],parts_raw[2::2])]
        row["flags"].append("indexed_override_tags")
    cur=a
    for d,label in parts:
        if label and (not d or "\\" in label or "{" in label or "}" in label or not latin(label)):
            row["parse_error"]="invalid_text_unit"
            return row
        row["units"].append(dict(start_cs=cur,end_cs=cur+d,
                                 kind="text" if label else "gap" if d else "zero",label=label))
        cur+=d
    row.update(tag_sum_cs=cur-a,tag_end_cs=cur,tag_offset_cs=cur-b)
    row["flags"].append("display_tag_exact" if cur==b else "display_tag_mismatch")
    if cur>audio_cs:
        row["parse_error"]="out_of_audio"
        return row
    sung=[u for u in row["units"] if u["kind"]=="text"]
    if not sung:
        row["parse_error"]="no_timed_lyric_text"
        return row
    fst,last=sung[0]["start_cs"],sung[-1]["end_cs"]
    row.update(first_text_cs=fst,last_text_cs=last,text_duration_cs=last-fst,
               leading_nontext_cs=fst-a,trailing_nontext_cs=cur-last)
    if fst>a: row["flags"].append("leading_nontext")
    if last<cur: row["flags"].append("trailing_nontext")
    if any(u["kind"]=="gap" and fst<u["start_cs"]<last for u in row["units"]):
        row["flags"].append("internal_nontext")
    if any(u["end_cs"]-u["start_cs"]>=100 for u in sung): row["flags"].append("sustained_unit")
    if any(u["end_cs"]-u["start_cs"]<=10 for u in sung): row["flags"].append("rapid_unit")
    return row


def _signature(units):
    return tuple((u["kind"],u["start_cs"],u["end_cs"],latin(u["label"]) if u["kind"]=="text" else "")
                 for u in units)


def _track(row):
    return row["kind"],row["style"],row["layer"]


def _same_song_id(a,b):
    # v2.network.labels historically validates numeric song IDs with int().
    # Preserve metadata IDs and accept only digit-only aliases (leading zeros)
    # in the already hash-bound label rows, never for split/group identities.
    a,b=str(a),str(b)
    return a==b or (re.fullmatch(r"[0-9]+",a) is not None and
                    re.fullmatch(r"[0-9]+",b) is not None and int(a)==int(b))


def audit_pair(*, split, pair_id, group, scope, source_sha256, ass_text, audio_cs, staged_labels):
    """Return one private row per raw input event, bound only to verified train labels."""
    _split_guard(split)
    if scope not in ("timing_and_recognition","recognition_only"):
        raise ValueError("Unknown supervision scope")
    if type(audio_cs) is not int or audio_cs <= 0:
        raise ValueError("Invalid audio duration")
    if scope=="recognition_only" and staged_labels:
        raise ValueError("Recognition-only cannot supply boundary labels")
    events=[]
    for n,kind,fields in _event_rows(ass_text):
        if scope=="recognition_only":
            events.append(dict(source_line=n,kind=kind,flags=[],units=[]))
        else:
            events.append(_parse_event(n,kind,fields,audio_cs))
    by_line={r["source_line"]:r for r in events}
    bound=defaultdict(list)
    ambiguous=set()
    unmatched=0
    # Explicit source indices are authoritative and cannot be silently remapped.
    pending=[]
    numeric_alias_rows=0
    for i,label in enumerate(staged_labels):
        if (not _same_song_id(label["song_id"],pair_id) or str(label["group"])!=str(group)
                or label["split"]!="train"):
            raise ValueError("Staged label split or pair identity mismatch")
        numeric_alias_rows+=int(str(label['song_id'])!=str(pair_id))
        if "ass_line" not in label:
            pending.append((i,label))
            continue
        n=label["ass_line"]
        if type(n) is not int or n not in by_line:
            unmatched+=1
        else:
            bound[n].append((i,label))
    # Older unindexed rows require exact raw karaoke unit identity. Existing
    # indexed track choices narrow ambiguity, not candidate-text similarity.
    selected_tracks={_track(by_line[n]) for n in bound}
    for i,label in pending:
        signature=_signature(label["units"])
        hits=[r for r in events if not r["parse_error"] and
              r["event_start_cs"]==label["start_cs"] and r["tag_end_cs"]==label["end_cs"] and
              _signature(r["units"])==signature]
        if selected_tracks:
            hits=[r for r in hits if _track(r) in selected_tracks]
        if len(hits)==1:
            bound[hits[0]["source_line"]].append((i,label))
        else:
            unmatched+=1
            ambiguous.update(r["source_line"] for r in hits)
    selected_tracks={_track(by_line[n]) for n in bound}
    # Exact duplicated events never become duplicate labels. A unique staged
    # binding is retained; unindexed conflicts stay quarantined.
    fingerprints=defaultdict(list)
    for row in events:
        if scope!="recognition_only" and not row["parse_error"]:
            fingerprints[(row["event_start_cs"],row["event_end_cs"],_signature(row["units"]))].append(row["source_line"])
    duplicate=set()
    for ids in fingerprints.values():
        if len(ids)>1:
            authorized=[n for n in ids if n in bound]
            if len(authorized)==1:
                duplicate.update(n for n in ids if n!=authorized[0])
            elif len(authorized)>1:
                ambiguous.update(authorized)
                duplicate.update(n for n in ids if n not in authorized)
            # If none is authorized, no event can enter supervision.
    kept=[]
    for row in events:
        n=row["source_line"]
        row.update(event_key=f"{pair_id}:{n}",pair_id=str(pair_id),recording_group=str(group),
                   split=split,source_sha256=source_sha256,staged_label_indices=[i for i,_ in bound[n]],
                   start_eligible=False,end_eligible=False,gap_eligible=False,
                   previous_event_key=None,display_gap_cs=None,lyric_gap_cs=None,
                   display_overlap_cs=None,lyric_overlap_cs=None)
        if scope=="recognition_only":
            disposition,reason="excluded","recognition_only_pair"
        elif row["parse_error"]=="unsupported_event_kind" and not bound[n]:
            disposition,reason="excluded","unsupported_event_kind"
        elif n in ambiguous or len(bound[n])>1:
            disposition,reason="quarantined","ambiguous_source_event"
        elif n in duplicate:
            disposition,reason="quarantined","duplicate_source_event"
        elif not bound[n]:
            if _track(row) in selected_tracks:
                disposition,reason=("quarantined",row["parse_error"]) if row["parse_error"] else ("excluded","not_in_verified_labels")
            elif row["parse_error"]=="malformed_event":
                disposition,reason="quarantined","malformed_event"
            else:
                disposition,reason="excluded","nonselected_event_track"
        elif row["parse_error"]:
            disposition,reason="quarantined",row["parse_error"]
        else:
            _,label=bound[n][0]
            if (row["event_start_cs"]!=label["start_cs"] or row["tag_end_cs"]!=label["end_cs"] or
                    _signature(row["units"])!=_signature(label["units"])):
                disposition,reason="quarantined","verified_label_differs_from_source"
            else:
                disposition,reason="retained","verified_lyric_event"
                row["start_eligible"]=row["end_eligible"]=True
                kept.append(row)
        row.update(disposition=disposition,primary_reason=reason)
        if disposition!="retained":
            # No excluded event contributes units to the label manifest.
            row["units"]=[]
        row.pop("parse_error",None)
    # Display order is deterministic even for equal starts. Keep signed gaps,
    # not clamped intervals. A negative gap is evidence of overlap, not repair.
    kept.sort(key=lambda r:(r["event_start_cs"],r["source_line"]))
    texts=Counter("".join(latin(u["label"]) for u in r["units"] if u["kind"]=="text") for r in kept)
    for i,row in enumerate(kept):
        txt="".join(latin(u["label"]) for u in row["units"] if u["kind"]=="text")
        if texts[txt]>1: row["flags"].append("repeated_lyric_text")
        if i:
            prev=kept[i-1]
            dg=row["event_start_cs"]-prev["event_end_cs"]
            lg=row["first_text_cs"]-prev["last_text_cs"]
            row.update(previous_event_key=prev["event_key"],display_gap_cs=dg,lyric_gap_cs=lg,
                       display_overlap_cs=max(0,-dg),lyric_overlap_cs=max(0,-lg))
            if dg<0: row["flags"].append("display_overlap")
            if lg<0: row["flags"].append("lyric_overlap")
            if dg==0: row["flags"].append("touching_display")
            if 0<=lg<=20: row["flags"].append("rapid_transition")
            if lg>=200: row["flags"].append("long_annotated_pause")
            # Do not infer missing silence across excluded/ambiguous events
            # from the verified lyric track, even if the retained events touch.
            blocked=any(r["disposition"]!="retained" and _track(r) in selected_tracks and
                        r.get("event_start_cs") is not None and
                        prev["event_start_cs"]<=r["event_start_cs"]<=row["event_start_cs"]
                        for r in events)
            active=any(other is not row and other is not prev and
                       other["first_text_cs"]<row["first_text_cs"] and
                       other["last_text_cs"]>prev["last_text_cs"] for other in kept)
            row["gap_eligible"]=lg>=0 and dg>=0 and not blocked and not active
            if active: row["flags"].append("gap_crosses_other_lyric_event")
            if blocked: row["flags"].append("intervening_unretained_lyric_event")
        if any(other is not row and
               other["event_start_cs"] < row["event_end_cs"] and row["event_start_cs"] < other["event_end_cs"]
               for other in kept):
            row["flags"].append("overlapping_display_event")
        if any(other is not row and
               other["first_text_cs"] < row["last_text_cs"] and row["first_text_cs"] < other["last_text_cs"]
               for other in kept):
            row["flags"].append("possible_overlapping_vocals")
    for row in events:
        row["flags"]=sorted(set(row["flags"]))
    retained_labels=sum(len(r["staged_label_indices"]) for r in kept)
    return dict(pair_id=str(pair_id),recording_group=str(group),split=split,scope=scope,
                source_sha256=source_sha256,audio_duration_cs=audio_cs,
                staged_label_rows=len(staged_labels),numeric_id_alias_rows=numeric_alias_rows,retained_label_rows=retained_labels,
                unbound_staged_label_rows=unmatched,quarantined_staged_label_rows=len(staged_labels)-retained_labels-unmatched,events=events)


def _distribution(values):
    if not values:
        return dict(count=0, median=None,p90=None,p95=None)
    values=sorted(values)
    n=len(values)
    return dict(count=n,median=statistics.median(values),p90=values[math.ceil(n*.9)-1],
                p95=values[math.ceil(n*.95)-1])


def summarize(pairs):
    """No raw text, event/pair/group identifiers or individual timing records."""
    counts=Counter()
    flags=Counter()
    retained_flags=Counter()
    reasons=Counter()
    by_scope=Counter()
    by_group=defaultdict(Counter)
    per_pair=[]
    durations=defaultdict(list)
    for pair in pairs:
        _split_guard(pair["split"])
        by_scope[pair["scope"]]+=1
        local=Counter(events=len(pair["events"]),staged_labels=pair["staged_label_rows"],numeric_id_alias_rows=pair["numeric_id_alias_rows"],
                      retained_labels=pair["retained_label_rows"],unbound_staged_labels=pair["unbound_staged_label_rows"],quarantined_staged_labels=pair["quarantined_staged_label_rows"])
        for r in pair["events"]:
            local[r["disposition"]]+=1
            reasons[r["primary_reason"]]+=1
            flags.update(r["flags"])
            for key in ("start","end","gap"):
                local[key+"_eligible"]+=int(r[key+"_eligible"])
            if r["disposition"]!="retained":
                continue
            retained_flags.update(r['flags'])
            for key in ("event_duration_cs","text_duration_cs","leading_nontext_cs","trailing_nontext_cs",
                        "tag_offset_cs","display_gap_cs","lyric_gap_cs","display_overlap_cs","lyric_overlap_cs"):
                if r[key] is not None: durations[key].append(r[key])
            durations["start_offset_cs"].append(r["first_text_cs"]-r["event_start_cs"])
            durations["end_offset_cs"].append(r["last_text_cs"]-r["event_end_cs"])
            if r["lyric_gap_cs"] is not None and r["lyric_gap_cs"]>0:
                durations["positive_lyric_pause_cs"].append(r["lyric_gap_cs"])
        if local["events"] != sum(local[k] for k in ("retained","excluded","quarantined")):
            raise ValueError("Event disposition counts do not reconcile")
        if local["staged_labels"]!=sum(local[k] for k in ("retained_labels","unbound_staged_labels","quarantined_staged_labels")):
            raise ValueError("Staged label counts do not reconcile")
        counts.update(local)
        per_pair.append(dict(pair_id=pair["pair_id"],recording_group=pair["recording_group"],
                             scope=pair["scope"],counts=dict(local)))
        by_group[pair["recording_group"]].update(local)
    all_keys=("event_duration_cs","text_duration_cs","leading_nontext_cs","trailing_nontext_cs",
              "tag_offset_cs","display_gap_cs","lyric_gap_cs","display_overlap_cs","lyric_overlap_cs",
              "start_offset_cs","end_offset_cs","positive_lyric_pause_cs")
    aggregate=dict(pair_count=len(pairs),group_count=len(by_group),scope_counts=dict(by_scope),
                   pairs_with_retained=sum(p["counts"].get("retained",0)>0 for p in per_pair),
                   pairs_without_retained=sum(p["counts"].get("retained",0)==0 for p in per_pair),
                   groups_with_retained=sum(p["retained"]>0 for p in by_group.values()),
                   groups_without_retained=sum(p["retained"]==0 for p in by_group.values()),
                   event_counts={k:counts[k] for k in ("events","retained","excluded","quarantined","start_eligible",
                       "end_eligible","gap_eligible","staged_labels","numeric_id_alias_rows","retained_labels","unbound_staged_labels","quarantined_staged_labels")},
                   primary_reasons=dict(sorted(reasons.items())),flags=dict(sorted(flags.items())),retained_flags=dict(sorted(retained_flags.items())),
                   distributions_cs={k:_distribution(durations[k]) for k in all_keys},
                   acoustic_onset_accuracy=None)
    return aggregate,per_pair,[dict(recording_group=k,counts=dict(v)) for k,v in sorted(by_group.items())]


def build_manifest(pairs, receipt):
    pairs=sorted(pairs,key=lambda p:p["pair_id"])
    if len({p["pair_id"] for p in pairs})!=len(pairs):
        raise ValueError("Duplicate audited pair")
    aggregate,per_pair,per_group=summarize(pairs)
    manifest=dict(schema_version=SCHEMA,split="train",receipt=receipt,
                  pairs=pairs,by_pair=per_pair,by_group=per_group,aggregate=aggregate)
    return manifest,digest(manifest)


def _audio_cs(path):
    with wave.open(str(path),"rb") as f:
        if f.getparams()[:3] != (1,2,16000) or f.getcomptype()!="NONE":
            raise ValueError("Unexpected audio clock")
        return f.getnframes()//160  # complete 10 ms intervals only



def _read_json_receipt(path, expected_hash=None):
    raw=inside(PROJECT,path).read_bytes()
    if expected_hash is not None and hashlib.sha256(raw).hexdigest()!=expected_hash:
        raise ValueError("Corpus metadata receipt changed")
    return json.loads(raw.decode("utf-8-sig"))


def _metadata_rows(root, snapshot, *, weak_hash=None, pair_hash=None, legacy=False):
    # Metadata receipts only. Do not resolve/open WAV/ASS/label paths here.
    rows=_read_json_receipt(root/"dataset-timing/manifest.json",snapshot["manifest_sha256"])
    weak=_read_json_receipt(root/"recognition-only/manifest.json",weak_hash)
    if legacy: weak=[weak]
    raw=inside(PROJECT,root/"pairs-verified.csv").read_bytes()
    if pair_hash is not None and hashlib.sha256(raw).hexdigest()!=pair_hash:
        raise ValueError("Pair index receipt changed")
    import io
    pair_rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    pairs={r["id"]:r for r in pair_rows}
    if len(pairs)!=len(pair_rows) or len(pairs)!=len(rows)+len(weak):
        raise ValueError("Duplicate or incomplete pair metadata")
    snapshots={(str(r["id"]),s):r for s in ("train","validation","test")
               for r in snapshot["splits"][s]}
    if len(snapshots)!=len(rows):
        raise ValueError("Snapshot metadata count changed")
    identities={}
    for row in [*rows,*weak]:
        sid=str(row["id"])
        if sid in identities or sid not in pairs:
            raise ValueError("Duplicate or unknown pair receipt ID")
        pair=pairs[sid]
        w=row in weak
        source=dict(id=sid,group=str(row["group"]),split=row["split"],scope=pair["scope"],
                    audio=row["sha256"],labels=pair["label_sha256"],ass=pair["ass_sha256"],
                    media=row["media"],seconds=float(row["audio_seconds"]))
        if (any(str(pair[k])!=str(row[k]) for k in ("id","group","split")) or
                pair["scope"]!=("recognition_only" if w else "timing_and_recognition") or
                pair["wav_sha256"]!=source["audio"] or pair["amv_basename"]!=source["media"] or
                (row.get("ass_sha256") and row["ass_sha256"]!=source["ass"])):
            raise ValueError("Pair identity metadata mismatch")
        if w:
            if row["split"]!="train" or row["scope"]!="recognition_only" or row["transcript_sha256"]!=source["labels"]:
                raise ValueError("Weak pair identity mismatch")
        elif snapshots.get((sid,row["split"]))!=dict(id=sid,group=source["group"],audio=source["audio"],labels=source["labels"]):
            raise ValueError("Timing identity metadata mismatch")
        identities[sid]=source
    return rows,weak,pairs,identities


def verify_metadata(root, parent):
    """Check immutable receipts only for heldouts; never open their source files."""
    root=inside(PROJECT,root)
    old_root=inside(PROJECT,LEGACY_CORPUS)
    recorded=_read_json_receipt(root/"lineage.json")
    if (recorded.get("lineage_sha256")!=EXPECTED_LINEAGE or
        digest({k:v for k,v in recorded.items() if k!="lineage_sha256"})!=EXPECTED_LINEAGE or
        sha256(parent)!=recorded["parent_sha256"]):
        raise ValueError("Approved lineage receipt or parent changed")
    rows,weak,pairs,current=_metadata_rows(root,recorded["expanded_snapshot"],
                       weak_hash=recorded["weak_manifest_sha256"],pair_hash=recorded["pair_index_sha256"])
    _,_,_,legacy=_metadata_rows(old_root,recorded["legacy_snapshot"],legacy=True)
    if (digest(current)!=recorded["expanded_sources_sha256"] or
            digest(legacy)!=recorded["legacy_sources_sha256"] or
            any(current.get(sid)!=item for sid,item in legacy.items())):
        raise ValueError("Expanded or legacy source metadata changed")
    receipt=verify_partition(rows,weak,recorded["expanded_snapshot"],recorded,recorded)
    return rows,weak,pairs,receipt


def verify_train_files(train_rows, pair_index):
    """Verify actual TRAIN bytes before any source event/label extraction."""
    inputs=[]
    for row in train_rows:
        _split_guard(row["split"])
        pair=pair_index[str(row["id"])]
        source=inside(PROJECT,pair["ass_source"])
        label_path=inside(PROJECT,pair["label_file"])
        wav=inside(PROJECT,pair["wav"])
        for path,key in ((source,"ass_sha256"),(label_path,"label_sha256"),(wav,"wav_sha256")):
            if sha256(path)!=pair[key]:
                raise ValueError("Verified train source changed")
        audio_cs=_audio_cs(wav)
        if abs(audio_cs/100-float(row["audio_seconds"]))>.02:
            raise ValueError("Verified train duration changed")
        inputs.append((row,pair,source,label_path,audio_cs))
    return inputs


def collect_audit(root, parent):
    """Verify staged corpus, then extract only training ASS sources and labels."""
    root=inside(PROJECT,root)
    parent=inside(PROJECT,parent)
    if not root.is_relative_to(inside(PROJECT,"outputs")):
        raise ValueError("Expected staged corpus")
    rows,weak,pair_index,receipt=verify_metadata(root,parent)
    inputs=verify_train_files([r for r in rows if r["split"]=="train"]+weak,pair_index)
    audited=[]
    for row,pair,source,label_path,audio_cs in inputs:
        raw=source.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=pair["ass_sha256"]:
            raise ValueError("Source changed after verification")
        if pair["scope"]=="timing_and_recognition":
            label_raw=label_path.read_bytes()
            if hashlib.sha256(label_raw).hexdigest()!=pair["label_sha256"]:
                raise ValueError("Staged labels changed after verification")
            staged=[json.loads(s) for s in label_raw.decode("utf-8-sig").splitlines() if s.strip()]
            if len(staged)!=int(pair["lines"]):
                raise ValueError("Staged label count changed")
        else:
            staged=[]
        audited.append(audit_pair(split="train",pair_id=row["id"],group=row["group"],
                         scope=pair["scope"],source_sha256=pair["ass_sha256"],
                         ass_text=raw.decode("utf-8-sig"),audio_cs=audio_cs,staged_labels=staged))
    manifest,checksum=build_manifest(audited,receipt)
    if (manifest["aggregate"]["pair_count"],manifest["aggregate"]["group_count"])!=EXPECTED[:2]:
        raise ValueError("Audit pair counts changed")
    return manifest,checksum,receipt


def run(root,parent,out,*,verify_repeat=False):
    out=inside(PROJECT,out)
    base=inside(PROJECT,OUTPUT_ROOT)
    if out==base or not out.is_relative_to(base):
        raise ValueError("Choose a private labels output child")
    if out.exists()!=verify_repeat:
        raise ValueError("Expected existing audit for repeat verify or fresh child for extraction")
    manifest,checksum,receipt=collect_audit(root,parent)
    if verify_repeat:
        original=_read_json_receipt(out/"summary.json")
        file_digest=sha256(inside(PROJECT,out/"manifest.json"))
        if file_digest!=checksum or original["manifest_sha256"]!=checksum:
            raise ValueError("Repeated canonical manifest digest differs")
        return dict(schema_version=SCHEMA,split="train",repeat_verified=True,
                    manifest_sha256=checksum,**receipt)
    out.mkdir(parents=True,exist_ok=False)
    with (out/"manifest.json").open("xb") as f: f.write(canonical_bytes(manifest))
    summary=dict(schema_version=SCHEMA,manifest_sha256=checksum,receipt=receipt,**manifest["aggregate"])
    with (out/"summary.json").open("x",encoding="utf-8") as f:
        json.dump(summary,f,indent=2,sort_keys=True,allow_nan=False)
    with (out/"counts.csv").open("x",encoding="utf-8",newline="") as f:
        writer=csv.writer(f);writer.writerow(["metric","count"])
        writer.writerows(sorted(summary["event_counts"].items()))
        writer.writerows(("reason:"+k,v) for k,v in sorted(summary["primary_reasons"].items()))
        writer.writerows(("flag:"+k,v) for k,v in sorted(summary["flags"].items()))
        writer.writerows(("retained_flag:"+k,v) for k,v in sorted(summary["retained_flags"].items()))
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=CORPUS)
    parser.add_argument("--parent",type=Path,default=PARENT)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument('--verify-repeat',action='store_true')
    args=parser.parse_args()
    try:
        report=run(args.root,args.parent,args.out,verify_repeat=args.verify_repeat)
    except Exception as exc:
        # No private filenames, IDs, text or timelines in stdout/stderr.
        raise SystemExit("Boundary label audit failed: "+type(exc).__name__) from None
    print(json.dumps(report,sort_keys=True,allow_nan=False))


if __name__=="__main__":
    main()
