# ADR 0047: Waveform wheel navigation and explicit audition

- Status: accepted
- Date: 2027-01-01
- Issue: #94

## Context

While editing karaoke, wheel motion should navigate time horizontally.
A click in a waveform unit should only select the unit; the user wants
Space to start bounded audition deliberately.

## Decision

Handle unmodified wheel events only on the manual waveform canvas,
using positive wheel delta for later time. Scale by current visible
centisecond span and browser delta mode (pixel, line or page), clamp
to available pan range, and update the existing scrollbar. Do not seek
the player, change timing, commit a draft, or move the viewport during
a captured click/drag. Ctrl/Meta-wheel retains default browser behavior.

A waveform body click focuses the canvas and selects the unit, pausing
any current audition without starting or seeking playback. Focused Space
uses the existing bounded unit playback. Ordinary empty-area seek,
unit-boundary drag and deliberate strip-button audition remain unchanged.

## Consequences

Wheel movement and selection are view-only; no model, data, result,
undo history or persistence changes. Fine zoom retains centisecond
resolution and all existing saved-timeline behavior.
