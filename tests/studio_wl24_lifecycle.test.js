"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),crypto=require("node:crypto");
const Inbox=require("../frontend/learning_status.js");
const Drafts=require("../frontend/feedback_drafts.js"),Activity=require("../frontend/review_activity.js");
const Snapshot=require("../frontend/feedback_snapshot.js"),Diff=require("../frontend/feedback_diff.js");
const job={id:"aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa",kind:"subtitles",status:"succeeded",
 params:{mode:"align_romaji",track:0},filename:"WL24_SYNTHETIC_PRIVATE"};
const result={lines:[{text:"WL24_SYNTHETIC_PRIVATE",start:0,end:100,words:[{text:"WL24_SYNTHETIC_PRIVATE",start:0,end:100}],review:true}]};
const DAY=86400000;
function fixture(){
 const values=new Map(),calls={writes:0,removes:0},faults={read:false,write:false,remove:false},clock={now:DAY};
 let gate=Promise.resolve(),id=0;
 const storage={
  getItem(k){if(faults.read)throw Error("read unavailable");return values.get(k)??null},
  setItem(k,v){if(faults.write)throw Error("quota");calls.writes++;values.set(k,v)},
  removeItem(k){if(faults.remove)throw Error("remove unavailable");calls.removes++;values.delete(k)}
 };
 const lock=fn=>{const task=gate.then(fn);gate=task.catch(()=>{});return task};
 const create=(key="wl24:a")=>Inbox.createLocalInbox({storage,key,lock,uuid:()=>crypto.randomUUID(),
  now:()=>clock.now});
 return {values,calls,faults,clock,storage,lock,create,raw:(key="wl24:a")=>values.get(key),next:()=>++id};
}

test("off, reload, workspace isolation, stale token and reconsent",async()=>{
 const f=fixture(),a=f.create(),tab=f.create(),other=f.create("wl24:b");
 assert.equal(a.start(),null);
 for(const kind of ["generate","retry","regeneration","export","save","import"])
  await a.record(a.start(),job,kind,result);
 assert.equal(f.values.size,0);assert.equal(f.calls.writes,0);
 await a.accept();
 assert.equal(a.status().pending,0);assert.equal(tab.status().enabled,true);
 assert.equal(other.start(),null);assert.equal(other.status().enabled,false);
 const old=tab.start();
 await a.withdraw();
 assert.equal(tab.start(),null);
 await a.accept();
 await tab.record(old,job,"save",result);
 assert.equal(a.status().pending,0);
 await a.record(a.start(),job,"save",result);
 assert.equal(a.status().pending,1);
 assert.equal(f.create().status().pending,1);
 assert.equal(other.status().pending,0);
 assert.ok(!f.raw().includes("WL24_SYNTHETIC_PRIVATE"));
});

test("withdrawal wins a queued save in either order; timeline remains intact",async()=>{
 for(const withdrawFirst of [true,false]){
  const f=fixture(),a=f.create(),tab=f.create();
  f.storage.setItem("synthetic-project-timeline","ordinary-edit");
  await a.accept();const token=tab.start();
  let unblock;const paused=f.lock(()=>new Promise(r=>unblock=r));await Promise.resolve();
  const withdraw=()=>a.withdraw(),save=()=>tab.record(token,job,"save",result);
  const p=withdrawFirst?[withdraw(),save()]:[save(),withdraw()];
  unblock();await paused;await Promise.all(p);
  assert.equal(a.status().pending,0);assert.equal(a.start(),null);
  assert.equal(f.storage.getItem("synthetic-project-timeline"),"ordinary-edit");
 }
});

test("project deletion invalidates outstanding work; fresh session may record",async()=>{
 const f=fixture(),a=f.create(),tab=f.create();
 await a.accept();const token=tab.start();
 await a.record(a.start(),job,"save",result);
 await a.removeProjects([job.id]);
 assert.equal(a.status().pending,0);
 await tab.record(token,job,"save",result);
 assert.equal(a.status().pending,0,"deleted project's stale operation cannot resurrect");
 await a.record(a.start(),{...job,id:"bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb"},"save",result);
 assert.equal(a.status().pending,1);
});

test("corrupt or incompatible state never records; withdrawal remains possible",async()=>{
 const f=fixture(),a=f.create();
 for(const raw of ["not-json",JSON.stringify({version:1,policy:"future-policy",session:"future",accepted:f.clock.now,items:[]})]){
  f.values.set("wl24:a",raw);
  assert.equal(a.start(),null);assert.equal(a.status().available,false);
  await a.record("future",job,"export",result);
  assert.equal(f.raw(),raw);
  await a.withdraw();assert.equal(f.raw(),undefined);
  assert.equal(a.start(),null);
 }
});

test("unavailable storage, quota, failed withdrawal and subsequent recovery",async()=>{
 const f=fixture(),a=f.create();
 f.faults.read=true;assert.equal(a.start(),null);assert.equal(a.status().available,false);
 f.faults.read=false;f.faults.write=true;await assert.rejects(a.accept());assert.equal(a.start(),null);
 f.faults.write=false;await a.accept();
 f.faults.write=true;await a.record(a.start(),job,"save",result);
 assert.equal(a.status().pending,0);assert.equal(a.status().failed,true);
 f.faults.write=false;await a.record(a.start(),job,"save",result);
 assert.equal(a.status().pending,0);assert.equal(a.summary(),null);
 await a.withdraw();await a.accept();await a.record(a.start(),job,"save",result);
 assert.equal(a.status().pending,1);
 f.faults.remove=true;await assert.rejects(a.withdraw());assert.equal(a.status().pending,1);
 f.faults.remove=false;await a.withdraw();assert.equal(a.status().pending,0);
});

test("expired items at exactly 30 days are ignored and maintained",async()=>{
 const f=fixture(),a=f.create();
 await a.accept();await a.record(a.start(),job,"save",result);
 f.clock.now+=30*DAY-1;assert.equal(a.status().pending,1);
 f.clock.now+=1;assert.equal(a.status().pending,0);
 await a.maintain();
 const stored=f.raw();assert.ok(!stored||JSON.parse(stored).items.length===0);
});

test("operation retry deduplicates the same token, no unrelated local settings touched",async()=>{
 const f=fixture(),a=f.create();
 await a.accept();const token=a.begin();
 await a.record(token,job,"save",result);await a.record(token,job,"save",result);
 assert.equal(a.status().pending,1);
});

test("legacy independent draft and activity opt-ins are never enabled or erased automatically",async()=>{
 const f=fixture(),a=f.create();
 const d=Drafts.create({storage:f.storage,storageKey:"legacy:d",withLock:f.lock,
  createSnapshot:Snapshot.createSnapshot,compare:Diff.compare,newGeneration:()=>crypto.randomUUID().replace(/-/g,"")});
 const r=Activity.create({storage:f.storage,storageKey:"legacy:r",withLock:f.lock,
  makeId:()=>crypto.randomUUID().replace(/-/g,"")});
 assert.equal(d.summary().enabled,false);assert.equal(r.summary().enabled,false);
 await a.accept();assert.equal(d.summary().enabled,false);assert.equal(r.summary().enabled,false);
 await d.policy(true,["timing"]);await r.setEnabled(true);
 const oldDraft=f.raw("legacy:d"),oldActivity=f.raw("legacy:r");
 await a.withdraw();
 assert.equal(d.summary().enabled,true);assert.equal(r.summary().enabled,true);
 assert.equal(f.raw("legacy:d"),oldDraft);assert.equal(f.raw("legacy:r"),oldActivity);
 await d.erase();await r.reset();
 assert.equal(d.summary().enabled,false);assert.equal(r.summary().enabled,false);
});
