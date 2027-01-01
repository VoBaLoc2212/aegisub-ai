"""Local synthetic browser smoke only; no worker, models or real project data."""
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
app = create_app(root / "service", "synthetic-review-key-01234567890123456789", start_worker=False)
store = app.state.store
job, path = store.allocate()
store.enqueue(job, "subtitles", {"mode": "align_romaji", "track": 0})
with store.connect() as connection:
    connection.execute("UPDATE jobs SET status='succeeded' WHERE id=?", (job,))
source = {"duration": 500, "lines": [
    {"start": 50, "end": 150, "text": "synthetic alpha", "review": True,
     "review_reasons": ["LOW_ASR_CONFIDENCE"], "words": []},
    {"start": 200, "end": 300, "text": "unselected secret beta", "review": False, "words": []}
]}
(path / "artifacts" / "result.json").write_text(json.dumps(source), encoding="utf-8")
(path / "result_manifest.json").write_text(json.dumps({"artifacts": [
    {"name": "result.json", "media_type": "application/json"}]}), encoding="utf-8")
other_job, other_path = store.allocate()
store.enqueue(other_job, "subtitles", {"mode": "align_romaji", "track": 0})
with store.connect() as connection:
    connection.execute("UPDATE jobs SET status='succeeded' WHERE id=?", (other_job,))
(other_path / "artifacts" / "result.json").write_text(json.dumps(source), encoding="utf-8")
(other_path / "result_manifest.json").write_text(json.dumps({"artifacts": [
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
(root / "fixture.json").write_text(json.dumps({"port": sock.getsockname()[1], "job": job, "other_job": other_job}), encoding="utf-8")
server.run(sockets=[sock])
