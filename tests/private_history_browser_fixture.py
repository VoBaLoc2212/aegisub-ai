"""Isolated CL02 browser fixture: synthetic result generation only."""
import json
import socket
import sys
import threading
import time
from pathlib import Path

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
import uvicorn
from aegisub_ai.backend.api import create_app
from aegisub_ai.backend.catalog import BUILTIN_MODELS
from aegisub_ai.backend.store import atomic_json
from aegisub_ai.backend.worker import write_subtitles

root=Path(sys.argv[1]).resolve()
assert root.is_relative_to(HERE/"outputs") and root.name.startswith(".history-privacy-browser-")
timing=root/"synthetic-timing.bin";timing.write_bytes(b"not real weights")
BUILTIN_MODELS.clear();BUILTIN_MODELS["timing-default"]=("timing_v2",timing)
app=create_app(root/"service","history-browser-synthetic-key-1234567890",start_worker=False)
store=app.state.store


def finish(row):
    path=store.directory(row["id"])
    lines=[{"start":20,"end":100,"text":"kana","review":True,"review_reasons":["UNIT_DURATION"],
            "words":[{"start":20,"end":60,"text":"ka","plain":False},{"start":60,"end":100,"text":"na","plain":False}]}]
    result={"lines":lines,"duration":180,"manual_fusion":{"status":"off"}}
    data={"format":"aegisub-words-1","duration":180,"words":lines[0]["words"]}
    manifest=write_subtitles(path,row["params"],result,data,{})
    atomic_json(path/"result_manifest.json",manifest)
    store.finish(row["id"],"succeeded")


def seed(name):
    job,path=store.allocate()
    store.enqueue(job,"subtitles",{"mode":"align_romaji","track":0,"tag":"off","karaoke":False,
                                  "timing_model":"timing-default","media_file":"media.wav",
                                  "original_filename":name})
    row=store.claim();assert row["id"]==job
    finish(row)
    return job


a=seed("PRIVATE_PERSON_ONE.wav");b=seed("PRIVATE_PERSON_TWO.wav")
sock=socket.socket();sock.bind(("127.0.0.1",0));sock.listen()
server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",log_level="error",access_log=False))


def watch():
    while not (root/"stop").exists():
        row=store.claim()
        if row:
            assert row["kind"]=="subtitles" and row["params"]["mode"]=="align_romaji"
            # Fixed synthetic artifact, never perform decoding or model work.
            finish(row)
        time.sleep(.05)
    server.should_exit=True


threading.Thread(target=watch,daemon=True).start()
(root/"fixture.json").write_text(json.dumps({"port":sock.getsockname()[1],"a":a,"b":b}),encoding="utf8")
server.run(sockets=[sock])
