"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),crypto=require("node:crypto");
const UI=require("../frontend/feedback_ui.js"),D=require("../frontend/feedback_diff.js");
const fixtures=require("../examples/feedback/v1-diff.json");
const source={format:"studio-subtitle-v1",lines:[{start_cs:100,end_cs:200,text:"alpha",units:[]},{start_cs:300,end_cs:400,text:"private beta",units:[]}]};
const edited={format:source.format,lines:[{...source.lines[0],end_cs:220},{...source.lines[1],end_cs:420}]};
const snap={version:1,review_revision:"c".repeat(64),source,edited,source_status:[{status:"CHECK",reason_codes:[]},{status:"OK",reason_codes:[]}],edited_status:[{status:"EDITED",reason_codes:[]},{status:"EDITED",reason_codes:[]}],provenance:{pairing:"unpaired",job_id:"1".repeat(32),retry_parent_job_id:null,recording_family:null,audio_track:0,time_base:"cs",model_receipt:null,decoder_receipt:null,source_revision:"a".repeat(64),edited_revision:"b".repeat(64)}};
const old="d".repeat(64), ids=()=>crypto.randomUUID().replace(/-/g,"");
const diff=D.compare(snap), selections=diff.relations.map(r=>({id:r.id,scopes:["timing"],decision:"corrected_timing"}));
function setup({failAt=0,lost=false,staleAt=0}={}){
 let checks=0,posts=0,head=old,stored=new Map(),requests=[];
 const review={async check(s){assert.equal(s,snap);if(++checks===staleAt)throw Error("stale")}};
 const request=async(path,opt={})=>{
  requests.push({path,opt});
  if(opt.method==="POST"&&!path.endsWith("/withdraw")){
   const event=JSON.parse(opt.body);assert.equal(event.provenance.job_id,snap.provenance.job_id);
   if(stored.has(event.event_id)){assert.deepEqual(stored.get(event.event_id).event,event);return stored.get(event.event_id).receipt}
   assert.equal(opt.headers["X-Feedback-Previous-Revision"],head);
   if(++posts===failAt&&!lost)throw Object.assign(Error("failed"),{status:503});
   head=snap.provenance.edited_revision;
   const receipt={event_id:event.event_id,state:"confirmed-local",active:true,scopes:event.consent.scopes};
   stored.set(event.event_id,{event,receipt});
   if(posts===failAt&&lost)throw Error("lost response");
   return receipt;
  }
  if(path.endsWith("/withdraw")){const id=path.split("/").at(-2),e=stored.get(id);e.receipt={event_id:id,state:"withdrawn",active:false};return e.receipt}
  if(path.includes("?"))return {current_edited_revision:head,items:[...stored.values()].map(x=>x.receipt)};
  const e=stored.get(path.split("/").at(-1));if(!e)throw Object.assign(Error("missing"),{status:404});return e.receipt;
 };
 return {queue:UI.createQueue({review,diff:D,request,makeId:ids}),requests,stored};
}
test("two relation CAS uses A once then B; timing body excludes raw text",async()=>{
 const {queue,requests,stored}=setup();assert.equal(requests.length,0);
 const {head}=await queue.receipts(snap.provenance.job_id);
 const result=await queue.send(snap,diff,selections,head);
 assert.equal(result.length,2);assert.ok(result.every(x=>x.receipt));
 const posts=requests.filter(x=>x.opt.method==="POST");
 assert.deepEqual(posts.map(x=>x.opt.headers["X-Feedback-Previous-Revision"]),[old,snap.provenance.edited_revision]);
 for(const {opt} of posts){assert.ok(!opt.body.includes("alpha")&&!opt.body.includes("private beta"));const e=JSON.parse(opt.body);assert.deepEqual(Object.keys(e.payload),["timing"]);assert.notEqual(e.event_id,e.idempotency_key);assert.match(e.event_id,/^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$/);assert.equal(e.consent.destination,"local_only");assert.deepEqual(e.consent.purposes,["local_review"])}
 assert.equal(stored.size,2);assert.equal(queue.getPending(snap.provenance.job_id).length,0);
});
test("lost second response: exact lookup confirms committed event, withdrawal independent",async()=>{
 const {queue,requests,stored}=setup({failAt:2,lost:true});
 const results=await queue.send(snap,diff,selections,old);
 assert.ok(results[0].receipt);assert.equal(results[1].pending.state,"pending");assert.equal(stored.size,2);
 const pending=results[1].pending,body=pending.body;
 const id=pending.event.event_id;
 const retry=await queue.retry(snap,id);assert.equal(retry.receipt.event_id,id);assert.equal(requests.at(-1).opt.body,body);assert.equal(stored.size,2);
 const r=await queue.lookup(snap.provenance.job_id,id);assert.equal(r.event_id,id);
 assert.equal((await queue.withdraw(snap.provenance.job_id,id)).state,"withdrawn");
 assert.equal(stored.size,2);assert.equal(queue.getPending(snap.provenance.job_id).length,0);
});
test("second failure stops batch; preserves prior write and exact retry identity",async()=>{
 const {queue,requests,stored}=setup({failAt:2});
 const results=await queue.send(snap,diff,[...selections,selections[0]],old);
 assert.equal(results.length,2);assert.ok(results[0].receipt);assert.equal(results[1].pending.state,"failed");assert.equal(stored.size,1);
 const pending=results[1].pending;const body=pending.body;
 assert.equal(queue.getPending("other").length,0);
 await assert.rejects(queue.retry({...snap,review_revision:"other"},pending.event.event_id));
 const r=await queue.retry(snap,pending.event.event_id);assert.ok(r.receipt);assert.equal(requests.at(-1).opt.body,body);assert.equal(stored.size,2);
});
test("stale before second POST stops without rebase, leaves first committed",async()=>{
 const {queue,requests,stored}=setup({staleAt:2});
 const results=await queue.send(snap,diff,selections,old);
 assert.ok(results[0].receipt);assert.ok(results[1].stale);assert.equal(requests.length,1);assert.equal(stored.size,1);
});
test("uncertain/skip and invalid scope produce no requests even following valid selection",async()=>{
 for(const decision of ["uncertain","skip","corrected_text"]){const {queue,requests}=setup();await assert.rejects(queue.send(snap,diff,[selections[0],{...selections[1],decision}],old));assert.equal(requests.length,0)}
});
test("receipt listing reconciles unknown commit without new event",async()=>{
 const {queue,stored}=setup({failAt:1,lost:true});
 const results=await queue.send(snap,diff,selections,old);
 assert.equal(results.length,1);assert.equal(queue.getPending(snap.provenance.job_id).length,1);
 const listed=await queue.receipts(snap.provenance.job_id);assert.equal(listed.items.length,1);assert.equal(queue.getPending(snap.provenance.job_id).length,0);assert.equal(stored.size,1);
});
