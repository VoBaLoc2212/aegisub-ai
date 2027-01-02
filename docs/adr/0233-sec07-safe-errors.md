# ADR 0233: Separate reviewed public legacy errors from internal exceptions

## Context

SEC07 (#233) addresses medium CodeQL alert 37 in the legacy desktop
ASGI exception boundary. Raw exception strings and names are not public
diagnostics. Validation errors can wrap decoder output, filenames, paths
or input context; framework-handled errors may bypass route middleware.

## Decision

Keep existing host/token and successful route behavior. Distinguish
known expected validation via fixed reviewed literals and private
typed train-input codes. Recognize decorated validation categories only
to choose a static replacement, never copy exception attributes or
arbitrary details. Return a generic 500 and a fixed non-sensitive warning
for unknown backend faults. Sanitize FastAPI request validation and explicit
HTTP exception payloads, preserve relevant status/route semantics and
rebuild Allow from fixed method names. Apply DENY/no-store on every
normal and error response. Do not add raw diagnostic logging.

## Consequences

Users retain actionable reviewed messages for known invalid timing,
recognition, model setup and training input errors. Unrecognized faults
no longer disclose low-level details through the client, and nested
request-validation details are deliberately reduced. New safe messages
must be intentionally reviewed; arbitrary ValueError is not trusted.
No changes to recognition/model execution or the persistent service.
The fixture evidence proves the tested legacy boundary, not all
third-party logs or unrelated endpoints. Fresh required PR/default-branch
CodeQL analysis must establish actual alert remediation; never dismiss
or suppress the finding to satisfy a gate.
