"""KA07 synthetic-only conservative karaoke cut suggestions.

No producer, file, model or runtime Studio integration. Patterns are read
only from the fresh, checked-in KA02 synthetic task projection.
"""
from collections import Counter, defaultdict
from copy import deepcopy
import argparse
import json
import re
import unicodedata

from .units import tokenize
from .ka09_protocol import score_recording
from .ka02_unit_dataset import build_unit_manifest, read_task
from .ka02_fixtures import fixture_inputs

MAX_CHARS = 4096
DIGRAPH = re.compile(r"(?:ky|gy|sh|ch|ts|ny|hy|by|py|my|ry|ty|dy|sy|kw|gw)[aiueoāīūēō]", re.I)
LETTER = re.compile(r"[A-Za-zāīūēōĀĪŪĒŌ]")


def source_map(surface, normalized, *, body_span=None, kind="source-span", uncertain=False):
    """Conserve source code points; Japanese row readings have no inverse map."""
    if not isinstance(surface, str) or not isinstance(normalized, str) or not 0 < len(normalized) <= MAX_CHARS:
        raise ValueError("source_shape")
    a, b = body_span if body_span is not None else (0, len(surface))
    if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(surface) or len(surface) > MAX_CHARS:
        raise ValueError("source_span")
    body = surface[a:b]
    if kind == "reading-row":
        return {"surface": surface, "normalized": normalized, "body_span": [a, b],
                "segments": [{"source": [a, b], "normalized": [0, len(normalized)]}],
                "locked_pipes": [], "legal_cuts": [], "reason": "reading_uncertain" if uncertain else "reading_mapping_ambiguous"}
    if kind != "source-span" or uncertain or body.replace("|", "") != normalized:
        return {"surface": surface, "normalized": normalized, "body_span": [a, b],
                "segments": [], "locked_pipes": [], "legal_cuts": [],
                "reason": "reading_uncertain" if uncertain else "source_text_mismatch"}
    segments, pipes = [], []
    n = 0
    for i, char in enumerate(body, a):
        if char == "|":
            pipes.append(n)
        else:
            segments.append({"source": [i, i+1], "normalized": [n, n+1]})
            n += 1
    if any(x <= 0 or x >= n for x in pipes) or len(set(pipes)) != len(pipes):
        raise ValueError("invalid_explicit_pipe")
    # Deliberately conservative: letters only, no punctuation, whitespace,
    # grapheme-combining sequence or internal Japanese Romaji digraph cuts.
    forbidden = {i for m in DIGRAPH.finditer(normalized) for i in range(m.start()+1, m.end())}
    legal = [i for i in range(1, n) if i not in forbidden
             and LETTER.fullmatch(normalized[i-1]) and LETTER.fullmatch(normalized[i])
             and not unicodedata.combining(normalized[i])]
    return {"surface": surface, "normalized": normalized, "body_span": [a, b], "segments": segments,
            "locked_pipes": pipes, "legal_cuts": legal, "reason": None}


def _spans(row):
    n, time, result = 0, row["start_cs"], []
    if (not isinstance(row["text"], str) or not row["text"].strip() or len(row["text"]) > MAX_CHARS
            or not isinstance(row["units"], list) or not 0 < len(row["units"]) <= MAX_CHARS
            or type(time) is not int or type(row["end_cs"]) is not int or not 0 <= time < row["end_cs"] <= 3599999):
        raise ValueError("invalid_row")
    for side in ("start","end"):
        if "locked_"+side+"_cs" in row and row["locked_"+side+"_cs"] != row[side+"_cs"]:
            raise ValueError("invalid_anchor")
    seen = set()
    for unit in row["units"]:
        text = unit["text"]
        a, b = unit["start_cs"], unit["end_cs"]
        if (not isinstance(text, str) or type(unit["rest"]) is not bool or unit["rest"] != (not text.strip())
                or type(a) is not int or type(b) is not int or not time <= a < b <= row["end_cs"]
                or unit["id"] in seen):
            raise ValueError("invalid_unit")
        for side in ("start","end"):
            if "locked_"+side+"_cs" in unit and unit["locked_"+side+"_cs"] != unit[side+"_cs"]:
                raise ValueError("invalid_anchor")
        seen.add(unit["id"])
        result.append((n, n+len(text), unit))
        n += len(text)
        time = b
    if not result or "".join(x[2]["text"] for x in result) != row["text"]:
        raise ValueError("text_not_conserved")
    return result


def cuts(row):
    return sorted({b for _, b, _ in _spans(row) if 0 < b < len(row["text"])})


def _locks(row, confirmed, spans):
    previous = None
    lock = set(confirmed)
    n = len(row["text"])
    for a, b, u in spans:
        if u["rest"] or "locked_start_cs" in u or "locked_end_cs" in u:
            lock.update((a, b))
        if previous is not None and previous["end_cs"] < u["start_cs"]:
            lock.add(a)
        previous = u
    return {x for x in lock if 0 < x < n}


def _patterns(observations):
    """Exact normalized before-cut pattern only; conflict across families abstains."""
    groups = defaultdict(lambda: defaultdict(set))
    for text, before, after, family in observations:
        groups[(text, tuple(before))][tuple(after)].add(family)
    return {key: (next(iter(v)) if len(v) == 1 else None) for key, v in groups.items()}


def fixture_patterns():
    """Rebuild KA02's actual synthetic approval projection before pattern use."""
    fixture = fixture_inputs()
    args = tuple(fixture[k] for k in ("submissions", "authority", "mappings", "source_layouts"))
    manifest = build_unit_manifest(*args)
    view = read_task(manifest, "segmentation", *args)
    if view["evidence"] != "synthetic_only" or view["training_allowed"] is not False:
        raise ValueError("synthetic_scope_required")
    obs = []
    for e in view["examples"]:
        if (e["evidence"] != "synthetic" or e["training_authorized"] is not False
                or e["suggestion_only"] is not True or e["scopes"] != ["text"]):
            raise ValueError("segmentation_scope_required")
        ref = next(x for x in fixture["references"][e["family"]]["lines"] if x["id"] == e["line_id"])
        if cuts(ref) != e["before_cuts"] or e["locked_cuts"]:
            raise ValueError("pattern_layout_mismatch")
        obs.append((ref["text"], e["before_cuts"], e["after_cuts"], e["family"]))
    return _patterns(obs), {"manifest_receipt": view["manifest_receipt"], "approved_examples": len(obs),
                            "independent_families": len({x[3] for x in obs})}


def _retime(row, target, spans):
    """Keep exact existing spans and rests; interpolate new cuts mechanically."""
    nonempty = [(a,b,u) for a,b,u in spans if b > a]
    zero = defaultdict(list)
    for a,b,u in spans:
        if a == b:
            zero[a].append(deepcopy(u))
    old_ids = {u["id"] for _,_,u in spans}
    after, serial = [], 0

    def edge(a,b,u,offset):
        return u["start_cs"] + ((offset-a)*(u["end_cs"]-u["start_cs"]) + (b-a)//2)//(b-a)

    bounds = [0, *target, len(row["text"])]
    for a,b in zip(bounds, bounds[1:]):
        after.extend(zero.pop(a, []))
        exact = next((u for x,y,u in nonempty if x == a and y == b), None)
        if exact is not None:
            after.append(deepcopy(exact))
            continue
        left = next((x for x in nonempty if x[0] <= a < x[1]), None)
        right = next((x for x in nonempty if x[0] < b <= x[1]), None)
        if left is None or right is None or any(u["rest"] or "locked_start_cs" in u or "locked_end_cs" in u
                for x,y,u in nonempty if x < b and a < y):
            raise ValueError("rest_or_anchor_locked")
        start, end = edge(*left,a), edge(*right,b)
        if start >= end:
            raise ValueError("collapsed_unit")
        while True:
            serial += 1
            ident = f"{row['id']}:p{serial}"
            if ident not in old_ids:
                break
        after.append({"id":ident,"text":row["text"][a:b],"rest":False,"start_cs":start,"end_cs":end})
    after.extend(zero.pop(len(row["text"]), []))
    if zero:
        raise ValueError("rest_locked")
    result = {**deepcopy(row),"units":after}
    _spans(result)
    return result


def propose(row, mapping, patterns, *, confirmed=()):
    """Generate a reversible synthetic-only proposal; never alter input."""
    spans = _spans(row)
    if any(type(x) is not int or not 0 < x < len(row["text"]) for x in confirmed):
        raise ValueError("invalid_confirmed_cut")
    before = cuts(row)
    locked = sorted(_locks(row, confirmed, spans) | set(mapping["locked_pipes"]))
    def abstain(reason):
        return {"status":"abstain","reason":reason,"before_cuts":before,"locked_cuts":locked}
    if mapping["normalized"] != row["text"]:
        return abstain("source_text_mismatch")
    if mapping["reason"]:
        return abstain(mapping["reason"])
    if mapping["locked_pipes"]:
        return abstain("explicit_pipe_locked")
    if not set(locked) <= set(before):
        return abstain("invalid_confirmed_cut")
    key = (row["text"], tuple(before))
    if key not in patterns:
        return abstain("unmatched_pattern")
    target = patterns[key]
    if target is None:
        return abstain("conflicting_confirmations")
    target = list(target)
    if target == before:
        return abstain("no_change")
    if target != sorted(set(target)) or any(type(i) is not int or not 0 < i < len(row["text"]) for i in target):
        return abstain("invalid_pattern")
    if not set(locked) <= set(target):
        return abstain("locked_boundary")
    if not (set(before)^set(target)) <= set(mapping["legal_cuts"]):
        return abstain("illegal_cut")
    try:
        after = _retime(row,target,spans)
    except ValueError as exc:
        return abstain(str(exc))
    if cuts(after) != target:
        return abstain("cut_mismatch")
    return {"schema":"ka07-synthetic-proposal-v1","synthetic_only":True,"training_allowed":False,
            "status":"suggested","reason":"exact_approved_fixture_pattern",
            "before":deepcopy(row),"after":after,"mapping":deepcopy(mapping),
            "before_cuts":before,"after_cuts":target,"locked_cuts":locked,
            "added":sorted(set(target)-set(before)),"removed":sorted(set(before)-set(target))}


def _row(ident, texts, *, start=20, gap=False, edge_rest=False, inner_rest=False, review=False):
    units, pos = [], start
    seq = ([""] if edge_rest else []) + list(texts)
    if inner_rest:
        seq.insert(1,"")
    for i,text in enumerate(seq):
        if gap and i:
            pos += 7
        end = pos + (10 if not text else 20*len(text))
        units.append({"id":f"{ident}:u{i+1}","text":text,"rest":not text.strip(),"start_cs":pos,"end_cs":end})
        pos = end
    return {"id":ident,"text":"".join(seq),"start_cs":start,"end_cs":pos,"review":review,"units":units}


def synthetic_cases():
    """Fixed evaluation cases, independent families from approved pattern inputs."""
    cases = []
    def add(name,surface,*,normalized=None,kind="source-span",uncertain=False,confirmed=(),target=None,gap=False,
            edge_rest=False,inner_rest=False,editor_whole=False,review=False,repeat=False):
        normalized = normalized if normalized is not None else surface.replace("|","")
        text_units = [normalized] if editor_whole else tokenize(surface if kind=="source-span" else normalized)[0]
        row = _row("l1",text_units,gap=gap,edge_rest=edge_rest,inner_rest=inner_rest,review=review)
        items = [(row,source_map(surface,normalized,kind=kind,uncertain=uncertain),confirmed,target)]
        if repeat:
            repeat_row = _row("l2",text_units,start=row["end_cs"]+20)
            items.append((repeat_row,source_map(surface,normalized,kind=kind,uncertain=uncertain),confirmed,target))
        cases.append({"name":name,"control":"manual_editor" if editor_whole else "tokenizer","items":items})
    add("merge","kana",target=[],review=True)
    add("repeat","kana",target=[],repeat=True)
    # Same observable text/cuts, independently authored target differs:
    # demonstrates the exact-match heuristic is not generally reliable.
    add("same_text_alternate","kana",target=[2])
    add("explicit","ka|na",target=[2])
    add("confirmed","kana",confirmed=[2],target=[2])
    add("unknown","kaya",target=[2])
    add("punctuation","ka, na",target=[4])
    add("digraph","kyana",target=[3])
    add("reading","かな",normalized="kana",kind="reading-row",target=[2])
    add("unknown_reading","仮名",normalized="kana",kind="reading-row",uncertain=True,target=None)
    add("internal_rest","kana",inner_rest=True,target=[2])
    add("edge_rest","kana",edge_rest=True,target=[])
    add("gap","kana",gap=True,target=[2])
    add("split","kana",editor_whole=True,target=[2])
    return cases


def _metrics(c):
    return {**c,"precision":c["tp"]/(c["tp"]+c["fp"]) if c["tp"]+c["fp"] else None,
            "recall":c["tp"]/(c["tp"]+c["fn"]) if c["tp"]+c["fn"] else None}


def run():
    patterns,evidence = fixture_patterns()
    counts=defaultdict(Counter); reasons=Counter(); outcomes=[]; timing=defaultdict(Counter); changed_recordings=0
    for case in synthetic_cases():
        baseline,candidate=[],[]
        for row,mapping,confirmed,target in case["items"]:
            proposal=propose(row,mapping,patterns,confirmed=confirmed)
            suggested=proposal["status"]=="suggested"
            after=proposal["after"] if suggested else row
            baseline.append(deepcopy(row));candidate.append(deepcopy(after))
            c=counts[case["control"]];c["lines"]+=1;c["suggested"]+=int(suggested)
            if suggested:c["changed_cuts"]+=len(proposal["added"])+len(proposal["removed"])
            reasons[proposal["reason"]]+=1
            if target is None:c["unmatched_reference"]+=1
            else:
                c["reference_lines"]+=1
                for name,actual in (("baseline",set(cuts(row))),("candidate",set(cuts(after)))):
                    ref=set(target)
                    c[name+"_tp"]+=len(actual&ref);c[name+"_fp"]+=len(actual-ref);c[name+"_fn"]+=len(ref-actual)
                needed=set(cuts(row))^set(target);made=set(cuts(row))^set(cuts(after))
                c["required_edits"]+=len(needed);c["suggested_edits"]+=len(made)
                c["correct_edits"]+=len({x for x in needed&made if (x in cuts(after))==(x in target)})
            outcomes.append({"case":case["name"],"line":row["id"],"status":proposal["status"],"reason":proposal["reason"]})
        # Same fixed-ID reference for both arms, deliberately *not* an acoustic
        # benchmark; changed segmentation must fail KA09's identity gate.
        ref={"recording_id":"ka07-"+case["name"],"family_id":"ka07-family-"+case["name"],
             "duration_cs":max(x["end_cs"] for x in baseline)+50,"lines":baseline}
        changed_recordings+=baseline!=candidate
        for arm,lines in (("baseline",baseline),("candidate",candidate)):
            pred={**ref,"lines":lines,"effective_path":"default","effective_fusion":"applied","fallback":False,"runtime_ms":1}
            score=score_recording(ref,pred)
            d=timing[arm]
            for level in ("lines","units"):
                for k in ("reference","predicted","matched","joint50","joint100","unmatched_reference","extra_predictions"):
                    d[level+"_"+k]+=score[level][k]
            for k in ("check","review_units","unchecked","unchecked_misses","severe_unchecked"):
                d[k]+=score["workload"][k]
            d["problem_recordings"]+=bool(score["problems"])
    reports={}
    for mode,c in counts.items():
        reports[mode]={"lines":c["lines"],"reference_lines":c["reference_lines"],"unmatched_reference":c["unmatched_reference"],
                       "suggested":c["suggested"],"coverage":c["suggested"]/c["lines"],
                       "baseline":_metrics({k:c["baseline_"+k] for k in ("tp","fp","fn")}),
                       "candidate_if_accepted":_metrics({k:c["candidate_"+k] for k in ("tp","fp","fn")}),
                       "required_edits":c["required_edits"],"suggested_edits":c["suggested_edits"],"correct_edits":c["correct_edits"],
                       "edit_precision":c["correct_edits"]/c["suggested_edits"] if c["suggested_edits"] else None,
                       "edit_recall":c["correct_edits"]/c["required_edits"] if c["required_edits"] else None}
    return {"schema":"ka07-synthetic-report-v1","evidence":"synthetic_only","training_allowed":False,
            "approved_fixture_evidence":evidence,"controls":reports,"abstention_and_suggestion_reasons":dict(reasons),
            "cases":outcomes,"ka09_fixed_id_diagnostic":{"eligible":False,
            "reason":"changed_segmentation_requires_new_preregistered_projection_and_real_pairing",
            "changed_recordings":changed_recordings,"arms":{k:dict(v) for k,v in timing.items()}},
            "decision":"defer_production_suggestions_and_fitting"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview-fixture",action="store_true",help="print a checked-in synthetic proposal for isolated editor preview")
    args=parser.parse_args()
    if args.preview_fixture:
        patterns,_=fixture_patterns()
        row,mapping,confirmed,_=next(c for c in synthetic_cases() if c["name"]=="edge_rest")["items"][0]
        proposal=propose(row,mapping,patterns,confirmed=confirmed)
        print(json.dumps(proposal,ensure_ascii=True,sort_keys=True))
    else:
        print(json.dumps(run(),ensure_ascii=True,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
