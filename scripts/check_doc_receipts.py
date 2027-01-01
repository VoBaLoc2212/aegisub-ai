"""Validate declared SHA-256 receipts in tracked public Markdown.

No artifact/weight hashing and no private-report or output traversal. This
checker only validates bytes and the shape of explicit digest declarations.
"""
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys


ROOT=Path(__file__).resolve().parents[1]
SHA=re.compile(r"(?<![\w-])SHA-?256\b",re.I)
HEX=re.compile(r"[0-9a-fA-F]{64}\Z")
LIST_HEADER=re.compile(r"SHA-?256(?:[ \t]*\([^)]*\)|\))?[ \t]*:[ \t]*$",re.I)
BULLET=re.compile(r"^[ \t]*[-*+][ \t]+(.+)$")
HEADING=re.compile(r"^[ \t]*#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$")
RECEIPT_LABEL=re.compile(r"\b(?:aggregate|receipts?|checkpoint|manifest|model|source|digests?|hashes?|lock|training)\b",re.I)
FENCE=re.compile(r"^[ \t]*(`{3,}|~{3,})")
EXEC_LABEL=re.compile(r"(?:Aggregate|Original generated report|Measured source)[ \t]+$",re.I)


@dataclass(frozen=True,order=True)
class Violation:
    line: int
    reason: str


def _digest_like(token):
    """Recognize bare digest tokens, not nearby explanatory prose."""
    return bool(re.fullmatch(r"[0-9A-Za-z]{8,}",token) and (
        len(token)>=32 or re.fullmatch(r"[0-9a-fA-F]+",token)
        or any(ch.isdigit() for ch in token)))


def _token(rest):
    """Return (candidate, code_literal, balanced_markup, trailing_text).

    Sentence punctuation after a bare token does not belong to its digest.
    Code-literal contents are taken verbatim, excluding only delimiters.
    """
    text=rest.lstrip(" \t")
    if text.startswith("`"):
        end=text.find("`",1)
        if end<0:
            return text[1:],True,False,""
        return text[1:end],True,True,text[end+1:].strip()
    m=re.match(r"\S+",text)
    if m is None:
        return "",False,True,""
    raw=m.group(0)
    return raw.rstrip(".,;)]"),False,True,text[m.end():].strip()


def _error_for(token,balanced):
    if not balanced or HEX.fullmatch(token) is None:
        return "declared SHA-256 must be exactly 64 hexadecimal digits"
    return None


def _receipt_list(lines,start):
    """Parse the contiguous bullet block under an explicit receipt header.

    Supported fields: '- Label: `digest`', '- Label `digest`', or
    '- `path/name`: digest'. Stop at the first non-bullet (including blank)
    after the first entry, so unrelated prose/lists are not inferred.
    """
    index=start
    while index<len(lines) and not lines[index].strip():
        index+=1
    entries=[]
    first_indent=None
    while index<len(lines):
        m=BULLET.match(lines[index])
        if not m:
            break
        indent=len(lines[index][:len(lines[index])-len(lines[index].lstrip(" \t"))].expandtabs(4))
        if first_indent is None:
            first_indent=indent
        elif indent<first_indent:
            break
        body=m.group(1).strip()
        # A path label can contain a colon inside backticks; find the last
        # separator outside code spans, not a colon embedded in that label.
        outside=True
        sep=-1
        for pos,ch in enumerate(body):
            if ch=="`":
                outside=not outside
            elif ch==":" and outside:
                sep=pos
        if sep>=0:
            rest=body[sep+1:].strip()
        else:
            parts=body.rsplit(None,1)
            rest=parts[1] if len(parts)==2 else ""
        token,_,balanced,_=_token(rest)
        entries.append((index+1,_error_for(token,balanced)))
        index+=1
    return entries


def check_bytes(data):
    """Return line-only violations; never return document text or digest."""
    findings=set()
    line=1
    for byte in data:
        if (byte<32 and byte not in (9,10,13)) or byte==127:
            findings.add(Violation(line,f"unexpected ASCII control byte 0x{byte:02x}"))
        if byte==10:
            line+=1
    try:
        # Treat an optional UTF-8 BOM as encoding, not document content.
        text=data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        findings.add(Violation(data.count(b"\n",0,exc.start)+1,"invalid UTF-8 Markdown"))
        return sorted(findings)
    # Split only on LF, not Python's wider list of Unicode/control separators.
    lines=[line.rstrip("\r") for line in text.split("\n")]
    execution_receipt=False
    fence=None
    consumed_list_headers=set()
    for i,line in enumerate(lines):
        num=i+1
        marker=FENCE.match(line)
        if marker:
            run=marker.group(1)
            if fence is None:
                fence=(run[0],len(run))
            elif run[0]==fence[0] and len(run)>=fence[1] and not line[marker.end():].strip():
                fence=None
            continue
        if fence is not None:
            continue
        heading=HEADING.match(line)
        if heading:
            execution_receipt=heading.group(1).strip().casefold()=="execution receipt"
        list_marker=LIST_HEADER.search(line)
        if list_marker and (RECEIPT_LABEL.search(line[:list_marker.start()]) or not line[:list_marker.start()].strip(" \t-*#")):
            entries=_receipt_list(lines,i+1)
            if entries:
                consumed_list_headers.add(i)
                for index,error in entries:
                    if error:
                        findings.add(Violation(index,error))
        for m in SHA.finditer(line):
            rest=line[m.end():]
            delim=re.match(r"^[ \t]*[:=]",rest)
            explicit_separator=delim is not None
            if explicit_separator:
                if i in consumed_list_headers:
                    continue
                rest=rest[delim.end():]
            inline_label=execution_receipt and EXEC_LABEL.search(line[:m.start()]) is not None
            # A declaration may put its value on the following line, but
            # ordinary continuing prose after a bare marker is not a field.
            value_line=num
            if not rest.strip():
                j=i+1
                while j<len(lines) and not lines[j].strip():
                    j+=1
                rest=lines[j] if j<len(lines) else ""
                value_line=j+1 if j<len(lines) else num
            # A bare marker followed by punctuation/parenthetical prose
            # isn't a digest declaration; a list header was handled above.
            if not explicit_separator and not inline_label and not rest[:1].isspace() and not rest.startswith("`") and value_line==num:
                continue
            token,literal,balanced,tail=_token(rest)
            candidate_like=_digest_like(token)
            # Explicit assignment/key with one value, code literal, or
            # recognizable digest. Multi-word explanatory prose after a
            # generic colon is not inferred to be a hash field.
            key_value=explicit_separator and (not tail or literal or candidate_like
                       or bool(re.match(r"\s*\S+[.,;][ \t]",rest)))
            literal_field=literal and (explicit_separator or inline_label or candidate_like
                         or not tail or tail[:1] in ".,;)]")
            declared=literal_field or inline_label or key_value or candidate_like
            if not declared:
                continue
            error=_error_for(token,balanced)
            if error:
                findings.add(Violation(value_line,error))
    return sorted(findings)


def tracked_public_markdown(root=ROOT):
    """Read tracked docs and root README only, not workspace output trees."""
    listed=subprocess.check_output(["git","ls-files","-z","--","README.md","docs"],cwd=root)
    for name in listed.decode("utf-8").split("\0"):
        if not name:
            continue
        p=Path(name)
        if p.suffix.lower()!=".md" or (p.as_posix()!="README.md" and p.parts[0]!="docs"):
            continue
        path=root/p
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("Unsupported public Markdown symlink: "+p.as_posix())
        yield p,path


def main():
    count=errors=0
    for relative,path in tracked_public_markdown():
        count+=1
        for violation in check_bytes(path.read_bytes()):
            errors+=1
            print(f"{relative.as_posix()}:{violation.line}: {violation.reason}",file=sys.stderr)
    if errors:
        print(f"Documentation receipt check failed: {errors} violation(s)",file=sys.stderr)
        return 1
    print(f"Documentation receipt check passed: {count} tracked public Markdown files")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
