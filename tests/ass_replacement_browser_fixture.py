"""Isolated synthetic 85-row ASS replacement fixture, no AI worker or media."""
import json
import socket
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import uvicorn
from aegisub_ai.backend.api import create_app

root = Path(sys.argv[1]).resolve()
assert root.is_relative_to(HERE) and root.name.startswith(".feedback-browser-")
app = create_app(root / "service", "synthetic-replacement-key-0123456789012345", start_worker=False)
store = app.state.store
job, path = store.allocate()
store.enqueue(job, "subtitles", {"mode": "align_romaji", "track": 2})
with store.connect() as connection:
    connection.execute("UPDATE jobs SET status='succeeded' WHERE id=?", (job,))
rows = []
for i in range(85):
    start = 40 + i * 120
    end = start + 100
    a, b = f"A{i:02d}", f"B{i:02d}"
    rows.append({
        "start": start, "end": end, "text": a + " " + b, "review": i % 7 == 0,
        "words": [{"start": start, "end": start + 40, "text": a},
                  {"start": start + 40, "end": start + 60, "text": " ", "rest": True},
                  {"start": start + 60, "end": end, "text": b}]
    })
source = {"duration": 11000, "lines": rows}
(path / "artifacts" / "result.json").write_text(json.dumps(source), encoding="utf-8")
(path / "result_manifest.json").write_text(json.dumps({"artifacts": [
    {"name": "result.json", "media_type": "application/json"}]}), encoding="utf-8")
sock = socket.socket()
sock.bind(("127.0.0.1", 0))
sock.listen()
server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", log_level="error", access_log=False))

def watch():
    while not (root / "stop").exists():
        time.sleep(.1)
    server.should_exit = True

threading.Thread(target=watch, daemon=True).start()
(root / "fixture.json").write_text(json.dumps({"port": sock.getsockname()[1], "job": job}), encoding="utf-8")
server.run(sockets=[sock])
