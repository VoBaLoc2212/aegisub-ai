# syntax=docker/dockerfile:1
# Build downloads base images and packages only during an explicit owner build.
# The frontend has no ML libraries, media, or access to persistent job storage.
FROM nginx:1.28-alpine AS frontend
COPY docker/nginx.conf /etc/nginx/nginx.conf
COPY --chown=101:101 frontend/studio.css frontend/studio.js frontend/i18n.js frontend/feedback_contract.js frontend/feedback_snapshot.js frontend/feedback_diff.js frontend/feedback_ui.js frontend/ass_tracks.js frontend/ass_track_preview.js frontend/personal_profile.js frontend/personal_profile_ui.js frontend/feedback_drafts.js frontend/history_privacy.js frontend/review_activity.js frontend/learning_status.js /srv/studio/
# Only the exact supported interface catalogs, never arbitrary frontend files.
COPY --chown=101:101 frontend/locales/ar.json \
    frontend/locales/be.json \
    frontend/locales/bg.json \
    frontend/locales/ca.json \
    frontend/locales/cs.json \
    frontend/locales/da.json \
    frontend/locales/de.json \
    frontend/locales/el.json \
    frontend/locales/en.json \
    frontend/locales/es.json \
    frontend/locales/eu.json \
    frontend/locales/fa.json \
    frontend/locales/fi.json \
    frontend/locales/fr-FR.json \
    frontend/locales/gl.json \
    frontend/locales/hu.json \
    frontend/locales/id.json \
    frontend/locales/it.json \
    frontend/locales/ja.json \
    frontend/locales/ko.json \
    frontend/locales/lt.json \
    frontend/locales/nl.json \
    frontend/locales/pl.json \
    frontend/locales/pt-BR.json \
    frontend/locales/pt-PT.json \
    frontend/locales/ru.json \
    frontend/locales/sr-Cyrl-RS.json \
    frontend/locales/sr-Latn-RS.json \
    frontend/locales/sv.json \
    frontend/locales/th.json \
    frontend/locales/tr.json \
    frontend/locales/uk-UA.json \
    frontend/locales/vi.json \
    frontend/locales/zh-CN.json \
    frontend/locales/zh-TW.json \
    /srv/studio/locales/
USER 101:101
EXPOSE 8080
# Bypass the stock root-oriented entrypoint; our config is already complete.
ENTRYPOINT ["nginx", "-c", "/etc/nginx/nginx.conf"]
CMD ["-g", "daemon off;"]

# CPU-only local AI service. The HTML shell is kept here solely to bootstrap
# the local API key and container flag using the existing trusted-host logic.
FROM python:3.12-slim AS backend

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
COPY frontend/index.html ./frontend/index.html

# Host-workspace bind mounts replace these directories at runtime.
RUN mkdir -p /workspace/models /workspace/outputs /workspace/dataset \
    && useradd --uid 1000 --user-group --create-home --shell /usr/sbin/nologin studio \
    && chown -R studio:studio /workspace/outputs

USER studio
EXPOSE 8765
CMD ["python", "-m", "aegisub_ai.backend", "--host", "0.0.0.0", "--port", "8765", "--root", "/workspace/outputs/docker-backend"]
