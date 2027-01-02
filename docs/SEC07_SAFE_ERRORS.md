# SEC07: Safe legacy client-facing errors

Roadmap #226 · Inventory #227 · Issue #233 · Medium P2

## Baseline and disposition

Baseline committed main: `61b6932574bc7bbdf264e1bb0e6a30464a914cd8`.
Scope: [CodeQL alert 37](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/37),
`py/stack-trace-exposure` (CWE-209 / CWE-497), the legacy desktop
ASGI boundary in `app.py`. The protected alert is authoritative;
this public report records only the source-level boundary and synthetic tests,
not its protected trace, private inputs, or exploit payload.

At the baseline, `guard` caught arbitrary route exceptions and returned
exception stringification or its type name in the response as HTTP 400.
The sink was a client-visible JSON error; exception text from local dependencies,
decoder diagnostics, validation, OS faults and wrapped train input errors
could expose internal paths, model state, submitted values or other
implementation details. Returning 400 also misclassified unforeseen faults.
The bypass through framework-generated exception bodies needed separate
coverage. **Candidate remediation locally verified; alert closure is unverified
until fresh exact-head and default-branch CodeQL analysis.**

## Classification and error contract

The legacy HTTP boundary now selects only reviewed server-owned message
literals. A built-in ValueError is not inherently safe: an exact finite
catalog recognizes established validation and setup messages from recognition,
Romaji alignment/automatic processing, UVR, timing, ASS render and learning
helpers. Three known decorated categories (FFmpeg stderr suffix, invalid
ASS timestamp text, UVR model-path validation) are recognized only to choose
a fixed replacement literal; no portion of their original text is returned.
Recognition of a category is not proof of the fault's provenance, but even
a forged matching category can produce only its fixed safe public message.
Unknown ValueError, exception subclasses, OSError, malformed internal state
and all other unexpected faults produce the same generic Vietnamese message
and HTTP 500. An unexpected failure emits one fixed warning event, with no
exception string, traceback, type name, request path/body, upload filename
or credential. There is no unsafe diagnostic fallback. This intentionally
trades detailed client fault reports for a non-sensitive error contract.

| Boundary | Status and safe behavior |
|---|---|
| Guard rejection | Existing host and token checks still reject with 403 and the previous fixed Vietnamese message; backend is not reached. |
| Expected validation / documented setup failure | Existing HTTP 400 and reviewed safe guidance, including silence, invalid timing, missing model setup, invalid export data. Never expose decoder stderr, supplied timestamp or model path. |
| Legacy train preflight | Private typed codes select fixed filename-required, duplicate, missing pair, UTF-8 or invalid JSON guidance; upload names and JSON values no longer appear. Existing learning helper can wrap validation with a filename; only a recognized cause category is mapped to a safe message, not the wrapper or arbitrary nested causes. |
| FastAPI request validation | 422 remains. The UI receives a fixed field-specific message for known fields or a generic message; a safe minimal detail-list entry remains (no arbitrary input, nested location, validation message, or ctx). |
| Framework HTTP errors | 404/405 keep status and standard safe detail; 405 Allow is rebuilt only from recognized HTTP method literals. Other 4xx/5xx retain the error status and fixed public text. Arbitrary exception detail and headers are not forwarded. |
| Unknown backend failure | 500 (rather than exposing raw internal details as 400), fixed generic error and fixed warning, no error-object stringification. |

The legacy page still receives its own token on allowed local GET; token
and loopback host checks are otherwise unchanged. X-Frame-Options DENY and
Cache-Control no-store now apply to normal and error responses including
early guard rejections. The existing legacy UI already accepts the
`error` field with a fallback to a detail-list message. Successful
processing and route inputs are unchanged. No model, training algorithm,
audio decoder or persistent job API implementation changed. This is
not a redesign of request schema validation or a production authorization
audit; some malformed nested inputs that previously surfaced internal
KeyError/TypeError text now return a generic 500. Framework/library logging
outside this application boundary and unrelated persistent endpoints are
not certified by this fix.

## Verification

All test inputs and private-looking strings were invented. Actual legacy
FastAPI TestClient requests exercise:

- Expected export error and normal success; unexpected RuntimeError,
  OSError, unknown ValueError, near-match ValueError, subclass, KeyError
  and an exception whose stringification raises. None escape as raw
  response or application warning fields.
- Read, auto, align and render fault boundaries, mocked at processing
  functions; safe static errors and category replacements preserved,
  arbitrary exception details absent and temporary upload removed.
- Legacy train malformed multipart inputs, missing/duplicate filename pairs,
  invalid encoding/JSON and wrapped cause. Every trainer call is stubbed;
  no fit or weight access.
- Actual FastAPI 422 malformed field, injected Pydantic input/ctx, explicit
  HTTP 400/500 and arbitrary Allow header; no synthetic sentinel/path/
  token/traceback in error payloads or headers. Host/token rejection and
  normal route status preserved; local page still receives its intentional
  token on a permitted GET.
- Existing SEC02 HTTP track validation and real non-musical silent WAV decode
  followed by the existing safe silence message; engine loading prevented.
  Existing workflow local API access test unchanged.

Run inside the isolated local workspace through the workspace Python guard:

```text
python -B -m unittest -v test_sec07_safe_errors
python -B -m unittest -v test_sec02_ffmpeg_selector.SEC02Tests.test_authenticated_legacy_http_routes_reject_selector_before_handlers test_sec02_ffmpeg_selector.SEC02Tests.test_real_decode_and_http_silence_preserve_path_and_no_model test_workflows.WorkflowTests.test_local_api_access
```

Focused result on the isolated candidate, 2027-01-02 ICT: **15/15**
passed (12 SEC07 methods, three unchanged compatibility tests), no skips.
Every warning observed was the fixed application event; no sentinel or raw
exception diagnostics appeared. From the worktree, include its root and tests directory in PYTHONPATH as
the guarded invocation does. The full local suite was not run: scoped
checks do not read datasets or train and the host is resource-constrained.
Required Windows/Ubuntu full CI, ADR and CodeQL must still pass on the
exact PR head; inspect unresolved review comments and fresh default-branch
alert state before declaring 1/1 fixed. No suppression, dismissal or
security-setting change. No real audio/lyrics, dataset, holdout, model
weights, network transfer or training performed.

Decision record: [ADR 0233](adr/0233-sec07-safe-errors.md).
