# Docker Compose (local Studio + backend)

## Scope

The Compose deployment separates Studio and the CPU AI backend into
**two independently built containers**:

```text
Browser: http://127.0.0.1:8765/studio
                   |
                   v
 frontend (Nginx :8080; static CSS/JS + same-origin proxy)
                   |
          internal Docker network
                   |
                   v
 backend (FastAPI :8765; API + jobs + AI worker)
                   |
              local bind mounts
        models/ dataset/ outputs/
```

Only the frontend publishes a host port, bound to IPv4 loopback. The backend
has no published port and is reachable only from the Compose network. The
frontend serves the two Studio CSS/JS assets directly, while `/studio` (the
HTML shell containing the local key bootstrap), `/api/v1` and `/docs`
plus readiness endpoints are proxied to the backend on the same origin.
Studio requires no CORS configuration, public API endpoint, CDN, or browser-side
backend URL. FastAPI Swagger retains its existing documentation asset behavior. The proxy rejects non-loopback Host headers and removes
client-supplied forwarded headers; the existing API-key and trusted-host
checks remain enforced. Media uploads and artifact downloads are streamed.

The frontend image contains only Nginx, the proxy configuration, and static
assets. The backend image contains Python, FastAPI, AI dependencies, FFmpeg,
application source, and the HTML shell. Both are non-root and read-only;
the frontend has no project data mounts and uses only a bounded in-memory
tmpfs for Nginx PID/temporary directories. User media, source ASS, datasets,
checkpoints, outputs, private keys, and Hugging Face caches are not baked into
either image. This is an alternative to the Windows launchers, not a remote
training or hosted inference service.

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
  snapshots under `outputs/workspace-cache/huggingface/hub/`. Use the
  [fresh-clone setup](SETUP.md) with authorized private model access to stage them.
- For image setup only, access to the official Nginx and Python base images, OS package
  repositories, PyPI and PyTorch CPU package index, or already-prepared local
  images. The running service does not need internet access.

From the repository root, inspect the configuration without downloading,
building, or starting an image:

```powershell
docker compose config --quiet
docker compose config --services
```

Only after staging the assets and explicitly approving Docker's host storage and initial dependency
downloads, build and start both local containers:

```powershell
docker compose build frontend backend
docker compose up -d --no-build
docker compose ps
Invoke-RestMethod http://127.0.0.1:8765/ready
```

Open [Auto Subtitle Timing Studio](http://127.0.0.1:8765/studio) or
[Swagger API](http://127.0.0.1:8765/docs).
Compose uses `pull_policy: never` for both local application images
(`aegisub-ai-frontend:local` and `aegisub-ai-backend:local`), so startup does
not silently pull a remote image. The frontend waits for the backend's
`/ready` health check and has a health check on the same proxied route. Only
the frontend host port is published to `127.0.0.1`. Do not expose it to a
LAN, the internet, or an untrusted reverse proxy. The backend's explicit
`--host 0.0.0.0` is solely for communication on the private Compose network;
it does not change the ordinary Windows backend's loopback default.

If port 8765 is in use, set a different local port before starting:

```powershell
$env:AEGISUB_PORT = '8766'
docker compose up -d --no-build
```

Then open [Studio](http://127.0.0.1:8766/studio). Avoid running Windows Studio,
the Windows backend, training scripts, and Docker inference concurrently:
different OS-level file-lock mechanisms may not serialize them reliably.

## Persistent workspace paths

Only the backend receives these mounts. The frontend receives none.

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
The frontend and API use the same loopback origin behind Nginx. The local API key is stored
at `outputs/docker-backend/api-key.txt`; never paste it into public logs,
commit it or embed it in the image.

If a host permission check fails, correct access to the workspace directories
through the host OS; do not mount a drive root, disable the read-only model
mount, or change the container to privileged mode.

## Offline inference

Both running services share a private internal bridge. The backend sets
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
docker compose logs --tail=100 frontend backend
docker compose stop
docker compose down
```

These commands apply only when the owner has authorized a running Docker
deployment. Rebuild only the frontend after CSS/JS changes:

```powershell
docker compose build frontend
docker compose up -d --no-build --no-deps frontend
```

Backend or HTML-shell changes require a backend rebuild:

```powershell
docker compose build backend
docker compose up -d --no-build backend
docker compose ps
```

Recreate an updated service only after its build succeeds. Stop running AI
jobs before replacing the backend. After updates, verify `/ready` through
the frontend. The UI and API use one loopback origin.
Do not use commands that remove or purge the workspace's
persistent files or Docker data without a separate explicit request.

## Verification scope

Compose configuration, service/image separation, restrictive proxy routes,
mounts, and security settings were statically validated with the installed
Compose CLI and local configuration unit tests. No Docker engine image pull, build, container startup, or
real inference run is claimed here. Windows local backend tests and Studio frontend tests are
separate from Docker runtime verification.

## Repository rename compatibility

The source project is now Auto Subtitle Timing. The existing Compose project
name and local image tags remain unchanged deliberately so existing local
containers, images, volume and command workflows do not fork into a second
runtime. New clones use the renamed GitHub repository.
