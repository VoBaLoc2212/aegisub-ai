# ADR 0052: Deliberate local correction review and exact submission receipts

- Status: accepted
- Date: 2027-01-01
- Issue: #101 / Roadmap #96

## Context

A browser save and a review decision are distinct. F0 defines exact scoped
consent, F1a binds a saved snapshot, F1b projects relations, and F3 persists
local receipts with revision CAS. A grouped UI write is not atomic across
relations, and an HTTP response can disappear after a successful commit.

## Decision

Place a secondary Review corrections action beside the saved timeline controls.
It is the only entry to snapshot, diff and receipt listing. Show source and
saved rows side by side, signed boundary/unit deltas, original status/reasons
and explicit local, bounded A/B audition when attached media is available.
All relation selections, decisions and scopes start empty. Preview only the
approved projection, then require a separate checkbox and confirmation.

Use only unpaired, local_only/local_review v1 records and independent random
UUIDs. Never submit status-only, unresolved, uncertain or skipped relations.
Use same-origin authenticated F3 routes. Recheck the exact saved snapshot
before each write; advance observed revision A to B only on successful first
write. Stop on errors or stale revisions, never silently rebase or undo earlier
successful events. Keep an uncertain response's exact envelope in memory for
explicit receipt lookup or idempotent retry; no browser-local payload cache.
Display job-bound receipts and require explicit withdrawal confirmation.

Normal Studio actions do not trigger collection. No uploads, model learning,
training consent, provider calls, new model assets or data admission are enabled.
This is the local MVP stopping point; a separate review is needed for later
roadmap phases.

## Consequences

A review may record a successful subset. The receipt list is authoritative,
and a lost response is pending until resolved. Reloading the page loses the
in-memory exact retry body; a fresh explicit receipt list can still discover
a committed event. F3 can reject duplicate or historical revisions; this does
not affect ordinary save/export. Confirmed-local is not training eligibility.
