# ADR 0013: Persist user-selected Studio light and dark palettes

## Context

The owner preferred the original layout over the experimental workbench and
approved a classic Aegisub-inspired light palette. A subsequent requirement
asks for a light/dark choice without changing that layout or job behavior.
The Studio frontend is same-origin and subject to a strict no-inline-script
CSP.

## Decision

Add a compact, labeled two-option theme selector in the existing header
actions. The original dark CSS remains the base; the classic light
overrides apply only when the root element is not marked dark. A validated
localStorage preference selects the mode at script startup; invalid or
unavailable storage falls back to light. Changing the theme updates an HTML
data attribute and redraws the existing timeline using matching color
palettes. Timing calculations, artifact and job state remain unchanged.

## Consequences

The choice persists after a reload in the same browser origin and is still
usable for the current page if storage is blocked. The default is light.
A stored dark choice loads when the existing deferred, CSP-compliant script
starts; a brief default-light paint is possible on a slow reload. No backend
request, credential handling, model or project data is affected. A future
localization catalog can translate the selector label and options without
changing their stable values.
