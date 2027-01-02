"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
const P=require("../frontend/learning_status.js");
const id=n=>n.toString(16).padStart(32,"0");
const t=(vi,en)=>en;
const clone=x=>structuredClone(x);
const emptyDraft={available:true,error:false,enabled:false,scopes:[],count:0,relations:0,bytes:100,drafts:[]};
const emptyActivity={enabled:false,error:false,count:0,counts:{export:0,retry:0,regeneration:0,edited_save:0}};
const emptyPersonal={enabled:false,ready:false,support:0,groups:0};
const scope=()=>({records:0,revisions:0});
const remote={schema:"cl13-local-status-v1",history:{enabled:false,projects:0,pending_projects:0,project_limit:200,lines:0,check_lines:0},
  queue:{states:{pending:0,"confirmed-local":0,queued:0,acknowledged:0,quarantined:0,withdrawn:0,deleted:0},
    active_local_records:0,active_local_revisions:0,superseded_records:0,
    active_decisions:{corrected_timing:0,corrected_text:0,confirmed_unchanged:0,intentional_style:0},
    active_scopes:{timing:scope(),text:scope(),statistics:scope()},
    usage:{records:0,charged_bytes:0,budget:{queue_bytes:67108864,queue_records:8192}}},
  real_admission:{available:false,approved_examples:null,verified_references:null,community_contributions:null,trained_receipt:null,release_receipt:null,proposal_receipt:null}};
function fixture(){
  let drafts=clone(emptyDraft),activity=clone(emptyActivity),personal=clone(emptyPersonal);
  return {readers:{drafts:()=>drafts,activity:()=>activity,personal:()=>personal},
    setDraft(v){drafts=v},setActivity(v){activity=v},setPersonal(v){personal=v}};
}
test("open-only local summary distinguishes missing authority from zero and does not expose IDs",()=>{
  const f=fixture(),s=P.summarize(f.readers);
  assert.equal(s.drafts.revisions,0);assert.equal(s.history,null);assert.equal(s.queue,null);
  assert.equal(s.admission,null);assert.equal(s.trained,null);
  const r=P.summarize(f.readers,remote);
  assert.equal(r.history.projects,0);assert.equal(r.queue.active,0);assert.equal(r.queue.revisions,0);
  const bad=clone(remote);bad.queue.active_local_records=1;
  assert.equal(P.summarize(f.readers,bad).queue,null);
  const fake=clone(remote);fake.real_admission={available:true,approved_examples:999999,trained_receipt:"private-track-name"};
  assert.equal(P.summarize(f.readers,fake).trained,null);assert.equal(P.summarize(f.readers,fake).admission,null);
  assert.ok(!JSON.stringify(P.view(P.summarize(f.readers,fake),t)).includes("private-track-name"));
});
test("fixed lifecycle table: save, import, exact retry, pause, expiry and generate-only",()=>{
  const f=fixture(),data=clone(remote),table=[];
  function snap(){const s=P.summarize(f.readers,data);table.push([s.drafts.revisions,s.drafts.imported,s.drafts.relations,
    s.activity.projects,s.history.projects,s.queue.active,s.queue.revisions,s.queue.states.withdrawn,s.queue.states.quarantined,s.admission])}
  snap();
  data.history={...data.history,enabled:true,projects:1,lines:50,check_lines:8};snap(); // Generate, not learned
  const one={...emptyDraft,enabled:true,scopes:["timing"],count:1,relations:2,bytes:1800,drafts:[{job:id(1),origin:"editor",relations:2,saved_at:10}]};
  f.setDraft(one);f.setActivity({...emptyActivity,enabled:true,count:1,counts:{...emptyActivity.counts,edited_save:1}});snap(); // Save
  const two={...one,count:2,relations:3,bytes:2500,drafts:[...one.drafts,{job:id(2),origin:"imported",relations:1,saved_at:20}]};
  f.setDraft(two);snap(); // Import save
  f.setDraft({...two});snap(); // exact retry, no new revision
  f.setDraft({...two,enabled:false});snap(); // pause retains
  const q=data.queue;
  q.states["confirmed-local"]=2;q.active_local_records=2;q.active_local_revisions=1;
  q.active_decisions.corrected_timing=2;q.active_scopes.timing={records:2,revisions:1};q.usage.records=2;q.usage.charged_bytes=9000;snap();
  q.states["confirmed-local"]=0;q.states.withdrawn=1;q.states.quarantined=1;q.active_local_records=0;q.active_local_revisions=0;
  q.active_decisions.corrected_timing=0;q.active_scopes.timing=scope();snap(); // withdraw and quarantine
  f.setDraft({...emptyDraft,bytes:2500});snap(); // expiry leaves logical bytes until next explicit cleanup
  assert.deepEqual(table,[
    [0,0,0,0,0,0,0,0,0,null],[0,0,0,0,1,0,0,0,0,null],
    [1,0,2,1,1,0,0,0,0,null],[2,1,3,1,1,0,0,0,0,null],[2,1,3,1,1,0,0,0,0,null],
    [2,1,3,1,1,0,0,0,0,null],[2,1,3,1,1,2,1,0,0,null],
    [2,1,3,1,1,0,0,1,1,null],[0,0,0,1,1,0,0,1,1,null]]);
  assert.equal(P.summarize(f.readers,data).drafts.bytes,2500);
  f.setDraft({...two,drafts:[two.drafts[0],two.drafts[0]]});
  assert.equal(P.summarize(f.readers,data).drafts,null);
});
test("all outputs use count units and separate personal from community, no raw fields",()=>{
  const f=fixture();
  f.setDraft({...emptyDraft,enabled:true,scopes:["text"],count:1,relations:1,drafts:[{job:id(1),origin:"imported",relations:1,
      saved_at:123,secret:"PRIVATE_SOURCE_NAME"}]});
  f.setPersonal({enabled:true,ready:true,support:5,groups:2});
  const s=P.summarize(f.readers,remote),render=JSON.stringify(P.view(s,t));
  assert.ok(render.includes("current project revisions"));assert.ok(render.includes("draft revisions"));
  assert.ok(render.includes("display examples"));assert.ok(render.includes("Community contributions"));
  assert.ok(render.includes("No verified receipt"));assert.ok(!render.includes("PRIVATE_SOURCE_NAME"));assert.ok(!render.includes(id(1)));
  assert.ok(JSON.stringify(P.view(s,(vi,en)=>vi)).includes("Đóng góp cộng đồng"));
});
class Element{
  constructor(tag,doc){this.tag=tag;this.doc=doc;this.children=[];this.attributes={};this.open=false;this.disabled=false;this.textContent=""}
  append(...x){for(const i of x){i.parent=this;this.children.push(i)}}
  replaceChildren(...x){this.children=[];this.append(...x)}
  setAttribute(k,v){this.attributes[k]=v}
  showModal(){this.open=true}
  close(){this.open=false;this.onclose?.()}
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this)}
  focus(){this.doc.activeElement=this}
}
function dom(){
  const doc={createElement(tag){return new Element(tag,doc)}};doc.body=doc.createElement("body");return doc;
}
function scan(e,fn){if(fn(e))return e;for(const c of e.children){const r=scan(c,fn);if(r)return r}}
function byText(doc,text){return scan(doc.body,e=>e.tag==="button"&&e.textContent===text)}
test("consent dialog is self-contained, keyboard accessible and has no settings or counters",()=>{
  const doc=dom(),button=doc.createElement("button");doc.body.append(button);
  const unexpected=()=>{throw Error("Consent must be local only")};
  P.install({button,labels:(vi,en)=>en,document:doc,request:unexpected,
    readers:{activity:unexpected,drafts:unexpected,personal:unexpected}});
  button.onclick();
  const dialog=scan(doc.body,e=>e.tag==="dialog");
  assert.equal(dialog.attributes["aria-labelledby"],"learningStatusTitle");
  assert.equal(dialog.attributes["aria-describedby"],"learningStatusNote");
  assert.equal(doc.activeElement.textContent,"Close");
  assert.ok(scan(dialog,e=>e.attributes.role==="status"));
  assert.equal(scan(dialog,e=>["details","dl","summary"].includes(e.tag)),undefined);
  assert.equal(byText(doc,"Load local counts"),undefined);
  assert.equal(byText(doc,"I agree to use my karaoke editing data to train the AI model").disabled,true);
  let canceled=false;dialog.oncancel({preventDefault(){canceled=true}});
  assert.equal(canceled,true);assert.equal(doc.activeElement,button);
});
test("a failed consent write does not imply local capture",async()=>{
  const doc=dom(),button=doc.createElement("button");
  const sharing={status:()=>({available:true,enabled:false}),accept:async()=>{throw Error("private")}};
  P.install({button,labels:(vi,en)=>en,document:doc,sharing});button.onclick();
  const agree=byText(doc,"I agree to use my karaoke editing data to train the AI model");
  await agree.onclick();
  assert.equal(agree.hidden,false);
  assert.equal(agree.disabled,false);
  assert.equal(scan(doc.body,e=>e.attributes.role==="status").textContent,"Could not save your choice. Please retry.");
});
test("one local consent, revocation and privacy-safe timing changes",async()=>{
  const doc=dom(),button=doc.createElement("button");
  const data=new Map(),storage={getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};
  let time=100,requests=0,id=0;
  const sharing=P.createLocalInbox({storage,key:"q",lock:f=>f(),uuid:()=>String(++id),now:()=>time});
  P.install({button,labels:(vi,en)=>vi,readers:fixture().readers,actions:{},document:doc,sharing,request:()=>requests++});
  button.onclick();
  assert.equal(sharing.start(),null);assert.equal(data.size,0);
  assert.equal(scan(doc.body,e=>e.attributes.role==="tab"),undefined);
  const agree=byText(doc,"Tôi đồng ý sử dụng dữ liệu làm karaoke của mình để train model AI");
  await agree.onclick();
  const session=sharing.start();assert.ok(session);assert.equal(agree.hidden,true);
  const row={start:100,end:170,text:"private",words:[{start:100,end:170,text:"private"}]};
  const changed={...row,end:165,words:[{start:100,end:165,text:"private"}]};
  const changes=P.timingChanges([row],[changed]);
  assert.deepEqual(changes,[[70,0,65,[[0,70,0]],[[0,65,0]]]]);
  assert.deepEqual(P.timingChanges([row],[row]),[]);
  assert.deepEqual(P.timingChanges([row],[]),[]);
  const job={id:"local-job",filename:"private.wav"},result={lines:[row]};
  await sharing.record(session,job,"save",result,changes);
  assert.equal(sharing.status().pending,1);assert.ok(!data.get("q").includes("private"));
  await byText(doc,"Rút lại đồng ý và xóa dữ liệu đóng góp").onclick();
  assert.equal(data.size,0);assert.equal(sharing.start(),null);
  await sharing.accept();await sharing.record(session,job,"export",result);
  assert.equal(sharing.status().pending,0);
  for(const kind of ["generate","import","retry","regeneration","export"])await sharing.record(sharing.start(),job,kind,result);
  assert.equal(sharing.status().pending,5);
  await sharing.removeProjects([job.id]);assert.equal(sharing.status().pending,0);
  await sharing.record(sharing.start(),job,"save",result);
  time+=31*86400000;await sharing.maintain();assert.equal(JSON.parse(data.get("q")).items.length,0);
  assert.equal(requests,0);
});

function inboxHarness(){
  const data=new Map();let clock=100,seq=0,queue=Promise.resolve(),quota=false;
  const storage={getItem:k=>data.get(k)??null,setItem:(k,v)=>{if(quota)throw Error("quota");data.set(k,v)},removeItem:k=>data.delete(k)};
  const lock=fn=>{const out=queue.then(fn);queue=out.catch(()=>{});return out};
  const create=(enabled=true)=>P.createLocalInbox({storage,key:"q",lock:enabled?lock:null,now:()=>clock,uuid:()=>String(++seq)});
  return {data,create,tick:n=>clock+=n,quota:v=>quota=v};
}
const row=(start=100,end=170,text="synthetic")=>({start,end,text,review:true,words:[{start,end,text}]});
const fixtureResult={lines:[row()]}, fixtureJob={id:"private-local-lookup",filename:"NEVER-EXPOSE"};
test("six completion kinds: default off, prospective consent, duplicates, stale operations, and no backfill",async()=>{
  const h=inboxHarness(),a=h.create(),b=h.create();
  assert.equal(a.begin(),null);await a.record(null,fixtureJob,"generate",fixtureResult);assert.equal(h.data.size,0);
  await a.accept();
  for(const kind of ["generate","save","import","retry","regeneration","export"]){
    const token=a.begin(),ev=P.timingEvidence([row()],[row(100,165)]);
    await Promise.all([a.record(token,fixtureJob,kind,fixtureResult,ev),b.record(token,fixtureJob,kind,fixtureResult,ev)]);
  }
  assert.deepEqual(a.summary(),{observed:12,duplicates:6,dropped:0,expired:0,deleted:0,incomplete:0,legacy:0,retained:6,admitted:0});
  const items=JSON.parse(h.data.get("q")).items;
  assert.equal(items.length,6);
  for(const {event} of items){
    assert.deepEqual(Object.keys(event),["schema","kind","lines","checks","evidence"]);
    assert.ok(!JSON.stringify(event).includes("private"));
    assert.ok(!JSON.stringify(event).includes("synthetic"));
    assert.ok(!JSON.stringify(event).includes("NEVER-EXPOSE"));
  }
  const stale=b.begin();await a.removeProjects([fixtureJob.id]);
  await b.record(stale,fixtureJob,"generate",fixtureResult);
  assert.equal(a.summary().deleted,6);assert.equal(a.summary().retained,0);
  const old=a.begin();await b.withdraw();await b.accept();await a.record(old,fixtureJob,"save",fixtureResult);
  assert.equal(b.summary().observed,0);
});
test("comparison reports unknown rather than zero for changed text, unequal rows, unsupported units, caps",()=>{
  const changed=P.timingEvidence([row(),row(100,170,"a")],[row(100,165),row(100,170,"b")]);
  assert.deepEqual([changed.status,changed.compared,changed.unchanged,changed.skipped,changed.truncated,changed.changes.length],["incomplete",1,0,1,0,1]);
  assert.equal(P.timingEvidence([row()],[]).skipped,1);
  assert.equal(P.timingEvidence([{...row(),words:Array(129).fill({start:100,end:170})}],[row()]).skipped,1);
  const limited=P.timingEvidence(Array.from({length:70},()=>row()),Array.from({length:70},()=>row(100,165)));
  assert.deepEqual([limited.status,limited.compared,limited.truncated,limited.changes.length],["incomplete",70,6,64]);
  const none=P.activityEvent("export",fixtureResult,changed);
  assert.equal(none.evidence.status,"not-compared");assert.equal(none.evidence.changes.length,0);
  assert.equal(P.activityEvent("save",fixtureResult,{...changed,changes:[["private"]]}),null);
});
test("bounded event ledger, expiry, quota and unavailable locks cannot create default records",async()=>{
  const h=inboxHarness(),a=h.create(),b=h.create(false);
  assert.equal(b.status().available,false);
  await a.accept();assert.equal(b.begin(),null);
  const begin=performance.now();
  for(let i=0;i<501;i++)await a.record(a.begin(),fixtureJob,"generate",fixtureResult);
  const summary=a.summary();assert.equal(summary.retained,500);assert.equal(summary.dropped,1);
  assert.equal(summary.observed,summary.retained+summary.duplicates+summary.dropped+summary.deleted+summary.expired);
  assert.ok(new TextEncoder().encode(h.data.get("q")).length<=2*1024*1024);
  assert.ok(performance.now()-begin>=0);
  h.tick(31*86400000);await a.maintain();
  assert.equal(a.summary().expired,500);assert.equal(a.summary().retained,0);
  const pending=a.begin();h.quota(true);
  await a.record(pending,fixtureJob,"save",fixtureResult);
  assert.equal(a.summary(),null);assert.equal(a.status().failed,true);
  h.quota(false);await a.withdraw();assert.equal(h.data.size,0);
});
test("byte cap rejects records without damaging retained evidence",async()=>{
  const h=inboxHarness(),a=h.create();await a.accept();
  const large={...row(0,128),words:Array.from({length:128},(_,i)=>({start:i,end:i+1}))};
  const changed={...large,start:1,end:129,words:large.words.map(w=>({start:w.start+1,end:w.end+1}))};
  const lines=Array.from({length:64},()=>large),after=Array.from({length:64},()=>changed);
  const ev=P.timingEvidence(lines,after);
  for(let i=0;i<75;i++)await a.record(a.begin(),fixtureJob,"save",{lines:after},ev);
  const s=a.summary();assert.ok(s.dropped>0);assert.ok(s.retained>0);
  assert.equal(s.observed,s.retained+s.dropped);
  assert.ok(new TextEncoder().encode(h.data.get("q")).length<=2*1024*1024);
});
test("legacy activity not a delta or approval; corrupt history stays revocable",async()=>{
  const h=inboxHarness();
  h.data.set("q",JSON.stringify({version:1,policy:"timing-only-local-v1",session:"legacy",accepted:1,
    items:[{job:"private",at:2,kind:"save",lines:1,checks:0,changes:[[70,0,65,[],[]]]}]}));
  const a=h.create();await a.maintain();
  assert.equal(a.summary().legacy,1);
  assert.equal(JSON.parse(h.data.get("q")).items[0].event.evidence.status,"not-compared");
  h.data.set("q","corrupt");assert.equal(a.begin(),null);assert.equal(a.status().enabled,true);
  await a.withdraw();assert.equal(h.data.size,0);
});

test("stored payload rejects forged private fields even with version marker",async()=>{
  const h=inboxHarness(),a=h.create();await a.accept();
  await a.record(a.begin(),fixtureJob,"generate",fixtureResult);
  const data=JSON.parse(h.data.get("q"));
  data.items[0].event.raw_identifier="SYNTHETIC_CANARY";
  h.data.set("q",JSON.stringify(data));
  assert.equal(a.summary(),null);assert.equal(a.begin(),null);
  await a.withdraw();assert.equal(h.data.size,0);
});
test("synthetic operation overhead, counts only (not a production latency guarantee)",async t=>{
  const h=inboxHarness(),a=h.create(),runs=100;
  let clock=performance.now();
  for(let i=0;i<runs;i++)await a.record(a.begin(),fixtureJob,"save",fixtureResult);
  const off=performance.now()-clock;await a.accept();clock=performance.now();
  for(let i=0;i<runs;i++)await a.record(a.begin(),fixtureJob,"save",fixtureResult,P.timingEvidence([row()],[row(100,165)]));
  const on=performance.now()-clock;
  assert.equal(a.summary().retained,runs);
  t.diagnostic(JSON.stringify({synthetic:true,operations:runs,off_ms:Math.round(off*100)/100,on_ms:Math.round(on*100)/100,delta_per_op_ms:Math.round((on-off)/runs*1000)/1000}));
});

test("authoritative async state rejects stale cached consent and merges two writers",async()=>{
  const map=new Map(),storage={getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};
  let raw=null,seq=0,queue=Promise.resolve(),blocked=false;
  const lock=fn=>{const out=queue.then(fn);queue=out.catch(()=>{});return out};
  const authority={get:async()=>raw,set:async v=>{if(blocked)throw Error("unavailable");raw=v},clear:async()=>{raw=null}};
  const create=()=>P.createLocalInbox({storage,key:"q",authority,lock,uuid:()=>String(++seq)});
  const a=create(),b=create();await Promise.all([a.maintain(),b.maintain()]);
  assert.equal(a.status().enabled,false);assert.equal(raw,null);
  await a.accept();await b.maintain();
  const options=[a.begin(),b.begin()];
  await Promise.all([a.record(options[0],fixtureJob,"generate",fixtureResult),b.record(options[1],fixtureJob,"export",fixtureResult)]);
  await a.maintain();assert.equal(a.summary().retained,2);
  const stale=b.begin();await a.withdraw();await a.accept();
  // Deliberately omit the simulated cross-tab invalidation; canonical read
  // still rejects old token even though tab b's synchronous cache is stale.
  await b.record(stale,fixtureJob,"save",fixtureResult);
  await a.maintain();assert.equal(a.summary().retained,0);
  blocked=true;await a.record(a.begin(),fixtureJob,"save",fixtureResult);
  assert.equal(a.status().paused,true);assert.equal(a.summary(),null);assert.equal(a.begin(),null);
  assert.equal(JSON.parse(raw).items.length,0);
  await b.withdraw();assert.equal(raw,null);
});
test("unavailable authority never enables capture",async()=>{
  const authority={get:async()=>{throw Error("database unavailable")}};
  const a=P.createLocalInbox({storage:{},key:"q",authority,lock:f=>f()});
  await a.maintain();assert.equal(a.status().available,false);assert.equal(a.begin(),null);
  assert.equal(a.summary(),null);
});
