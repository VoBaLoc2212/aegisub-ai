# Strict local workspace execution

All project development, training, testing, processing, and build artifacts
should remain inside the project workspace. External media import is a
separate operation: read/copy only specifically authorized user source files
into the workspace, then perform all decoding and processing on the copy.
Never modify the source archive.

## Process-scoped preflight

The optional Windows wrapper `workspace.bat` uses the workspace's existing
Python environment, resolves project-owned temp and cache directories
inside `outputs/workspace-cache/`, and forces local Hub/offline mode
before launching the requested Python child. It rejects explicit path
escapes and URL arguments. It does not change persistent Windows settings.

```powershell
.\workspace.bat --probe
.\workspace.bat -- -m unittest discover -s tests -q
.\workspace.bat --cuda -- -m aegisub_ai.v2.phrase_end_eval --help
```

The guard supports Python project commands. It is **not an OS sandbox**:
arbitrary code, installed libraries and operating-system utilities can
still access paths permitted by the OS. A true workspace boundary also
requires filesystem-level permissions or a sandbox, with approved local
input mounts. Keep project-owned output/temporary paths explicit,
resolve symlinks/junctions before writing, and never use an external
working directory to bypass a failure.

With strict offline mode, pretrained assets must already be staged inside
the workspace. A missing local dependency/model is a blocker, not a reason
to silently fall back to an external cache or a download. The existing
ordinary desktop/backend launchers remain available for compatibility.
The owner authorized staging Whisper Base, Small and the pinned encoder
into the workspace cache; `studio.bat` now uses the strict wrapper for
real offline generation. Only use the strict wrapper for commands whose
required inputs exist locally.

## Agent rules

- Scope commands, virtual environments, temp/cache files, logs and outputs
  to the workspace; do not write outside it.
- Resolve all source/destination paths before executing a project operation,
  including junctions, symlinks and cache directories.
- No cloud builds, external processing, unexpected downloads or remote data
  transfer. If a necessary input is outside the workspace, request
  explicit authorization to read/copy that specific input locally.
- Do not overwrite deployed models. Candidate runs have separate output
  directories; model promotion follows frozen validation/test evidence.
