"""Recover lyrics from bounded, previously uncovered vocal regions.

Never requests lyrics from external providers. Re-decodes only a user's
local audio. Existing lines and unit timings are immutable.
"""
from collections import Counter
from copy import deepcopy
import re

import numpy as np

from ..ass import render
from .align import project
from .japanese import phrases
from .review import LOW_ASR, UNCERTAIN_READING, drift_reasons, mark, reasons
from .units import latin
from .vad import uncovered_regions

RECOVERED = "RECOVERED_LYRICS"
DEFAULT = {"threshold": .85, "minimum": 25, "margin": 12, "max_frames": 500,
           "limit": 20, "min_logprob": -.65, "min_word_prob": .6, "max_no_speech": .4}


def decode_windows(audio, regions, whisper):
    """Retry each unclaimed clip independently; retain the actual ASR evidence."""
    decoded = []
    for a,b in regions:
        clip = audio[a*320:min(len(audio),b*320)]
        try:
            segments,_ = whisper.transcribe(
                clip, language="ja", task="transcribe", word_timestamps=True,
                beam_size=5, temperature=0., condition_on_previous_text=False,
                vad_filter=False)
            raw=[]
            for s in segments:
                raw.append(dict(text=s.text.strip(), start=float(s.start), end=float(s.end),
                                avg_logprob=float(s.avg_logprob), no_speech_prob=float(s.no_speech_prob),
                                words=[float(w.probability) for w in s.words or []
                                       if w.probability is not None]))
            decoded.append({"start":a,"end":b,"segments":raw})
        except (ValueError,RuntimeError,OSError) as exc:
            decoded.append({"start":a,"end":b,"segments":[],"error":type(exc).__name__})
    return decoded


def eligible(seg, a, b, probability, cfg):
    text=seg["text"]
    if not text or not re.search(r"[\u3040-\u30ff\u3400-\u9fff]",text):
        return None,"non_japanese"
    if re.fullmatch(r"(?:ご視聴ありがとうございました|チャンネル登録お願いします)[。!！ ]*",text):
        return None,"boilerplate"
    raw=[seg["avg_logprob"],seg["no_speech_prob"],seg["start"],seg["end"],*seg["words"]]
    if not np.isfinite(raw).all() or not seg["words"] or seg["avg_logprob"]<cfg["min_logprob"] or seg["no_speech_prob"]>cfg["max_no_speech"] or np.mean(seg["words"])<cfg["min_word_prob"]:
        return None,"asr_confidence"
    start=max(a,min(b,a+round(seg["start"]*50)))
    end=max(start,min(b,a+round(seg["end"]*50)))
    rows,uncertain=phrases(text)
    count=sum(map(len,rows))
    if count<2 or end-start<4*count or end-start<12:
        return None,"density"
    if np.mean(probability[start:end])<.65:
        return None,"activity"
    return dict(rows=rows,text=text,start=start,end=end,uncertain=uncertain,
                avg_logprob=seg["avg_logprob"],no_speech=seg["no_speech_prob"],
                word_prob=float(np.mean(seg["words"]))),None


def recover_result(result, scores, probability, decoded, cfg=None, tag="off", prior=None, onset_scale=1.):
    """Add accepted new lines without re-aligning or rewriting retained lines."""
    cfg={**DEFAULT,**(cfg or {})}
    # Match the exact configured window set: malformed cache or accidental
    # user input must not insert a line inside existing source coverage.
    allowed=set(uncovered_regions(result,probability,**{k:cfg[k] for k in
                ("threshold","minimum","margin","max_frames","limit")}))
    lines=deepcopy(result["lines"])
    source=deepcopy(result.get("transcript",[]))
    old_count=len(lines)
    rejects=Counter()
    accepted=0
    used=set()
    original_intervals=[(l["start"],l["end"]) for l in lines]
    for window in decoded:
        a,b=int(window["start"]),int(window["end"])
        if (a,b) not in allowed or (a,b) in used:
            rejects["invalid_window"]+=1
            continue
        used.add((a,b))
        if window.get("error"):
            rejects["decode_error"]+=1
            continue
        items=[]
        for seg in window["segments"]:
            item,why=eligible(seg,a,b,probability,cfg)
            if why:
                rejects[why]+=1
            else:
                if items and item["start"]<items[-1]["end"]:
                    rejects["overlapping_asr"]+=1
                    continue
                items.append(item)
        rows=[row for item in items for row in item["rows"]]
        if not rows:continue
        if b-a<4*sum(map(len,rows)):
            rejects["density"]+=1
            continue
        try:
            block=project(scores[a:b], rows, result["duration"], tag,2*a,prior=prior,
                          onset_scale=onset_scale)["lines"]
        except (ValueError,RuntimeError):
            rejects["alignment"]+=1
            continue
        if any(l["start"]<y and x<l["end"] for l in block for x,y in original_intervals):
            rejects["overlap_existing"]+=1
            continue
        offset=0
        for item in items:
            index=len(source)
            selected=block[offset:offset+len(item["rows"])]
            offset+=len(selected)
            source.append(dict(japanese=item["text"],start=2*item["start"],end=2*item["end"],
                               rows=[],region_frames=[a,b],recovered=True,
                               asr={"avg_logprob":item["avg_logprob"],"no_speech_prob":item["no_speech"],
                                    "word_prob":item["word_prob"]}))
            for l in selected:
                l["source_index"]=index
                l["recovered"]=True
                codes={RECOVERED}
                if item["uncertain"]:codes.add(UNCERTAIN_READING)
                mark(l,reasons(l)|codes|drift_reasons(l,2*item["start"],2*item["end"]))
                lines.append(l)
        accepted+=1
    if len(lines)==old_count:
        return {**result,"recovery":{"status":"applied","windows":len(allowed),
                                     "attempted":len(used),"accepted_windows":0,
                                     "recovered_lines":0,"recovered_units":0,"rejected":dict(rejects)}}
    # Restore chronological order and rebuild all pointers. Original text,
    # times, flags and source metadata are kept; only indices may change.
    order=sorted(range(len(source)),key=lambda k:(source[k]["start"],source[k]["end"],k))
    remap={old:new for new,old in enumerate(order)}
    source=[source[k] for k in order]
    for s in source:s["rows"]=[]
    lines.sort(key=lambda l:(l["start"],l["end"]))
    for i,l in enumerate(lines):
        l["source_index"]=remap[l["source_index"]]
        source[l["source_index"]]["rows"].append(i)
        for w in l["words"]:w["segment"]=i
    return {**result,"lines":lines,"transcript":source,"ass":render(lines,tag),
            "recovery":{"status":"applied","windows":len(allowed),"attempted":len(used),
                        "accepted_windows":accepted,"recovered_lines":len(lines)-old_count,
                        "recovered_units":sum(len(l["words"]) for l in lines if l.get("recovered")),
                        "rejected":dict(rejects)}}
