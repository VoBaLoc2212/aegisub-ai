"""KA06 isolated synthetic browser fixture. Never opens real media or projects."""
from copy import deepcopy
import json
from pathlib import Path
import socket
import sys
import threading
import time

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import uvicorn
from aegisub_ai.ass import render
from aegisub_ai.backend.api import create_app
from aegisub_ai.v2.ka06_pauses import editor_projection, fixture_cases, preview, propose_line

root = Path(sys.argv[1]).resolve()
assert root.is_relative_to(HERE) and root.name.startswith(".ka06-browser-")
cases={c["category"]:c for c in fixture_cases()}
c=cases["instrumental_break"]
base=c["baseline"]
plan=propose_line(base,c["frames"],enabled=True)
after=preview(base,c["frames"],plan,[x["id"] for x in plan["suggestions"]],confirmed=True)
authored=deepcopy(cases["authored_whitespace"]["baseline"])
for row in [authored,*authored["units"]]:
    for key in ("start_cs","end_cs","locked_start_cs","locked_end_cs"):
        if key in row:row[key]+=140
authored["id"]="l2"
for i,unit in enumerate(authored["units"],1):unit["id"]=f"l2:u{i}"

def actual(row):
    data=editor_projection(row)
    for word in data["words"]:word["plain"]=False
    return data

baseline=[actual(base),actual(authored)]
candidate=[actual(after),actual(authored)]
app=create_app(root/"service","synthetic-ka06-key-not-production",start_worker=False)
store=app.state.store
job,path=store.allocate()
store.enqueue(job,"subtitles",{"mode":"align_romaji","track":0})
with store.connect() as con:
    con.execute("UPDATE jobs SET status='succeeded' WHERE id=?",(job,))
(path/"artifacts"/"result.json").write_text(json.dumps({"duration":300,"lines":baseline}),encoding="utf-8")
(path/"result_manifest.json").write_text(json.dumps({"artifacts":[
    {"name":"result.json","media_type":"application/json"}]}),encoding="utf-8")
sock=socket.socket()
sock.bind(("127.0.0.1",0));sock.listen()
server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",log_level="error",access_log=False))
def watch():
    while not (root/"stop").exists():time.sleep(.1)
    server.should_exit=True
threading.Thread(target=watch,daemon=True).start()
(root/"fixture.json").write_text(json.dumps({"port":sock.getsockname()[1],"job":job,
    "baseline":baseline,"candidate":candidate,"ass":{"k":render(candidate,"k"),"kf":render(candidate,"kf")}}),encoding="utf-8")
server.run(sockets=[sock])
