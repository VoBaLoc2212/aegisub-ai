"""WL02: offline references and target-blind predictor inputs, no file IO."""
from collections import Counter
import re
from ..ass import read_time

LIMIT_BYTES = 5 * 1024 * 1024
TAG = re.compile(r"\{\\(kf|ko|k|K)(\d+)\}([^{}\\]*)")
SCHEMA = "wl02-reference-v1"


def _fields(raw, fmt):
    index = fmt.index("text")
    left = raw.split(",", index)
    if len(left) != index + 1:
        raise ValueError("invalid_fields")
    right_count = len(fmt) - index - 1
    right = left[-1].rsplit(",", right_count)
    if len(right) != right_count + 1:
        raise ValueError("invalid_fields")
    return dict(zip(fmt, left[:-1] + right, strict=True))


def _line(fields, number):
    start, end = (read_time(fields[k]) for k in ("start", "end"))
    if not 0 <= start < end <= 3599999:
        raise ValueError("invalid_line_time")
    if fields.get("effect", "").strip():
        raise ValueError("event_effect")
    payload = fields["text"]
    units, cursor, pos, char = [], start, 0, 0
    while pos < len(payload):
        m = TAG.match(payload, pos)
        if m is None:
            raise ValueError("unsupported_caption")
        length, fragment = int(m[2]), m[3]
        if cursor + length > end or (fragment and length == 0):
            raise ValueError("invalid_karaoke_duration")
        if len(units) >= 4096:
            raise ValueError("unit_budget")
        units.append(dict(index=len(units), start_cs=cursor, end_cs=cursor+length,
                          text=fragment, char_start=char, char_end=char+len(fragment),
                          rest=not bool(fragment.strip()), tag=m[1], implicit=False))
        cursor += length
        char += len(fragment)
        pos = m.end()
    text = "".join(u["text"] for u in units)
    # Do not turn ASS annotations into explicit predictor grammar.
    if not text.strip():
        raise ValueError("empty_text")
    if "|" in text or "-->" in text or any(c in text for c in "\r\n\t\x00"):
        raise ValueError("predictor_grammar_conflict")
    if cursor < end:
        units.append(dict(index=len(units), start_cs=cursor, end_cs=end, text="",
                          char_start=char, char_end=char, rest=True, tag=None, implicit=True))
    return dict(source_event=number, start_cs=start, end_cs=end, text=text, units=units)


def extract(source, *, style, layer):
    """Select exact owner-verified style/layer; preserve source order and loss accounting.

    An ASS track selection does not establish source audio/clock authorization.
    No reference timestamps, timing-derived separators or IDs enter primary text.
    """
    if not isinstance(source, str) or "\0" in source or len(source.encode("utf8")) > LIMIT_BYTES:
        raise ValueError("file_budget_or_encoding")
    if not isinstance(style, str) or not style or type(layer) is not int or layer < 0:
        raise ValueError("explicit_track_required")
    section, fmt, rows, outcomes, counts, events = "", None, [], [], Counter(), 0
    for number, raw in enumerate(source.lstrip("\ufeff").splitlines(), 1):
        if len(raw) > 65536:
            raise ValueError("line_budget")
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section, fmt = line.lower(), None
            continue
        if section != "[events]":
            continue
        kind, sep, data = raw.partition(":")
        if not sep:
            raise ValueError("malformed_event")
        if kind.strip().lower() == "format":
            fmt = [v.strip().lower() for v in data.split(",")]
            if len(fmt)>32 or len(set(fmt))!=len(fmt) or not {"layer","style","start","end","text"} <= set(fmt):
                raise ValueError("invalid_events_format")
            continue
        events += 1
        if events > 10000 or fmt is None:
            raise ValueError("event_budget_or_missing_format")
        reason, excluded_units = None, 0
        if kind.strip().lower() != "dialogue":
            reason = "non_dialogue"
        else:
            fields = _fields(data.removeprefix(" ") if fmt[0]=="text" else data, fmt)
            # Count only recognizable tags for excluded events, not invented units.
            excluded_units = len(TAG.findall(fields["text"]))
            if fields["style"].strip()!=style or fields["layer"].strip()!=str(layer):
                reason = "other_track"
            else:
                try:
                    row = _line(fields, number)
                except ValueError as e:
                    reason = str(e) if str(e) in {
                        "invalid_line_time","event_effect","unsupported_caption",
                        "invalid_karaoke_duration","unit_budget","empty_text",
                        "predictor_grammar_conflict"} else "invalid_line_time"
                else:
                    rows.append(row)
                    reason = "selected"
        counts[reason] += 1
        outcomes.append(dict(source_event=number, reason=reason,
                             recognized_excluded_tags=0 if reason=="selected" else excluded_units))
    if not events:
        raise ValueError("empty_events")
    # Prioritize fidelity over silently fixing unsorted or overlapping annotations.
    selected_units = sum(len(r["units"]) for r in rows)
    usable = bool(rows) and not (set(counts) - {"selected", "other_track", "non_dialogue"}) and not any(a["end_cs"]>b["start_cs"] for a,b in zip(rows,rows[1:]))
    predictor = "\n".join(row["text"] for row in rows) if usable else None
    return dict(schema=SCHEMA, primary_text=predictor, reference_rows=rows,
                outcomes=outcomes, aggregate=dict(events=events, selected=len(rows),
                  excluded=events-len(rows), selected_units=selected_units,
                  explicit_rests=sum(u["rest"] and not u["implicit"] for r in rows for u in r["units"]),
                  implicit_rests=sum(u["implicit"] for r in rows for u in r["units"]),
                  recognized_excluded_tags=sum(o["recognized_excluded_tags"] for o in outcomes),
                  reasons=dict(sorted(counts.items())), usable=usable))


def render_caption(row):
    """Reconstruct supported exact original karaoke caption; implicit tail not a tag."""
    return "".join("{\\%s%d}%s" % (u["tag"], u["end_cs"]-u["start_cs"], u["text"])
                   for u in row["units"] if not u["implicit"])


def explicit_input(text, *, condition, source_kind):
    """Separate optional user-provided input, never generated from a reference."""
    if source_kind != "independent_user_input" or condition not in ("user_pipes", "user_anchors"):
        raise ValueError("independent_input_required")
    if not isinstance(text,str) or not text.strip():
        raise ValueError("empty_input")
    lines = [x for x in text.splitlines() if x.strip()]
    if condition == "user_pipes" and (not any("|" in x for x in lines) or any("-->" in x for x in lines)):
        raise ValueError("condition_mismatch")
    if condition == "user_anchors" and not all("-->" in x for x in lines):
        raise ValueError("condition_mismatch")
    return {"condition":condition,"source_kind":source_kind,"text":text}


def readiness(candidate):
    """WL01 verification candidates are not admitted by rights alone."""
    return (candidate.get("scope")=="timing_and_recognition"
            and candidate.get("identity_verified") is True
            and candidate.get("permissions",{}).get("reference_extraction")=="allowed"
            and candidate.get("artifact_refs") is True
            and candidate.get("track_clock_verified") is True)
