# CL05 synthetic implementation evidence

Issue #122 / roadmap #96. Base 01be181, With Lyrics Studio.

## Results

- Parser fixture matrix: 8/8, including 11-event mixed file (4 supported;
  7 excluded with per-row reasons), exact selected rows, 4-track ambiguous
  bilingual/layer case, reordered Format and Text in a non-final position,
  explicit and implicit rests, UTF-8 BOM, tag modes, and file/event/line/track
  budgets. No source ASS or media was accessed.
- All Studio Node tests: 104/104 passing (including existing With Lyrics
  tests). CI workflow includes the new parser and existing With Lyrics tests.
- Real isolated local Chrome: 6/6 checks passing, using only a new synthetic
  backend fixture. Ambiguous selection begins unchecked and cannot apply;
  cancel preserves rows and saved storage; malformed and oversized file
  preserves both; explicit selection imports one supported row, without
  saving or changing AI original; undo restores original rows; zero
  observed runtime exceptions.
- Direct shell/asset and Docker/Nginx static allowlist regression tests:
  14 pass, 1 skipped (existing conditional case).
- No network transfer of imported files, automatic feedback, model fitting,
  new data, real cleanup, or serving change. No lossless ASS rendering claim.

## Reproduction

    node --test tests/studio_*.test.js
    node tests/studio_ass_tracks_smoke.cjs
    python -m unittest discover -s tests -p test_studio.py
    python -m unittest discover -s tests -p test_docker_config.py

The browser smoke uses the existing Windows loopback-only synthetic
feedback browser fixture in an isolated worktree. It retains private
scratch only under ignored outputs; no browser data is committed. See
[ASS track preview](ASS_TRACK_PREVIEW.md) for the supported subset and
bounds. CL04 (#124) follows this preview foundation for atomic complete
replacement, durable revision/undo behavior and broader import verification.
