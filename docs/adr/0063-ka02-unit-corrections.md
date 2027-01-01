# ADR 0063: Project only F5-approved synthetic karaoke unit targets

- Status: accepted
- Date: 2027-01-01
- Issue: #132 / Roadmap #96

## Context

KA01 positional units and KA09 fixed identity gates cannot treat
local Save or #99's unpaired diff as supervised acoustic truth.
F5 handles consent, authority, clocks, withdrawal, family split,
conflict and deduplication. Generic timing admission does not by itself
establish karaoke unit mapping, rest or sustain semantics.

## Decision

Reuse actual F5 build_manifest with independently supplied synthetic
authority; fail closed if missing. Bind exact numeric KA01 positional
source and corrected unit maps to F5 receipts and scoped F0 payload.
Enforce source ranges, conserved text, clocks and anchors, monotonic
spans, ID integrity and single-line bounds. Keep unsupported relations
visible; do not infer identity from equal lyric or nearby time.

Project alignment, duration, sustain, pause and segmentation views.
Acoustic tasks require F5 acoustic_timing; segmentation requires
F5 text_only and conserved text. Duration keeps bounds and rests;
sustain needs explicit annotation and quarantines contradictions
across same-timing duplicates. Structural changes are suggestions,
not fixed-ID scored predictions. Never promote duplicates or copy
raw text into timing records. Rebuild before reads using fresh
authority; stale or tampered receipts cannot authorize views.

## Consequences

Only synthetic mechanics. No fitting permission, real acoustic bytes
or actual user data. #99 unpaired feedback, unsupported row mappings
and missing producers/evidence remain ineligible; #125-127 and
independent authorization must establish real pairing later.
KA09 protocol and stable serving unchanged; no frozen access.
