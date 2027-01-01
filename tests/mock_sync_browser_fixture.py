"""Loopback-only F4b browser fixture; independent of every production route."""
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json
import sys
from unittest.mock import patch
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from aegisub_ai.feedback.ingestion import LocalMockIngestion,MockAuthenticator
from aegisub_ai.feedback.mock_sync import MockSyncClient,MockTransport,SyntheticAuthority,SyncError
from mock_sync_fixture import local_review

directory=Path(sys.argv[1]).resolve()
if not directory.is_relative_to(ROOT/"outputs") or not directory.name.startswith(".f4b-browser-"):
    raise SystemExit("isolated synthetic output required")
directory.mkdir(parents=True,exist_ok=True)
credential=uuid4().hex
service=LocalMockIngestion(directory/"server",MockAuthenticator({credential:uuid4().hex}))
transport=MockTransport(service,credential)
authority=SyntheticAuthority()
record=local_review()
authority.seed_review(record)
local=record["event_id"]
project=record["provenance"]["job_id"]
def reopen():
    return MockSyncClient(directory/"client",authority,transport,synthetic=True)
client=reopen()
clock=1798761605

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass
    def send(self,status,body,content_type):
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers()
        self.wfile.write(body)
    def reply(self,status,data):
        self.send(status,json.dumps(data).encode(),"application/json")
    def do_GET(self):
        if self.path=="/":
            self.send(200,(ROOT/"tests"/"mock_sync_demo.html").read_bytes(),"text/html; charset=utf-8")
        else:
            self.reply(404,{"error":"Not found"})
    def do_POST(self):
        global client,clock
        try:
            if (self.path!="/mock" or self.headers.get("Content-Type")!="application/json"
                    or self.headers.get("Origin") not in (None,"http://127.0.0.1:"+str(self.server.server_port))):
                self.reply(403,{"error":"Mock request refused"});return
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=32768:
                raise SyncError("Mock request limit")
            args=json.loads(self.rfile.read(size))
            action=args.pop("action")
            clock+=10
            fields={"history":set(),"preview":{"scopes","purposes"},"confirm":{"preview","rights","explicit"},
                    "pause":{"paused"},"tick":{"online","lost"},"restart":set(),
                    "withdraw":{"event"},"retry":{"event"},"delete":set()}
            if action not in fields or set(args)!=fields[action]:
                raise SyncError("Invalid mock action")
            if action=="preview":
                self.reply(200,client.preview(local,now=clock,**args));return
            if action=="confirm":
                client.confirm(now=clock,**args)
            elif action=="pause":
                client.pause(**args)
            elif action=="tick":
                if args["lost"] is True:
                    original=transport.create
                    def lost(manifest,body):
                        original(manifest,body)
                        raise TimeoutError()
                    with patch.object(transport,"create",side_effect=lost):
                        client.tick(clock,online=args["online"])
                else:
                    client.tick(clock,online=args["online"])
            elif action=="restart":
                client=reopen()
            elif action=="withdraw":
                client.withdraw(now=clock,**args)
            elif action=="retry":
                client.retry(now=clock,**args)
            elif action=="delete":
                client.delete_project(project,clock)
            self.reply(200,client.history())
        except (SyncError,ValueError,KeyError,TypeError):
            self.reply(400,{"error":"Mock action unavailable; local Save remains independent"})

server=HTTPServer(("127.0.0.1",0),Handler)
server.timeout=.2
(directory/"fixture.json").write_text(json.dumps({"port":server.server_port}),encoding="utf-8")
try:
    while not (directory/"stop").exists():
        server.handle_request()
finally:
    server.server_close()
