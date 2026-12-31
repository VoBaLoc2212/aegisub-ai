"""Serve the same-origin, private Studio frontend on the local backend."""
import html
import ipaddress
import os
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from .manager import PROJECT

ASSETS={"studio.css":"text/css","studio.js":"application/javascript"}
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


def install_studio(app,token,directory=None):
    directory=Path(directory or PROJECT/"frontend").resolve()

    @app.get("/",include_in_schema=False)
    def studio_redirect():
        return RedirectResponse("/studio",status_code=307)

    @app.get("/studio",include_in_schema=False)
    def studio(request:Request):
        try:source=(directory/"index.html").read_text(encoding="utf-8-sig")
        except OSError:raise HTTPException(404,"Studio frontend not installed") from None
        page=source.replace("__STUDIO_API_KEY__",html.escape(token,quote=True) if local_bootstrap(request) else "")
        page=page.replace("__STUDIO_CONTAINER__","1" if os.environ.get("AEGISUB_STUDIO_CONTAINER")=="1" else "0")
        return HTMLResponse(page,headers=HEADERS)

    @app.get("/studio/assets/{name}",include_in_schema=False)
    def asset(name:str):
        path=(directory/name).resolve()
        if name not in ASSETS or path.parent!=directory or not path.is_file():
            raise HTTPException(404,"Studio asset not found")
        return FileResponse(path,media_type=ASSETS[name],headers={"Cache-Control":"no-store",
                            "Cross-Origin-Resource-Policy":"same-origin","X-Content-Type-Options":"nosniff"})
