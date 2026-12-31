# syntax=docker/dockerfile:1
# CPU-only local deployment. Build downloads the base image and packages;
# a Docker build is an explicit owner operation (never part of inference).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUTF8=1 \
    PYTHONNOUSERSITE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /workspace

# ffmpeg is used for audio/video streams; libgomp supports CPU inference.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends ca-certificates ffmpeg libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-ja.txt requirements-v2.txt ./
# Install CPU Torch first so the following project requirements reuse it.
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch>=2.6,<3" \
    && python -m pip install --no-cache-dir -r requirements-v2.txt

COPY aegisub_ai ./aegisub_ai
COPY frontend ./frontend

# Host-workspace bind mounts replace these directories at runtime.
RUN mkdir -p /workspace/models /workspace/outputs /workspace/dataset \
    && useradd --uid 1000 --create-home --shell /usr/sbin/nologin studio \
    && chown -R studio:studio /workspace/outputs

USER studio
EXPOSE 8765

CMD ["python", "-m", "aegisub_ai.backend", "--host", "0.0.0.0", "--port", "8765", "--root", "/workspace/outputs/docker-backend"]
