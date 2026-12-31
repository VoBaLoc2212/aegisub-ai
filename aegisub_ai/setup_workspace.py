"""Fresh-clone setup for Studio. All project files/caches stay in this checkout."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024 * 1024
GITHUB_API = "https://api.github.com/"
DEPENDENCY_PROBE = (
    "import torch,numpy,faster_whisper,huggingface_hub,safetensors,"
    "sudachipy,sudachidict_core,sherpa_onnx,fastapi,uvicorn,multipart,imageio_ffmpeg;"
    "print('Python dependencies OK; torch',torch.__version__)"
)


def inside(root, path):
    root = Path(root).resolve()
    path = Path(path)
    path = (root / path if not path.is_absolute() else path).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Setup requires paths inside the project workspace")
    return path


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def valid(path, spec):
    return path.is_file() and path.stat().st_size == spec["size"] and sha(path) == spec["sha256"]


MODEL_NAMES = {"romaji-v2.pt", "romaji-asr.pt", "romaji-duration.json", "romaji-onset.pt",
               "romaji-vad.pt", "romaji-recovery.json", "romaji-confidence.json",
               "romaji-phrase-end.json", "romaji-confidence-phrase-end.json"}


def validate_lock(lock):
    def check_spec(spec, limit):
        if type(spec["size"]) is not int or not 0 < spec["size"] <= limit or not re.fullmatch("[a-f0-9]{64}", spec["sha256"]):
            raise ValueError("Invalid pinned asset checksum or size")
    if lock["version"] != 1 or set(lock["models"]) != MODEL_NAMES:
        raise ValueError("Setup asset lock has unexpected model inventory")
    for spec in lock["models"].values():
        check_spec(spec, 200*MIB)
    release = lock["release"]
    if release["repo"] != "VoBaLoc2212/aegisub-ai-models" or not re.fullmatch(r"models-v[0-9.]+", release["tag"]) or not re.fullmatch(r"aegisub-ai-models-v[0-9.]+\.zip", release["asset"]):
        raise ValueError("Unexpected model release target")
    check_spec(release, 200*MIB)
    expected = {"Systran/faster-whisper-base", "Systran/faster-whisper-small", "openai/whisper-small"}
    if len(lock["whisper"]) != 3 or {e["repo"] for e in lock["whisper"]} != expected:
        raise ValueError("Unexpected public Whisper inventory")
    for e in lock["whisper"]:
        names = {"model.safetensors"} if e["repo"] == "openai/whisper-small" else {"config.json", "model.bin", "tokenizer.json", "vocabulary.txt"}
        if not re.fullmatch("[a-f0-9]{40}", e["revision"]) or set(e["files"]) != names:
            raise ValueError("Unexpected Whisper snapshot")
        for spec in e["files"].values():
            check_spec(spec, 2*1024*MIB)


def setup_env(root, offline=False):
    root = Path(root).resolve()
    cache = inside(root, "outputs/workspace-cache")
    env = os.environ.copy()
    paths = {"TEMP": "tmp", "TMP": "tmp", "TMPDIR": "tmp", "PIP_CACHE_DIR": "pip",
             "HF_HOME": "huggingface", "HF_HUB_CACHE": "huggingface/hub",
             "HUGGINGFACE_HUB_CACHE": "huggingface/hub", "HF_XET_CACHE": "huggingface/xet",
             "TRANSFORMERS_CACHE": "huggingface/transformers", "TORCH_HOME": "torch",
             "UV_CACHE_DIR": "uv", "XDG_CACHE_HOME": "xdg", "PYTHONPYCACHEPREFIX": "pycache"}
    for name, relative in paths.items():
        target = inside(root, cache / relative); target.mkdir(parents=True, exist_ok=True)
        env[name] = str(target)
    env.update(PYTHONNOUSERSITE="1", PYTHONUTF8="1", PYTHONPATH=str(root),
               PIP_DISABLE_PIP_VERSION_CHECK="1", PIP_NO_INPUT="1",
               HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_XET="1",
               HF_HUB_DISABLE_SYMLINKS_WARNING="1", GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never",
               HF_HUB_OFFLINE="1" if offline else "0", TRANSFORMERS_OFFLINE="1" if offline else "0")
    return env


def run(root, env, *args):
    subprocess.run([str(a) for a in args], cwd=root, env=env, check=True)


def python_path(root):
    return inside(root, ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")


def deps_ready(python, root, env):
    if not python.is_file():
        return False
    probe = subprocess.run([str(python), "-X", "utf8", "-c", DEPENDENCY_PROBE],
                           cwd=root, env=env, capture_output=True, text=True)
    if probe.returncode == 0:
        print(probe.stdout.strip(), flush=True)
        return True
    return False


def prepare_dependencies(root, env, offline=False, check=False):
    python = python_path(root)
    if deps_ready(python, root, env):
        return python
    if offline or check:
        raise ValueError("Local Python dependencies are missing; run setup.bat online once")
    if not python.exists():
        print("Creating Python 3.12 virtual environment in .venv", flush=True)
        run(root, env, sys.executable, "-m", "venv", "--copies", inside(root, ".venv"))
    print("Installing Studio CPU dependencies in .venv", flush=True)
    # Explicit index/cache: no inherited private package index or global config.
    pip = [python, "-m", "pip", "--isolated", "install", "--disable-pip-version-check",
           "--no-input", "--cache-dir", env["PIP_CACHE_DIR"]]
    run(root, env, *pip, "--index-url", "https://download.pytorch.org/whl/cpu", "torch>=2.6,<3")
    run(root, env, *pip, "--index-url", "https://pypi.org/simple", "-r", inside(root, "requirements-v2.txt"))
    if not deps_ready(python, root, env):
        raise ValueError("Installed environment failed the Studio dependency probe")
    return python


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward GitHub account tokens to an asset-storage host."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urllib.parse.urlparse(newurl)
        host = url.hostname or ""
        if url.scheme != "https" or not (host in {"api.github.com", "github.com"} or host.endswith(".githubusercontent.com")):
            raise ValueError("GitHub sent an unexpected asset redirect")
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if host != "api.github.com":
            redirected.remove_header("Authorization")
        return redirected


def github_token(repo, root, env):
    """Read only the intended GitHub credential into process memory, never log it."""
    token = env.get("GITHUB_TOKEN") or env.get("GH_TOKEN")
    if token:
        return token
    gh = shutil.which("gh")
    if gh:
        completed = subprocess.run([gh, "auth", "token", "--hostname", "github.com"],
                                   cwd=root, env=env, capture_output=True, text=True)
        if completed.returncode == 0 and completed.stdout.strip():
            return completed.stdout.strip()
    git = shutil.which("git")
    if git:
        data = "protocol=https\nhost=github.com\npath=" + repo + ".git\n\n"
        completed = subprocess.run([git, "credential", "fill"], cwd=root, env=env, input=data,
                                   capture_output=True, text=True)
        if completed.returncode == 0:
            fields = dict(line.split("=", 1) for line in completed.stdout.splitlines() if "=" in line)
            if fields.get("password"):
                return fields["password"]
    raise ValueError("Private model access required. Authenticate GitHub CLI/Git Credential Manager, "
                     "set a scoped GITHUB_TOKEN for this process, or download the release ZIP into outputs/setup-downloads "
                     "and run setup.bat --bundle <workspace ZIP>")


def github_request(opener, path, token, accept="application/vnd.github+json"):
    req = urllib.request.Request(GITHUB_API + path, headers={
        "Authorization": "Bearer " + token, "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "aegisub-ai-setup"})
    return opener.open(req, timeout=180)


def download_bundle(root, spec, env):
    dest = inside(root, Path("outputs/setup-downloads") / spec["asset"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    if valid(dest, spec):
        return dest
    if dest.exists():
        raise ValueError("Existing downloaded model bundle has an unexpected hash; move it aside first")
    token = github_token(spec["repo"], root, env)
    opener = urllib.request.build_opener(SafeRedirect())
    part = inside(root, dest.with_suffix(dest.suffix + ".part"))
    try:
        with github_request(opener, "repos/" + spec["repo"], token) as response:
            repo = json.load(response)
        if repo.get("full_name") != spec["repo"] or repo.get("visibility") != "private":
            raise ValueError("Configured model repository is not the expected private repository")
        route = "repos/" + spec["repo"] + "/releases/tags/" + urllib.parse.quote(spec["tag"], safe="")
        with github_request(opener, route, token) as response:
            release = json.load(response)
        if release.get("draft") or release.get("tag_name") != spec["tag"]:
            raise ValueError("Model release is not the pinned published version")
        asset = next((a for a in release["assets"] if a["name"] == spec["asset"]), None)
        if not asset or asset["size"] != spec["size"] or asset.get("state") != "uploaded":
            raise ValueError("Pinned release asset missing or incorrect size")
        print("Downloading private model release", spec["tag"], flush=True)
        with github_request(opener, "repos/" + spec["repo"] + "/releases/assets/" + str(int(asset["id"])),
                            token, "application/octet-stream") as response, part.open("wb") as output:
            total = 0
            while chunk := response.read(MIB):
                total += len(chunk)
                if total > spec["size"]:
                    raise ValueError("Release exceeds pinned bundle size")
                output.write(chunk)
        if not valid(part, spec):
            raise ValueError("Release bundle SHA-256 mismatch")
        try:
            os.link(part, dest)
        except FileExistsError:
            if not valid(dest, spec):
                raise ValueError('Concurrent model bundle change') from None
        return dest
    except urllib.error.HTTPError as exc:
        raise ValueError("GitHub model release unavailable (HTTP %d); check private repo access" % exc.code) from None
    finally:
        part.unlink(missing_ok=True)


def model_status(root, lock):
    missing = []
    for name, spec in lock["models"].items():
        path = inside(root, Path("models") / name)
        if path.exists():
            if not valid(path, spec):
                raise ValueError("Existing model differs from pinned release: " + name + "; no overwrite performed")
        else:
            missing.append(name)
    return missing


def install_models(root, lock, bundle):
    missing = model_status(root, lock)
    if not missing:
        return
    bundle = inside(root, bundle)
    if not valid(bundle, lock["release"]):
        raise ValueError("Model bundle SHA-256 or size mismatch")
    expected = {"manifest.json", *("models/" + n for n in lock["models"])}
    stage_root = inside(root, "outputs/setup-downloads"); stage_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=stage_root) as tmp:
        stage = Path(tmp)
        with zipfile.ZipFile(bundle) as archive:
            entries = archive.infolist()
            if len(entries) != len(expected) or {i.filename for i in entries} != expected:
                raise ValueError("Bundle contains missing, duplicate or unexpected files")
            manifest = archive.getinfo("manifest.json")
            if manifest.file_size > 65536:
                raise ValueError("Bundle manifest too large")
            meta = json.loads(archive.read(manifest))
            if meta != {"version": lock["release"]["tag"], "files": lock["models"]}:
                raise ValueError("Bundle manifest does not match pinned release")
            for name, spec in lock["models"].items():
                info = archive.getinfo("models/" + name)
                if info.file_size != spec["size"]:
                    raise ValueError("Bundle entry size mismatch: " + name)
                path = stage / name
                with archive.open(info) as source, path.open("xb") as sink:
                    shutil.copyfileobj(source, sink, MIB)
                if not valid(path, spec):
                    raise ValueError("Bundle entry checksum mismatch: " + name)
        # Verify the entire package before installing even one file.
        model_dir = inside(root, "models"); model_dir.mkdir(parents=True, exist_ok=True)
        for name in missing:
            path = inside(root, model_dir / name)
            try:
                os.link(stage / name, path)  # exclusive publish; never overwrite a model
            except FileExistsError:
                if not valid(path, lock["models"][name]):
                    raise ValueError("Concurrent model change: " + name) from None
    print("Installed and SHA-256 verified", len(lock["models"]), "model files", flush=True)


def whisper_status(root, lock, *, fix_refs=False):
    missing = []
    cache = inside(root, "outputs/workspace-cache/huggingface/hub")
    for entry in lock["whisper"]:
        repo_root = inside(root, cache / ("models--" + entry["repo"].replace("/", "--")))
        for name, spec in entry["files"].items():
            path = inside(root, repo_root / "snapshots" / entry["revision"] / name)
            if not valid(path, spec):
                if path.exists():
                    raise ValueError("Existing Whisper file differs from pinned snapshot: " + entry["repo"] + "/" + name)
                missing.append((entry["repo"], entry["revision"], name))
        if any(item[0] == entry["repo"] for item in missing):
            continue
        # faster-whisper requests its base/small model by main; explicitly pin it.
        ref = inside(root, repo_root / "refs" / "main")
        if ref.exists() and ref.read_text(encoding="ascii").strip() != entry["revision"]:
            raise ValueError("Whisper main ref differs from pinned snapshot, not overwritten: " + entry["repo"])
        if not ref.exists():
            if fix_refs:
                ref.parent.mkdir(parents=True, exist_ok=True)
                with ref.open("x", encoding="ascii") as stream:
                    stream.write(entry["revision"])
            else:
                missing.append((entry["repo"], entry["revision"], "refs/main"))
    return missing


def stage_whisper(root, lock):
    from huggingface_hub import hf_hub_download
    cache = inside(root, "outputs/workspace-cache/huggingface/hub")
    for repo, revision, name in whisper_status(root, lock, fix_refs=True):
        print("Staging public pretrained asset", repo, name, flush=True)
        hf_hub_download(repo_id=repo, filename=name, revision=revision, cache_dir=cache,
                        token=False, local_files_only=False)
    if whisper_status(root, lock, fix_refs=True):
        raise ValueError("Whisper staging incomplete")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--offline", action="store_true", help="Use already-staged dependencies/assets only; no network")
    args.add_argument("--check", action="store_true", help="Verify dependencies/checkpoints/caches without installing or downloading")
    args.add_argument("--bundle", type=Path, help="Verified model ZIP already copied inside this workspace")
    args.add_argument("--stage-whisper", action="store_true", help=argparse.SUPPRESS)
    opts = args.parse_args()
    try:
        root = ROOT
        if sys.version_info[:2] != (3, 12):
            raise ValueError("Install 64-bit Python 3.12, then rerun setup.bat")
        lock = json.loads((root / "setup-assets.json").read_text(encoding="utf8"))
        validate_lock(lock)
        if opts.stage_whisper:
            stage_whisper(root, lock)
            return
        env = setup_env(root, offline=opts.offline or opts.check)
        python = prepare_dependencies(root, env, offline=opts.offline, check=opts.check)
        missing = model_status(root, lock)
        if missing:
            if opts.check:
                raise ValueError("Missing deployed checkpoint files: " + ", ".join(missing))
            if opts.bundle:
                bundle = inside(root, opts.bundle)
            elif opts.offline:
                bundle = inside(root, Path("outputs/setup-downloads") / lock["release"]["asset"])
                if not valid(bundle, lock["release"]):
                    raise ValueError("Offline model bundle missing; provide --bundle <workspace ZIP>")
            else:
                bundle = download_bundle(root, lock["release"], env)
            install_models(root, lock, bundle)
        print("Deployed model files verified:", len(lock["models"]), flush=True)
        assets = whisper_status(root, lock, fix_refs=not opts.check)
        if assets:
            if opts.offline or opts.check:
                raise ValueError("Missing pinned Whisper assets; run online setup once or stage exact snapshots")
            print("Fetching pinned public Whisper assets (about 1.6 GB on a fresh clone)", flush=True)
            run(root, env, python, "-m", "aegisub_ai.setup_workspace", "--stage-whisper")
        if whisper_status(root, lock):
            raise ValueError("Whisper verification incomplete")
        print("All model and Whisper hashes verified. Studio can run offline.", flush=True)
        print("Launch studio.bat (Windows) or .venv/bin/python -m aegisub_ai.workspace_guard -- -m aegisub_ai.backend", flush=True)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        print("Setup failed:", exc if not isinstance(exc, subprocess.CalledProcessError) else "dependency or asset stage failed; see preceding output", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
