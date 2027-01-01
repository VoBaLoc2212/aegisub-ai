# ADR 0066: Full ASS track replacement is an explicit local edit transaction

- Status: accepted
- Date: 2027-01-01
- Issue: #124 (CL04)

## Context

ASS discovery (#122) separates overlapping styles/languages and unsupported
events, but replacing a full generated timeline can discard pending manual
work or accidentally retain prior rows and misattribute imported provenance.

## Decision

Use the bounded selected track and show the existing/selected extents,
counts, signed endpoint differences, omissions and loss warnings. No implied
timebase adjustment. Confirm replacement of the complete editable timeline
when it contains rows or pending work, and capture the previous working
draft and origin in one undo transaction. Preserve AI source, media and
persisted timeline until an explicit successful Save. A single browser
Storage write updates the existing job key only after validating the
current/legacy revision token against the loaded state. Reject observed stale
or failed writes without modifying the saved result. Keep in-memory undo,
not a second persistent full timeline. Preserve imported origin across
Save/reopen, including source-equal imported payloads; undo restores origin.

The empty result area can open a standalone ASS editor with export-only
persistence and no AI job or feedback. An imported track is a local editable
reference, never proof of audio pairing, consent, or a training example.

## Consequences

The 85-to-80 synthetic fixture is an exact replacement rather than append;
the source timeline is unchanged. Unsupported styles/effects remain
unsupported; mismatched media duration must be corrected before valid
Save/Export. Browser Storage has no cross-tab atomic CAS; the token detects
observed stale bytes, not simultaneous process-level races. #125 and #126
must supply separate pairing/comparison evidence and #120 needs its own
opt-in; no automatic feedback or training here.
