# ADR 0230: Local media object URLs must discard untrusted MIME metadata

## Context

SEC04 (#230), GitHub CodeQL alerts #1 and #2, rule
js/xss-through-dom (CWE-79, CWE-116), reported a local File reaching
URL.createObjectURL and a media element src in the legacy index.html
and Studio Manual Editor. The browser-provided File MIME is not a
content security boundary: HTML/SVG or misleading extension metadata
may be supplied. A blob document must not inherit active document MIME.

## Decision

At each local playback boundary, create a new Blob from the original
File with the literal application/octet-stream MIME before constructing
its object URL. This applies to the two reported sinks and equivalent
Studio preview and local feedback audition paths. Legacy and Manual
Editor selection accept only nonempty browser File objects; Studio
preview keeps its existing selection and size policies. Do not use the
File.type as the blob response MIME. Browser-native audio/video decoders
may sniff supported binary formats; unsupported formats retain the
existing local waveform/backend fallback. The File itself is not
rewritten: original filename, size, bytes, upload and export semantics
remain unchanged. URL lifetimes/revocation, caption/ASS DOM text,
localization and user editing are untouched.

## Evidence and limits

The static Node guard checks all equivalent File-to-preview URL sinks.
The isolated Chrome fixture drives actual file input events on both
entrypoints, including text/html disguised as WAV and image/svg+xml
disguised as MP4; captures the Blob MIME and exact bytes at the genuine
URL.createObjectURL call; verifies media decode failure, no active
document execution, and Manual Editor fallback. Known and unknown
WAV metadata and generated WebM remain decodable. All fixtures
are synthetic and local. Run:

- node --test tests/studio_preview.test.js
- node tests/studio_media_security_smoke.cjs (Windows local Chrome and
  guarded workspace Python; automatically resolves an ancestor workspace)
- node --test tests/studio*.test.js

This does not claim content validation for every codec, universal
browser support, or closure of CodeQL alerts without the required
exact-revision GitHub rescan. No active owner media, user project,
model, feedback collection or network publication is involved.