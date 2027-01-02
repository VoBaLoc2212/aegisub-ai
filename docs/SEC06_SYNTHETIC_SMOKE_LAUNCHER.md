# SEC06: Direct synthetic smoke process launcher

Roadmap #226 · inventory #227 · issue #232 · Medium P2

## Baseline and evidence boundary

Original alert inventory: default branch
`d8d3df23257bd8ed6fd23129b822752807744b46`.
Candidate base after SEC02:
`61b6932574bc7bbdf264e1bb0e6a30464a914cd8`.

The 13 inventory findings #3 through #15 share the
`js/shell-command-injection-from-environment` rule. Their original
smoke scripts launched a workspace Python batch command via a Windows
command interpreter and selected Chrome from an inherited override.
The protected CodeQL source-to-sink details are authoritative. Every
affected launcher was inspected and replaced; no exploit reproduction,
protected trace or private data is published. Finding closure remains
**unverified** until exact PR and fresh default-branch CodeQL analysis.

## Decision and process boundary

Use one test-only shared launcher
`tests/synthetic_smoke_launcher.cjs`, implementing the direct-argument
approach previously proven by the WL24 synthetic browser test. Its
fixture allowlist contains six known synthetic Python scripts, each
with its own fixed isolated output prefix. No user-supplied fixture,
command string, executable or arbitrary browser destination.

- Resolve a normal checkout or its owning workspace from the canonical
  checkout path. Worktree depth is no longer assumed. Validate local
  Python executable, fixture and output directory as plain paths; reject
  path redirection. Every synthetic run creates a unique directory
  below that checkout's outputs.
- Spawn the workspace `.venv/Scripts/python.exe` directly with a
  structured argument vector and explicit `shell: false`. The same
  `aegisub_ai.workspace_guard --cuda -- -B` invocation as the prior
  batch wrapper is retained, with initial Python startup ignoring
  inherited Python environment and user-site configuration. The guard
  still resolves staged local CUDA, temp/cache directories and offline
  mode. No model worker is enabled by any fixture.
- Chrome uses the fixed local installed executable, no
  `CHROME_EXE` override or PATH lookup, direct structured argv and
  explicit `shell: false`. Validate integer loopback debugging ports
  and exact loopback Studio navigation; the dedicated mock-sync case
  retains its original blank page. Retain previous flags and
  automation behavior, explicitly bind DevTools to loopback, and keep
  temporary browser files/profile in the isolated directory.
- Local operator-controlled installed executables remain trusted.
  This is not an OS filesystem sandbox or binary-signature check.
  The current full browser scripts remain Windows-oriented, matching
  their previous workspace-managed Python and installed Chrome
  requirements. The new plan-level unit tests run in Windows and Ubuntu
  CI without launching host binaries.

An environment-selected shell is no longer in these 13 process
creation paths. No existing browser assertion, user action or test
fixture was removed or weakened. Other smoke scripts outside the
protected inventory are not claimed as findings fixed by this work.

## Per-alert candidate receipt

| Baseline alert | Affected test entry point | Actual local synthetic smoke checks |
|---|---|---:|
| [3](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/3) | `studio_ass_replacement_smoke.cjs` | 13/13 |
| [4](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/4) | `studio_ass_tracks_smoke.cjs` | 8/8 |
| [5](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/5) | `studio_feedback_drafts_smoke.cjs` | 12/12 |
| [6](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/6) | `studio_feedback_review_smoke.cjs` | 17/17 |
| [7](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/7) | `studio_history_privacy_smoke.cjs` | 11/11 |
| [8](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/8) | `studio_ka06_pauses_smoke.cjs` | 7/7 |
| [9](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/9) | `studio_ka07_preview_smoke.cjs` | 5/5 |
| [10](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/10) | `studio_karaoke_line_sync_smoke.cjs` | 11/11 |
| [11](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/11) | `studio_learning_status_smoke.cjs` | 13/13 |
| [12](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/12) | `studio_mock_sync_smoke.cjs` | 6/6 |
| [13](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/13) | `studio_personal_profile_smoke.cjs` | 10/10 |
| [14](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/14) | `studio_playback_highlight_smoke.cjs` | 9/9 |
| [15](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/15) | `studio_review_activity_smoke.cjs` | 9/9 |
| **Total** | **13/13 migrated and executed** | **131/131** |

All these rows share the same disposition: locally verified remediation
candidate, not a claimed alert state change.

## Reproducibility and regression checks

Dated 2027-01-02 UTC, isolated local Windows worktree, one browser smoke
at a time with memory guard. No model or private inputs. Existing
fixture directories are synthetic and stay within local outputs.

```text
node --test tests/synthetic_smoke_launcher.test.cjs
node --check tests/synthetic_smoke_launcher.cjs
node tests/studio_ass_replacement_smoke.cjs
```

Repeat the last command for every listed entry point. The plan-level
suite runs name/path, worktree-depth, exact argv, non-shell, environment
override, output confinement, invalid fixture/URL/port, unique
directory, mock-sync flag and inventory coverage checks without starting
any placeholder executable: **6/6** passed. The same suite is included
in required tests CI on Windows and Ubuntu. Actual local Chromium
smokes: **13/13** process exits successful and **131/131** existing
assertions passed. Browser and fixture startup were not simulated.
The documented Windows smoke requirement is a staged local workspace
environment and Chrome in its standard installation; arbitrary override
paths no longer select a binary.

No model weights, corpus, owner media, raw lyrics, frozen test, training,
network contribution, public artifact or security setting was changed.
Final status needs exact-head Windows/Ubuntu CI, ADR and CodeQL,
absence of unresolved introduced review threads, approved merge,
fresh default-branch CodeQL finding states and local/remote parity.
Do not dismiss alerts or infer closure from CI alone.
