# ADR 0014 — Local, state-preserving Studio interface localization

## Context

The owner requested interface-language parity with Aegisub while retaining
the established web Studio layout, local/offline workflow, light/dark
themes, timing and CHECK functionality, and source-data protections.
Aegisub's current development `po/LINGUAS` lists 34 translated catalogs,
with English as the base language (35 choices). Stable v3.5.1 has 33
translations plus English; Swedish is the extra development locale.
This is UI localization, not expanding the Japanese/Romaji ASR pipeline.

## Decision

Use stable semantic message keys, independently authored local JSON
catalogs and a small dependency-free JavaScript localization engine.
English and Vietnamese are built-in fallbacks synchronized with their
JSON files. Switch the active language and rebind static/dynamic text
without creating or restarting a job. Store only the validated locale ID
in localStorage; theme preference remains independent. Load only
whitelisted locale paths from the same origin; reject incomplete,
unknown-key or placeholder-incompatible catalogs. The selected language
remains usable even when localStorage or a nondefault catalog request
fails. Use text/attribute assignments and nonrecursive interpolation,
never translated markup.

Preserve user-provided lyrics, names, backend logs/details, file paths,
timestamps, model identifiers and outputs; display-only bidi isolation
does not alter stored or submitted values. Arabic and Persian set RTL
document direction, while numeric timecodes, media/timeline seek and ASS
output retain their existing LTR timing semantics.

FastAPI and Docker/Nginx expose exactly `i18n.js` and the 35 fixed source
catalogs as static, no-store, same-origin/nosniff assets. No arbitrary file
names, filenames from user inputs, symlinked redirects, external
translation APIs, CDN scripts, or new data mounts. Explicitly preserve
the existing API key checks independently of source asset access.

## Consequences

The interface can offer 35 validated catalogs, each 274 keys (9,590
entries) with exact placeholder parity. Deployed source includes the
standalone localization files; an already-running backend must be
restarted by its owner to install the new asset routes, and Docker needs
an explicitly authorized image rebuild for the new static allowlist.
No runtime translation service, model weights, dataset, or actual user
job is changed. Catalog checks establish structural completeness, not
professional localization accuracy; backend-only detail/logs can remain
raw, and native-speaker review is still useful. CI runs deterministic
Node localization tests and Python asset/path/auth and Docker static
allowlist checks. No live Docker build or deployment is claimed.
