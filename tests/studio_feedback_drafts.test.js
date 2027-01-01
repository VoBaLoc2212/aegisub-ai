"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),crypto=require("node:crypto");
const Drafts=require("../frontend/feedback_drafts.js"),Snapshot=require("../frontend/feedback_snapshot.js"),Diff=require("../frontend/feedback_diff.js");
const cp=x=>JSON.parse(JSON.stringify(x));
const job={id:"aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa",kind:"subtitles",status:"succeeded",params:{track:0,mode:"align_romaji"}};
const original={lines:[
 {start:100,end:200,text:"synthetic alpha",review:true,words:[]},
 {start:300,end:450,text:"synthetic beta",words:[{start:300,end:375,text:"synthetic "},{start:375,end:450,text:"beta"}]}
],checkpoints:{timing:{id:"synthetic",sha256:"b".repeat(64)}}};
const rows=()=>cp(original.lines);
const input=(lineRows,previousRows=rows(),origin="editor",more={})=>({job,original,previousRows,
 saved:{status:"ready",job_id:job.id,key:"synthetic-key",raw:"committed",rows:lineRows,origin},isCurrent:()=>true,...more});
function setup({shared=null,wrapSnapshot=null,lock=true,storageKey=Drafts.KEY}={}){
 let values=shared?.values||new Map(),gate=shared?.gate||{tail:Promise.resolve()},writes=0,quota=false,clock=1_000_000;
 const storage={getItem:k=>values.get(k)??null,setItem:(k,v)=>{if(quota)throw Error("QuotaExceeded");writes++;values.set(k,v)},removeItem:k=>values.delete(k)};
 const serial=fn=>{const run=gate.tail.then(fn);gate.tail=run.catch(()=>{});return run};
 const controller=Drafts.create({storage,storageKey,withLock:lock?serial:null,createSnapshot:wrapSnapshot||Snapshot.createSnapshot,
  compare:Diff.compare,now:()=>clock,newGeneration:()=>crypto.randomUUID().replace(/-/g,"")});
 return {controller,storage,shared:{values,gate},writes:()=>writes,quota:v=>quota=v,time:v=>clock=v,record:()=>JSON.parse(values.get(storageKey)||"null")};
}
const endEdit=(n=220)=>{const r=rows();r[0].end=n;return r};
test("off capture performs zero projection and zero writes; enabling does not backfill",async()=>{
 let projected=0;
 const s=setup({wrapSnapshot:async x=>{projected++;return Snapshot.createSnapshot(x)}});
 assert.equal((await s.controller.capture(input(endEdit()))).status,"off");
 assert.equal(projected,0);assert.equal(s.writes(),0);
 assert.deepEqual(s.controller.summary().drafts,[]);
 await s.controller.policy(true,["timing"]);
 assert.equal(projected,0);assert.equal(s.controller.summary().count,0);
});
test("one valid timing edit captures one scoped draft; ten repeated saves deduplicate",async()=>{
 const s=setup();await s.controller.policy(true,["timing"]);const a=endEdit();
 assert.equal((await s.controller.capture(input(a))).status,"captured");
 const saved=s.record(),written=s.writes();
 for(let i=0;i<10;i++)assert.equal((await s.controller.capture(input(a,a))).status,"duplicate");
 assert.equal(s.writes(),written);assert.deepEqual(s.record(),saved);
 assert.equal(s.controller.summary().count,1);assert.equal(s.controller.summary().relations,1);
 const d=saved.drafts[0];assert.equal(d.origin,"editor");assert.equal(d.track,0);
 assert.deepEqual(Object.keys(d.relations[0].payload),["timing"]);
 assert.ok(!JSON.stringify(d).includes("synthetic alpha"));assert.ok(!JSON.stringify(d).includes("synthetic beta"));
 assert.equal(d.relations[0].payload.timing.after[0].end_cs,220);
 assert.ok(!("consent" in d)&&!("decision" in d)&&!("training_eligible" in d));
});
test("CHECK-only and pre-opt-in old correction do not create a label or backfill",async()=>{
 const s=setup();await s.controller.policy(true,["timing","text"]);
 const checked=rows();checked[0].review=false;checked[0].edited=true;
 assert.equal((await s.controller.capture(input(checked))).status,"unchanged");
 const old=endEdit();const checkOld=cp(old);checkOld[0].review=false;
 assert.equal((await s.controller.capture(input(checkOld,old))).status,"unchanged");
 const newer=cp(old);newer[1].words[0].end=365;newer[1].words[1].start=365;
 assert.equal((await s.controller.capture(input(newer,old))).status,"captured");
 const payload=s.record().drafts[0].relations;
 assert.equal(payload.length,1);assert.equal(payload[0].payload.timing.before[0].start_cs,300);
});
test("timing/segmentation edits replace current scoped draft; revert to source removes it",async()=>{
 const s=setup();await s.controller.policy(true,["timing","text"]);
 const a=endEdit();await s.controller.capture(input(a));
 const b=cp(a);b[1].words[0].end=360;b[1].words[1].start=360;
 await s.controller.capture(input(b,a));assert.equal(s.controller.summary().relations,2);
 const revision=s.record().drafts[0].revision;
 const c=cp(b);c[0].end=230;
 await s.controller.capture(input(c,b));
 assert.notEqual(s.record().drafts[0].revision,revision);
 assert.equal(s.controller.summary().relations,2);
 assert.equal((await s.controller.capture(input(rows(),c))).status,"superseded");
 assert.equal(s.controller.summary().count,0);
});
test("text only contains no time fields; imported source remains distinct",async()=>{
 const s=setup();await s.controller.policy(true,["text"]);
 const a=rows();a[0].text="synthetic alpha changed";a[0].end=240;
 assert.equal((await s.controller.capture(input(a,rows(),"imported"))).status,"captured");
 const d=s.record().drafts[0];assert.equal(d.origin,"imported");
 assert.ok(JSON.stringify(d).includes("synthetic alpha changed"));
 assert.ok(!JSON.stringify(d).includes("start_cs"));assert.ok(!JSON.stringify(d).includes("end_cs"));
 const snapshot=await Snapshot.createSnapshot(input(a,rows(),"imported"));
 assert.deepEqual(s.controller.match(snapshot),{origin:"imported",relations:1});
 const wrongOrigin=await Snapshot.createSnapshot(input(a));
 assert.equal(s.controller.match(wrongOrigin),null);
});
test("pause retains old drafts without new capture; change scopes clears; erase is independent",async()=>{
 const s=setup();await s.controller.policy(true,["timing"]);const a=endEdit();await s.controller.capture(input(a));
 await s.controller.policy(false,["timing"]);assert.equal(s.controller.summary().count,1);
 assert.equal((await s.controller.capture(input(endEdit(230),a))).status,"off");
 await s.controller.policy(true,["text"]);assert.equal(s.controller.summary().count,0);
 const b=rows();b[0].text="synthetic alpha updated";await s.controller.capture(input(b));
 s.storage.setItem("ordinary.saved.timeline","unchanged");await s.controller.erase();
 assert.equal(s.storage.getItem(Drafts.KEY),null);assert.equal(s.storage.getItem("ordinary.saved.timeline"),"unchanged");
 assert.equal(s.controller.summary().enabled,false);
});
test("quota failure, invalid state, and unavailable lock are fail-closed; ordinary storage unaffected",async()=>{
 const s=setup();await s.controller.policy(true,["timing"]);s.storage.setItem("ordinary.saved.timeline","kept");
 s.quota(true);assert.equal((await s.controller.capture(input(endEdit()))).status,"unavailable");
 assert.equal(s.controller.summary().count,0);assert.equal(s.controller.summary().error,true);
 assert.equal(s.storage.getItem("ordinary.saved.timeline"),"kept");
 s.quota(false);s.storage.setItem(Drafts.KEY,"malformed");
 assert.equal((await s.controller.capture(input(endEdit()))).status,"unavailable");await s.controller.erase();
 assert.equal(s.storage.getItem(Drafts.KEY),null);
 const blocked=setup({lock:false});await assert.rejects(blocked.controller.policy(true,["timing"]));
 assert.equal(blocked.storage.getItem(Drafts.KEY),null);
});
test("two-tab stale save and pause/erase/re-enable generation race cannot capture",async()=>{
 let release;const gate=new Promise(r=>release=r);
 let projected=0;const a=setup({wrapSnapshot:async x=>{if(++projected===1)await gate;return Snapshot.createSnapshot(x)}});
 const b=setup({shared:a.shared});
 await a.controller.policy(true,["timing"]);
 let current=true;const pending=a.controller.capture(input(endEdit(),rows(),"editor",{isCurrent:()=>current}));
 current=false;await b.controller.capture(input(endEdit(240)));
 release();assert.equal((await pending).status,"stale");
 assert.equal(b.record().drafts[0].relations[0].payload.timing.after[0].end_cs,240);
 let release2;const gate2=new Promise(r=>release2=r);
 const c=setup({shared:a.shared,wrapSnapshot:async x=>{await gate2;return Snapshot.createSnapshot(x)}});
 const pending2=c.controller.capture(input(endEdit(260),endEdit(240)));
 await b.controller.erase();await b.controller.policy(true,["timing"]);release2();
 assert.equal((await pending2).status,"stale");assert.equal(b.controller.summary().count,0);
});
test("stale source/revision/track cannot match; 30-day logical expiry and confirmed project erase",async()=>{
 const s=setup();await s.controller.policy(true,["timing"]);const a=endEdit();await s.controller.capture(input(a));
 const snapshot=await Snapshot.createSnapshot(input(a));assert.equal(s.controller.match(snapshot).relations,1);
 assert.equal(s.controller.match({...snapshot,provenance:{...snapshot.provenance,audio_track:1}}),null);
 assert.equal(s.controller.match({...snapshot,provenance:{...snapshot.provenance,source_revision:"e".repeat(64)}}),null);
 s.time(1_000_000+Drafts.TTL);assert.equal(s.controller.summary().count,0);assert.equal(s.controller.match(snapshot),null);
 s.time(1_000_001);await s.controller.removeProjects([job.id]);assert.equal(s.controller.summary().count,0);
});
test("two workspace namespaces at the same browser origin do not share opt-in or drafts",async()=>{
 const a=setup({storageKey:Drafts.KEY+":a"}),b=setup({shared:a.shared,storageKey:Drafts.KEY+":b"});
 await a.controller.policy(true,["timing"]);
 await a.controller.capture(input(endEdit()));
 assert.equal(b.controller.summary().enabled,false);assert.equal(b.controller.summary().count,0);
 await b.controller.policy(true,["text"]);await b.controller.erase();
 assert.equal(a.controller.summary().count,1);assert.equal(a.controller.summary().enabled,true);
});
test("paused/failed/canceled operations that never invoke capture do not write any draft",async()=>{
 const s=setup();await s.controller.policy(true,["timing"]);const before=s.writes();
 // The controller intentionally has no event listener for keystrokes, CHECK,
 // canceled split, playback, export, or Generate. Only the Save hook calls it.
 assert.equal(s.controller.summary().count,0);assert.equal(s.writes(),before);
});
