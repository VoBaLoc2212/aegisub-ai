# ADR 0015: Preview-only ASS colors and independent transport

- Status: accepted
- Date: 2027-01-01
- Issue: #27

## Context

Studio already renders karaoke timing and plain subtitles inside the browser
but uses fixed colors and browser-native media controls. Users want an
Aegisub-inspired way to inspect timing without replacing the original Studio
dashboard or changing generated files.

## Decision

Use native RGB color pickers for Primary (Color 1, sung/plain) and Secondary
(Color 2, unsung), preserving the existing ASS defaults. Display opaque
ASS BGR codes and apply CSS variables to the overlay; persist only strictly
validated RGB values in browser-local storage. Provide an explicit reset and
preview-only explanatory label. Retain a dark outline and shadow.

Use a separate accessible transport driven by real HTMLMediaElement state:
play/pause, seek, duration, ±5 seconds, volume, mute and video fullscreen.
Keep the timeline LTR, use localized accessible labels, and disable controls
for missing or unsupported media. Fullscreen contains the player and transport.

## Consequences

No timing, ASS export, API, model, job, or training data change is needed.
Browser preview styling is illustrative rather than a full libass renderer.
Browser codec and fullscreen availability remain platform-dependent.
Custom controls add DOM/media event synchronization that is verified through
deterministic tests. No external assets, analytics, cloud processing or
additional package dependencies are introduced.

## Alternatives considered

- Change exported ASS colors automatically: rejected because preview is a
  non-destructive review tool.
- Fake progress with an independent timer: rejected because seeking, browser
  buffering and latency could misrepresent subtitle timing.
- Rebuild the entire workbench: rejected to preserve the existing dashboard.
