"""Keep a new blind karaoke holdout separate from all previously seen groups.

Audit only local metadata and source ASS. Imported recordings must already be
inside the workspace. No model inference, training, or external lookup is
performed here. A candidate is not a verified pair until its audio version and
synchronization have been independently listened to.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import tempfile
import subprocess
import wave
from collections import Counter, defaultdict
from pathlib import Path

from ..ass import read_time
from .units import latin

WORKSPACE = Path(__file__).resolve().parents[2]
OUT = Path("outputs/priority-v1/holdout")
ASS_DIR = Path("Aegisub Full Project")
SKIP_DIRS = ("stabilization-clean-venv", "chrome", ".venv", ".tools", ".git", "tmp", "__pycache__")
MEDIA_SUFFIXES = {".wav", ".mp3", ".mp4", ".mov", ".wmv", ".mkv", ".flac", ".ogg",
                  ".m4a", ".avi", ".webm", ".aac", ".m4v"}
MIN_LINES = 18
MIN_UNITS = 300
MIN_COVERAGE = .52


def local_path(root: Path, value, *, must_exist=False) -> Path:
    """Reject escaping paths (including junction/symlink resolution)."""
    root = root.resolve(strict=True)
    p = Path(value)
    resolved = (root / p if not p.is_absolute() else p).resolve(strict=must_exist)
    if not resolved.is_relative_to(root):
        raise ValueError("Path outside workspace")
    return resolved


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_csv(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def local_files(root: Path, directory: Path, suffixes, *, skip=()):
    """Traverse project data without following links or dependency caches."""
    start = local_path(root, directory)
    if not start.is_dir():
        return
    for folder, dirs, files in os.walk(start, followlinks=False):
        base = Path(folder)
        dirs[:] = [d for d in dirs if d not in skip
                   and not (base / d).is_symlink() and not (base / d).is_junction()
                   and (base / d).resolve().is_relative_to(root)]
        for name in files:
            p = base / name
            if p.suffix.casefold() in suffixes and not p.is_symlink() and p.resolve().is_relative_to(root):
                yield p


def checkpoint_history(root):
    """Audit only project checkpoints, including completed backend jobs."""
    import torch
    candidates = []
    for directory in ("models", "outputs", "dataset"):
        candidates.extend(local_files(root, Path(directory), {".pt"}, skip=SKIP_DIRS))
    groups, audio = set(), set()
    entries = []
    for p in sorted(candidates):
        try:
            meta = torch.load(p, map_location="cpu", weights_only=True)
        except Exception as exc:
            raise ValueError(f"Cannot safely audit checkpoint: {p.relative_to(root)}") from exc
        if not isinstance(meta, dict) or not ("groups" in meta or "provenance" in meta):
            raise ValueError(f"Checkpoint has no group provenance: {p.relative_to(root)}")
        these_groups = {str(x) for x in meta.get("groups", [])}
        these_hashes = {str(x) for x in meta.get("used", [])}
        splits = meta.get("provenance", {}).get("splits", {})
        for entries0 in splits.values():
            these_groups |= {str(x["group"]) for x in entries0}
            these_hashes |= {x["audio"] for x in entries0}
        entries.append({"file": p.relative_to(root).as_posix(), "sha256": digest(p),
                        "known_groups": len(these_groups), "known_audio": len(these_hashes),
                        "provenance_splits": {k: len(v) for k, v in splits.items()}})
        groups.update(these_groups)
        audio.update(these_hashes)
    return groups, audio, entries


def dataset_history(root, exclude=()):
    """Exclude all old train, validation and test material, including pilot."""
    paths = [local_path(root, x, must_exist=True) for x in (
        "outputs/expanded-v2/manifest.json", "outputs/onset-v1/manifest.json",
        "outputs/media-pairing-v2/pilot-local/manifest.json")]
    for folder in ("outputs", "dataset"):
        for p in local_files(root, Path(folder), {".json"}, skip=SKIP_DIRS):
            if p.name != "manifest.json" or p in paths:
                continue
            rows = read_json(p)
            if isinstance(rows, list) and rows and isinstance(rows[0], dict) and "wav" in rows[0]:
                paths.append(p)
    omit={local_path(root,p) for p in exclude}
    groups, audio, manifests, known_refs = set(), set(), [], {}
    for p in paths:
        if p in omit:
            continue
        rows = read_json(p)
        if not isinstance(rows, list):
            raise ValueError("Invalid historical dataset")
        for r in rows:
            if not all(k in r for k in ("group", "sha256", "wav", "split")):
                raise ValueError("Incomplete historical dataset provenance")
            g = str(r["group"])
            groups.add(g)
            audio.add(r["sha256"])
            wav = local_path(root, p.parent / r["wav"], must_exist=True)
            lab = local_path(root, wav.with_suffix(".labels.jsonl"), must_exist=True)
            if r["sha256"] not in known_refs:
                ls = [json.loads(x) for x in lab.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
                known_refs[r["sha256"]] = (g, lyric_signature(ls), wav)
        manifests.append({"file": p.relative_to(root).as_posix(), "sha256": digest(p),
                          "splits": dict(Counter(str(x["split"]) for x in rows))})
    return groups, audio, manifests, known_refs


def lyric_signature(lines):
    units = [latin(u["label"]) for l in lines for u in l["units"]
             if u["kind"] == "text" and latin(u["label"])]
    chars = "".join(units)
    return {
        "unit8": {tuple(units[i:i+8]) for i in range(max(0, len(units)-7))},
        "char20": {chars[i:i+20] for i in range(max(0, len(chars)-19))},
    }


def overlap(a, b):
    vals = [len(a[k] & b[k]) / min(len(a[k]), len(b[k]))
            for k in a if len(a[k]) > 20 and len(b[k]) > 20]
    return max(vals, default=0.)


def parse_audited_ass(path: Path, candidates, song, group):
    """Re-read each indexed event, require exact metadata and untangled timing.

    Duplicate identical events are harmless; any conflicting overlap is an
    unresolved label conflict. No reference times are shifted or synthesized.
    """
    raw = path.read_text(encoding="utf-8-sig").splitlines()
    out = []
    for c in sorted(candidates, key=lambda x: (read_time(x["start"]), int(x["ass_line"]))):
        n = int(c["ass_line"])
        if not (1 <= n <= len(raw)):
            raise ValueError("Stale ASS line index")
        fields = raw[n-1].split(",", 9)
        if len(fields) != 10 or ":" not in fields[0]:
            raise ValueError("Invalid indexed ASS event")
        a, b = map(read_time, fields[1:3])
        if (a, b, fields[3]) != (read_time(c["start"]), read_time(c["end"]), c["style"]):
            raise ValueError("Stale ASS timing or style")
        parts = re.split(r"\{\\[kK](?:f|o)?(\d+)[^{}]*\}", fields[-1])
        if len(parts) < 3 or parts[0].strip() or a >= b:
            raise ValueError("Missing clean karaoke tags")
        cursor = a
        units = []
        for d0, text in zip(parts[1::2], parts[2::2]):
            d = int(d0)
            label = re.sub(r"\{[^{}]*\}", "", text).strip()
            if (not d and label) or "\\" in label or "{" in label or "}" in label:
                raise ValueError("Unsupported indexed karaoke unit")
            if label and not latin(label):
                raise ValueError("Non-Romaji sung unit")
            units.append({"start_cs": cursor, "end_cs": cursor+d, "kind":
                          ("zero" if not d else "text" if label else "gap"), "label": label})
            cursor += d
        if cursor != b or sum(u["kind"] == "text" for u in units) != int(c["text_units"]):
            raise ValueError("Indexed unit count or duration mismatch")
        line = {"song_id": str(song), "group": str(group), "split": "test",
                "ass_line": n, "start_cs": a, "end_cs": b, "units": units}
        if out and out[-1]["end_cs"] > a:
            if (out[-1]["start_cs"], out[-1]["end_cs"], out[-1]["units"]) == (a,b,units):
                continue
            raise ValueError("Conflicting overlapping source events")
        out.append(line)
    return out


def candidate_status(row, lines, history_refs, screened):
    g = str(row["group"])
    if not lines:
        return "NO_CLEAN_LABELS", "", 0.
    count = sum(u["kind"] == "text" for l in lines for u in l["units"])
    if g in screened:
        return "PREVIOUSLY_SCREENED_OR_REJECTED", screened[g], 0.
    if len(lines) < MIN_LINES or count < MIN_UNITS:
        return "INSUFFICIENT_LABELS", "", 0.
    sig = lyric_signature(lines)
    best = max(((overlap(sig, v), k) for k, v in history_refs.items()), default=(0.,""))
    if best[0] > .5:
        return "POSSIBLE_PREVIOUS_LYRIC_DUPLICATE", best[1], best[0]
    return "AWAITING_LOCAL_MEDIA", best[1], best[0]


def audit(root: Path, out: Path):
    root = root.resolve(strict=True)
    out = local_path(root, out)
    out.mkdir(parents=True, exist_ok=True)
    seen_groups, seen_audio, manifests, refs = dataset_history(root)
    cp_groups, cp_audio, checkpoints = checkpoint_history(root)
    seen_groups |= cp_groups
    seen_audio |= cp_audio
    refs_by_group = {f'{g}:{h[:8]}': sig for h, (g, sig, _) in refs.items()}
    screened = {str(x["group"]): x["status"] for x in read_csv(local_path(root, "outputs/expanded-v2/screen.csv"))
                if str(x["group"]) not in seen_groups}
    files = read_csv(local_path(root,"outputs/ass-audit-306/files.csv"))
    pairs = {x["id"]: x for x in read_csv(local_path(root,"outputs/media-pairing-v2/media-pairs-306.csv"))}
    by_id = defaultdict(list)
    for c in read_csv(local_path(root,"outputs/ass-audit-306/candidates.csv")):
        by_id[c["id"]].append(c)
    media = []
    for directory in (ASS_DIR, Path("dataset"), Path("outputs")):
        media.extend(local_files(root,directory,MEDIA_SUFFIXES,skip=(
            "stabilization-clean-venv", "chrome", ".venv", "tmp", "priority-v1")))
    media.extend(local_files(root,out/"import",MEDIA_SUFFIXES,skip=("tmp",)))
    basenames = defaultdict(list)
    for p in media:
        basenames[p.name.casefold()].append(p.relative_to(root).as_posix())
    exact_groups = defaultdict(list)
    for row in files:
        if row["group"] and row["group"] not in seen_groups:
            exact_groups[row["group"]].append(row)
    records=[]
    for g, versions in sorted(exact_groups.items(), key=lambda kv:int(kv[0])):
        parsed=[]
        for row in versions:
            p = local_path(root,ASS_DIR / row["filename"],must_exist=True)
            error = ""
            try:
                lines=parse_audited_ass(p,by_id[row["id"]],row["id"],g)
            except ValueError as exc:
                error=str(exc);lines=[]
            clean_units=sum(u["kind"]=="text" for l in lines for u in l["units"])
            parsed.append((row,p,lines,clean_units,error))
        # Prefer a complete usable, non-alternate representation over a stale
        # audit estimate. Never merge rows across versions.
        row,p,lines,clean_units,error=max(parsed,key=lambda v:(
            len(v[2])>=MIN_LINES and v[3]>=MIN_UNITS, len(v[2]), v[3],
            v[0]["tier"]!="Alternate version"))
        pair=pairs[row["id"]]
        status, similar, similarity=candidate_status(row,lines,refs_by_group,screened)
        if error:
            status="LABEL_CONFLICT"
        if g in screened:
            status="PREVIOUSLY_SCREENED_OR_REJECTED"
            error=screened[g]
        hints=[]
        for version in [row]+[x for x in versions if x["id"]!=row["id"]]:
            q=pairs[version["id"]]
            for k in ("selected_media","audio_hint","other_direct_references","suggestions_only"):
                # Old metadata contains semicolon-separated alternatives.
                for h in re.split(r";\s*",q.get(k,"")):
                    h=h.strip()
                    if h and h not in hints:
                        hints.append(h)
        hits=sorted({x for hint in hints for x in basenames.get(Path(hint).name.casefold(),[])})
        if status=="AWAITING_LOCAL_MEDIA" and hits:
            status="AWAITING_INDEPENDENT_PAIR_VERIFICATION"
        records.append({"group":g,"ass_id":row["id"],"ass":p.relative_to(root).as_posix(),
                        "ass_sha256":digest(p),"tier":row["tier"],"audit_candidate_lines":int(row["candidate_lines"]),
                        "clean_lines":len(lines),"clean_units":clean_units,
                        "label_seconds":round(sum(l["end_cs"]-l["start_cs"] for l in lines)/100,2),
                        "last_label_seconds":round(lines[-1]["end_cs"]/100,2) if lines else 0,
                        "status":status,"label_or_screen_issue":error,
                        "nearest_prior_group_or_screen_reason":similar,"lyric_overlap":round(similarity,4),
                        "media_hints":hints,"local_hint_hits":hits,
                        "historical_pair_status":pair["evidence"]})
    summary={"source_ass_files":len(files),"known_catalog_groups":len({x["group"] for x in files if x["group"] in seen_groups}),
             "all_historical_groups":len(seen_groups),"all_historical_audio_identities":len(seen_audio),
             "unclassified_source_files":sum(not x["group"] for x in files),
             "other_source_groups":len(exact_groups),"other_source_files":sum(map(len,exact_groups.values())),
             "status_counts":dict(Counter(x["status"] for x in records)),
             "local_media_files_scanned":len(media),
             "verified_fresh_pairs":0,
             "no_model_inference_or_tuning":True}
    result={"schema":1,"summary":summary,"historical_manifests":manifests,
            "historical_checkpoints":checkpoints,"seen_groups":sorted(seen_groups),
            "seen_audio":sorted(seen_audio),"candidates":records}
    ready=[r for r in records if r["status"] in ("AWAITING_LOCAL_MEDIA","AWAITING_INDEPENDENT_PAIR_VERIFICATION")]
    plan_path=out/"import-plan.csv"
    previous={}
    if plan_path.exists():
        previous={r["group"]:r for r in read_csv(plan_path)
                  if any(r.get(k,"").strip() for k in ("media","version_verified","sync_verified","verification_note"))}
        current={r["group"]:r for r in ready}
        if any(g not in current or old["ass_sha256"]!=current[g]["ass_sha256"]
               for g,old in previous.items()):
            raise ValueError("Edited import plan contains a changed or no-longer-eligible candidate; preserve it and choose a new audit directory")
    (out/"audit.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    with plan_path.open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=("group","ass_id","ass","ass_sha256","clean_lines","clean_units","last_label_seconds",
                                            "media_hints","media","track","version_verified","sync_verified","verification_note"))
        writer.writeheader()
        for r in sorted(ready,key=lambda x:(-x["clean_lines"],-x["clean_units"])):
            d={k:r[k] for k in ("group","ass_id","ass","ass_sha256","clean_lines","clean_units","last_label_seconds")}
            d.update(media_hints=" | ".join(r["media_hints"]),media="",track=0,
                     version_verified="",sync_verified="",verification_note="")
            if r["group"] in previous:
                d.update({k:previous[r["group"]][k] for k in ("media","track","version_verified","sync_verified","verification_note")})
            writer.writerow(d)
    return result


def decode_local(root, media, track=0):
    """Use the workspace-bundled FFmpeg only, never an external executable."""
    import numpy as np
    import imageio_ffmpeg
    path=local_path(root, media, must_exist=True)
    ff=local_path(root, imageio_ffmpeg.get_ffmpeg_exe(), must_exist=True)
    if track<0:
        raise ValueError("Invalid track")
    args=[str(ff),"-nostdin","-v","error","-protocol_whitelist","file,pipe",
          "-i",str(path),"-map",f"0:a:{track}","-vn","-sn","-dn",
          "-af","aresample=16000:async=1:first_pts=0","-ac","1","-ar","16000","-f","f32le","pipe:1"]
    run=subprocess.run(args,cwd=root,capture_output=True,check=False)
    if run.returncode or not run.stdout:
        raise ValueError("Local media decode failed")
    return np.frombuffer(run.stdout,dtype="<f4").copy()


def acoustic_signature(waveform):
    """Coarse spectral fingerprint, robust to gain and codec changes.

    32 log-frequency bands of a 0.5-second window, sampled every 0.25 s.
    Returns normalized temporal spectral changes. No training or model
    inference, and never stores/reconstructs identifiable audio.
    """
    import numpy as np
    x=np.asarray(waveform,dtype=np.float32)
    width,hop=8000,4000
    if len(x)<width:
        return np.empty((0,32),dtype=np.float32)
    # A windowed FFT with bounded batches avoids allocating the full STFT.
    window=np.hanning(width).astype(np.float32)
    bins=np.geomspace(20,3800,33)
    freq=np.fft.rfftfreq(width,1/16000)
    index=np.searchsorted(freq,bins)
    vectors=[]
    for start in range(0, (len(x)-width)//hop+1, 256):
        ids=np.arange(start,min(start+256,(len(x)-width)//hop+1))*hop
        y=x[ids[:,None]+np.arange(width)]*window
        power=(np.abs(np.fft.rfft(y,axis=1))**2)
        bands=np.column_stack([power[:,a:b].mean(1) for a,b in zip(index[:-1],index[1:])])
        vectors.append(np.log(bands+1e-10))
    spec=np.concatenate(vectors)
    # Per-frame center removes broad-band level; differences remove most
    # stationary EQ and emphasize the evolving sound, not just style.
    spec-=spec.mean(axis=1,keepdims=True)
    spec=np.diff(spec,axis=0)
    norm=np.linalg.norm(spec,axis=1,keepdims=True)
    return (spec/np.maximum(norm,1e-5)).astype(np.float32)


def acoustic_similarity(a,b):
    """Max average aligned fingerprint similarity over selected windows.

    Check multiple 20-second clips to detect trimming/re-encoding. This is
    a conservative duplicate flag, not proof that zero matches are unique.
    """
    import numpy as np
    if len(a)>len(b):
        a,b=b,a
    n=min(80,len(a))
    if n<40 or len(b)<n:
        return 0.
    offsets=sorted({0,(len(a)-n)//4,(len(a)-n)//2,3*(len(a)-n)//4,len(a)-n})
    best=0.
    for o in offsets:
        q=a[o:o+n]
        scores=sum(np.correlate(b[:,i],q[:,i],mode="valid") for i in range(q.shape[1]))/n
        best=max(best,float(scores.max(initial=0.)))
    return best


def read_pcm(path):
    import numpy as np
    with wave.open(str(path),"rb") as w:
        if w.getparams()[:3]!=(1,2,16000):
            raise ValueError("Historical WAV not mono PCM16 at 16 kHz")
        return np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").astype("f")/32768


def freeze(root: Path, audit_path: Path, plan: Path, destination: Path):
    """Freeze independently verified local pairs, with no training/eval leakage.

    The plan requires explicit user/reviewer confirmation of the exact audio
    version and synchronization. Coverage/duration/energy/identity checks are
    additional gates, not substitutes for those confirmations.
    """
    import numpy as np
    root=root.resolve(strict=True)
    audit_path=local_path(root,audit_path,must_exist=True)
    plan=local_path(root,plan,must_exist=True)
    destination=local_path(root,destination)
    if destination.exists():
        raise FileExistsError("Use a new holdout directory")
    previous=read_json(audit_path)
    seen_groups, seen_audio, _, refs=dataset_history(root)
    cp_groups, cp_audio, _=checkpoint_history(root)
    seen_groups|=cp_groups;seen_audio|=cp_audio
    # A stale audit must never admit material subsequently seen by a model.
    if set(previous["seen_groups"])!=seen_groups or set(previous["seen_audio"])!=seen_audio:
        raise ValueError("Historical knowledge changed; re-audit before freeze")
    references={f'{g}:{h[:8]}':sig for h,(g,sig,_) in refs.items()}
    permitted={r["group"]:r for r in previous["candidates"]
               if r["status"] in ("AWAITING_LOCAL_MEDIA","AWAITING_INDEPENDENT_PAIR_VERIFICATION")}
    by_id=defaultdict(list)
    for c in read_csv(local_path(root,"outputs/ass-audit-306/candidates.csv")):
        by_id[c["id"]].append(c)
    submitted=[r for r in read_csv(plan) if r.get("media","").strip()]
    if not submitted:
        raise ValueError("No confirmed local recordings; holdout remains empty")
    fingerprints={h:acoustic_signature(read_pcm(wav)) for h,(_,_,wav) in refs.items()}
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        staging=Path(tmp)/"data"
        staging.mkdir()
        manifest=[]
        for r in submitted:
            g=str(r["group"])
            if g not in permitted or g in seen_groups:
                raise ValueError("Previously seen, rejected, or unapproved group")
            expected=permitted[g]
            if r["ass_id"]!=expected["ass_id"] or r["ass_sha256"]!=expected["ass_sha256"]:
                raise ValueError("Candidate labels changed")
            if r.get("version_verified","").strip().lower() not in {"yes","true","1"} or \
               r.get("sync_verified","").strip().lower() not in {"yes","true","1"} or \
               not r.get("verification_note","").strip():
                raise ValueError("Independently verify audio version and timing before freeze")
            ass=local_path(root,r["ass"],must_exist=True)
            media=local_path(root,r["media"],must_exist=True)
            if ass.relative_to(root).as_posix()!=expected["ass"] or digest(ass)!=expected["ass_sha256"]:
                raise ValueError("Source ASS changed")
            if media.suffix.lower() not in MEDIA_SUFFIXES:
                raise ValueError("Invalid local media")
            lines=parse_audited_ass(ass,by_id[r["ass_id"]],r["ass_id"],g)
            count=sum(u["kind"]=="text" for l in lines for u in l["units"])
            sig=lyric_signature(lines)
            if len(lines)<MIN_LINES or count<MIN_UNITS or any(overlap(sig,v)>.5 for v in references.values()):
                raise ValueError("Insufficient or duplicate lyrics")
            waveform=decode_local(root,media,int(r.get("track") or 0))
            if len(waveform)<163840 or not np.isfinite(waveform).all():
                raise ValueError("Invalid audio")
            acoustic=acoustic_signature(waveform)
            similar=max((acoustic_similarity(acoustic,v) for v in fingerprints.values()),default=0.)
            if similar>=.80:
                raise ValueError("Possible duplicate audio or re-encoded excerpt; independent review required")
            if lines[-1]["end_cs"]*160>len(waveform):
                raise ValueError("Reference beyond audio")
            coverage=sum(l["end_cs"]-l["start_cs"] for l in lines)/(len(waveform)/160)
            if coverage<MIN_COVERAGE:
                raise ValueError("Partial annotation; blind whole-song benchmark requires >=52% coverage")
            for l in lines:
                clip=waveform[l["start_cs"]*160:l["end_cs"]*160]
                if not len(clip) or np.mean(clip**2)<=1e-7:
                    raise ValueError("Silent labelled line")
            path=staging/"test"/f"{int(r['ass_id']):03d}.wav"
            path.parent.mkdir(exist_ok=True,parents=True)
            with wave.open(str(path),"wb") as w:
                w.setparams((1,2,16000,0,"NONE","not compressed"))
                w.writeframes(np.clip(np.rint(waveform*32768),-32768,32767).astype("<i2").tobytes())
            h=digest(path)
            if h in seen_audio:
                raise ValueError("Previously seen decoded audio")
            with path.with_suffix(".labels.jsonl").open("w",encoding="utf-8") as f:
                for l in lines:
                    f.write(json.dumps(l,ensure_ascii=False)+"\n")
            manifest.append({"id":str(r["ass_id"]),"group":g,"split":"test","wav":path.relative_to(staging).as_posix(),
                             "sha256":h,"label_sha256":digest(path.with_suffix(".labels.jsonl")),
                             "audio_seconds":len(waveform)/16000,"lines":len(lines),"units":count,
                             "ass_sha256":digest(ass),"source_media_sha256":digest(media),
                             "manual_verification":r["verification_note"],"coverage":coverage,
                             "max_prior_acoustic_similarity":round(similar,4)})
            seen_groups.add(g);seen_audio.add(h);references[f'{g}:{h[:8]}']=sig;fingerprints[h]=acoustic
        (staging/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
        (staging/"blind-policy.json").write_text(json.dumps({"schema":1,"audit_sha256":digest(audit_path),
            "plan_sha256":digest(plan),"manifest_sha256":digest(staging/"manifest.json"),
            "evaluation_only":True,"included_groups":[r["group"] for r in manifest]},indent=2),
            encoding="utf-8")
        staging.rename(destination)
    return manifest


def verify_blind(root, directory):
    """Verify a frozen evaluation-only dataset against every current checkpoint.

    Does not call the existing same-training-dataset gate or run the model.
    This is the gate for an independent evaluator, not a training dataset.
    """
    root=root.resolve(strict=True)
    directory=local_path(root,directory,must_exist=True)
    manifest=local_path(root,directory/"manifest.json",must_exist=True)
    policy=read_json(local_path(root,directory/"blind-policy.json",must_exist=True))
    if not policy.get("evaluation_only") or policy.get("manifest_sha256")!=digest(manifest):
        raise ValueError("Blind policy or manifest changed")
    rows=read_json(manifest)
    if not rows or sorted(policy["included_groups"])!=sorted(str(r["group"]) for r in rows):
        raise ValueError("Invalid holdout groups")
    groups,audio,_,_=dataset_history(root,exclude=(manifest,))
    cp_groups,cp_audio,checkpoints=checkpoint_history(root)
    groups|=cp_groups;audio|=cp_audio
    for r in rows:
        if r["split"]!="test" or str(r["group"]) in groups or r["sha256"] in audio:
            raise ValueError("Blind holdout leaked into known dataset/model provenance")
        wav=local_path(root,directory/r["wav"],must_exist=True)
        lab=local_path(root,wav.with_suffix(".labels.jsonl"),must_exist=True)
        if not wav.is_relative_to(directory) or not lab.is_relative_to(directory):
            raise ValueError("Frozen dataset references external files")
        if digest(wav)!=r["sha256"] or digest(lab)!=r["label_sha256"]:
            raise ValueError("Frozen audio or labels changed")
        groups.add(str(r["group"]));audio.add(r["sha256"])
    return {"verified_blind_songs":len(rows),"checked_checkpoints":len(checkpoints),
            "manifest_sha256":digest(manifest),"evaluation_only":True}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    a=sub.add_parser("audit");a.add_argument("--output",type=Path,default=OUT)
    f=sub.add_parser("freeze");f.add_argument("--audit",type=Path,default=OUT/"audit.json")
    f.add_argument("--plan",type=Path,default=OUT/"import-plan.csv");f.add_argument("--output",type=Path,required=True)
    v=sub.add_parser("verify");v.add_argument("--dataset",type=Path,required=True)
    args=p.parse_args()
    if args.action=="audit":
        print(json.dumps(audit(WORKSPACE,args.output)["summary"],indent=2))
    elif args.action=="verify":
        print(json.dumps(verify_blind(WORKSPACE,args.dataset),indent=2))
    else:
        m=freeze(WORKSPACE,args.audit,args.plan,args.output)
        print("Frozen",len(m),"independently verified test recordings")


if __name__=="__main__":
    main()
