# ADR 0030: Public Markdown receipt syntax guard

## Status

Accepted for documentation integrity (Issue #61).

## Context

The published V4 validation decision report at revision 6ac878e contained
one unexpected ASCII backspace byte in its original-report SHA-256
receipt. The original local generated report's verified digest is
`bc36628200eeb2c496f4578647fea8622d0814b4c39316b2ebcbcae80184d3e6`.
The public copy is corrected by replacing that one byte with ASCII b;
the original output and all decision tables, aggregate counts, renderer,
and serving/model semantics are unchanged.

## Decision

Add a standard-library documentation check to the existing Windows and
Ubuntu CI test jobs:

~~~text
python scripts/check_doc_receipts.py
~~~

It enumerates only Git-tracked public Markdown in docs/ and root
README.md. It does not traverse outputs/, private traces, features,
model weights or frozen-test data. ASCII control bytes other than tab
and ordinary CR/LF line endings (and ASCII DEL) are rejected. An invalid
UTF-8 document is also rejected. Diagnostics contain the public relative
filename, line and error category only, not the line's contents or digest.

Check explicit SHA-256 receipt forms: code-literal declarations,
delimited key/value fields, digest-shaped bare values, the established
Execution receipt labelled fields, and contiguous labelled bullet lists
under explicit receipt headers. Exactly 64 hexadecimal characters,
case-insensitive, are required. Ordinary explanatory prose and fenced
code examples are not treated as declarations, and nested receipt lists
stop on lower-indented siblings. This is deliberately not a broad scan
for every occurrence of SHA-256 terminology or a claim that every
digest-looking string in Markdown references an accessible artifact.

Synthetic fixtures cover backspace and other ASCII controls, LF/CRLF,
tab, uppercase hexadecimal, malformed hex, truncation, nested lists,
ordinary prose, UTF-8 errors and output redaction. No actual private
artifact is needed by CI; the owner-local original artifact was hashed
only for this specific correction.

## Consequences

The report typo is detectable in future changes without uploading
private evidence. The guard checks declaration syntax, not the external
artifact's provenance or bytes; a valid 64-character digest can still
be wrong and requires its own authorized hash verification. There is
no change to validation decisions, deployment, or frozen-test scope.
