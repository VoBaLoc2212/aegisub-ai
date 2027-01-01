"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),crypto=require("node:crypto");
const A=require("../frontend/review_activity.js"),fixture=require("../examples/feedback/v1-activity-sessions.json");
const id=n=>n.toString(16).padStart(32,"0"),uuid=()=>crypto.randomUUID().replace(/-/g,"");
const job=(n=1)=>({id:id(n),kind:"subtitles",status:"succeeded",params:{mode:"align_romaji",timing_model:"timing-default",original_filename:"PRIVATE_CANARY.wav",account:"PRIVATE_USER"}});
const source={lines:[{review:true,text:"PRIVATE_LYRIC"},{review:false,text:"DO_NOT_KEEP"}],path:"PRIVATE_PATH",media_hash:"PRIVATE_HASH"};
function setup(opts={}){
 const values=new Map(),writes=[];
 const storage={getItem:k=>values.get(k)??null,setItem(k,v){if(opts.block)throw Error("quota");writes.push(v);values.set(k,v)},removeItem:k=>values.delete(k)};
 const create=()=>A.create({storage,storageKey:"synthetic",withLock:opts.noLock?null:fn=>Promise.resolve(fn()),makeId:uuid});
 return {controller:create(),create,values,writes,storage};
}
test("default off is inert; Generate/close/play/reopen have no activity API",async()=>{
 const {controller:c,writes,values}=setup();
 for(const kind of A.KINDS)assert.equal(c.begin(job(),source,kind),null);
 assert.equal(c.summary().enabled,false);assert.equal(writes.length,0);assert.equal(values.size,0);
 assert.deepEqual(c.suggestions([job(2),job(1)]).map(r=>r.job),[id(2),id(1)]);
});
test("one bit per successful kind per eligible job: ten repeated exports do not amplify",async()=>{
 const {controller:c,values}=setup();await c.setEnabled(true);
 const pending=c.begin(job(),source,"export");assert.ok(pending);assert.equal(c.summary().count,0);
 assert.equal((await c.complete(pending)).status,"recorded");
 assert.equal((await c.complete(pending)).status,"ignored");
 for(let i=0;i<10;i++)assert.equal((await c.complete(c.begin(job(),source,"export"))).status,"duplicate");
 for(const k of ["retry","regeneration","edited_save"])assert.equal((await c.complete(c.begin(job(),source,k))).status,"recorded");
 assert.deepEqual(c.summary().counts,{export:1,retry:1,regeneration:1,edited_save:1});
 const raw=values.get("synthetic"),s=JSON.parse(raw),record=s.records[0];
 assert.ok(!raw.includes("PRIVATE")&&!raw.includes("DO_NOT_KEEP"));
 assert.deepEqual(Object.keys(record).sort(),["activity","check_count","line_count","model_version","project_key"]);
 assert.notEqual(s.links[0].job_id,record.project_key);assert.ok(!JSON.stringify(record).includes(job().id));
 assert.deepEqual(c.suggestions([job()])[0].reasons,["retry","regeneration","edited_save"]);
 assert.equal(c.suggestions([job()])[0].score,7);
});
test("uncompleted, canceled and failed actions never write; pause/reset invalidate pending",async()=>{
 const {controller:c}=setup();await c.setEnabled(true);
 c.begin(job(),source,"export");c.begin(job(),source,"retry");c.begin(job(),source,"edited_save");
 assert.equal(c.summary().count,0);
 const t=c.begin(job(),source,"retry");await c.setEnabled(false);await c.setEnabled(true);
 assert.equal((await c.complete(t)).status,"ignored");
 const old=c.begin(job(),source,"export");await c.reset();await c.setEnabled(true);
 assert.equal((await c.complete(old)).status,"ignored");assert.equal(c.summary().count,0);
});
test("cross-tab deletion removes derived suggestions and rejects in-flight tokens",async()=>{
 const {controller:a,create}=setup(),b=create();await a.setEnabled(true);
 await a.complete(a.begin(job(),source,"retry"));
 const t=b.begin(job(),source,"edited_save");
 await a.removeProjects([id(1)]);assert.equal((await b.complete(t)).status,"ignored");
 assert.equal(a.summary().count,0);assert.ok(a.suggestions([job()])[0].abstain);
});
test("export-only abstains; retry-only and edited-save are suggestions, never labels",async()=>{
 const {controller:c,values}=setup();await c.setEnabled(true);
 await c.complete(c.begin(job(1),source,"export"));await c.complete(c.begin(job(2),source,"retry"));
 assert.equal(c.suggestions([job(1),job(2),job(3)])[0].job,id(2));
 assert.equal(c.suggestions([job(1)])[0].abstain,true);
 assert.ok(!/correction|reward|preference|training|decision|confirmed/i.test(values.get("synthetic")));
});
test("strict eligibility and categorical #121 model/count projection",()=>{
 assert.equal(A.project({...job(),status:"failed"},source),null);
 assert.equal(A.project({...job(),kind:"karaoke"},source),null);
 assert.equal(A.project({...job(),params:{mode:"auto"}},source),null);
 assert.equal(A.project({...job(),params:{...job().params,operation:"apply_retry"}},source),null);
 assert.equal(A.project(job(),{lines:[]}),null);
 assert.deepEqual(A.project(job(),source),{model_version:"timing-v2-default",line_count:2,check_count:1});
 assert.equal(A.project(job(),{...source,manual_fusion:{status:"applied",version:"manual-acoustic-fusion-1"}}).model_version,"timing-v2-default+manual-acoustic-fusion-1");
 assert.equal(A.project(job(),{...source,manual_fusion:{status:"mixed"}}).model_version,"timing-v2-default-fallback");
 assert.equal(A.project({...job(),params:{...job().params,timing_model:"PRIVATE_MODEL"}},source).model_version,"timing-v2-custom");
});
test("capacity at 200, dedup existing works, malformed or unavailable storage fails closed",async()=>{
 const {controller:c,values}=setup();await c.setEnabled(true);
 for(let i=1;i<=200;i++)assert.equal((await c.complete(c.begin(job(i),source,"export"))).status,"recorded");
 assert.equal((await c.complete(c.begin(job(201),source,"export"))).status,"capacity");
 assert.equal((await c.complete(c.begin(job(1),source,"retry"))).status,"recorded");
 assert.equal(c.summary().count,200);
 values.set("synthetic",JSON.stringify({...JSON.parse(values.get("synthetic")),private_name:"bad"}));
 assert.equal(c.begin(job(),source,"retry"),null);assert.equal(c.summary().error,true);
 assert.equal((await c.reset()).status,"reset");assert.equal(c.summary().error,false);
 const unavailable=setup({noLock:true}).controller;assert.equal((await unavailable.setEnabled(true)).status,"unavailable");
 const blocked=setup({block:true}).controller;assert.equal((await blocked.setEnabled(true)).status,"unavailable");
});
test("tie handling and no evidence keep existing order; no mutation",()=>{
 const entries=[{activity:{retry:1}},{activity:{regeneration:1,edited_save:1}},{activity:{retry:1}},{activity:{export:1}},{}];
 const before=JSON.stringify(entries);assert.deepEqual(A.prioritize(entries).map(x=>x.index),[1,0,2,3,4]);
 assert.deepEqual(A.prioritize([{}, {activity:{export:1}},{}]).map(x=>x.index),[0,1,2]);
 assert.equal(JSON.stringify(entries),before);
});
test("synthetic equal-budget independent explicit decisions report denominators",t=>{
 const rows=fixture.sessions, K=fixture.budget, totalErrors=rows.filter(x=>x.decision==="correction").length;
 const activity=A.prioritize(rows.map(x=>({activity:Object.fromEntries(x.activity.map(k=>[k,1]))}))).slice(0,K).map(x=>rows[x.index]);
 const checks=rows.map((x,i)=>({x,i})).sort((a,b)=>b.x.checks-a.x.checks||a.i-b.i).slice(0,K).map(x=>x.x);
 const chronological=rows.slice(0,K);
 function metrics(selected){
  const correction=selected.filter(x=>x.decision==="correction").length,unchanged=selected.filter(x=>x.decision==="confirmed_unchanged").length,
   missing=selected.filter(x=>x.decision==="missing").length,uncertain=selected.filter(x=>x.decision==="uncertain").length;
  return {ids:selected.map(x=>x.id).join(""),budget:K,reviewedExplicit:correction+unchanged,correction,confirmedUnchanged:unchanged,missing,uncertain,coverage:[correction,totalErrors],yield:[correction,K],decisionYield:[correction,correction+unchanged],falseSuggestions:[unchanged,K]};
 }
 const result={activity:metrics(activity),checkOnly:metrics(checks),chronological:metrics(chronological)};
 assert.deepEqual(result.activity,{ids:"DHCG",budget:4,reviewedExplicit:3,correction:2,confirmedUnchanged:1,missing:1,uncertain:0,coverage:[2,5],yield:[2,4],decisionYield:[2,3],falseSuggestions:[1,4]});
 assert.deepEqual(result.checkOnly.ids,"IFGJ");assert.deepEqual(result.chronological.ids,"ABCD");
 assert.equal(rows.length,12);assert.equal(totalErrors,5);t.diagnostic(JSON.stringify(result));
});
test("Studio optional activity hooks do not send data and remain separate from drafts",()=>{
 const fs=require("node:fs"),source=fs.readFileSync(require("node:path").join(__dirname,"../frontend/studio.js"),"utf8");
 const module=fs.readFileSync(require("node:path").join(__dirname,"../frontend/review_activity.js"),"utf8");
 assert.match(source,/installFeedbackDrafts\(\);installReviewActivity\(\);installFeedbackUI\(\)/);
 assert.match(source,/finishReviewActivity\(activity\);/);
 assert.match(source,/void reviewActivity\?\.removeProjects/);
 assert.match(source,/const activity=fromJob&&state\.job\?\.id===jobId\?beginReviewActivity/);
 assert.match(source,/savedRevision=editWriteRevision\(jobId,lines,origin,savedRevision\);/);
 assert.match(source,/if\(capture\)try\{captureFeedbackDraft\(capture\)\}catch\{\}\s+finishReviewActivity\(activity\);/);
 assert.doesNotMatch(module,/fetch\(|XMLHttpRequest|sendBeacon|feedback\/|keydown|keyup|addEventListener\("input"/);
});
