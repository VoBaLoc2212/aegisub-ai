"""Start the private local backend at a stable loopback address."""

import argparse
import os
import threading
import time
import webbrowser
from urllib.request import urlopen
from pathlib import Path

import uvicorn

from .api import DEFAULT_ROOT, create_app


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--host", choices=["127.0.0.1","0.0.0.0"], default="127.0.0.1")
    p.add_argument("--open-studio", action="store_true", help="Open the local Studio after startup")
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    args = p.parse_args()
    if not 1024 <= args.port <= 65535:
        p.error("Choose a port between 1024 and 65535")
    if args.host=="0.0.0.0" and os.environ.get("AEGISUB_STUDIO_CONTAINER")!="1":
        p.error("External binding is only supported in explicit local Compose mode")
    if args.open_studio and args.host!="127.0.0.1":
        p.error("Opening the browser is only supported by the Windows loopback launcher")
    app = create_app(args.root)
    url=f"http://127.0.0.1:{args.port}/studio"
    print(f"Studio: {url}",flush=True)
    if args.open_studio:
        def open_when_ready():
            for _ in range(60):
                try:
                    with urlopen(f"http://127.0.0.1:{args.port}/ready",timeout=1) as response:
                        if response.status==200:
                            webbrowser.open(url);return
                except OSError:pass
                time.sleep(.5)
            print("Open Studio manually: "+url,flush=True)
        threading.Thread(target=open_when_ready,daemon=True).start()
    print(f"Backend: http://127.0.0.1:{args.port}/docs", flush=True)
    print(f"API key file (unless AEGISUB_BACKEND_KEY is set): {args.root / 'api-key.txt'}", flush=True)
    uvicorn.run(app, host=args.host, port=args.port, workers=1)


if __name__ == "__main__":
    main()
