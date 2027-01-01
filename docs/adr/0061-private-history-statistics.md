# ADR 0061: Separate private display history from opt-in local counts

- Status: accepted
- Date: 2027-01-01
- Issue: #121 / Roadmap #96

## Context

Operational project history requires exact identity for reattachment,
retry, edited timelines and export. A media filename or tag can contain
private information. A completed Generate is not a correctness label.
Statistics must not damage an existing project or withdrawal receipt.

## Decision

Use neutral display/export names by default. Store optional local song and
ASS aliases in a separate lazy SQLite table. Explicit preview and
revision-checked redaction change only display aliases, never source
identity or result history. Store a separate opt-in setting and rotating
epoch. Only newly submitted eligible direct With Lyrics Studio jobs with
active opt-in reserve bounded slots. Successful finish projects exactly
four fields: independent random project key, allowlisted model category,
line count and CHECK count. Keep job links private outside the statistics
table/view. No backfill or label, upload or model change. Disable/clear
invalidate pending. Project deletion removes aliases, counter and links
in the same transaction as existing history and feedback deletion. Default
jobs/reads avoid migration, and optional capacity/failure stays independent
of ordinary Generate and export. The CL01 optional browser correction
draft policy is an independent consent boundary; neither policy or an
alias update authorizes the other or creates a feedback receipt.

## Consequences

Duplicate aliases are not project identities. Residual private operational
metadata persists until explicit deletion, with no forensic erase claim.
Counts can be absent due to capacity, cancellation or optional failure;
absence is not a correctness label. No remote withdrawal service or
training admission in this issue. Synthetic tests establish mechanics only.
