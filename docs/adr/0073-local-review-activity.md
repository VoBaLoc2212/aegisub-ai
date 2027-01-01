# ADR 0073: Optional local activity as a review-navigation hint

- Status: accepted
- Date: 2027-01-01
- Issue: #123 / Roadmap #96

## Context

Successful exports, edits and retries can indicate workflow friction
but do not prove a prediction correct or incorrect. Generating a
project, inactivity or no CHECK must never be treated as a preference,
reward, correction or consent.

## Decision

Use a separate opt-in browser-local namespace, default off, independent
of #120 drafts and #121 Generate statistics. Admit only direct completed
With Lyrics jobs. Store an independent random project key, categorical
model version and original line/CHECK counts from #121, plus a capped
one-bit indicator for each successful export dispatch, CHECK retry,
applied regeneration and edited Save. Keep the operational job mapping
separate from counted records. No filenames, lyrics, timestamps, media,
keystrokes, new network/API or training interface; no scanning/backfill.
Require Web Locks, exact validation and epoch invalidation. Bound records
to 200 and 256 KiB; pause prevents new indicators; reset and confirmed
history deletion clear the linked suggestions and reject pending tokens.

Score retry=3, regeneration=2, edited_save=2, preserve existing order on
ties, and abstain when none present. Export alone never suggests review.
Display reasons in an independent navigation view, with per-job indicators.
Open normal explicit review, never preselect or infer approval. Compare
synthetic scripted sessions at equal K using independent decisions;
unknown/unreviewed are not confirmed unchanged.

## Consequences

The synthetic comparison shows no correction yield/coverage advantage,
so no normal review order changes. An export indicator is browser dispatch,
not proof of download completion. In-flight operations not observed after
navigation/reload are omitted; no background collection. Browser-local
records may persist after another browser's deletion but cannot suggest
absent jobs; reset erases the namespace. No training eligibility or
release decision proceeds from these counts.
