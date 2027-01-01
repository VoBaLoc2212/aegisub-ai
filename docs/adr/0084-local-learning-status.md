# ADR 0084: Display aggregate status without implying learning

- Status: accepted for local status visibility
- Date: 2027-01-01
- Issue: #129 (CL13)

## Context

Local draft, history and explicit review data are not interchangeable
with verified training examples. Opening a settings view must never
cause new collection or a request. F5 real producer authority is
unavailable; synthetic fixture counts must not become user metrics.

## Decision

Add an accessible bilingual aggregate dialog. Read browser-only
controller summaries on opening; call the new authenticated aggregate
status endpoint only on deliberate Load. Use one read transaction,
existing F3 lifecycle metadata and unique project/revision grouping,
selected scope/decision extraction, existing history and policy-charge
accounting. Return counts only, unknown for unavailable sources and
no verified evidence, training, contribution or release claims. Keep
personal display independent. Delegate opt-out, reset and withdrawal
to existing confirmed controls; no new erase endpoint or project/model
mutation. No automatic refresh, retry, upload, training or schema
creation.

## Consequences

Users can distinguish unapproved local drafts, history-only signals,
local review receipts, quarantine, withdrawal and storage. Counts are
different units and may not be summed; verified references, proposal
and release remain unknown until actual trusted receipts exist.
Synthetic aggregate, queue and mock keyboard tests exercise lifecycle
counts and no-network opening. Existing normal workflow and stable
model remain unchanged. See [CL13 report](../LEARNING_STATUS.md).
