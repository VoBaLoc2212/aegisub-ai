"""Start the private local backend at a stable loopback address."""

import argparse
from pathlib import Path

import uvicorn

from .api import DEFAULT_ROOT, create_app


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    args = p.parse_args()
    if not 1024 <= args.port <= 65535:
        p.error("Choose a port between 1024 and 65535")
    app = create_app(args.root)
    print(f"Backend: http://127.0.0.1:{args.port}/docs", flush=True)
    print(f"API key file (unless AEGISUB_BACKEND_KEY is set): {args.root / 'api-key.txt'}", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1)


if __name__ == "__main__":
    main()
