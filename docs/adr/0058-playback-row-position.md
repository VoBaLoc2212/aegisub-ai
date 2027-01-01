# ADR 0058: Separate playback position from result-row selection

- Status: accepted
- Date: 2027-01-01
- Issue: #143

## Context

The Studio canvas and media transport already expose playback time, but
reviewing a long result list does not reveal which line is at that time.
Selection is a separate manual action and controls review, retry and editor
entry points; following playback must not change it.

## Decision

Compute current rows from the usable audio/video element's actual media clock
and half-open centisecond intervals. Preserve fractional timestamps to
microsecond precision, avoiding binary floating-point boundary noise. Use a
balanced interval index keyed to the result lines. Every visible overlapping
row gets a distinct playback tint, triangle and per-line progress indicator;
only the first visible active row in original table order has aria-current
time. Do not announce every animation tick or automatically select, scroll,
focus or rebuild the table. The active row and selection styles can coexist.

Use the existing animation frame lifecycle even with caption preview off.
Update only active rows and changed progress variables. Update the canvas
cursor from the same clock, repainting on media events or changed 5-cs
buckets during animation. Pause retains the current position; end, gap,
unavailable/error media and detachment clear it. Filter or result revision
changes rebuild the index and immediately evaluate the current position.
Theme/RTL/reduced-motion styles preserve the existing transport and table.

## Consequences

Playback presentation works for audio and video without altering user
selection, history, export or feedback behavior. Overlapping lines are
deterministic and hidden rows do not become new selections. There is no
implicit feedback or model activation. Synthetic Node and local interactive
checks cover media clocks and presentation, not recognition quality.
