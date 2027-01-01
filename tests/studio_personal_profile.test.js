"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
const P=require("../frontend/personal_profile.js"),S=require("../frontend/feedback_snapshot.js"),C=require("../frontend/feedback_contract.js");
const d=n=>n.toString(16).padStart(64,"0"),id=n=>n.toString(16).padStart(12,"0")+"41118111111111111111";
const e=(n,g,s=-10,t=20,source=1,rev=1)=>({key:d(n),group:d(g+1000),source:d(source+2000),revision:d(rev+3000),start_cs:s,end_cs:t});
const on=()=>P.reduce(P.empty(),{type:"enable",enabled:true});
const confirm=(p,examples)=>P.reduce(p,{type:"confirm",examples});
const plain=(start,end,text="invented")=>({start,end,text,words:[],review:false});
const karaoke=(start,end,first,last)=>({start,end,text:"A B",review:false,words:[
  {start:first,end:first+5,text:"A"},{start:first+5,end:first+10,text:" ",rest:true},{start:first+10,end:last,text:"B"}]});
test("off by default, strict minimal store, no implicit history labels",()=>{
  const p=P.empty();assert.deepEqual(P.summarize(p),{enabled:false,ready:false,support:0,groups:0,start_cs:0,end_cs:0});
  assert.throws(()=>confirm(p,[e(1,1)]),/profile_off/);
  for(const type of ["generate","export","import","retry","save"])assert.deepEqual(P.reduce(p,{type,examples:[e(1,1)]}),p);
  assert.throws(()=>P.load(JSON.stringify({...p,extra:"lyrics"})),/invalid_profile/);
  assert.throws(()=>P.validate({...p,examples:[{...e(1,1),text:"do not store"}]}),/invalid_profile/);
});
test("minimum 5 examples and 2 project groups; bounded robust median with outlier",()=>{
  const records=[e(1,1,-9,20),e(2,1,-10,22),e(3,1,-12,18),e(4,2,-10,20),e(5,2,200,-200)];
  const four=confirm(on(),records.slice(0,4));assert.equal(P.summarize(four).ready,false);
  const oneGroup=confirm(on(),records.map(x=>({...x,group:d(888)})));assert.equal(P.summarize(oneGroup).ready,false);
  const summary=P.summarize(confirm(on(),records));assert.deepEqual(summary,{enabled:true,ready:true,support:5,groups:2,start_cs:-10,end_cs:20});
  const huge=confirm(on(),records.map(x=>({...x,start_cs:190,end_cs:-200})));
  assert.equal(P.summarize(P.reduce(confirm(on(),records),{type:"enable",enabled:false})).ready,false);
  assert.equal(P.summarize(huge).start_cs,50);assert.equal(P.summarize(huge).end_cs,-50);
});
test("incremental equals recomputation; duplicate, supersession, source replacement and withdrawal",()=>{
  const a=[e(1,1),e(2,1),e(3,1),e(4,2),e(5,2)];
  let p=on();for(const example of a)p=confirm(p,[example]);
  assert.deepEqual(p,confirm(on(),a));assert.deepEqual(confirm(p,a),p);
  const revised=e(2,1,-15,7,1,2);p=confirm(p,[revised]);
  assert.deepEqual(p,confirm(on(),a.map(x=>x.key===revised.key?revised:x)));
  const changedSource=e(6,1,-9,7,2,3);p=confirm(p,[changedSource]);
  assert.deepEqual(p,confirm(on(),[a[3],a[4],changedSource]));
  p=P.reduce(p,{type:"withdraw",key:changedSource.key});assert.equal(P.summarize(p).ready,false);assert.equal(p.examples.length,2);
  assert.deepEqual(P.reduce(p,{type:"reset"}),P.empty());
});
test("duplicate revision cannot change timing; batch invalid or budget exhausted is rejected",()=>{
  const p=confirm(on(),[e(1,1)]);
  assert.throws(()=>confirm(p,[e(1,1,-20,20)]),/revision_conflict/);
  assert.throws(()=>confirm(p,[e(2,2),e(2,2)]),/invalid_examples/);
  assert.throws(()=>confirm(p,Array.from({length:P.LIMITS.examples+1},(_,i)=>e(i+5,i+5))),/profile_full/);
  assert.equal(p.examples.length,1);
});
async function snap(jobNum,sourceRows,afterRows,origin="editor"){
  const job={id:id(jobNum),kind:"subtitles",status:"succeeded",params:{track:0}};
  return S.createSnapshot({job,original:{lines:sourceRows,duration:1000},saved:{status:"ready",job_id:job.id,origin,rows:afterRows}});
}
test("style candidates only exact content/units unchanged; imported style remains explicit and deduplicated",async()=>{
  const src=[karaoke(50,150,60,140),plain(200,300,"two"),plain(350,450,"three")];
  const after=structuredClone(src);after[0].start=40;after[0].end=165;after[1].text="different";after[2].review=true;
  const a=await P.candidates(await snap(1,src,after,"imported"));
  assert.equal(a.items.length,1);assert.equal(a.items[0].example.start_cs,-10);assert.equal(a.items[0].example.end_cs,15);
  const b=await P.candidates(await snap(1,src,after));assert.equal(b.items[0].example.key,a.items[0].example.key);
  assert.deepEqual(confirm(confirm(on(),a.items.map(x=>x.example)),b.items.map(x=>x.example)).examples,a.items.map(x=>x.example));
  const unsafe=structuredClone(after);unsafe[0].words[0].start-=1;
  assert.equal((await P.candidates(await snap(1,src,unsafe))).items.length,0);
  const inserted=structuredClone(src);inserted.push(plain(550,600,"new"));assert.equal((await P.candidates(await snap(1,src,inserted))).items.length,0);
});
test("proposal keeps immutable absolute karaoke, source bytes and statuses; clamps shared gaps/media",()=>{
  const rows=[karaoke(10,100,20,90),karaoke(110,200,120,190),plain(220,260,"end")],before=JSON.stringify(rows);
  const summary={ready:true,start_cs:-50,end_cs:50};
  const p=P.propose({kind:"saved_timeline",rows},summary,270);
  assert.equal(JSON.stringify(rows),before);assert.equal(p.rows[0].start,0);assert.equal(p.rows[0].end,105);
  assert.equal(p.rows[1].start,105);assert.equal(p.rows[1].end,210);assert.equal(p.rows[2].start,210);assert.equal(p.rows[2].end,270);
  assert.deepEqual(p.rows.map(x=>x.words),rows.map(x=>x.words));assert.deepEqual(p.rows.map(x=>x.review),rows.map(x=>x.review));
  assert.throws(()=>P.propose(p,summary,270),/original_required/);
  assert.deepEqual(P.propose({kind:"saved_timeline",rows},summary,270),p);
});
test("skip overlaps, out-of-media, CHECK, inverted and locked; neutral and reset are exact A",()=>{
  const rows=[plain(10,100),plain(90,120),{...plain(150,200),review:true},karaoke(230,250,230,250),plain(280,300)];
  const p=P.propose({kind:"saved_timeline",rows},{ready:true,start_cs:50,end_cs:-50},290);
  assert.deepEqual(p.details.map(x=>x.reason),["overlap","overlap","check","outside_media","outside_media"]);
  const inverted=P.propose({kind:"saved_timeline",rows:[plain(50,60)]},{ready:true,start_cs:10,end_cs:-10},100);
  assert.equal(inverted.details[0].reason,"inverted");assert.equal(inverted.changed,0);
  const locked=P.propose({kind:"saved_timeline",rows:[karaoke(20,40,20,40)]},{ready:true,start_cs:5,end_cs:-5},100);
  assert.equal(locked.details[0].reason,"locked");
  assert.deepEqual(P.propose({kind:"saved_timeline",rows},P.summarize(P.empty()),300).rows,rows);
  const marked=P.markASS("\uFEFF[Script Info]\nTitle: Test");assert.ok(P.isMarkedASS(marked));assert.ok(!P.isMarkedASS("[Script Info]"));
});
test("separate synthetic target recordings: deviation and workload, not acoustic accuracy",()=>{
  const p=confirm(on(),[e(1,1,-10,20),e(2,1,-11,19),e(3,1,-9,21),e(4,2,-10,20),e(5,2,160,-160)]);
  const held=[plain(100,200,"target A"),karaoke(300,400,310,390),plain(500,600,"target C"),
    {...plain(700,800,"ambiguous"),review:true}];
  const proposal=P.propose({kind:"saved_timeline",rows:held},P.summarize(p),1000);
  const expected=held.map((r,i)=>i===3?r:{...r,start:r.start-10,end:r.end+20});
  const deviation=(rows)=>P.median(rows.flatMap((r,i)=>[Math.abs(r.start-expected[i].start),Math.abs(r.end-expected[i].end)]));
  const workload=(rows)=>rows.reduce((n,r,i)=>n+Number(r.start!==expected[i].start)+Number(r.end!==expected[i].end),0);
  assert.equal(deviation(held),10);assert.equal(deviation(proposal.rows),0);
  assert.equal(workload(held),6);assert.equal(workload(proposal.rows),0);assert.equal(proposal.changed,3);assert.equal(proposal.skipped,1);
});
