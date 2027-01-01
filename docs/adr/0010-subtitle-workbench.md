# ADR 0010: Preserve the original Studio layout with a classic palette

## Context

The owner initially requested a conventional Aegisub-inspired workbench.
The experimental layout was implemented and validated locally, but the owner
explicitly rejected its appearance and requested restoring the previous
Studio arrangement with only an Aegisub-like color palette.

## Decision

Restore the original Studio HTML, JS behavior, responsive breakpoints and
layout styles from the merged rebranding baseline. Do not merge the
experimental workbench, waveform feature or new navigation controls. Apply
a bounded color-only theme: neutral light-gray surfaces, white fields, blue
selection/primary accents, gray borders, visually distinct CHECK/recovery
states and a dark media/timeline display. Only canvas drawing colors change
in JavaScript. Keep the separately requested technical issue-report template.

## Consequences

The original Studio workflow and layout return with a familiar desktop
palette. All existing user jobs, Generate, CHECK retry, karaoke preview and
exports keep the original behavior. The experimental workbench tests and
CI additions are removed from the final diff; the prior experiment remains
in feature-branch history, not the final merged product. No new waveform,
manual editor, model, backend or deployment change is included.
