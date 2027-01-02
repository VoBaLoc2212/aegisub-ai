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
test("keyboard cancel, focus, settings/withdraw delegation, and explicit-only local request",async()=>{
  const doc=dom(),button=doc.createElement("button");doc.body.append(button);
  const f=fixture();let requests=0,opened=[];
  const actions=Object.fromEntries(["drafts","history","activity","review","personal"].map(k=>[k,{available:()=>k!=="personal",open:()=>opened.push(k)}]));
  P.install({button,labels:(vi,en)=>en,readers:f.readers,request:async()=>{requests++;return clone(remote)},actions,document:doc});
  button.onclick();
  assert.equal(requests,0);assert.deepEqual(opened,[]);
  const dialog=scan(doc.body,e=>e.tag==="dialog");
  assert.equal(dialog.attributes["aria-labelledby"],"learningStatusTitle");
  assert.equal(dialog.attributes["aria-describedby"],"learningStatusNote");
  assert.equal(doc.activeElement.textContent,"Close");
  assert.ok(scan(dialog,e=>e.attributes.role==="status"));
  let canceled=false;dialog.oncancel({preventDefault(){canceled=true}});
  assert.equal(canceled,true);assert.equal(doc.activeElement,button);assert.equal(requests,0);assert.deepEqual(opened,[]);
  button.onclick();await byText(doc,"Load local counts").onclick();assert.equal(requests,1);
  assert.equal(byText(doc,"Open timing profile").disabled,true);
  byText(doc,"Manage drafts").onclick();assert.deepEqual(opened,["drafts"]); // existing explicit control only
  button.onclick();byText(doc,"Review corrections").onclick();assert.deepEqual(opened,["drafts","review"]);assert.equal(requests,1);
});
test("failed explicit read clears authoritative values, no automatic retry or side effect",async()=>{
  const doc=dom(),button=doc.createElement("button");doc.body.append(button);let n=0;
  P.install({button,labels:(vi,en)=>en,readers:fixture().readers,actions:{},document:doc,request:async()=>{n++;throw Error("private file")}});
  button.onclick();assert.equal(n,0);
  await byText(doc,"Load local counts").onclick();assert.equal(n,1);
  const status=scan(doc.body,e=>e.attributes.role==="status");
  assert.ok(status.textContent.startsWith("Counts unavailable"));assert.ok(!status.textContent.includes("private file"));
  assert.equal(byText(doc,"Load local counts").disabled,false);
  byText(doc,"Close").onclick();assert.equal(n,1);
});

test("training tabs switch without requests and expose one panel at a time",()=>{
  const doc=dom(),button=doc.createElement("button");let calls=0;
  P.install({button,labels:(vi,en)=>en,readers:fixture().readers,document:doc,actions:{},request:()=>calls++});
  button.onclick();
  const d=scan(doc.body,e=>e.tag==="dialog");
  const panels=d.children.filter(e=>e.attributes.role==="tabpanel");
  assert.equal(panels.length,5);
  for(const [i,label] of ["Start","Corrections","Personal","Privacy","Counts"].entries()){
    const tab=byText(doc,label);tab.onclick();
    assert.equal(tab.attributes["aria-selected"],"true");
    assert.deepEqual(panels.filter(p=>!p.hidden).map(p=>p.id),[tab.attributes["aria-controls"]]);
    assert.equal(panels[i].attributes["aria-labelledby"],tab.id);
  }
  byText(doc,"Counts").onkeydown({key:"ArrowRight",preventDefault(){}});
  assert.equal(doc.activeElement,byText(doc,"Start"));
  byText(doc,"View corrections").onclick();
  assert.equal(doc.activeElement,byText(doc,"Corrections"));
  assert.equal(calls,0);
});
