"""Synthetic-only two-project browser fixture for personal display preferences."""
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
app = create_app(root / "service", "synthetic-profile-key-01234567890123456789", start_worker=False)
store = app.state.store

def add_project(label):
    job, path = store.allocate()
    store.enqueue(job, "subtitles", {"mode": "align_romaji", "track": 0})
    with store.connect() as connection:
        connection.execute("UPDATE jobs SET status='succeeded' WHERE id=?", (job,))
    source = {"duration": 1000, "lines": [
        {"start": 100 + 225*i, "end": 200 + 225*i, "text": f"synthetic {label} {i}",
         "review": False, "words": []} for i in range(3)
    ]}
    (path / "artifacts" / "result.json").write_text(json.dumps(source), encoding="utf-8")
    (path / "result_manifest.json").write_text(json.dumps({"artifacts": [
        {"name": "result.json", "media_type": "application/json"}]}), encoding="utf-8")
    return job
job=add_project("A")
other_job=add_project("B")
sock=socket.socket()
sock.bind(("127.0.0.1", 0))
sock.listen()
server=uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", log_level="error", access_log=False))
def watch():
    while not (root / "stop").exists():
        time.sleep(.1)
    server.should_exit=True
threading.Thread(target=watch, daemon=True).start()
(root / "fixture.json").write_text(json.dumps({"port":sock.getsockname()[1],"job":job,"other_job":other_job}), encoding="utf-8")
server.run(sockets=[sock])
