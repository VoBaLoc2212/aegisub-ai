# Docker Compose (local Studio + backend)

## Scope

The Compose deployment runs the same FastAPI queue/worker and the Studio
frontend in **one CPU-only container**. It is an alternative to the existing
Windows launchers, not a new training pipeline, hosted service, or replacement
for local checkpoints. The image contains application source, frontend assets,
FFmpeg, and Python dependencies only. User media, source ASS, datasets,
checkpoints, outputs, private keys, and Hugging Face caches are not baked into
the image.

The build context is the repository root. Docker maintains image layers,
container metadata and daemon storage independently of that context (on Windows,
Docker Desktop commonly manages them in its own Linux VM/WSL disk). **An actual
image build/pull/run is an explicit owner operation and is not permitted under a
strict workspace-only storage rule without a separate approved Docker engine
storage exception.** The commands below are instructions, not evidence that an
image has been built or a container started.

## Prerequisites

- Docker Desktop or Docker Engine with the Compose plugin, in Linux-container
  mode, and access to the local project mount.
- The `models/`, `dataset/`, and `outputs/` directories already exist in the
  workspace. Bind mounts fail rather than creating a missing host directory.
- Existing trained checkpoints in `models/` and any required staged pretrained
  snapshots under `outputs/workspace-cache/huggingface/hub/`.
- For image setup only, access to the official Python base image, OS package
  repositories, PyPI and PyTorch CPU package index, or an already-prepared local
  image. The running service does not need internet access.

From the repository root, inspect the configuration without downloading,
building, or starting an image:

```powershell
docker compose config --quiet
```

Only after explicitly approving Docker's host storage and initial dependency
downloads, build and start the local container:

```powershell
docker compose build
docker compose up -d --no-build
docker compose ps
```

Open [Aegisub-AI Studio](http://127.0.0.1:8765/studio) or
[Swagger API](http://127.0.0.1:8765/docs).
Compose uses `pull_policy: never` for the local application image, so startup does
not silently pull a remote image. The host port is published **only** to `127.0.0.1`. Do not expose it to a LAN,
the internet, or an untrusted reverse proxy. The container's explicit
`--host 0.0.0.0` allows Docker's host-port forwarding within its private
network; it does not change the ordinary Windows backend's loopback default.

If port 8765 is in use, set a different local port before starting:

```powershell
$env:AEGISUB_PORT = '8766'
docker compose up -d --no-build
```

Then open [Studio](http://127.0.0.1:8766/studio). Avoid running Windows Studio,
the Windows backend, training scripts, and Docker inference concurrently:
different OS-level file-lock mechanisms may not serialize them reliably.

## Persistent workspace paths

| Host directory (relative to repository) | Container | Access |
|---|---|---|
| `models/` | `/workspace/models` | read-only |
| `dataset/` | `/workspace/dataset` | read-only |
| `outputs/` | `/workspace/outputs` | read/write |
| `outputs/docker-backend/` | same relative path | persistent API queue, uploads, artifacts, key |
| `outputs/workspace-cache/` | same relative path | cache/temp directories |

The SQLite queue and job data are separated from the existing Windows backend's
`outputs/backend/` directory; successfully generated output files remain local
and are retained when the Docker container stops. Docker's image root is
read-only at runtime and the service runs as an unprivileged container user.
The frontend and API use the same loopback origin. The local API key is stored
at `outputs/docker-backend/api-key.txt`; never paste it into public logs,
commit it or embed it in the image.

If a host permission check fails, correct access to the workspace directories
through the host OS; do not mount a drive root, disable the read-only model
mount, or change the container to privileged mode.

## Offline inference

The running service uses a private internal bridge and sets
`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, and local Hub, Torch, temporary
and package cache paths. Ensure the exact needed model snapshots have been
staged in the workspace before starting offline inference.

- Supplied Romaji/Japanese lyrics: existing timing model and Whisper Base
  features.
- Automatic Romaji: Whisper Small and the pinned OpenAI Whisper Small
  encoder cache as well as the timing, CTC and other installed compatible
  profiles.
- Optional sizes or vocal-separation models not staged locally cannot be
  downloaded by the offline service. Leave vocals separation off if its
  verified model is absent.
- Select **CPU** in Studio; CUDA, Docker GPU passthrough, and accelerated
  model packages are not configured or validated here.

An unavailable model, missing cache snapshot, unsupported audio track or
failed inference should be diagnosed using the job log rather than by switching
to remote computation.

## Maintenance

```powershell
docker compose logs --tail=100 studio
docker compose stop
docker compose down
```

These commands apply only when the owner has authorized a running Docker
deployment. Do not use commands that remove or purge the workspace's
persistent files or Docker data without a separate explicit request.

## Verification scope

Compose configuration was statically validated with the installed Compose CLI.
No Docker engine image pull, build, container startup, or real inference run
is claimed here. Windows local backend tests and Studio frontend tests are
separate from Docker runtime verification.
