/* Invented timing-only examples. No real media, lyrics, samples or human labels. */
(function(root){
"use strict";
const Lab=typeof module==="object"&&module.exports?require("./f8_preference_lab.js"):root.F8PreferenceLab;
const units=boundary=>[{unit_id:"u1",rest:false,start_cs:0,end_cs:boundary},{unit_id:"u2",rest:false,start_cs:boundary,end_cs:200}];
const spec=Object.freeze([
 // group, original boundary, alternative boundary, scores, current ordering, eligibility, scripted human, optional scripted agent
 [1,102,100,0,3,"alt",true,"alt",null],
 [1,100,102,0,3,"inc",true,"inc","alt"],
 [2,103,100,0,4,"alt",false,null,null],
 [2,99,101,2,2,"alt",true,"tie",null],
 [3,102,100,0,null,"alt",true,"uncertain",null],
 [3,100,102,3,0,"alt",true,"neither",null],
 [4,101,102,0,1,"inc",true,"skip",null],
 [4,100,101,0,3,"inc",true,"inc",null]
]);
async function makePairs(){
 const cases=[],bindings=[];
 for(let n=0;n<spec.length;n++){
  const [g,base,alt,baseScore,altScore,current,eligible,human,agent]=spec[n];
  const context={recording_family:await Lab.digest("synthetic-family-"+g),recording_receipt:await Lab.digest("synthetic-recording-"+g),
    decoder_receipt:await Lab.digest("synthetic-clock-v1"),audio_track:0,time_base:"cs",interval_cs:[0,200],source_revision:await Lab.digest("synthetic-revision-"+n)};
  const context_receipt=await Lab.digest(context);
  async function candidate(boundary,rank_score,tag){
    const body={context_receipt,model_receipt:await Lab.digest("synthetic-"+tag),rank_score,units:units(boundary)};
    return {candidate_id:await Lab.digest(body),...body};
  }
  const incumbent=await candidate(base,baseScore,"incumbent"),alternative=await candidate(alt,altScore,"alternative");
  const candidate_ids=[incumbent.candidate_id,alternative.candidate_id].sort(),incumbent_id=incumbent.candidate_id;
  const pair_id=await Lab.digest({context_receipt,candidate_ids,incumbent_id});
  const pair={pair_id,context,incumbent_id,candidates:current==="alt"?[alternative,incumbent]:[incumbent,alternative]};
  bindings.push({pair_id,context_receipt,candidate_ids,incumbent_id,eligible_ids:eligible?candidate_ids:[incumbent_id]});
  cases.push({pair,reference:units(100),human,agent,incumbent,alternative});
 }
 return {cases,authority:{schema:"f8-authority-v1",mode:"synthetic",bindings}};
}
async function makeCases(){
 const {cases,authority}=await makePairs();let counter=0,flip=0;
 const id=()=>("00000000000040008000"+(++counter).toString(16).padStart(12,"0"));
 const ledger=Lab.createLedger({makeId:id,bit:()=>flip++%2});
 async function scripted(c,choice,actor){
  if(choice===null)return null;
  const s=await ledger.begin(c.pair,authority,actor);
  if(s.status!=="ready")throw Error("fixture_binding_failed");
  let decision=choice,reason;
  if(choice==="inc"||choice==="alt"){
    const target=choice==="inc"?c.incumbent:c.alternative;
    decision=Lab.canonical(s.sides.A)===Lab.canonical(target.units)?"preferred_a":"preferred_b";
    reason="timing";
  }else reason={tie:"equal",neither:"both_poor",uncertain:"insufficient_evidence",skip:"skipped"}[choice];
  if(!["uncertain","skip"].includes(decision))for(const side of ["A","B"])ledger.audition(s.session_id,side,{context_receipt:s.context_receipt,interval_cs:s.interval_cs,completed:true});
  const r=ledger.approve(s.session_id,{decision,reason,approved:true});
  if(r.status!=="recorded")throw Error("fixture_record_failed");
  return r.record;
 }
 const out=[];
 for(const c of cases)out.push({pair:c.pair,reference:c.reference,human:await scripted(c,c.human,"human"),agent:await scripted(c,c.agent,"agent")});
 return {cases:out,authority};
}
async function makeDemoPair(){const {cases,authority}=await makePairs();return {pair:cases[0].pair,authority}}
const api={makePairs,makeCases,makeDemoPair};
if(typeof module==="object"&&module.exports)module.exports=api;else root.F8SyntheticCases=api;
})(globalThis);
