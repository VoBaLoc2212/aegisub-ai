"""Combine two Japanese ASR views, a personal Romaji lexicon and within-song repeats."""
from collections import Counter
from copy import deepcopy
from difflib import SequenceMatcher
import re

import numpy as np
import torch
from torch.nn import functional as F

from ..ass import render, timestamp
from ..v2.automatic import automatic_project
from ..v2.align import project
from ..v2.duration import retime
from ..v2.review import LOW_ASR, LOW_ONSET, UNIT_DURATION, mark, reasons, unit_reasons
from ..v2.units import latin
from .recognition_v2 import display_units


def units(line):
    return [latin(w["text"]) for w in line["words"]]


def align_votes(words, alternatives):
    """Map substitutions between exact neighboring runs, without moving time slots."""
    out = [None] * len(words)
    if not alternatives:
        return out
    match = SequenceMatcher(None, words, alternatives, autojunk=False)
    for kind, a, b, c, d in match.get_opcodes():
        if kind == "equal" or (kind == "replace" and b-a == d-c <= 2 and match.ratio() >= .55):
            out[a:b] = alternatives[c:d]
    return out


def personal(token, lex):
    # Common doubled consonants can be written as a single onset in karaoke.
    plain = re.sub(r"^([bcdfghjklmpqrstvwxyz])\1", r"\1", token)
    counts = lex["units"]
    if plain != token and counts.get(plain, 0) >= max(12, 8*counts.get(token, 0)):
        return plain
    return token


def repeats(lines, hidden):
    """Match separated occurrences by normalized acoustic contour and phonetic similarity."""
    if not lines:
        return {}
    x = hidden.float()
    x = x - x.mean(0)
    seq = [units(l) for l in lines]
    shapes = []
    for line in lines:
        a, b = line["start"]//2, (line["end"]+1)//2
        pooled = F.adaptive_avg_pool1d(x[a:b].T[None], 8)
        shapes.append(F.normalize(pooled, dim=1).flatten())
    h = torch.stack(shapes)
    sim = (h @ h.T / 8).numpy()
    found = {}
    for i, line in enumerate(lines):
        if len(seq[i]) < 5 or line.get("recovered"):
            continue
        best = .0
        for j, other in enumerate(lines):
            if (abs(line["start"]-other["start"]) < 1200 or other.get("recovered")
                    or sim[i,j] < .44 or len(seq[j]) < 5):
                continue
            ratio = SequenceMatcher(None, seq[i], seq[j], autojunk=False).ratio()
            if ratio >= .68 and ratio + sim[i,j] > best:
                best = ratio + sim[i,j]
                found[i] = j
    return found


@torch.inference_mode()
def token_views(net, x, y, line, vocab):
    a = max(0, line["start"]//2-6)
    b = min(len(x), len(y), (line["end"]+1)//2+6)
    if not 0 < b-a <= 1400:
        return [], []
    batch = torch.stack((x[a:b], y[a:b])).to(next(net.parameters()).device, dtype=torch.float32)
    prob = net.ctc(net(batch)).float().softmax(-1).cpu().numpy()
    views = []
    for p in prob:
        ids = p.argmax(-1)
        views.append([vocab[k] for t,k in enumerate(ids) if 0 < k < len(vocab) and
                      (t == 0 or ids[t-1] != k)])
    return views


def prepare(result, hidden, separated, net, vocab, segments, scores, prior):
    try:
        raw = automatic_project(scores, segments, result["duration"], tag="off")
        second = retime(raw, scores, prior, onset_scale=1.9)["lines"]
    except ValueError:
        second = []
    other = [(w, LOW_ASR not in reasons(l)) for l in second for w in l["words"]]
    lines = result["lines"]
    repeat = repeats(lines, hidden)
    evidence = []
    for i, line in enumerate(lines):
        tokens = units(line)
        neighbors = [(latin(w["text"]), strong) for w,strong in other
                     if line["start"]-8 <= w["start"] < line["end"]-2]
        text = [u for u,_ in neighbors]
        strong = bool(text) and all(ok for _,ok in neighbors)
        alt = units(lines[repeat[i]]) if i in repeat else []
        confident_repeat = i in repeat and not lines[repeat[i]]["review"]
        a,b = token_views(net, hidden, separated, line, vocab)
        evidence.append(dict(ctc=[a, b], votes=[align_votes(tokens, z) for z in (text, alt, a, b)],
                             clean_asr=strong, clean_repeat=confident_repeat, repeat=repeat.get(i),
                             agreement=[SequenceMatcher(None, tokens, z, autojunk=False).ratio()
                                        for z in (text, alt, a, b)]))
    return evidence


def propose(tokens, info, lex, mode):
    output = []
    for j, (old, votes) in enumerate(zip(tokens, zip(*info["votes"]))):
        second, repeated, mix, voice = votes
        word = old
        # A different repeat must also have local acoustic support.
        if repeated and repeated != old and repeated in (mix, voice) and repeated == second:
            word = repeated
        elif mode >= 1 and mix and mix == voice and mix == second:
            word = mix
        elif mode >= 2 and mix and mix == voice and mix == repeated:
            word = mix
        elif mode >= 2 and second and second in (mix, voice) and info["clean_asr"]:
            word = second
        elif mode >= 3 and mix and mix == voice and old != mix:
            # Require a seen context before accepting a CTC-only substitution.
            left = lex["pairs"].get(tokens[j-1]+" "+mix, 0) if j else 0
            right = lex["pairs"].get(mix+" "+tokens[j+1], 0) if j+1 < len(tokens) else 0
            if left + right >= 6:
                word = mix
        if word != old and (lex["units"].get(word, 0) < 2 or
                            personal(old, lex) == word or personal(word, lex) == old):
            word = old
        short = personal(word, lex)
        if short != word and short == second and short in (mix, voice):
            word = short
        output.append(word)
    return output


def repair(line, scores, radius):
    """Resolve weak starts only by moving to real nearby peaks, within local bounds."""
    ws = line["words"]
    for k,w in enumerate(ws):
        if w["prob"] >= .25 or not radius:
            continue
        previous = max(ws[k-1]["start"]+10, ws[k-1]["end"]-4) if k else w["start"]
        left = max((previous+1)//2, w["start"]//2-radius)
        right = min((w["end"]-10)//2, w["start"]//2+radius, len(scores)-1)
        if right < left:
            continue
        best = left + int(np.argmax(scores[left:right+1,-2]))
        strength = float(1 / (1 + np.exp(-np.clip(scores[best,-2], -10, 10))))
        if strength >= .40:
            if k:
                ws[k-1]["end"] = min(ws[k-1]["end"], 2*best)
            w.update(start=2*best, prob=round(strength, 4))
    if radius:
        for k,w in enumerate(ws[:-1]):
            if w["end"] - w["start"] == 8 and ws[k+1]["start"] >= w["start"]+10:
                w["end"] += 2
    line["start"] = ws[0]["start"]
    line["label"] = timestamp(line["start"])+" - "+timestamp(line["end"])


def loop_replacement(line, info, scores, prior, duration, index):
    # Require repetition inside a flagged line and disagreement with both acoustic views.
    old = units(line)
    if (not line["review"] or len(old) < 8 or len(set(old)) > .35*len(old)
            or max(info["agreement"][2:]) > .4):
        return None
    mix, voice = info["ctc"]
    start, stop = (line["start"]+1)//2, line["end"]//2
    if not mix or not voice or stop-start < 4*len(mix):
        return None
    agreement = SequenceMatcher(None, mix, voice, autojunk=False).ratio()
    if agreement < .30 or len(set(mix)) < 2 or len(mix) > 32:
        return None
    predicted = project(scores[start:stop], [mix], duration, "off", start*2,
                        prior=prior, onset_scale=1.9)["lines"][0]
    if predicted["start"] < line["start"] or predicted["end"] > line["end"]:
        return None
    for w in predicted["words"]:
        w["segment"] = index
    revised = dict(line, **predicted)
    mark(revised, reasons(predicted) | reasons(line) | {"REPEATED_ASR_RESCUE"})
    return revised


def combine(result, evidence, scores, lex, cfg, prior, tag="kf"):
    lines = deepcopy(result["lines"])
    stats = Counter()
    audit = []
    for i,(line,info) in enumerate(zip(lines,evidence,strict=True)):
        if line.get("recovered"):
            continue
        old = units(line)
        rescued = loop_replacement(line, info, scores, prior, result["duration"], i)
        if rescued is not None:
            lines[i] = rescued
            stats["rescued"] += 1
            audit.append(dict(line=i, original=line, action="repeated_asr_rescue"))
            continue
        new = propose(old, info, lex, cfg["mode"])
        before = reasons(line)
        if new != old:
            for w, token, prev in zip(line["words"], new, old):
                if token != prev:
                    w["text"] = display_units([token], [w])[0]
                    stats["changes"] += 1
            line["text"] = "".join(w["text"] for w in line["words"])
        if info["repeat"] is not None:
            stats["repeats"] += 1
        repair(line, scores, cfg["radius"])
        codes = (before - {LOW_ONSET, UNIT_DURATION}) | unit_reasons(line["words"])
        second, chorus, a, b = info["agreement"]
        if (LOW_ASR in codes and old == new and len(old) >= 4
                and ((info["clean_asr"] and second >= .95) or
                     (info["clean_repeat"] and chorus == 1.) or
                     (second == 1. and min(a,b) >= .8))
                and max(a,b) >= cfg["agreement"]):
            codes.remove(LOW_ASR)
            stats["confirmed"] += 1
        mark(line, codes)
        if new != old or codes != before or info["repeat"] is not None:
            audit.append(dict(line=i, repeat=info["repeat"], agreement=info["agreement"],
                              old=sorted(before), new=sorted(codes), changed=new != old))
    return dict(result, lines=lines, ass=render(lines, tag),
                singing=dict(stats=dict(stats), audit=audit, config=cfg))
