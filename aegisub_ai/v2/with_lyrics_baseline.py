"""KA01: synthetic-only comparator for the supplied-lyrics worker.

No file-input option, real model loading, audio decoding or training. Synthetic
scores are not a quality measurement. The real worker, parser, DP, fusion
binding/dispatch, result writer and exporters are exercised; acoustic boundaries
and asset bytes are fixtures.
"""
from collections import Counter
from contextlib import ExitStack
from functools import partial
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import numpy as np

BASE_REVISION = "01be1810951e774a4e21bc06721c6ce9edd9d231"
SCHEMA = "with-lyrics-baseline-v1"
PATHS = ("default", "fusion_disabled", "enhancement_unavailable")
# Explicit reference times in centiseconds, hand-authored synthetic text/units.
CASES = (
    dict(id="romaji", fmt="romaji", source="Karaoke!", rows=[["Ka", "ra", "o", "ke!"]],
         spans=[[(20, 36), (36, 56), (58, 76), (78, 100)]], track=1),
    dict(id="pipe", fmt="romaji", source="  Ka|ra o|ke!  ", rows=[["Ka", "ra o", "ke!"]],
         spans=[[(24, 60), (98, 134), (142, 168)]], track=2),
    dict(id="japanese", fmt="japanese", source="\u30ab\u30ca", rows=[["ka", "na"]],
         spans=[[(24, 60), (98, 134)]], track=0),
    dict(id="japanese_uncertain", fmt="japanese", source="AI", rows=[["A", "I"]],
         spans=[[(24, 60), (80, 112)]], track=0),
    dict(id="auto_mixed", fmt="auto", source="ka|na\n\u30a2\u30a4",
         rows=[["ka", "na"], ["a", "i"]],
         spans=[[(20, 42), (44, 65)], [(90, 114), (116, 140)]], track=0),
    dict(id="anchored_gap", fmt="romaji", source="0:00:00.03 --> 0:00:01.55 ka|na",
         rows=[["ka", "na"]], spans=[[(24, 60), (98, 134)]], anchors=[(3, 155)], track=1),
    dict(id="repeated", fmt="romaji", source="ka|na\n\nka|na",
         rows=[["ka", "na"], ["ka", "na"]],
         spans=[[(10, 30), (32, 52)], [(80, 102), (104, 126)]], track=0),
    # Existing Japanese reading normalization loses the supplied compound cut.
    dict(id="japanese_pipe_unsupported", fmt="japanese", source="\u30ab\u30ca|\u30a2\u30a4",
         rows=[["ka", "na", " a", "i"]], spans=[[(20,36),(38,56),(58,80),(82,100)]],
         mapping_error="japanese_explicit_boundary", track=0),
    # A naturally aligned internal gap is supported, but an empty explicit pipe
    # is not currently a lyric-unit grammar. Refusal is a measured limitation.
    dict(id="explicit_rest_unsupported", fmt="romaji", source="ka||na",
         error="invalid_input", track=0),
    dict(id="mixed_anchor_unsupported", fmt="romaji",
         source="0:00:00.00 --> 0:00:00.60 ka\nna", error="invalid_input", track=0),
    dict(id="empty", fmt="auto", source=" \n ", error="empty_input", track=0),
    dict(id="too_short", fmt="romaji", source="ka|na", rows=[["ka", "na"]],
         spans=[[(0, 8), (8, 16)]], duration_cs=10, error="insufficient_audio", track=0),
)


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path, content):
    path.write_text(content, encoding="utf8")


def _reference(case):
    rows = []
    for i, (units, spans) in enumerate(zip(case.get("rows", []), case.get("spans", []), strict=True), 1):
        ident = f"l{i}"
        a, b = case.get("anchors", [])[i-1] if case.get("anchors") else (spans[0][0], spans[-1][1])
        line = {"id": ident, "text": "".join(units), "start_cs": a, "end_cs": b,
                "review": False, "units": [
                    {"id": f"{ident}:u{j}", "text": u, "start_cs": s, "end_cs": t, "rest": False}
                    for j, (u, (s,t)) in enumerate(zip(units, spans, strict=True), 1)]}
        if case.get("anchors"):
            line.update(locked_start_cs=a, locked_end_cs=b)
        rows.append(line)
    return {"recording_id": case["id"], "family_id": f"synthetic-{case['id']}",
            "duration_cs": case.get("duration_cs", 200), "lines": rows}


def source_mapping(case):
    """Retain exact surface and stable IDs; Japanese maps at source-row level.

    Relative source spans are Python code-point offsets into the raw source
    line (including anchor prefixes). Never claim a false inverse of a reading.
    Exact surface bytes/text are separate from normalized text and ID mapping.
    """
    from ..backend.worker import normalize_lyrics
    from .align import parse_lyrics
    raw = case["source"]
    normalized, uncertain = normalize_lyrics(raw, case["fmt"], return_review=True)
    parsed, windows = parse_lyrics(normalized)
    if parsed != case.get("rows") or windows != case.get("anchors"):
        raise AssertionError("golden input normalization drift")
    src = [(index, line) for index, line in enumerate(raw.splitlines(), 1) if line.strip()]
    if len(src) != len(parsed):
        raise ValueError("source row cardinality")
    output = []
    for i, ((source_row, source_line), units, flag) in enumerate(zip(src, parsed, uncertain, strict=True), 1):
        source_body = source_line.strip()
        at = len(source_line)-len(source_line.lstrip())
        if "-->" in source_body:
            fields = source_body.split(maxsplit=3)
            source_body = fields[3]
            at = source_line.index(source_body, source_line.index(fields[2])+len(fields[2]))
        japanese = case["fmt"] == "japanese" or (case["fmt"] == "auto" and bool(
            re.search("[\u3040-\u30ff\u3400-\u9fff]", source_body)))
        explicit = "|" in source_body and not japanese
        if japanese and "|" in source_body:
            # Current reading conversion may remove delimiters. Do not record
            # a false locked boundary mapping for unsupported syntax.
            raise ValueError("japanese_explicit_boundary")
        mapped = []
        for j, unit in enumerate(units, 1):
            span = None
            if not japanese:
                if source_line[at:at+len(unit)] != unit:
                    raise ValueError("source span mismatch")
                span = [at, at+len(unit)]
                at += len(unit) + int(explicit)
            mapped.append({"id": f"l{i}:u{j}", "text": unit, "source_span": span})
        if not japanese and ("|".join(units) if explicit else "".join(units)) != source_body:
            raise ValueError("source content mismatch")
        row = {"id": f"l{i}", "source_row": source_row, "source_line": source_line,
               "mapping_kind": "reading-row" if japanese else "source-span",
               "source_format": "japanese" if japanese else "romaji",
               "explicit_boundaries": explicit, "uncertain_reading": flag,
               "normalized_text": "".join(units), "units": mapped}
        if windows:
            row["anchors_cs"] = list(windows[i-1])
        output.append(row)
    return {"source_text": raw, "requested_format": case["fmt"], "normalized_input": normalized,
            "rows": output}


def _scores(case):
    from .units import INITIALS, VOWELS, classes
    n = (case.get("duration_cs", 200)+1)//2
    z = np.full((n, len(INITIALS)+len(VOWELS)+3), -5, dtype="f")
    for units, spans in zip(case.get("rows", []), case.get("spans", []), strict=True):
        for text, (a,b) in zip(units, spans, strict=True):
            start, end = a//2, b//2
            if start >= n:
                continue
            v, c = classes(text)
            z[start:end, [v, len(VOWELS)+c, -3]] = 0, 0, 4
            z[start, -2] = 5
            z[min(n-1,end), -1] = 5
    return z


def inspect_result(result, source, duration_cs):
    """Validate before attaching source IDs; never remap missing/extra rows."""
    lines = result.get("lines")
    if not isinstance(lines, list):
        return "missing", ["missing_lines"], None, {"lines": 0, "units": 0, "check_lines": 0}
    counts = {"lines": len(lines), "units": sum(len(l["words"]) for l in lines if isinstance(l,dict) and isinstance(l.get("words"),list)),
              "check_lines": sum(l.get("review") is True for l in lines if isinstance(l,dict))}
    if not lines:
        return "missing", ["missing_lines"], None, counts
    if source.get("mapping_error"):
        return "invalid", [source["mapping_error"]], None, counts
    expected = source["rows"]
    if len(lines) != len(expected):
        return "invalid", ["line_count"], None, counts
    reasons, mapped = [], []
    previous = 0
    for row, actual in zip(expected, lines, strict=True):
        if not isinstance(actual, dict):
            return "invalid", ["line_type"], None, counts
        a,b = actual.get("start"), actual.get("end")
        span = type(a) is int and type(b) is int and previous <= a < b <= duration_cs
        if not span:
            reasons.append("line_span")
        if actual.get("text") != row["normalized_text"]:
            reasons.append("line_text")
        if row.get("anchors_cs") and [a,b] != row["anchors_cs"]:
            reasons.append("anchor")
        if type(actual.get("review")) is not bool:
            reasons.append("review_type")
        words = actual.get("words")
        if not isinstance(words,list) or len(words) != len(row["units"]):
            reasons.append("unit_count")
            continue
        units = []
        cursor = a
        for w, u in zip(words,row["units"],strict=True):
            if not isinstance(w,dict):
                reasons.append("unit_type")
                continue
            s,t = w.get("start"),w.get("end")
            if not span or type(s) is not int or type(t) is not int or not cursor <= s < t <= b:
                reasons.append("unit_span")
            elif span:
                cursor = t
            if w.get("text") != u["text"] or w.get("plain") is not False:
                reasons.append("unit_text")
            units.append({"id":u["id"], "text":w.get("text"), "start_cs":s, "end_cs":t, "rest":False})
        mapped.append({"id":row["id"],"text":actual.get("text"),"start_cs":a,"end_cs":b,
                       "review":actual.get("review"),"units":units})
        if span:
            previous = b
    return ("invalid", sorted(set(reasons)), None,counts) if reasons else ("valid",[],mapped,counts)


def _export_receipt(client, job_id, key, job_dir, result):
    from ..ass import references
    original = job_dir/"artifacts"/"subtitles.ass"
    refs = [(l["start"],l["end"]) for l in result["lines"]]
    plain = original.read_text(encoding="utf-8-sig")
    assert references(plain) == refs and not re.search(r"\\k(?:f)?\d+", plain)
    headers={"X-Aegisub-Key":key}
    reopened=client.get(f"/api/v1/jobs/{job_id}",headers=headers)
    assert reopened.status_code == 200 and reopened.json()["status"] == "succeeded"
    assert reopened.json()["params"]["mode"] == "align_romaji"
    saved=client.get(f"/api/v1/jobs/{job_id}/artifacts/result.json",headers=headers)
    assert saved.status_code == 200 and saved.json() == result
    plain_response=client.get(f"/api/v1/jobs/{job_id}/render?karaoke=false",headers=headers)
    assert plain_response.status_code == 200 and plain_response.content.decode("utf-8-sig").splitlines() == plain.splitlines()
    for tag in ("k","kf"):
        response=client.get(f"/api/v1/jobs/{job_id}/render?karaoke=true&tag={tag}",headers=headers)
        assert response.status_code == 200
        ass = response.content.decode("utf-8-sig")
        assert references(ass) == refs
        events = [l.split(",",9)[9] for l in ass.splitlines() if l.startswith("Dialogue:")]
        for event,line in zip(events,result["lines"],strict=True):
            # Independent parsed fragments check exact unit starts, ends and
            # empty gap lengths, not merely the sum of all karaoke tags.
            from ..ass import safe
            expected=[]
            cursor=line["start"]
            for i,w in enumerate(line["words"]):
                if w["start"]>cursor:
                    expected.append(("k",w["start"]-cursor,""))
                text=w["text"] if i else w["text"].lstrip()
                expected.append((tag,w["end"]-w["start"],safe(text)))
                cursor=w["end"]
            if cursor<line["end"]:
                expected.append(("k",line["end"]-cursor,""))
            actual=[(k,int(n),t) for k,n,t in re.findall(r"\{\\(kf|k)(\d+)\}([^{}]*)",event)]
            assert actual == expected
            assert sum(n for _,n,_ in actual) == line["end"]-line["start"]
    return {"plain": True, "k": True, "kf": True, "dialogue_lines":len(refs),
            "karaoke_requested_at_generation":False,"karaoke_render_tag":"kf","reopened":True}


def run_case(case, mode, root):
    from fastapi.testclient import TestClient
    import torch
    from ..backend.api import create_app
    from ..backend.worker import execute
    from . import manual_fusion
    from .features import WIDTH

    if mode not in PATHS:
        raise ValueError("unknown control")
    root.mkdir()
    timing, duration, onset = (root/n for n in ("fixture-timing.bin","fixture-duration.json","fixture-onset.bin"))
    timing.write_bytes(b"synthetic timing fixture, not weights")
    if mode != "enhancement_unavailable":
        _write(duration,json.dumps({"version":"duration-1","table":{"0":[0.]*6,"1":[0.]*6}}))
        onset.write_bytes(b"synthetic onset fixture, not weights")
        bindings = {k:_sha(p) for k,p in zip(("timing","duration","onset"),(timing,duration,onset),strict=True)}
    else:
        bindings = {}
    key = "synthetic-baseline-only-key-not-production"
    receipt = {"path":mode,"recording_id":case["id"],"requested_mode":"align_romaji",
               "requested_fusion":mode!="fusion_disabled","track":case["track"],"device":"cpu",
               "lyrics_transport":"multipart_lyrics_file" if case["id"] in ("pipe","auto_mixed") else "form_lyrics",
               "model_id":"timing-default","model_fixture_sha256":_sha(timing),
               "fixture_only":True, "reference":None if case.get("error") or case.get("mapping_error") else _reference(case),
               "score_eligible":not bool(case.get("error") or case.get("mapping_error")), "expected_rejection":case.get("error"),
               "source":{"source_text":case["source"],"requested_format":case["fmt"]},
               "status":"rejected","errors":[],"counts":{"lines":0,"units":0,"check_lines":0},
               "prediction":None,"asr_calls":0,"decode_calls":0,"timing_predict_calls":0}
    try:
        receipt["source"] = source_mapping(case)
    except ValueError as exc:
        if case.get("mapping_error") == str(exc):
            receipt["source"]["mapping_error"] = str(exc)
        elif case.get("error") not in ("invalid_input","empty_input"):
            raise
    z = _scores(case)
    base = np.zeros((len(z),WIDTH),np.float32)
    audio = np.zeros(case.get("duration_cs",200)*160,np.float32)
    with ExitStack() as stack:
        def mock(name, **kwargs):
            return stack.enter_context(patch(name, **kwargs))
        stack.enter_context(patch.dict("aegisub_ai.backend.catalog.BUILTIN_MODELS",
                                      {"timing-default":("timing_v2",timing)},clear=True))
        guards = [mock(name, side_effect=AssertionError("Transcript/real feature loader forbidden"))
                  for name in ("aegisub_ai.recognize.recognize", "aegisub_ai.v2.automatic.run_auto",
                               "aegisub_ai.v2.automatic.transcriber","aegisub_ai.v2.features.encoder")]
        mock("aegisub_ai.v2.network.load_model",return_value=(object(),{"synthetic":True}))
        predict = mock("aegisub_ai.v2.network.predict",return_value=z)
        decode = mock("aegisub_ai.recognize.decode",return_value=audio)
        mock("aegisub_ai.v2.align.features",return_value=base)
        mock("aegisub_ai.v2.manual_fusion.BINDINGS",new=bindings)
        fusion = mock("aegisub_ai.v2.manual_fusion.apply_installed",
                      wraps=partial(manual_fusion.apply_installed,duration_path=duration,onset_path=onset))
        frontend = mock("aegisub_ai.lyrics.encoder.frontend",return_value=object())
        mock("aegisub_ai.lyrics.encoder.features",return_value=torch.zeros((len(z),768)))
        mock("aegisub_ai.v2.onset.load_detector",return_value=(object(),{"duration_sha256":bindings.get("duration")}))
        mock("aegisub_ai.v2.onset.evidence",return_value=z[:,-2:])
        app = create_app(root/"service",key,start_worker=False)
        with TestClient(app,base_url="http://localhost") as client:
            data={"mode":"align_romaji","lyrics_format":case["fmt"],"track":case["track"],
                  "timing_model":"timing-default","manual_fusion":str(mode!="fusion_disabled").lower(),
                  "karaoke":"false","device":"cpu"}
            files={"media":("fixture.wav",b"synthetic media fixture; decode patched")}
            if case["id"] in ("pipe","auto_mixed"):
                files["lyrics_file"]=("fixture.txt",case["source"].encode("utf8"))
            else:
                data["lyrics"]=case["source"]
            before = perf_counter()
            resp=client.post("/api/v1/subtitles/jobs",headers={"X-Aegisub-Key":key},files=files,data=data)
            receipt["http_status"]=resp.status_code
            if resp.status_code == 422 and case.get("error") == "empty_input":
                receipt["errors"]=["empty_input"]
            else:
                assert resp.status_code == 202, (case["id"],resp.status_code)
                job=resp.json(); params=job["params"]; job_dir=app.state.store.directory(job["id"])
                assert params["mode"] == "align_romaji" and params["track"] == case["track"]
                assert (job_dir/"inputs"/"lyrics.txt").read_text(encoding="utf8") == case["source"]
                assert app.state.store.claim()["id"] == job["id"]
                try:
                    execute(job_dir)
                except ValueError:
                    if case.get("error") not in ("invalid_input","insufficient_audio"):
                        raise
                    receipt["errors"]=[case["error"]]
                    app.state.store.finish(job["id"],"failed",case["error"])
                    assert not (job_dir/"result_manifest.json").exists()
                else:
                    app.state.store.finish(job["id"],"succeeded")
                    summary=json.loads((job_dir/"result_manifest.json").read_text(encoding="utf8"))
                    result=json.loads((job_dir/"artifacts"/"result.json").read_text(encoding="utf8"))
                    receipt["fusion"]=result["manual_fusion"]
                    receipt["checkpoints"]=result["checkpoints"]
                    status,reasons,lines,counts=inspect_result(result, receipt["source"], len(audio)//160)
                    receipt.update(status=status, errors=reasons, counts=counts)
                    if status=="valid":
                        receipt["prediction"]={"recording_id":case["id"],"family_id":receipt["reference"]["family_id"],
                                               "duration_cs":result["duration"],"lines":lines,
                                               "effective_path":mode,"effective_fusion":result["manual_fusion"]["status"],
                                               "fallback":result["manual_fusion"]["status"] in ("mixed","fallback","unavailable","incompatible")}
                        receipt["export"]=_export_receipt(client,job["id"],key,job_dir,result)
                    assert summary["lines"]==counts["lines"] and summary["units"]==counts["units"]
                    assert summary["check_lines"]==counts["check_lines"]
            receipt["wall_ms"]=round((perf_counter()-before)*1000,3)
            if receipt["prediction"] is not None:
                receipt["prediction"]["runtime_ms"]=max(1,round(receipt["wall_ms"]))
        receipt["asr_calls"]=sum(g.call_count for g in guards[:3])
        receipt["decode_calls"]=decode.call_count
        receipt["timing_predict_calls"]=predict.call_count
        receipt["fusion_calls"]=fusion.call_count
        receipt["synthetic_encoder_calls"]=frontend.call_count
        assert not receipt["asr_calls"] and guards[-1].call_count==0
        if receipt["decode_calls"]:
            assert decode.call_args.args[1] == case["track"]
    if receipt["expected_rejection"]:
        assert receipt["status"] == "rejected"
    if case.get("mapping_error"):
        assert receipt["status"] == "invalid"
    return receipt


def run_baseline():
    from .manual_fusion import BINDINGS, DEPLOYED_CONFIG, VERSION
    from .network import VERSION as TIMING_VERSION
    # Record the declared immutable production bindings, not installed real files.
    dependencies={}
    for package in ("numpy", "torch", "SudachiPy", "SudachiDict-core"):
        try:
            dependencies[package]=version(package)
        except PackageNotFoundError:
            dependencies[package]="unknown"
    declared={"source_revision":BASE_REVISION,"fixture_dependency_versions":dependencies,"timing_model_id":"timing-default",
              "timing_network":TIMING_VERSION,"fusion_version":VERSION,
              "fusion_config":list(DEPLOYED_CONFIG),"declared_model_bindings":dict(BINDINGS),
              "acoustic_measurement":False}
    receipts=[]
    # Keep every temporary service DB, artifact and synthetic asset within
    # this checkout; no writes to system-wide temp or model caches.
    temp_root = Path(__file__).resolve().parents[2] / "outputs"
    temp_root.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix=".ka01-synthetic-", dir=temp_root) as temp:
        root=Path(temp)
        for case in CASES:
            for mode in PATHS:
                receipts.append(run_case(case,mode,root/f"{case['id']}-{mode}"))
    path_counts={}
    for path in PATHS:
        selected=[r for r in receipts if r["path"]==path]
        status=Counter(r["status"] for r in selected)
        path_counts[path]={"jobs":len(selected),**{s:status[s] for s in ("valid","invalid","missing","rejected")},
                          "lines":sum(r["counts"]["lines"] for r in selected),
                          "units":sum(r["counts"]["units"] for r in selected),
                          "check_lines":sum(r["counts"]["check_lines"] for r in selected),
                          "asr_calls":sum(r["asr_calls"] for r in selected),
                          "fusion_status":dict(Counter(r.get("fusion",{}).get("status","not_run") for r in selected))}
    return {"schema":SCHEMA,"evidence":"synthetic_only","comparator":declared,
            "cases":receipts,"aggregate":path_counts}


if __name__=="__main__":
    print(json.dumps(run_baseline(),ensure_ascii=True,indent=2,sort_keys=True))
