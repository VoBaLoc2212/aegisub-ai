# ADR 0231: Deterministic ASS timestamp and Romaji unit parsers

- Status: proposed remediation; exact-head CI/CodeQL and post-merge alert state pending
- Issue: #231 (SEC05, parent #226)
- Date: 2027-01-02

## Context

High CodeQL findings #38 and #39 (`py/polynomial-redos`, CWE-1333/400)
identify regex use in `aegisub_ai/ass.py::read_time` and
`aegisub_ai/v2/units.py::tokenize`. Uncontrolled subtitle/lyrics fields reach
these parsers through the ASS reference/import and supplied-lyrics alignment
paths. Regex backtracking or unbounded conversion is unnecessary; the accepted
timestamp shape and auto-unit grammar are deterministic. This remediation does
not infer a measured exploit, retrain the model, alter alignment choices, or
change the historical With Lyrics scorer or baseline.

## Decision

- Parse ASS timestamps using stripped text, a colon search bounded to the
  4,300-character hour prefix plus separator, exact fixed suffix length,
  and explicit decimal/separator/range checks. Preserve the former Unicode
  decimal behavior and ASCII minute/second tens, surrounding whitespace and
  integer centiseconds. Bound hour conversion at 4,300 decimal characters
  (Python 3.12's default conversion cap), including leading zeros; a
  stricter interpreter cap continues to reject. Reject larger fields even
  if runtime configuration raises/disables that limit. Error detail for
  malformed input is at most 128 input characters plus an ellipsis.
- Discover Romaji auto-unit starts in one forward pass using explicit
  Unicode classes equivalent to the prior regex case semantics, including
  macrons and the four extra case-insensitive ASCII-range characters.
  Preserve greedy consonant prefixes, vowel and optional n/N lookahead
  semantics, consonant-only fallback runs, original source slices and
  punctuation, explicit pipe control, and unchanged Latin normalization.
- Use synthetic regression fixtures and operation-count bounds, not
  production examples, machine-dependent wall-time assertions or relaxed
  parser acceptance. Keep CI/CodeQL and existing security requirements
  enabled; no alert dismissal.

## Consequences

Timestamp stripping is at most linear in the input; subsequent separator
search, shape, decimal validation, slices and integer conversion are bounded
by the explicit cap and fixed suffix. Romaji boundary scanning is linear in
characters, with disjoint output slices and output-proportional memory.
There is no repeated search/backtracking over either input. Latin
normalization and other independent input-size and alignment limits are
unchanged. No global parser-security or model-quality claim is implied.

Normal accepted timestamp/lyrics examples retain exact outcomes. Over-cap
hour fields now always reject, even in a nonstandard interpreter that would
formerly permit an arbitrarily large decimal conversion; malformed error
detail is intentionally truncated. The explicit Unicode classes avoid
locale-dependent behavior and are regression-tested on Python 3.12.
Windows/Ubuntu CI and fresh default-branch CodeQL must confirm the exact
integration and per-alert state. See the [SEC05 evidence](../SEC05_PARSER_REMEDIATION.md).
