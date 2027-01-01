"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const {webcrypto}=require("node:crypto");
const C=require("../frontend/feedback_contract.js"),S=require("../frontend/feedback_snapshot.js");
const vector=require("../examples/feedback/v1-snapshot.json");
const id="11111111111141118111111111111111",
      parent="22222222222242228222222222222222",
      retry="33333333333343338333333333333333";
const clone=x=>JSON.parse(JSON.stringify(x));
const code=c=>e=>e instanceof S.FeedbackSnapshotError&&e.code===c;
function original(){
  return {...clone(vector.source),checkpoints:{timing:{id:"synthetic-timing",sha256:"a".repeat(64)}},
    duration:320};
}
function job(){return {id,kind:"subtitles",status:"succeeded",params:{track:1}}}
function savedRows(){
  const rows=clone(vector.source.lines);
  rows[0].start=99;rows[0].review=false;rows[0].edited=true;
  return rows;
}
function saved(rows=savedRows(),origin="editor"){
  return {status:"ready",job_id:id,key:"studio.manual.timeline.v1:"+id,
    raw:JSON.stringify({version:1,lines:rows,origin,source_job_id:id}),rows,origin};
}
function harness(rows=savedRows()){
  const j=job(),o=original();
  let currentSaved=saved(rows),freshJob=clone(j),freshSource=clone(o);
  const context={job:j,original:o,edited:{lines:clone(rows)},sequence:1,busy:false,visible:"edited"};
  let calls=0;
  const adapter=S.createReviewAdapter({readContext:()=>context,
    readSaved:()=>currentSaved,loadJob:async()=>{calls++;if(freshJob===null)throw Error("404");return clone(freshJob)},
    loadOriginal:async()=>{calls++;return clone(freshSource)}});
  return {adapter,context,calls:()=>calls,setSaved:v=>currentSaved=v,setJob:v=>freshJob=v,setSource:v=>freshSource=v};
}
test("canonical source fixture maps plain words, literal rests, Unicode and exact order",async()=>{
  const p=S.projectRows(vector.source).payload;
  assert.deepEqual(p,vector.expected_payload);
  assert.equal(await C.canonicalDigest(p),vector.expected_digest);
  const changed=clone(vector.source);changed.lines[0].review=false;changed.lines[0].edited=true;
  assert.equal(await C.canonicalDigest(S.projectRows(changed).payload),vector.expected_digest);
  const duplicate=clone(vector.source);duplicate.lines.push(clone(duplicate.lines[0]));
  assert.equal(S.projectRows(duplicate).payload.lines.length,3);
  assert.notEqual(await C.canonicalDigest(S.projectRows(duplicate).payload),vector.expected_digest);
});
test("explicit snapshot binds immutable job, separate UI flags and complete checkpoint receipt",async()=>{
  const snapshot=await S.createSnapshot({job:job(),original:original(),saved:saved()});
  assert.equal(snapshot.provenance.job_id,id);
  assert.equal(snapshot.provenance.audio_track,1);
  assert.equal(snapshot.provenance.source_revision,vector.expected_digest);
  assert.equal(snapshot.provenance.model_receipt,await C.canonicalDigest([{name:"timing",id:"synthetic-timing",sha256:"a".repeat(64)}]));
  assert.equal(snapshot.provenance.pairing,"unpaired");
  assert.equal(snapshot.provenance.recording_family,null);assert.equal(snapshot.provenance.decoder_receipt,null);
  assert.equal(snapshot.has_correction,true);assert.equal(snapshot.has_status_changes,true);
  assert.equal(snapshot.source_status[0].status,"CHECK");assert.equal(snapshot.edited_status[0].status,"EDITED");
  assert.throws(()=>snapshot.source.lines[0].text="mutation",TypeError);
});
test("revert to original and status-only edits have no content correction",async()=>{
  const rows=clone(vector.source.lines);
  const a=await S.createSnapshot({job:job(),original:original(),saved:saved(rows)});
  assert.equal(a.has_correction,false);assert.equal(a.has_status_changes,false);
  rows[0].review=false;rows[0].edited=true;
  const b=await S.createSnapshot({job:job(),original:original(),saved:saved(rows)});
  assert.equal(b.has_correction,false);assert.equal(b.has_status_changes,true);
  assert.equal(b.provenance.edited_revision,vector.expected_digest);
  assert.notEqual(a.review_revision,b.review_revision);
});
test("unverified legacy/imported, incomplete receipt and unknown track cannot be invented",async()=>{
  const j=job();delete j.params.track;
  const o=original();o.checkpoints.unverified={id:"incomplete"};
  o.recording_family="b".repeat(64);o.decoder_receipt="c".repeat(64);
  for(const origin of ["legacy","imported"]){
    const a=await S.createSnapshot({job:j,original:o,saved:saved(savedRows(),origin)});
    assert.equal(a.provenance.model_receipt,null);assert.equal(a.provenance.audio_track,null);
    assert.equal(a.provenance.pairing,"unpaired");assert.equal(a.provenance.recording_family,null);
    assert.equal(a.provenance.decoder_receipt,null);
    assert.ok(a.unpaired_reasons.includes(origin==="legacy"?"legacy_saved_timeline":"imported_timeline"));
  }
});
test("apply retry must carry exact original source and retry job provenance",async()=>{
  const j=job();Object.assign(j.params,{operation:"apply_retry",source_job_id:parent,retry_job_id:retry});
  const o=original();o.retry_revision={source_job_id:parent,retry_job_id:retry};
  const a=await S.createSnapshot({job:j,original:o,saved:saved()});
  assert.equal(a.provenance.retry_parent_job_id,parent);
  o.retry_revision.retry_job_id=id;
  await assert.rejects(S.createSnapshot({job:j,original:o,saved:saved()}),code("stale_retry"));
  await assert.rejects(S.createSnapshot({job:{...j,kind:"retry_check"},original:o,saved:saved()}),code("invalid_source_job"));
});
test("absent, corrupt, mismatched source/saved inputs fail closed",async()=>{
  for(const [input,expected] of [
    [{status:"missing"},"saved_revision_missing"],[{status:"invalid"},"saved_revision_invalid"],
    [{...saved(),job_id:parent},"saved_job_mismatch"]]){
    await assert.rejects(S.createSnapshot({job:job(),original:original(),saved:input}),code(expected));
  }
  const corrupt=original();corrupt.lines[0].words[0].end=999;
  assert.throws(()=>S.projectRows(corrupt),code("invalid_timeline"));
  await assert.rejects(S.createSnapshot({job:job(),original:{...original(),manual_edited:true},saved:saved()}),code("invalid_source"));
});
test("adapter is inert and both visible views yield same comparison",async()=>{
  const h=harness();assert.equal(h.calls(),0);
  const a=await h.adapter.begin();assert.equal(h.calls(),2);
  h.context.visible="original";
  const b=await h.adapter.begin();assert.equal(h.calls(),4);
  assert.deepEqual(a,b);
  assert.equal(await h.adapter.check(b),b);assert.equal(h.calls(),6);
  await assert.rejects(h.adapter.check(a),code("review_stale"));
});
test("pending editor transactions block before source fetch; canceled operation resumes",async()=>{
  const h=harness();h.context.busy=true;
  await assert.rejects(h.adapter.begin(),code("editor_busy"));assert.equal(h.calls(),0);
  h.context.busy=false;const a=await h.adapter.begin();
  h.context.busy=true;await assert.rejects(h.adapter.check(a),code("editor_busy"));
  h.context.busy=false;const b=await h.adapter.begin();
  assert.equal(a.review_revision,b.review_revision);
});
test("saved two-tab change, invalid storage and deleted or changed source reject",async()=>{
  const h=harness();const a=await h.adapter.begin();
  const newer=savedRows();newer[0].end=201;h.setSaved(saved(newer));
  await assert.rejects(h.adapter.check(a),code("saved_revision_changed"));
  await assert.rejects(h.adapter.begin(),code("saved_revision_changed"));
  h.context.edited={lines:clone(newer)};const b=await h.adapter.begin();
  h.setJob(null);await assert.rejects(h.adapter.check(b),code("source_unavailable"));
  h.setJob(job());const c=await h.adapter.begin();
  const altered=original();altered.lines[0].start=98;h.setSource(altered);
  await assert.rejects(h.adapter.check(c),code("source_changed"));
  h.setSource(original());h.setSaved({status:"invalid"});
  await assert.rejects(h.adapter.begin(),code("saved_revision_invalid"));
});
test("invalidation during async source load cannot resurrect a stale review",async()=>{
  const c={job:job(),original:original(),edited:{lines:savedRows()},sequence:1,busy:false};
  let resume;const a=S.createReviewAdapter({readContext:()=>c,readSaved:()=>saved(),
    loadJob:()=>new Promise(r=>resume=r),loadOriginal:async()=>original()});
  const pending=a.begin();a.invalidate("source_changed");resume(job());
  await assert.rejects(pending,code("review_stale"));
});
test("observer invalidation only active and never performs reads",async()=>{
  const h=harness(),reasons=[];const unsub=h.adapter.onInvalidate(x=>reasons.push(x));
  h.adapter.invalidate("initial");assert.deepEqual(reasons,[]);
  const a=await h.adapter.begin();h.adapter.invalidate("editor_busy");
  assert.deepEqual(reasons,["editor_busy"]);assert.equal(h.calls(),2);
  await assert.rejects(h.adapter.check(a),code("review_stale"));unsub();
});
test("Studio strict saved-loader remains compatible with legacy ordinary restore",()=>{
  const src=fs.readFileSync(path.join(__dirname,"../frontend/studio.js"),"utf8");
  const storage=new Map(),ctx=vm.createContext({document:{getElementById:()=>null,querySelector:()=>null},
    window:{localStorage:{getItem:k=>storage.get(k)??null}}});
  vm.runInContext(src.slice(0,src.lastIndexOf("\nwire();")),ctx);
  storage.set("studio.manual.v1:"+id,JSON.stringify({lines:savedRows()}));
  assert.equal(ctx.editReadSavedTimeline(id,true).origin,"legacy");
  assert.equal(ctx.editLoadSavedResult(id,original()).manual_edited,true);
  storage.set(ctx.editTimelineKey(id),JSON.stringify({version:99,lines:savedRows()}));
  assert.equal(ctx.editReadSavedTimeline(id,true).status,"invalid");
  assert.equal(ctx.editLoadSavedResult(id,original()).manual_edited,true);
  storage.set(ctx.editTimelineKey(id),JSON.stringify({version:1,source_job_id:parent,origin:"editor",lines:savedRows()}));
  assert.equal(ctx.editReadSavedTimeline(id,true).status,"invalid");
  storage.set(ctx.editTimelineKey(id),JSON.stringify({version:1,source_job_id:id,origin:"editor",lines:savedRows()}));
  assert.equal(ctx.editReadSavedTimeline(id,true).origin,"editor");
});
test("Studio installs inert review facade and invalidates on two-tab saved changes",async()=>{
  const dir=path.join(__dirname,"../frontend");
  const storage=new Map([[ "studio.manual.timeline.v1:"+id,saved().raw ]]),listeners={};
  const ctx=vm.createContext({document:{getElementById:()=>null,querySelector:()=>null},
    window:{localStorage:{getItem:k=>storage.get(k)??null},addEventListener:(name,fn)=>listeners[name]=fn},
    crypto:webcrypto,TextEncoder});
  for(const file of ["feedback_contract.js","feedback_snapshot.js","studio.js"]){
    let source=fs.readFileSync(path.join(dir,file),"utf8");
    if(file==="studio.js")source=source.slice(0,source.lastIndexOf("\nwire();"));
    vm.runInContext(source,ctx);
  }
  vm.runInContext("state.job="+JSON.stringify(job())+";state.originalResult="+JSON.stringify(original())+
    ";state.editedResult="+JSON.stringify({lines:savedRows()})+
    ";var reads=0;json=async path=>{reads++;return path.endsWith('result.json')?state.originalResult:state.job};installFeedbackSnapshot()",ctx);
  assert.equal(vm.runInContext("reads",ctx),0);
  const snap=await ctx.StudioFeedbackReview.begin();
  assert.equal(vm.runInContext("reads",ctx),2);
  listeners.storage({key:"studio.manual.timeline.v1:"+parent});assert.equal(await ctx.StudioFeedbackReview.check(snap),snap);
  listeners.storage({key:"studio.manual.timeline.v1:"+id});
  await assert.rejects(ctx.StudioFeedbackReview.check(snap),e=>e.code==="review_stale");
  assert.equal(vm.runInContext("reads",ctx),4);
});
