# Fresh-clone Studio setup

[README](../README.md) · [Studio](FRONTEND.md) · [Docker](DOCKER.md) · [Workspace rule](WORKSPACE.md)

The source repository is public. The owner intentionally keeps the trained
inference checkpoints in a **separate private model repository**:
[VoBaLoc2212/aegisub-ai-models](https://github.com/VoBaLoc2212/aegisub-ai-models).
The repository owner must grant each intended user read access to that
private repository. A public source clone alone does not authorize access
to the models.

## Windows (Python 3.12 x64)

Install Python 3.12 and Git. Clone the public source repository and run:

```powershell
git clone https://github.com/VoBaLoc2212/auto-subtitle-timing.git
cd auto-subtitle-timing
.\setup.bat
.\studio.bat
```

Studio opens at http://127.0.0.1:8765/studio. Keep the local terminal open.
No training is necessary. The installer uses CPU PyTorch by default; a
separately staged compatible workspace CUDA runtime remains optional.
FFmpeg is supplied by the installed imageio-ffmpeg dependency.

### Start, stop and update an existing installation

```powershell
.\setup.bat --check
.\studio.bat
```

If Studio opens on a different port, use the URL printed by the launcher.
Normally it is http://127.0.0.1:8765/studio. API documentation is at
http://127.0.0.1:8765/docs and health/readiness at
http://127.0.0.1:8765/ready. Keep the backend terminal open and stop it
with Ctrl+C. Avoid starting a second worker on the same port/data root.

For a new source revision, stop the backend, then use:

```powershell
git pull --ff-only
.\setup.bat
.\studio.bat
```

The installer reuses verified assets and dependencies. It does not replace
locally modified checkpoints or delete completed jobs.

### Private model access

The installer uses an existing GitHub CLI or Git Credential Manager
login, or a process-scoped GitHub token with read permission for the
private repository. It never prints or stores the token in the checkout.
If no authorized login is available or access is denied, the installer
stops rather than bypassing access control.

If GitHub CLI is installed, authenticate interactively in your own
terminal with `gh auth login` before running setup. Do not paste a
token into the repository or send it to other people. The repository
owner can invite intended collaborators from the private model repo's
Settings (manage access). A public source clone or access to the public
repo does not automatically grant model access.

For users without a CLI login, download the pinned ZIP from the private
[models-v1.0.0 release](https://github.com/VoBaLoc2212/aegisub-ai-models/releases/tag/models-v1.0.0)
while signed into an authorized GitHub account. Copy it into
`outputs/setup-downloads/` within the clone and run:

```powershell
.\setup.bat --bundle outputs\setup-downloads\aegisub-ai-models-v1.0.0.zip
```

Do not upload the checkpoint ZIP to the public source repository or share
GitHub credentials. Owners manage model-repo collaborators separately.
No personal recordings, ASS/lyrics, training datasets, AI caches, API
keys, user job history or research candidate checkpoints are in the release.

## What is installed

- A local `.venv` with CPU PyTorch from the official PyTorch CPU index
  and runtime packages from official PyPI, using `requirements-v2.txt`.
- Nine exact deployed model and profile files from private release
  `models-v1.0.0` (34,311,333 bytes, approximately 34 MB).
- Three pinned public pretrained snapshots directly from Hugging Face:
  faster-whisper Base, faster-whisper Small and OpenAI Whisper Small
  encoder (about 1.60 GB in total). These are not redistributed in the
  private release. They are staged in the workspace Hugging Face cache.
- Local temp, cache and output directories. Nothing is installed into
  a global Python environment. Python itself and Git are prerequisites.

The source-controlled `setup-assets.json` pins every expected checkpoint,
archive and pretrained file by SHA-256/size and exact revision. Setup
validates the entire ZIP before installing any checkpoint, does not
extract arbitrary archive paths and never replaces a differing local
model. The "main" cache references for the pinned Whisper revisions are
verified. Existing verified files are reused. First setup requires network
access and sufficient local disk space. Later inference runs offline.

```powershell
.\setup.bat --check       # Verify installed dependencies, models and caches
.\setup.bat --offline     # Install only from already-staged exact assets; never download
.\workspace.bat --probe  # Verify workspace-only execution paths
```

On Linux/macOS with a compatible Python 3.12 runtime, the equivalent
bootstrap is `python3.12 -m aegisub_ai.setup_workspace`; run the local
backend afterward using `.venv/bin/python -m aegisub_ai.workspace_guard -- -m aegisub_ai.backend`.
Windows is the locally validated setup platform.

## Docker alternative

Stage exact model and pretrained assets in the clone first (setup can
perform this step on Windows). Then separately approve Docker engine
storage and initial image downloads. The [split Compose guide](DOCKER.md)
shows the independent frontend/backend images, isolated network, and
loopback port. Model/cache contents remain bind-mounted rather than
included in either image. The Docker image build/start has not been
executed under the owner's strict workspace rule.

## Troubleshooting

| Symptom | What to do |
|---|---|
| `setup.bat` reports missing or incorrect Python | Install Python 3.12 x64 and make the launcher available. |
| GitHub model release unavailable / HTTP 404 or 401 | Confirm the private model-repo invitation, GitHub login and release access. Use the authorized local ZIP fallback if needed. |
| SHA-256 mismatch / existing model differs | Do not bypass validation. Preserve existing models and use the exact pinned release in a separate checkout. |
| Whisper assets missing | Run online setup once, then run `setup.bat --check`; offline Studio cannot fetch assets. |
| Port 8765 already in use | Stop the existing server or run `.\studio.bat --port 8766`. |
| Worker not ready | Open `/ready`, inspect the local backend terminal and the job log. |
| Docker config passes but no local images | After explicitly approving engine storage, build both images before `up --no-build`. See [Docker](DOCKER.md). |

## Verification

The pinned release was uploaded as a draft to a verified **private**
repository. The exact ZIP was downloaded again and SHA-256 matched
`be57a9b2af992c5b3c7929e94c3c5cbaf86d29d4adeb1a4f6a803ee58ac8dc57`
before publication. Existing local checkpoints are unchanged.
`setup.bat --check` passed on the original workspace. The setup tests
exercise archive hashes, traversal and corruption rejection, immutable
installation, pinned Whisper cache references, and credential-safe redirects.

A separate clean source checkout inside the local workspace began with
no virtual environment and no private model files. The installer
created its venv, installed CPU PyTorch and all dependencies from the
official indexes, downloaded the private release through the configured
GitHub login, and verified all nine installed files. The already verified
large public Whisper blobs were staged from the workspace rather than
re-downloading 1.60 GB; both missing faster-whisper configuration files
were actually fetched from their pinned public Hub revisions. All
pretrained hashes and cache refs passed. The fresh checkout then passed
`setup.bat --check` and ran the real offline backend on CPU:
supplied-Romaji alignment (4 lines), automatic Romaji including the CTC
refinement (5 lines), and both kf ASS exports. This validates fresh
dependency/model installation and inference, not a timing-accuracy
improvement. Private smoke evidence:
`outputs/release-build/fresh-clone/outputs/setup-smoke/report.json`.

The full suite passed 154 Python tests and 5 JavaScript tests; split
Docker Compose config validation passed. A Windows CI path-normalization
regression in checkpoint history protection was corrected by comparing
resolved paths. Docker image build/runtime remains untested.

## Synthetic immutable package research

For the separate F10a offline verification contract, see [model package contract](MODEL_PACKAGE_CONTRACT.md) and [registry options](MODEL_REGISTRY_OPTIONS.md). These synthetic fixtures do not change the pinned setup lock, provider, model catalog, serving path or legacy prerequisites. Node 22 is needed only to exercise the new standalone verifier.
