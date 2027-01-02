# SEC02: Audio decoder command boundary

Roadmap #226 · Inventory #227 · Issue #228 · Critical P0

## Baseline and disposition

Baseline default-branch commit:
`d8d3df23257bd8ed6fd23129b822752807744b46`.

Scope: [CodeQL alert 40](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/40),
`py/command-line-injection` (CWE-78/88), at the recognition decoder
subprocess boundary. The protected finding is authoritative. The prior
desktop multipart input flowed into recognition and then the FFmpeg
stream specifier; the existing range check did not prove the value was
an exact integer, and dynamic formatting constructed a language argument.

No protected path trace, exploit reproduction, private file or raw payload
is published. **Candidate remediation locally verified; alert closure
unverified.** A fresh CodeQL scan on the exact PR head and default branch
must demonstrate the actual finding is fixed. No dismissal or suppression.

## Defensive design

- The common selector accepts only an exact built-in Python `int` in
  the existing persistent API range 0 through 100. Reject bool, float,
  string, arbitrary object, integer subclass, negative, and oversized
  values before resolving a media path, resolving an executable, or
  spawning a process.
- Choose the actual argument from a finite server-owned table of
  `0:a:0` through `0:a:100`. No caller-provided string conversion or
  interpolation into FFmpeg option grammar. A valid ordinal still means
  exactly that audio stream; missing streams still fail via FFmpeg.
- Resolve a local installed FFmpeg binary through the existing fixed-name
  system dependency lookup or offline imageio fallback. Convert to a
  checked absolute existing file; reject missing files and Windows batch
  or command wrappers. No caller option selects a binary or arbitrary
  command flag. The process uses separate argv entries and explicit
  `shell=False`; the input filename is one absolute existing-file
  argument, not shell text.
- Preserve `file,pipe` protocol restriction, delayed-audio time origin,
  16 kHz mono and 44.1 kHz stereo vocal-input resampling. The byte/copy
  behavior and optional vocal-separation handoff are unchanged.

The operator's installed dependencies and process environment remain
trusted local configuration; this is not OS sandboxing or artifact
signature verification. File access authorization, FFmpeg demuxer
security, other process call sites, and error redaction are separate
review boundaries. This issue does not authorize external media access
or network protocols. The shared recognition module imports no HTTP or CLI modules;
new constant imports therefore add no reverse dependency. Tests exercise
both HTTP applications and both lightweight CLI entry points, while the
optional research CLI sources are syntax-checked without importing models.

## Caller inventory

| Surface | Boundary |
|---|---|
| Desktop `POST /read`, `/v2/auto`, `/v2/align` | All three multipart track fields share 0..100 form constraints; invalid input rejected before handler |
| Persistent backend `/api/v1/subtitles/jobs` and karaoke alias | Existing 0..100 validation uses the same constant; jobs cannot queue an invalid selection |
| Backend worker recognition / automatic / alignment and CHECK retry | Persisted track still checked at common decoder, regardless of upstream validation |
| Main `time` CLI and v2 `align` / `auto` CLI | Parsing uses bounded integer choices before expensive work |
| Optional segment preview and singing preview CLIs | Same bounded integer choices; no research executable run in this audit |
| Dataset CSV decoding, batch recognition, direct Python API and other internal callers | Common decoder rejects noncanonical types and out-of-range values; no source dataset inspected |

The 100 maximum matches the prior persistent backend contract. Legacy
desktop and CLI calls above that bound are now consistently rejected.
Multipart and CLI parsers may normalize accepted numeric text into
a Python integer, but raw text cannot reach the selector.

## Local synthetic verification

Workspace-managed Python, dated 2027-01-02 UTC, isolated worktree:

```text
python -B -m unittest test_sec02_ffmpeg_selector test_timing.Tests.test_media test_reference_pairing.SelectedTrackSyntheticMediaTests -v
```

Run with the checkout and its `tests` directory on the local Python path
through the workspace guard. New fixture tests and two existing media
regressions cover:

- All 101 permitted selector strings; 18 invalid Python type/range/code
  grammar examples, including hostile formatting subclass, rejected with
  zero subprocess calls.
- Actual authenticated legacy desktop form requests: 15 invalid cases
  across three routes return 422; five persistent API invalid cases
  return 422 with no new queue entry.
- Real CLI entry parsers reject four invalid cases each; no recognition
  callback or output file produced.
- Exact fixed decoder argv, explicit non-shell invocation, missing
  executable and Windows batch rejection.
- Real FFmpeg decodes non-musical silence from a Unicode, spaced,
  shell-metacharacter filename; both 16 kHz mono and 44.1 kHz stereo
  decoder modes verified, with optional vocal model stage substituted
  by a mock. Actual authenticated `/read` on silent WAV reaches the
  decoder and returns the existing silence error without any model load.
- Existing two-stream synthetic Matroska impulses verify selectable
  stream identities; existing delayed audio/video offset and imageio
  offline fallback test remain passing.

Local result: **11/11 focused tests passed** (9 new, 2 regressions).
All fixture bytes are synthetic and stored only below local workspace
outputs; no model weights, datasets, lyrics, owner media, frozen holdout,
training, external network transfer, or alert changes.

Pending: required Windows/Ubuntu CI, ADR and CodeQL checks, resolution of
newly introduced review comments, merge under repository rules, fresh
default-branch CodeQL alert state and local/remote parity. CI success
alone is not evidence of an actual alert state change.
