"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),crypto=require("node:crypto");
const U=require("../aegisub_ai/v2/ka08_personal.cjs"),C=require("../frontend/feedback_contract.js");
const sha=n=>n.toString(16).padStart(64,"0");
const hash=x=>crypto.createHash("sha256").update(C.canonicalJson(x)).digest("hex");
const line=(id="l1",kind="short-long")=>{
  const cut=kind==="short-long"?130:kind==="long-short"?170:150;
  return {id,text:"kana",start_cs:100,end_cs:200,review:false,units:[
    {id:id+":u1",text:"ka",rest:false,start_cs:110,end_cs:cut},{id:id+":u2",text:"na",rest:false,start_cs:cut,end_cs:190}]};
};
const confirmation=(n,delta=6,kind="short-long",id="l1",family=n,revision=n,source=family)=>{
  const before=line(id,kind),after=structuredClone(before);after.units[0].end_cs+=delta;after.units[1].start_cs+=delta;
  const f=sha(family),key=hash({purpose:"ka08-personal-boundary-v1",family:f,line:id,left:before.units[0].id,right:before.units[1].id});
  return {evidence:"synthetic_only",classification:"personal_style",source_kind:"confirmed_personal",decision:"intentional_style",
    profile_generated:false,family:f,source_revision:sha(source+1000),revision:sha(revision+2000),admission_receipt:sha(n+3000),key,before,after};
};
const enable=(day=10)=>U.reduce(U.empty(),{type:"enable",enabled:true},day);
const confirm=(p,x,day=10)=>U.reduce(p,{type:"confirm",confirmations:x},day);
const good=()=>Array.from({length:6},(_,i)=>confirmation(i+1,[6,6,7,5,6,-10][i]));
const supported=()=>confirm(enable(),good());
const rec=rows=>({recording_id:"synthetic-ka08-eval-fixture",family_id:"synthetic-ka08-eval-family-fixture",duration_cs:1000,lines:rows});
const lineSummary={enabled:true,ready:true,support:6,groups:6,start_cs:-10,end_cs:10};
test("disabled by default and no history/shared/profile-generated labels",()=>{
  assert.equal(U.summarize(U.empty(),0).enabled,false);
  assert.throws(()=>confirm(U.empty(),[confirmation(1)]),/profile_off/);
  for(const type of ["save","generate","history","export","retry","import","shared"])assert.equal(U.reduce(enable(),{type,confirmations:[confirmation(1)]},10).examples.length,0);
  for(const change of [{classification:"acoustic_timing"},{source_kind:"generate_history"},{profile_generated:true},{decision:"corrected_timing"},{evidence:"real"}])
    assert.throws(()=>confirm(enable(),[{...confirmation(1),...change}]),/not_explicit_personal_fixture/);
  const marked=confirmation(1);marked.after.ka08_personal_copy=true;
  assert.throws(()=>confirm(enable(),[marked]),/profile_generated_example/);
});
test("source-bound dedup, exact replay no expiry refresh, supersession and deterministic withdrawal",()=>{
  const samples=good(),p=supported(),dup=confirm(p,[samples[0]],11);
  assert.equal(dup.examples.length,6);assert.equal(dup.examples.find(x=>x.key===samples[0].key).confirmed_day,10);
  assert.throws(()=>confirm(p,[{...samples[0],key:sha(999)}]),/source_key_mismatch/);
  assert.throws(()=>confirm(p,[samples[0],samples[0]]),/duplicate_batch/);
  const revised=confirmation(1,7,"short-long","l1",1,99);
  const next=confirm(p,[revised]);
  assert.deepEqual(next,confirm(enable(),[revised,...samples.slice(1)]));
  const removed=U.reduce(next,{type:"withdraw",key:revised.key},10);
  assert.deepEqual(removed,confirm(enable(),samples.slice(1)));
  const changedSource=confirmation(8,6,"long-short","l2",1,100,200);
  const replaced=confirm(next,[changedSource]);
  assert.ok(!replaced.examples.some(x=>x.key===revised.key));assert.equal(replaced.examples.length,6);
});
test("minimum independent family support, conflict abstention and robust family median",()=>{
  const p=U.summarize(supported(),10).table["short-long"];
  assert.deepEqual([p.support,p.families,p.offset_cs,p.ready,p.agreement],[6,6,6,true,5]);
  assert.equal(U.summarize(confirm(enable(),good().slice(0,4)),10).table["short-long"].reason,"insufficient");
  const onlyTwo=Array.from({length:6},(_,i)=>confirmation(i+1,6,"short-long","l"+(i+1),i%2+1,i+1,i%2+1));
  assert.equal(U.summarize(confirm(enable(),onlyTwo),10).table["short-long"].reason,"insufficient");
  const opposing=Array.from({length:6},(_,i)=>confirmation(i+1,i<3?6:-6));
  assert.equal(U.summarize(confirm(enable(),opposing),10).table["short-long"].reason,"conflict");
  const large=Array.from({length:6},(_,i)=>confirmation(i+1,12));
  // Observed 12 cs accepted, inferred adjustment capped at 8 cs.
  assert.equal(U.summarize(confirm(enable(),large),10).table["short-long"].offset_cs,8);
});
test("expiry, reset, schema version, count and byte cap",()=>{
  const p=supported();assert.equal(U.summarize(p,39).active_examples,6);
  assert.equal(U.summarize(p,40).active_examples,0);assert.equal(U.reduce(p,{type:"expire"},40).examples.length,0);
  assert.deepEqual(U.reduce(p,{type:"reset"},12),{...U.empty(),last_day:12});
  assert.throws(()=>U.summarize(p,9),/clock_regression/);
  assert.throws(()=>U.load(JSON.stringify({...p,version:2})),/invalid_profile_version_or_shape/);
  assert.throws(()=>U.load("x".repeat(U.LOCK.max_bytes+1)),/profile_byte_budget/);
  const full=confirm(enable(),Array.from({length:128},(_,i)=>confirmation(i+1)));
  assert.equal(full.examples.length,128);
  assert.throws(()=>confirm(full,[confirmation(129)]),/invalid_profile_version_or_shape/);
});
test("project only one exact existing contiguous unlocked boundary",()=>{
  const c=confirmation(1);assert.equal(U.projectConfirmation(c,10).context,"short-long");
  const changed=structuredClone(c);changed.after.text="kane";changed.after.units[1].text="ne";
  assert.throws(()=>U.projectConfirmation(changed,10),/unsupported_unit_relation/);
  const gap=structuredClone(c);gap.before.units[1].start_cs++;assert.throws(()=>U.projectConfirmation(gap,10),/unsupported_unit_relation/);
  for(const variant of ["lock","cut","rest"]){
    const x=confirmation(1);
    if(variant==="lock")x.before.units[0].locked_end_cs=x.before.units[0].end_cs;
    if(variant==="cut")x.before.locked_cuts=x.after.locked_cuts=[2];
    if(variant==="rest"){for(const l of [x.before,x.after]){l.text="ka ";l.units[1].text=" ";l.units[1].rest=true}}
    assert.throws(()=>U.projectConfirmation(x,10),/unsupported_unit_relation/);
  }
});
test("apply unit rule without changing identity, rests, line edges, anchor or CHECK",()=>{
  const s=U.summarize(supported(),10),a=line("l1"),rest=line("l2"),locked=line("l3"),check=line("l4"),neutral=line("l5","balanced");
  for(const [i,r] of [rest,locked,check,neutral].entries()){const d=150*(i+1);r.start_cs+=d;r.end_cs+=d;for(const u of r.units){u.start_cs+=d;u.end_cs+=d}}
  rest.text="ka ";rest.units[1].text=" ";rest.units[1].rest=true;
  locked.units[0].locked_end_cs=locked.units[0].end_cs;locked.units[1].locked_start_cs=locked.units[1].start_cs;
  check.review=true;const base=rec([a,rest,locked,check,neutral]),before=JSON.stringify(base),out=U.proposeUnits(base,s);
  assert.equal(out.counts.changed_boundaries,1);assert.equal(out.record.lines[0].units[0].end_cs,136);
  assert.deepEqual(out.record.lines.slice(1),base.lines.slice(1));assert.equal(JSON.stringify(base),before);
  assert.deepEqual(out.record.lines.map(l=>[l.start_cs,l.end_cs]),base.lines.map(l=>[l.start_cs,l.end_cs]));
  assert.equal(out.counts.locked_or_rest,2);assert.equal(out.counts.check_lines,1);assert.equal(out.counts.unsupported_context,1);
});
test("clamp near unit edge and reject unsafe simultaneous changes or overlapping lines",()=>{
  const s=U.summarize(supported(),10),r=line();r.units[0].start_cs=110;r.units[0].end_cs=187;r.units[1].start_cs=187;
  const forced={...s,table:{...s.table,"long-short":{ready:true,offset_cs:8}}};
  const p=U.proposeUnits(rec([r]),forced);assert.equal(p.record.lines[0].units[0].end_cs,189);assert.equal(p.counts.clamped,1);
  const multi={id:"l1",text:"abc",start_cs:10,end_cs:100,review:false,units:[
    {id:"l1:u1",text:"a",rest:false,start_cs:10,end_cs:15},{id:"l1:u2",text:"b",rest:false,start_cs:15,end_cs:20},{id:"l1:u3",text:"c",rest:false,start_cs:20,end_cs:100}]};
  const aggressive={...s,table:{...s.table,balanced:{ready:true,offset_cs:8},"short-long":{ready:true,offset_cs:-8}}};
  const bad=U.proposeUnits(rec([multi]),aggressive);assert.deepEqual(bad.record,rec([multi]));assert.equal(bad.counts.unsafe_lines,1);
  const overlapping=rec([line("l1"),line("l2")]);const out=U.proposeUnits(overlapping,s);
  assert.deepEqual(out.record,overlapping);assert.equal(out.counts.overlap_lines,2);
});
test("actual #106 line comparator keeps units, guards explicit line anchors",()=>{
  const a=line(),anchored=line("l2");anchored.start_cs+=150;anchored.end_cs+=150;for(const u of anchored.units){u.start_cs+=150;u.end_cs+=150}
  anchored.locked_start_cs=anchored.start_cs;anchored.locked_end_cs=anchored.end_cs;
  const base=rec([a,anchored]),p=U.lineComparator(base,lineSummary);
  assert.equal(p.record.lines[0].start_cs,90);assert.equal(p.record.lines[0].end_cs,210);
  assert.deepEqual(p.record.lines[0].units,a.units);assert.deepEqual(p.record.lines[1],anchored);assert.equal(p.guarded,1);
});
test("explicit copy, repeated apply idempotent, stale preview refusal, marked copy and disable/reset undo",()=>{
  const p=supported(),base=rec([line()]),session=U.begin(base),proposal=U.preview(session,p,10,lineSummary);
  assert.throws(()=>U.apply(session,proposal,p,10,lineSummary,false),/explicit_apply_required/);
  const applied=U.apply(session,proposal,p,10,lineSummary,true);
  assert.equal(applied.copy.ka08_personal_copy,true);assert.equal(applied.copy.lines[0].ka08_personal_copy,true);
  assert.throws(()=>U.begin(applied.copy),/synthetic_record_required/);
  assert.deepEqual(U.apply(applied,proposal,p,10,lineSummary,true),applied);
  const tampered=structuredClone(proposal);tampered.unit.lines[0].end_cs++;
  assert.throws(()=>U.apply(session,tampered,p,10,lineSummary,true),/stale_or_modified_preview/);
  const removed=U.reduce(p,{type:"withdraw",key:good()[0].key},10);
  assert.throws(()=>U.apply(session,proposal,removed,10,lineSummary,true),/stale_or_modified_preview/);
  assert.deepEqual(U.undo(applied).base,base);assert.equal(U.undo(applied).applied,null);
  for(const action of [{type:"enable",enabled:false},{type:"reset"}]){
    const next=U.updateProfile(applied,p,action,10);
    assert.equal(next.session.applied,null);assert.deepEqual(U.preview(next.session,next.profile,10,lineSummary).unit,base);
  }
  assert.deepEqual(base,session.base);
});
