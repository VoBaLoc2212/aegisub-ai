"""Serve the same-origin, private Studio frontend on the local backend."""
import hashlib
import html
import ipaddress
import os
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from .manager import PROJECT

ASSETS={"studio.css":"text/css","studio.js":"application/javascript","i18n.js":"application/javascript","feedback_contract.js":"application/javascript","feedback_snapshot.js":"application/javascript","feedback_diff.js":"application/javascript","feedback_ui.js":"application/javascript","ass_tracks.js":"application/javascript","ass_track_preview.js":"application/javascript","personal_profile.js":"application/javascript","personal_profile_ui.js":"application/javascript","feedback_drafts.js":"application/javascript","history_privacy.js":"application/javascript","review_activity.js":"application/javascript","learning_status.js":"application/javascript"}
LOCALE_IDS=frozenset({
    'ar', 'be', 'bg', 'ca', 'cs', 'da', 'de', 'el', 'en', 'es', 'eu', 'fa',
    'fi', 'fr-FR', 'gl', 'hu', 'id', 'it', 'ja', 'ko', 'lt', 'nl', 'pl', 'pt-BR',
    'pt-PT', 'ru', 'sr-Cyrl-RS', 'sr-Latn-RS', 'sv', 'th', 'tr', 'uk-UA', 'vi', 'zh-CN', 'zh-TW',
})
LOCALE_ASSETS={locale+'.json' for locale in LOCALE_IDS}
ASSET_HEADERS={"Cache-Control":"no-store","Cross-Origin-Resource-Policy":"same-origin",
               "X-Content-Type-Options":"nosniff"}
HEADERS={
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                               "connect-src 'self'; media-src 'self' blob:; img-src 'self' data: blob:; "
                               "font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
    "X-Frame-Options":"DENY",
    "Referrer-Policy":"no-referrer",
    "Cross-Origin-Resource-Policy":"same-origin",
    "Cache-Control":"no-store",
    "X-Content-Type-Options":"nosniff",
}


def local_bootstrap(request):
    """Only embed the API key for direct loopback or explicit local container mode."""
    if request.url.hostname not in {"127.0.0.1","localhost","::1"} or not request.client:
        return False
    try:
        host=ipaddress.ip_address(request.client.host)
    except ValueError:
        return False
    if host.is_loopback:
        return True
    # Docker's loopback host port arrives via a private bridge address.
    # This mode is explicitly enabled only by our isolated local Compose file.
    return os.environ.get("AEGISUB_STUDIO_CONTAINER")=="1" and host.is_private and not host.is_unspecified


def install_studio(app,token,directory=None,workspace_root=None):
    directory=Path(directory or PROJECT/"frontend").resolve()
    # No persistent identifier file, path, key-derived verifier, or startup
    # capture. Local feedback is isolated by the existing store directory's
    # filesystem identity; the raw identity is never returned.
    workspace_receipt=""
    if workspace_root is not None:
        try:
            info=Path(workspace_root).stat()
            if info.st_ino:
                workspace_receipt=hashlib.sha256(
                    f"studio-feedback-workspace-v1:{info.st_dev}:{info.st_ino}".encode()
                ).hexdigest()
        except OSError:
            pass

    @app.get("/",include_in_schema=False)
    def studio_redirect():
        return RedirectResponse("/studio",status_code=307)

    @app.get("/studio",include_in_schema=False)
    def studio(request:Request):
        try:source=(directory/"index.html").read_text(encoding="utf-8-sig")
        except OSError:raise HTTPException(404,"Studio frontend not installed") from None
        bootstrap=local_bootstrap(request)
        page=source.replace("__STUDIO_API_KEY__",html.escape(token,quote=True) if bootstrap else "")
        page=page.replace("__STUDIO_FEEDBACK_WORKSPACE__",workspace_receipt if bootstrap else "")
        page=page.replace("__STUDIO_CONTAINER__","1" if os.environ.get("AEGISUB_STUDIO_CONTAINER")=="1" else "0")
        return HTMLResponse(page,headers=HEADERS)

    def confined_asset(candidate: Path, parent: Path):
        """Only regular files at the exact expected path; do not follow aliases."""
        try:
            path=candidate.resolve()
            if path!=candidate or path.parent!=parent or not path.is_file():
                raise HTTPException(404,"Studio asset not found")
        except (OSError, RuntimeError):
            raise HTTPException(404,"Studio asset not found") from None
        return path

    @app.get("/studio/assets/{name}",include_in_schema=False)
    def asset(name:str):
        if name not in ASSETS:
            raise HTTPException(404,"Studio asset not found")
        path=confined_asset(directory/name,directory)
        return FileResponse(path,media_type=ASSETS[name],headers=ASSET_HEADERS)

    @app.get("/studio/assets/locales/",include_in_schema=False)
    def locale_directory():
        raise HTTPException(404,"Studio asset not found")

    @app.get("/studio/assets/locales/{name}",include_in_schema=False)
    def locale_asset(name:str):
        if name not in LOCALE_ASSETS:
            raise HTTPException(404,"Studio asset not found")
        # A redirected/symlinked locales directory is not an authorized asset root.
        root=directory/"locales"
        try:
            if root.resolve()!=root:
                raise HTTPException(404,"Studio asset not found")
        except (OSError, RuntimeError):
            raise HTTPException(404,"Studio asset not found") from None
        path=confined_asset(root/name,root)
        return FileResponse(path,media_type="application/json",headers=ASSET_HEADERS)
