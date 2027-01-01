"""CL08: deliberately synthetic-only local acoustic-window experiment.

No production import, API, actual media decoder, private data, or training.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from time import perf_counter
from uuid import uuid4

SAMPLE_HZ = 1000
FRAME_CS = 2
EXTRACTOR = "synthetic-envelope-delta-u8-v1"
SCOPE = "cl08-local-features-v1"
PURPOSE = "local-alignment-research"
MAX_SOURCE_CS = 6000
MAX_WINDOW_CS = 200
MAX_WINDOWS = 4
MAX_COVERAGE_CS = 800
MAX_ARTIFACT_BYTES = 8192
MAX_PROJECT_BYTES = 16384
MAX_STORE_BYTES = 65536
MAX_ARTIFACTS = 32
TTL_SECONDS = 86400
MAX_CONSENTS = 64
MAX_DEPENDENTS = 64
MIN_FREE_BYTES = 268435456

# No supplied samples or paths are accepted; only these invented non-musical
# noise, isolated transients and steady tone fixture recipes.
FIXTURES = {
    "transients": (600, (71, 271, 471)),
    "quiet": (600, ()),
    "sparse": (600, (71, 371, 571)),
    "steady": (600, (71, 271, 471)),
}
WINDOWS = ((40, 100), (240, 300), (440, 500))


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("ascii")


def digest(obj):
    return sha256(canonical(obj)).hexdigest()


def _integer(value):
    return type(value) is int


def _clock(now):
    if not _integer(now) or now < 0:
        raise ValueError("invalid synthetic clock")


def _fixture(name):
    if not isinstance(name, str) or name not in FIXTURES:
        raise ValueError("unknown synthetic fixture")
    return FIXTURES[name]


def source_receipt(name, track=0):
    duration, _ = _fixture(name)
    if not _integer(track) or track != 0:
        raise ValueError("unsupported synthetic track")
    return digest({"fixture": name, "recipe": 1, "track": track,
                   "sample_hz": SAMPLE_HZ, "duration_cs": duration})


def _coverage(name, windows):
    duration, _ = _fixture(name)
    if not isinstance(windows, (tuple, list)) or not 1 <= len(windows) <= MAX_WINDOWS:
        raise ValueError("invalid windows")
    result = []
    for item in windows:
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            raise ValueError("invalid window")
        a, b = item
        if (not _integer(a) or not _integer(b) or a < 0 or b > duration or
                a % FRAME_CS or b % FRAME_CS or not 0 < b-a <= MAX_WINDOW_CS or
                result and result[-1][1] > a):
            raise ValueError("invalid window clock")
        result.append((a, b))
    if sum(b-a for a,b in result) > MAX_COVERAGE_CS or duration > MAX_SOURCE_CS:
        raise ValueError("coverage budget")
    return tuple(result)


def _sample(name, index):
    # Stateless deterministic integer-noise + isolated 12ms impulses.
    _, events = _fixture(name)
    if any(0 <= index - event * 10 < 12 for event in events):
        return 95 if index % 2 else -95
    if name == "steady":
        return (index % 4 - 2) * 10
    return ((index * 73 + 17) % 11) - 5


def _frames(name, windows):
    # Two quantized summaries per 20ms frame; no phase, waveform or text.
    rows = []
    for a,b in windows:
        for cs in range(a,b,FRAME_CS):
            x = [_sample(name, index) for index in range(cs*10,(cs+FRAME_CS)*10)]
            rows.append((cs, sum(abs(n) for n in x)//len(x),
                         sum(abs(v-u) for u,v in zip(x,x[1:]))//(len(x)-1)))
    return rows


def _evidence(name, windows):
    return {"schema": SCOPE, "extractor": EXTRACTOR,
            "clock": {"time_base":"cs","frame_cs": FRAME_CS,
                      "sample_hz":SAMPLE_HZ,"origin_cs":0},
            "purpose": PURPOSE, "destination":"local_only",
            "source_receipt":source_receipt(name), "track":0,
            "duration_cs":_fixture(name)[0], "coverage":windows,
            "rows":_frames(name,windows)}


def _valid_body(body, name, receipt):
    if not isinstance(body, bytes) or len(body)>MAX_ARTIFACT_BYTES:
        return None
    if sha256(body).hexdigest()!=receipt:
        return None
    try:
        obj=json.loads(body)
        windows=_coverage(name,obj["coverage"])
        if canonical(_evidence(name,windows)) != body:
            return None
    except (KeyError,ValueError,TypeError,UnicodeError):
        return None
    return obj


@dataclass(frozen=True)
class Consent:
    token: str
    project: str
    source: str
    scope: str
    purpose: str
    destination: str
    granted: int
    expires: int


@dataclass
class Artifact:
    consent: Consent
    fixture: str
    receipt: str
    body: bytes
    state: str


class SyntheticStore:
    """Virtual durable mock registry: persistence/atomicity are simulated.

    No real file or network API. A crash leaves a pending record, which
    recover() discards. Not a production persistence or auth implementation.
    """
    def __init__(self, *, max_store_bytes=MAX_STORE_BYTES,
                 max_project_bytes=MAX_PROJECT_BYTES, free_bytes=MIN_FREE_BYTES+MAX_STORE_BYTES):
        self.max_store_bytes=max_store_bytes
        self.max_project_bytes=max_project_bytes
        self.free_bytes=free_bytes
        self.consent={}
        self.used=set()
        self.artifacts={}
        self.dependencies={}
        self.now=0

    def _advance(self,now):
        _clock(now)
        if now < self.now:
            raise ValueError("clock regression")
        self.now=now

    def opt_in(self, project, fixture, now, *, explicit=False, rights=False,
               scope=None, purpose=None, destination=None, ttl=TTL_SECONDS):
        self._advance(now)
        if (explicit is not True or rights is not True or scope!=SCOPE or
                purpose!=PURPOSE or destination!="local_only" or not _integer(ttl) or
                not 1<=ttl<=TTL_SECONDS or not isinstance(project,str) or
                len(project)!=32 or any(c not in "0123456789abcdef" for c in project) or
                len(self.consent)>=MAX_CONSENTS):
            return None
        c=Consent(uuid4().hex,project,source_receipt(fixture),scope,purpose,destination,now,now+ttl)
        self.consent[c.token]=c
        return c.token

    def _authorized(self, token, project, name, start, now):
        c=self.consent.get(token)
        return (c if c and token not in self.used and c.project==project and
                c.source==source_receipt(name) and c.granted < start <= now < c.expires else None)

    def _room(self,owner,size):
        # Reserve complete canonical body before writing; pending counts too.
        total=sum(len(a.body) for a in self.artifacts.values())
        own=sum(len(a.body) for a in self.artifacts.values() if a.consent.project==owner)
        return (len(self.artifacts)<MAX_ARTIFACTS and size<=MAX_ARTIFACT_BYTES and
                total+size<=self.max_store_bytes and own+size<=self.max_project_bytes and
                self.free_bytes-total-size>=MIN_FREE_BYTES)

    def capture(self, project, fixture, windows, *, token=None, start, now, outcome="success"):
        self._advance(now)
        _fixture(fixture)
        if not _integer(start) or outcome not in ("success","failure","cancel","crash"):
            raise ValueError("invalid synthetic invocation")
        c=self._authorized(token,project,fixture,start,now)
        if not c:
            return {"status":"off-or-unapproved","artifact":None}
        # Single use; no retry/backfill or later implicit capture.
        self.used.add(token)
        if outcome in ("failure","cancel"):
            return {"status":"generation-not-complete","artifact":None}
        try:
            coverage=_coverage(fixture,windows)
        except ValueError:
            return {"status":"invalid-coverage","artifact":None}
        body=canonical(_evidence(fixture,coverage))
        if not self._room(project,len(body)):
            return {"status":"quota","artifact":None}
        key=uuid4().hex
        self.artifacts[key]=Artifact(c,fixture,sha256(body).hexdigest(),body,"pending")
        if outcome=="crash":
            return {"status":"interrupted","artifact":None}
        self.artifacts[key].state="active"
        return {"status":"captured","artifact":key}

    def read(self,key,project,fixture,now):
        self._advance(now)
        a=self.artifacts.get(key)
        if (not a or a.state!="active" or a.consent.project!=project or
                a.fixture!=fixture or a.consent.expires<=now or
                self.consent.get(a.consent.token)!=a.consent):
            return None
        return _valid_body(a.body,fixture,a.receipt)

    def dependent(self,key,project,fixture,now, *, pairing_verified=False,
                  source=None, track=None, frame_cs=None):
        obj=self.read(key,project,fixture,now)
        if not obj or not support_pass(score(fixture,obj)):
            return None
        # Independent pairing gate; no content/scope inference. Dependency
        # itself is neither a target nor an admission to train.
        if (pairing_verified is not True or source!=source_receipt(fixture) or
                type(track) is not int or track!=0 or type(frame_cs) is not int or
                frame_cs!=FRAME_CS or len(self.dependencies)>=MAX_DEPENDENTS):
            return None
        dep=uuid4().hex
        self.dependencies[dep]=(key,project)
        return dep

    def eligible(self,dep,project,fixture,now):
        self._advance(now)
        d=self.dependencies.get(dep)
        obj=self.read(d[0],project,fixture,now) if d and d[1]==project else None
        return bool(obj and support_pass(score(fixture,obj)))

    def _remove(self,keys):
        keys=set(keys)
        for k in keys:
            self.artifacts.pop(k,None)
        for dep,(key,_) in list(self.dependencies.items()):
            if key in keys:
                del self.dependencies[dep]

    def withdraw(self, token,project):
        c=self.consent.get(token)
        if not c or c.project!=project:
            return False
        self._remove(k for k,a in self.artifacts.items() if a.consent.token==token)
        self.consent.pop(token)
        self.used.discard(token)
        return True

    def delete(self,project, *, confirmed=False):
        if confirmed is not True:
            return False
        for token,c in list(self.consent.items()):
            if c.project==project:
                self.withdraw(token,project)
        return True

    def recover(self,now):
        self._advance(now)
        self._remove(k for k,a in self.artifacts.items()
                     if a.state!="active" or self.read(k,a.consent.project,a.fixture,now) is None)
        for token,c in list(self.consent.items()):
            if c.expires<=now:
                self.withdraw(token,c.project)

    def usage(self):
        return {"artifacts":len(self.artifacts),"bytes":sum(len(a.body) for a in self.artifacts.values()),
                "pending":sum(a.state=="pending" for a in self.artifacts.values()),
                "dependencies":len(self.dependencies)}


def on_demand(fixture, *, explicit_reselection, verified_source, track):
    # Fresh synthetic reselection; no saved feature artifact.
    if explicit_reselection is not True or verified_source!=source_receipt(fixture) or type(track) is not int or track!=0:
        return None
    duration,_=_fixture(fixture)
    return {"rows":_frames(fixture,((0,duration),))}


def detect(obj):
    return [] if obj is None else [cs for cs,energy,delta in obj["rows"] if energy>=35 and delta>=65]


def score(name,obj):
    _,truth=_fixture(name)
    hits=detect(obj)
    errors=[]
    for t in truth:
        near=[h for h in hits if abs(h-t)<=4]
        if near:
            h=min(near,key=lambda h:abs(h-t))
            errors.append(abs(h-t)*10)
            hits.remove(h)
    return {"targets":len(truth),"matched":len(errors),"false_positive":len(hits),
            "missed":len(truth)-len(errors),"errors_ms":errors}


def support_pass(report):
    # Fixed toy support gate, independent of a consent/pairing decision.
    return bool(report["targets"] and report["matched"]*10>=report["targets"]*9
                and report["false_positive"]==0 and report["errors_ms"]
                and max(report["errors_ms"])<=40)


def synthetic_generate(store,project,fixture,windows,*,token=None,start,now,outcome="success"):
    # Model normal temporary video cleanup using a virtual disposable buffer,
    # not an actual upload. No fallback raw retention, even on skip/crash.
    temporary=bytearray(_fixture(fixture)[0]*10)
    peak=len(temporary)
    try:
        result=store.capture(project,fixture,windows,token=token,start=start,now=now,outcome=outcome)
        peak+=store.usage()["bytes"]
    finally:
        temporary.clear()
    return {"generation":outcome,"capture":result,"temporary_bytes_after":len(temporary),
            "peak_modeled_bytes":peak}


def experiment():
    totals={}
    for mode in ("off","on-demand","bounded"):
        start_timer=perf_counter()
        result={"targets":0,"matched":0,"false_positive":0,"missed":0,"errors_ms":[],
                "stored_bytes":0,"peak_modeled_bytes":0,"duration_cs":0}
        for name in FIXTURES:
            store=SyntheticStore()
            project=uuid4().hex
            token=store.opt_in(project,name,1,explicit=True,rights=True,scope=SCOPE,
                               purpose=PURPOSE,destination="local_only") if mode=="bounded" else None
            run=synthetic_generate(store,project,name,WINDOWS,token=token,start=2,now=3)
            key=run["capture"]["artifact"]
            obj=(on_demand(name,explicit_reselection=True,verified_source=source_receipt(name),track=0)
                 if mode=="on-demand" else store.read(key,project,name,3))
            report=score(name,obj)
            for k in ("targets","matched","false_positive","missed"):
                result[k]+=report[k]
            result["errors_ms"]+=report["errors_ms"]
            result["stored_bytes"]+=store.usage()["bytes"]
            result["duration_cs"]+=_fixture(name)[0]
            # Peak serialized temporary feature representation (not RSS).
            result["peak_modeled_bytes"]=max(result["peak_modeled_bytes"],run["peak_modeled_bytes"],
                                             len(canonical(obj)) if obj else 0)
        result["bytes_per_minute"]=round(result["stored_bytes"]*6000/result["duration_cs"])
        result["p90_ms"]=(sorted(result["errors_ms"])[(9*len(result["errors_ms"])+9)//10-1]
                           if result["errors_ms"] else None)
        result["runtime_ms"]=round((perf_counter()-start_timer)*1000,3)
        result["support_pass"]=(result["matched"]*10>=result["targets"]*9 and
                                result["false_positive"]==0 and result["p90_ms"] is not None and
                                result["p90_ms"]<=40 and result["bytes_per_minute"]<=65536)
        totals[mode]=result
    return totals


if __name__=="__main__":
    print(json.dumps(experiment(),sort_keys=True))
