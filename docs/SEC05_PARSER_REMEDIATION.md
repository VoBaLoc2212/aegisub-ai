# SEC05 #231: ASS timestamp and Romaji unit parser remediation

**Disposition: implementation and focused local verification complete;
CodeQL closure is pending exact-head and fresh default-branch analysis.**
Parent #226, baseline inventory #227, High P1.

## Evidence and scope

Protected CodeQL [alert 38](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/38)
and [alert 39](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/39)
were assigned at source revision `d8d3df23257bd8ed6fd23129b822752807744b46`.
Both are `py/polynomial-redos`, CWE-1333/400. The protected alert details are
authoritative; this report does not publish attack payloads or private
traces. Reviewed actual source and consuming call sites, not merely regex
signatures.

| Alert | Source-to-parser boundary | Remediation evidence | Current state |
|---|---|---|---|
| 38 | ASS references/import read Dialogue start/end fields; alignment `parse_lyrics` also passes user-supplied anchor endpoints to `read_time` | Remove the regex from `read_time`; bounded prefix search and conversion, exact eight-character `mm:ss.cc` suffix, decimal checks, original centisecond arithmetic; long malformed early rejection. | Locally implemented/tested; exact CodeQL closure pending. |
| 39 | User-supplied lyrics and alignment `parse_lyrics` call `tokenize`; automatic segmentation computes match starts before slicing original text. | Remove regex-driven boundary discovery; forward-only deterministic scanner matching the old grammar; unchanged explicit pipes, Latin normalization, source slicing and errors. | Locally implemented/tested; exact CodeQL closure pending. |

No data-source discovery, old corpus or skipped ASS access, media, raw lyrics,
model weights, inference, frozen payload, training, external transfer or
security-setting changes. All processing and untracked scratch fixtures
remained under the authorized local workspace. No model or production
alignment policy change. See [ADR 0231](adr/0231-sec05-bounded-parsers.md).

## Compatibility and complexity

- ASS hour accepts Unicode decimal digits and remains bounded at 4,300
  decimal characters including zeros. The colon search scans at most 4,301
  characters after stripping and no hour or suffix slices are made for a
  malformed unbounded-length value. Minutes/seconds must have ASCII 0-5
  tens and decimal units; centiseconds two decimal digits. This retains
  legacy case-sensitive punctuation/shape and surrounding whitespace.
  Numeric conversion only occurs after the cap check. Over-cap values fail
  even if the runtime's conversion limit is disabled. A stricter runtime
  limit still applies. Invalid input diagnostics show at most 128 input
  characters plus ellipsis. The rest of the ASS reader/render path is
  unchanged.
- Romaji start scanner increments the index monotonically. The greedy
  consonant prefix and vowel/optional n branch consumes input directly;
  consonant-only fallback consumes its entire run, using the fact that the
  previous ASCII-range letters are covered by the explicit consonant
  and vowel classes. The negative lookahead is reduced to bounded checks
  of the next character. The same source-text slices assign unmatched
  punctuation/whitespace to the original units; leading text goes to the
  first unit. Explicit pipes bypass automatic splitting, and the unchanged
  `latin()` validation preserves accepted/rejected normalized units.
  This removes the costly regex paths, not unrelated regexes.

## Executed local checks

Windows NEXORA workspace-managed CPython **3.12.16**, Unicode data 15.0.0,
interpreter integer conversion limit 4,300. Exact compatibility tests use
explicit Unicode code-point escapes, not OS locale. The existing CI matrix
uses Python 3.12 on Windows and Ubuntu; cross-platform execution is still
pending. Locally focused work only; full heavy model tests were not run.

| Check | Result |
|---|---:|
| New SEC05 parser synthetic regressions (valid shape, Unicode, long malformed, explicit pipes, forward scan bound) | 8/8 |
| Existing WL02 reference synthetic tests including valid ASS tags/rests | 10/10 |
| Existing KA06 pause/render synthetic tests including preserved authored rests and pipe rejection | 16/16 |
| Existing selected V2 alignment text/anchors/gaps/import and boundary-label centisecond tests | 5/5 |
| Total focused tests on final source | **39/39** |

Guarded local Python unittest commands, run from the isolated worktree
using the workspace-managed environment (root wrapper supplies the local
interpreter/environment; no training command):

```text
python -B -m unittest discover -s tests -p test_sec05_parsers.py -v
python -B -m unittest discover -s tests -p test_wl02_reference.py -v
python -B -m unittest discover -s tests -p test_ka06_pauses.py -v
python -B -m unittest tests.test_v2.TestAlign.test_text tests.test_v2.TestAlign.test_spans_and_gaps tests.test_v2.TestAlign.test_fixed tests.test_v2.TestAlign.test_clean_import tests.test_v4_boundary_labels.BoundaryLabelTests.test_centiseconds_and_leading_trailing_nontext -v
```

These commands passed together in a local guarded test job. No full CI
receipt or cross-platform result is claimed before it exists.

### Differential and growth evidence (synthetic only)

A read-only differential script loaded the **pinned baseline source** via
Git and compared the regenerated functions with the new functions using
only generated strings. Exhaustive 14-character representative alphabet
rows of length 0–4 plus 10,000 pseudorandom rows (seed 231) gave 64,241
exact accept/error-and-output matches. Ten thousand generated short
timestamp strings and ten thousand valid integer timestamps gave 20,000
exact accept/error-and-centisecond matches. Separate single-character
checks over **all 1,114,112 Unicode code points** matched each old
consonant/vowel/ASCII-letter class and each decimal/n/y literal condition
to the new direct predicates. These were bounded synthetic comparisons,
not a run of the old regex on long pathological inputs. Untracked
scratch outputs are not Git artifacts. The explicit over-cap rejection
and truncated diagnostic are deliberate boundary changes, not a
discrepancy in the normal-domain differential test.

New committed tests exercise 200,000-character malformed timestamp and
lyric fields. An indexed synthetic string counts character reads for
long consonant-only, punctuation, alternating lookahead and mixed cases;
the scanner stays within `5 * input_length + 4` reads. This structural
check avoids machine-speed-dependent pass/fail thresholds. Timestamp
search after stripping is bounded by the explicit prefix, with no
large malformed slices or integer conversion. A local supplemental
7-repetition median observation on already constructed synthetic inputs
had the following elapsed ms (50 invocations per timestamp repetition,
one tokenizer invocation per repetition):

| Input characters (approximately) | Reject oversized timestamp (ms) | Tokenize consonant run + punctuation and short synthetic unit (ms) |
|---:|---:|---:|
| 50,000 | 0.0009 | 2.24 |
| 100,000 | 0.0009 | 4.452 |
| 200,000 | 0.0009 | 9.798 |
| 400,000 | 0.0009 | 18.145 |

These illustrative measurements exclude string construction and are not
general throughput, latency guarantees or CI timing assertions. Growth
bounds rest on bounded shape/conversion and one-pass character scanning,
not those measurements.

## Merge and closure controls

Exact final PR head must pass required Windows/Ubuntu tests, ADR, CodeQL,
and every review thread must have a genuine disposition. No bypass,
security-rule change or manual alert dismissal. After merge verify fresh
default-branch CodeQL analysis and actual alert #38/#39 states; local and
remote main must match. Any remaining finding stays explicitly open with
evidence. This is a parser hardening PR, not proof of complete
application security or an improvement to learned timing accuracy.
