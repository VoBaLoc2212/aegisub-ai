"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const Lab=require("../examples/feedback/f8_preference_lab.js"),Fixtures=require("../examples/feedback/f8_synthetic_cases.js");
const clone=x=>JSON.parse(JSON.stringify(x));
const playback=(s,over={})=>({context_receipt:s.context_receipt,interval_cs:s.interval_cs,completed:true,...over});
function ids(){let n=0;return()=>("00000000000040008000"+(++n).toString(16).padStart(12,"0"))}
async function demo(){return Fixtures.makeDemoPair()}
function complete(l,s){for(const side of ["A","B"])assert.equal(l.audition(s.session_id,side,playback(s)),true)}
const approved=(decision,reason)=>({decision,reason,approved:true});
test("stable candidate digests, same media context, synthetic-only authority",async()=>{
 const {pair,authority}=await demo(),again=await demo();
 assert.equal(pair.pair_id,again.pair.pair_id);assert.deepEqual(pair.candidates.map(x=>x.candidate_id),again.pair.candidates.map(x=>x.candidate_id));
 assert.equal((await Lab.verifyPair(pair,authority)).status,"eligible");
 assert.equal((await Lab.verifyPair(pair,{...authority,mode:"real"})).reason,"authority_missing");
 const wrong=clone(pair);wrong.context.audio_track=1;
 assert.equal((await Lab.verifyPair(wrong,authority)).reason,"binding_mismatch");
 const altered=clone(pair);altered.candidates[0].units[0].end_cs--;
 assert.equal((await Lab.verifyPair(altered,authority)).reason,"candidate_identity_mismatch");
 const impossible=clone(pair);impossible.candidates[0].units[0].end_cs=201;
 assert.equal((await Lab.verifyPair(impossible,authority)).reason,"candidate_infeasible");
 assert.equal((await Lab.verifyPair(pair,{...authority,bindings:[]})).reason,"binding_missing_or_duplicate");
 assert.equal((await Lab.verifyPair(pair,{...authority,bindings:[...authority.bindings,authority.bindings[0]]})).reason,"binding_missing_or_duplicate");
});
test("inversion changes presentation only; same winner normalized by stable candidate IDs",async()=>{
 const {pair,authority}=await demo();
 const l0=Lab.createLedger({makeId:ids(),bit:()=>0}),l1=Lab.createLedger({makeId:ids(),bit:()=>1});
 const a=await l0.begin(pair,authority),b=await l1.begin(pair,authority);
 assert.equal(a.status,"ready");assert.deepEqual(a.sides.A,b.sides.B);assert.deepEqual(a.sides.B,b.sides.A);
 assert.equal(a.context_receipt,b.context_receipt);assert.deepEqual(a.interval_cs,b.interval_cs);
 assert.ok(!JSON.stringify(a).includes(pair.incumbent_id));assert.ok(!JSON.stringify(a).includes("rank_score"));
 complete(l0,a);complete(l1,b);
 const r0=l0.approve(a.session_id,approved("preferred_a","timing")).record,r1=l1.approve(b.session_id,approved("preferred_b","timing")).record;
 assert.deepEqual(r0.presentation,[...r1.presentation].reverse());
 assert.equal(r0.chosen_id,r1.chosen_id);assert.equal(r0.rejected_id,r1.rejected_id);
 assert.equal(r0.training_eligible,false);
});
test("same interval and completed evidence required, approval distinct from audition",async()=>{
 const {pair,authority}=await demo(),l=Lab.createLedger({makeId:ids(),bit:()=>0}),s=await l.begin(pair,authority);
 assert.equal(l.audition(s.session_id,"A",playback(s,{context_receipt:"f".repeat(64)})),false);
 assert.equal(l.audition(s.session_id,"A",playback(s,{interval_cs:[0,199]})),false);
 assert.equal(l.audition(s.session_id,"A",playback(s,{completed:false})),false);
 assert.equal(l.audition(s.session_id,"A",playback(s,{interval_cs:null})),false);
 assert.equal(l.approve(s.session_id,approved("preferred_a","timing")).reason,"equal_audition_missing");
 assert.equal(l.audition(s.session_id,"A",playback(s)),true);
 assert.equal(l.approve(s.session_id,approved("tie","equal")).reason,"equal_audition_missing");
 assert.equal(l.audition(s.session_id,"B",playback(s)),true);
 assert.equal(l.approve(s.session_id,{decision:"preferred_a",reason:"timing",approved:false}).reason,"approval_missing");
 assert.equal(l.approve(s.session_id,{...approved("preferred_a","timing"),free_text:"PRIVATE_CANARY"}).reason,"approval_missing");
 assert.equal(l.approve(s.session_id,approved("preferred_a","free text")).reason,"decision_invalid");
 assert.equal(l.list().length,0);
 assert.equal(l.approve(s.session_id,approved("preferred_a","timing")).status,"recorded");
});
test("tie, neither, uncertain, skip, and cancel have distinct semantics",async()=>{
 const {pair,authority}=await demo();
 for(const [decision,reason] of [["tie","equal"],["neither","both_poor"],["uncertain","insufficient_evidence"],["skip","skipped"]]){
  const l=Lab.createLedger({makeId:ids(),bit:()=>0}),s=await l.begin(pair,authority);
  if(["tie","neither"].includes(decision))complete(l,s);
  const r=l.approve(s.session_id,approved(decision,reason)).record;
  assert.equal(r.decision,decision);assert.equal(r.chosen_id,null);assert.equal(r.rejected_id,null);assert.equal(r.training_eligible,false);
  assert.equal(l.choices("human").length,decision==="tie"?1:0);
 }
 const l=Lab.createLedger({makeId:ids(),bit:()=>0}),s=await l.begin(pair,authority);
 assert.equal(l.cancel(s.session_id),true);assert.equal(l.approve(s.session_id,approved("skip","skipped")).reason,"session_missing");assert.equal(l.list().length,0);
});
test("duplicate sessions, order inversion and withdrawal cannot inflate or resurrect a vote",async()=>{
 const {pair,authority}=await demo();let flip=0;
 const l=Lab.createLedger({makeId:ids(),bit:()=>flip++%2});
 const a=await l.begin(pair,authority),b=await l.begin(pair,authority);
 complete(l,a);complete(l,b);
 const r=l.approve(a.session_id,approved("preferred_a","timing")).record;
 assert.equal(l.approve(b.session_id,approved("preferred_b","timing")).reason,"duplicate_or_withdrawn");
 assert.equal(l.withdraw(r.event_id,false),false);assert.equal(l.choices("human").length,1);
 assert.equal(l.withdraw(r.event_id,true),true);assert.equal(l.choices("human").length,0);
 assert.deepEqual(l.list(),[{schema:"f8-preference-v1",mode:"synthetic",event_id:r.event_id,state:"withdrawn",training_eligible:false}]);
 const c=await l.begin(pair,authority);complete(l,c);
 assert.equal(l.approve(c.session_id,approved("preferred_a","timing")).reason,"duplicate_or_withdrawn");
 assert.equal(l.withdraw(r.event_id,true),false);
});
test("agent diagnostics cannot become human votes, even for same pair and session roles",async()=>{
 const {pair,authority}=await demo(),l=Lab.createLedger({makeId:ids(),bit:()=>0});
 const human=await l.begin(pair,authority,"human"),agent=await l.begin(pair,authority,"agent");
 complete(l,human);complete(l,agent);
 assert.equal(l.approve(human.session_id,approved("preferred_a","timing")).record.actor,"human");
 assert.equal(l.approve(agent.session_id,approved("preferred_b","timing")).record.actor,"agent");
 assert.equal(l.choices("human").length,1);assert.equal(l.choices("agent").length,1);
 assert.notEqual(l.choices("human")[0].chosen_id,l.choices("agent")[0].chosen_id);
});
test("no eligible alternative or missing features abstain before ranking",async()=>{
 const {cases,authority}=await Fixtures.makePairs();
 const blocked=cases[2].pair,verified=await Lab.verifyPair(blocked,authority);
 assert.equal(verified.reason,"alternative_not_eligible");
 assert.equal(Lab.select(blocked,"fixed_scorer",false).id,blocked.incumbent_id);
 assert.equal((await Lab.createLedger({makeId:ids(),bit:()=>0}).begin(blocked,authority)).status,"abstain");
 const tied=cases[3].pair,missing=cases[4].pair,small=cases[6].pair;
 for(const pair of [tied,missing,small])assert.deepEqual(Lab.select(pair,"fixed_scorer",true),{id:pair.incumbent_id,abstain:true});
});
test("fixed synthetic opportunity and applied safety metrics, fixed scorer loses",async t=>{
 const {cases,authority}=await Fixtures.makeCases();
 const result=await Lab.evaluate(cases,authority);
 assert.deepEqual(result.totals,{cases:8,candidates:16,groups:4,eligible:7,eligible_groups:4,better_raw:3,better_eligible:2,better_groups:2,human_groups:3,better_eligible_human:1,missing_decisions:1,neither:1,uncertain:1,skip:1,tie:1,verified_human:4,agent_diagnostics:1});
 assert.deepEqual(result.abstention_reasons,{alternative_not_eligible:1});
 assert.deepEqual(result.strategies.keep_original,{error_cs:18,changes:0,improved:0,harmed:0,correct_incumbent_damage:0,review_volume:0,retained_errors:5,preference_hits:3,preference_denominator:4});
 assert.deepEqual(result.strategies.current_order,{error_cs:14,changes:4,improved:2,harmed:1,correct_incumbent_damage:1,review_volume:4,retained_errors:4,preference_hits:3,preference_denominator:4});
 assert.deepEqual(result.strategies.fixed_scorer,{error_cs:20,changes:3,improved:1,harmed:2,correct_incumbent_damage:2,review_volume:3,retained_errors:6,preference_hits:2,preference_denominator:4});
 t.diagnostic(JSON.stringify(result));
});
test("unapproved, withdrawn, agent-in-human-slot and duplicate event cannot supply preference evidence",async()=>{
 const {cases,authority}=await Fixtures.makeCases();
 const wrong=clone(cases);wrong[1].human=wrong[1].agent;wrong[1].agent=null;
 const r=await Lab.evaluate(wrong,authority);
 assert.equal(r.totals.verified_human,3);assert.equal(r.totals.agent_diagnostics,0);
 const withdrawn=clone(cases);withdrawn[0].human={schema:"f8-preference-v1",mode:"synthetic",event_id:cases[0].human.event_id,state:"withdrawn",training_eligible:false};
 assert.equal((await Lab.evaluate(withdrawn,authority)).totals.verified_human,3);
 const noApproval=clone(cases);noApproval[0].human.approved=false;
 assert.equal((await Lab.evaluate(noApproval,authority)).totals.verified_human,3);
 const duplicate=clone(cases);duplicate[1].human.event_id=duplicate[0].human.event_id;
 await assert.rejects(Lab.evaluate(duplicate,authority),/duplicate_synthetic_event/);
 await assert.rejects(Lab.evaluate(cases,{...authority,mode:"real"}),/synthetic_authority_required/);
});
test("standalone mock demo is not a production asset, has no uploads or storage",()=>{
 const root=path.resolve(__dirname,".."),read=f=>fs.readFileSync(path.join(root,f),"utf8");
 const html=read("examples/feedback/f8_preference_demo.html"),js=read("examples/feedback/f8_preference_demo.js"),lab=read("examples/feedback/f8_preference_lab.js");
 for(const f of ["frontend/index.html","aegisub_ai/backend/studio.py","Dockerfile","docker/nginx.conf"])assert.doesNotMatch(read(f),/f8_preference/);
 assert.equal((html.match(/<audio /g)||[]).length,1);assert.doesNotMatch(html,/type="file"|https?:\/\//);
 assert.match(html,/id="approval" type="checkbox"/);assert.match(html,/id="withdrawApproval"/);
 assert.match(js,/silentWav\(\)/);assert.match(js,/session\.interval_cs/);assert.match(js,/ledger\.audition/);
 assert.doesNotMatch(js+lab,/fetch\(|XMLHttpRequest|sendBeacon|localStorage|sessionStorage|indexedDB|\/api\/v1/);
});

test("verified pair rejects different unit identity/rest and identical timing even with rehashed synthetic binding",async()=>{
 const {pair,authority}=await demo();
 async function rebind(units){
  const p=clone(pair),b=clone(authority),alt=p.candidates.find(c=>c.candidate_id!==p.incumbent_id),old=alt.candidate_id;
  alt.units=units;const {candidate_id,...body}=alt;alt.candidate_id=await Lab.digest(body);
  const ids=p.candidates.map(c=>c.candidate_id).sort(),ctx=alt.context_receipt;
  p.pair_id=await Lab.digest({context_receipt:ctx,candidate_ids:ids,incumbent_id:p.incumbent_id});
  b.bindings[0]={pair_id:p.pair_id,context_receipt:ctx,candidate_ids:ids,incumbent_id:p.incumbent_id,eligible_ids:ids};
  return Lab.verifyPair(p,b);
 }
 const inc=pair.candidates.find(c=>c.candidate_id===pair.incumbent_id),alt=pair.candidates.find(c=>c.candidate_id!==pair.incumbent_id);
 const different=clone(alt.units);different[1].rest=true;
 assert.equal((await rebind(different)).reason,"unit_identity_mismatch");
 assert.equal((await rebind(inc.units)).reason,"identical_timing");
});
test("published synthetic record schema matches exact active and redacted ledger shapes",async()=>{
 const schema=require("../examples/feedback/f8_preference_schema.json");
 const {pair,authority}=await demo(),l=Lab.createLedger({makeId:ids(),bit:()=>0}),s=await l.begin(pair,authority);
 complete(l,s);const r=l.approve(s.session_id,approved("preferred_a","timing")).record;
 assert.deepEqual(Object.keys(r).sort(),[...schema.oneOf[0].required].sort());
 assert.equal(schema.oneOf[0].additionalProperties,false);assert.equal(schema.oneOf[0].properties.mode.const,"synthetic");
 assert.equal(schema.oneOf[0].properties.training_eligible.const,false);
 assert.equal(l.withdraw(r.event_id,true),true);
 assert.deepEqual(Object.keys(l.list()[0]).sort(),[...schema.oneOf[1].required].sort());
});