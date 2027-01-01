/* F8 synthetic-only blind preference protocol. Not a production Studio asset. */
(function(root){
"use strict";
const SHA=/^[a-f0-9]{64}$/,UUID=/^[a-f0-9]{12}4[a-f0-9]{3}[89ab][a-f0-9]{15}$/;
const CHOICES=["preferred_a","preferred_b","tie","neither","uncertain","skip"];
const REASONS={preferred_a:["timing","rest","other"],preferred_b:["timing","rest","other"],tie:["equal"],neither:["both_poor"],uncertain:["insufficient_evidence"],skip:["skipped"]};
const exact=(v,keys)=>v&&typeof v==="object"&&!Array.isArray(v)&&Object.keys(v).sort().join(",")===keys;
const clone=x=>JSON.parse(JSON.stringify(x));
const shaOk=x=>typeof x==="string"&&SHA.test(x);
const uuidOk=x=>typeof x==="string"&&UUID.test(x);
const int=(x,min,max)=>Number.isSafeInteger(x)&&x>=min&&x<=max;
function canonical(v){
  if(v===null||typeof v==="boolean"||typeof v==="string"||Number.isSafeInteger(v))return JSON.stringify(v);
  if(Array.isArray(v))return "["+v.map(canonical).join(",")+"]";
  if(v&&typeof v==="object")return "{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+":"+canonical(v[k])).join(",")+"}";
  throw Error("invalid_synthetic_value");
}
async function digest(v,subtle=root.crypto?.subtle){
  if(!subtle)throw Error("crypto_unavailable");
  const bytes=await subtle.digest("SHA-256",new TextEncoder().encode(canonical(v)));
  return [...new Uint8Array(bytes)].map(x=>x.toString(16).padStart(2,"0")).join("");
}
const randomId=()=>root.crypto.randomUUID().replace(/-/g,""),randomBit=()=>root.crypto.getRandomValues(new Uint8Array(1))[0]&1;
const fail=reason=>({status:"abstain",reason});
function contextOk(c){
  return exact(c,"audio_track,decoder_receipt,interval_cs,recording_family,recording_receipt,source_revision,time_base")&&
    [c.decoder_receipt,c.recording_family,c.recording_receipt,c.source_revision].every(shaOk)&&c.time_base==="cs"&&int(c.audio_track,0,255)&&
    Array.isArray(c.interval_cs)&&c.interval_cs.length===2&&int(c.interval_cs[0],0,10000000)&&int(c.interval_cs[1],c.interval_cs[0]+1,10000000)&&c.interval_cs[1]-c.interval_cs[0]<=3000;
}
function unitsOk(units,context){
  if(!Array.isArray(units)||!units.length||units.length>128)return false;
  let end=context.interval_cs[0];const seen=new Set();
  for(const u of units){
    if(!exact(u,"end_cs,rest,start_cs,unit_id")||typeof u.unit_id!=="string"||!/^u[1-9][0-9]{0,3}$/.test(u.unit_id)||seen.has(u.unit_id)||typeof u.rest!=="boolean"||
      !int(u.start_cs,end,context.interval_cs[1]-1)||!int(u.end_cs,u.start_cs+1,context.interval_cs[1]))return false;
    seen.add(u.unit_id);end=u.end_cs;
  }
  return true;
}
const unitIdentity=units=>units.map(u=>[u.unit_id,u.rest]);
async function verifyPair(pair,authority,{hash=digest}={}){
  try{
    if(!exact(authority,"bindings,mode,schema")||authority.schema!=="f8-authority-v1"||authority.mode!=="synthetic"||!Array.isArray(authority.bindings)||authority.bindings.length>1000)return fail("authority_missing");
    if(!exact(pair,"candidates,context,incumbent_id,pair_id")||!shaOk(pair.pair_id)||!shaOk(pair.incumbent_id)||!contextOk(pair.context)||!Array.isArray(pair.candidates)||pair.candidates.length!==2)return fail("malformed_pair");
    const ctx=await hash(pair.context),bindings=authority.bindings.filter(b=>b?.pair_id===pair.pair_id);
    if(bindings.length!==1)return fail("binding_missing_or_duplicate");
    const b=bindings[0];
    if(!exact(b,"candidate_ids,context_receipt,eligible_ids,incumbent_id,pair_id")||b.context_receipt!==ctx||b.incumbent_id!==pair.incumbent_id||
      !Array.isArray(b.candidate_ids)||b.candidate_ids.length!==2||!b.candidate_ids.every(shaOk)||new Set(b.candidate_ids).size!==2||
      !Array.isArray(b.eligible_ids)||new Set(b.eligible_ids).size!==b.eligible_ids.length||b.eligible_ids.some(x=>!b.candidate_ids.includes(x)))return fail("binding_mismatch");
    for(const c of pair.candidates){
      if(!exact(c,"candidate_id,context_receipt,model_receipt,rank_score,units")||!shaOk(c.candidate_id)||c.context_receipt!==ctx||!shaOk(c.model_receipt)||
        !(c.rank_score===null||int(c.rank_score,-100,100))||!unitsOk(c.units,pair.context))return fail("candidate_infeasible");
      const {candidate_id,...body}=c;if(await hash(body)!==candidate_id)return fail("candidate_identity_mismatch");
    }
    const ids=pair.candidates.map(c=>c.candidate_id).sort();
    if(ids[0]===ids[1]||!ids.includes(pair.incumbent_id)||canonical(ids)!==canonical([...b.candidate_ids].sort())||
      await hash({context_receipt:ctx,candidate_ids:ids,incumbent_id:pair.incumbent_id})!==pair.pair_id)return fail("candidate_binding_mismatch");
    if(canonical(unitIdentity(pair.candidates[0].units))!==canonical(unitIdentity(pair.candidates[1].units)))return fail("unit_identity_mismatch");
    if(canonical(pair.candidates[0].units)===canonical(pair.candidates[1].units))return fail("identical_timing");
    if(!ids.every(x=>b.eligible_ids.includes(x)))return fail("alternative_not_eligible");
    return {status:"eligible",pair:clone(pair),context_receipt:ctx};
  }catch{return fail("verification_unavailable")}
}
function createLedger({hash=digest,makeId=randomId,bit=randomBit}={}){
  const sessions=new Map(),records=new Map(),closed=new Set();
  async function begin(pair,authority,actor="human"){
    if(!["human","agent"].includes(actor))return fail("actor_invalid");
    if(sessions.size>=1000||records.size>=1000)return fail("mock_capacity");
    const verified=await verifyPair(pair,authority,{hash});
    if(verified.status!=="eligible")return verified;
    const p=verified.pair,session_id=makeId(),orderBit=bit();
    if(!uuidOk(session_id)||sessions.has(session_id)||records.has(session_id)||![0,1].includes(orderBit))return fail("random_unavailable");
    const order=[...p.candidates].sort((a,b)=>a.candidate_id.localeCompare(b.candidate_id));
    if(orderBit===1)order.reverse();
    // Normalized pair+actor key prevents order-inversion vote inflation.
    const key=actor+":"+p.pair_id;
    sessions.set(session_id,{p,actor,key,ctx:verified.context_receipt,order,heard:new Set()});
    return {status:"ready",session_id,context_receipt:verified.context_receipt,interval_cs:[...p.context.interval_cs],
      sides:{A:clone(order[0].units),B:clone(order[1].units)}};
  }
  function audition(session_id,side,playback){
    const s=sessions.get(session_id);
    if(!s||!["A","B"].includes(side)||!exact(playback,"completed,context_receipt,interval_cs")||playback.completed!==true||
      playback.context_receipt!==s.ctx||!Array.isArray(playback.interval_cs)||playback.interval_cs.length!==2||playback.interval_cs[0]!==s.p.context.interval_cs[0]||playback.interval_cs[1]!==s.p.context.interval_cs[1])return false;
    s.heard.add(side);return true;
  }
  function approve(session_id,value){
    if(!exact(value,"approved,decision,reason"))return fail("approval_missing");
    const {decision,reason,approved}=value;
    const s=sessions.get(session_id);
    if(!s)return fail("session_missing");
    if(approved!==true)return fail("approval_missing");
    if(!CHOICES.includes(decision)||!REASONS[decision].includes(reason))return fail("decision_invalid");
    if(!["uncertain","skip"].includes(decision)&&s.heard.size!==2)return fail("equal_audition_missing");
    if(closed.has(s.key))return fail("duplicate_or_withdrawn");
    const event_id=makeId();if(!uuidOk(event_id)||records.has(event_id)||sessions.has(event_id))return fail("random_unavailable");
    const presentation=s.order.map(c=>c.candidate_id);
    const chosen=decision==="preferred_a"?0:decision==="preferred_b"?1:null;
    const record={schema:"f8-preference-v1",mode:"synthetic",event_id,session_id,actor:s.actor,pair_id:s.p.pair_id,
      context_receipt:s.ctx,group_receipt:s.p.context.recording_family,interval_cs:[...s.p.context.interval_cs],
      presentation,decision,reason,chosen_id:chosen===null?null:presentation[chosen],
      rejected_id:chosen===null?null:presentation[1-chosen],auditioned:[...s.heard].sort(),approved:true,training_eligible:false,state:"mock-confirmed"};
    closed.add(s.key);sessions.delete(session_id);records.set(event_id,record);return {status:"recorded",record:clone(record)};
  }
  function cancel(session_id){return sessions.delete(session_id)}
  function withdraw(event_id,approved=false){
    const r=records.get(event_id);if(approved!==true||!r||r.state!=="mock-confirmed")return false;
    records.set(event_id,{schema:"f8-preference-v1",mode:"synthetic",event_id,state:"withdrawn",training_eligible:false});
    // Keep only the normalized private key in the closed set (anti-resurrection).
    return true;
  }
  function list(){return [...records.values()].map(clone)}
  // Diagnostic choice records only, still explicitly non-admissible.
  function choices(actor){return list().filter(r=>r.state==="mock-confirmed"&&r.actor===actor&&["preferred_a","preferred_b","tie"].includes(r.decision))}
  return Object.freeze({begin,audition,approve,cancel,withdraw,list,choices});
}
// A preregistered illustrative training-only score, never fitted or serving.
// No independent reference or preference label is read at selection time.
function select(pair,strategy,eligible){
  const incumbent=pair.incumbent_id,alt=pair.candidates.find(c=>c.candidate_id!==incumbent),base=pair.candidates.find(c=>c.candidate_id===incumbent);
  if(strategy==="keep_original"||!eligible||!alt||!base)return {id:incumbent,abstain:true};
  if(strategy==="current_order"){const id=pair.candidates[0].candidate_id;return {id,abstain:id===incumbent}}
  if(strategy!=="fixed_scorer")throw Error("unknown_strategy");
  if(alt.rank_score===null||base.rank_score===null||alt.rank_score-base.rank_score<2)return {id:incumbent,abstain:true};
  return {id:alt.candidate_id,abstain:false};
}
function timingError(units,reference){
  if(!Array.isArray(reference)||canonical(unitIdentity(units))!==canonical(unitIdentity(reference)))throw Error("invalid_reference");
  return units.reduce((n,u,i)=>n+Math.abs(u.start_cs-reference[i].start_cs)+Math.abs(u.end_cs-reference[i].end_cs),0);
}
function verifiedVote(record,pair,ctx,actor){
  try{
  if(!exact(record,"actor,approved,auditioned,chosen_id,context_receipt,decision,event_id,group_receipt,interval_cs,mode,pair_id,presentation,reason,rejected_id,schema,session_id,state,training_eligible")||
    record.schema!=="f8-preference-v1"||record.mode!=="synthetic"||record.actor!==actor||record.approved!==true||record.training_eligible!==false||
    record.state!=="mock-confirmed"||!uuidOk(record.event_id)||!uuidOk(record.session_id)||record.event_id===record.session_id||record.pair_id!==pair.pair_id||
    record.context_receipt!==ctx||record.group_receipt!==pair.context.recording_family||canonical(record.interval_cs)!==canonical(pair.context.interval_cs)||
    !Array.isArray(record.presentation)||record.presentation.length!==2||canonical([...record.presentation].sort())!==canonical(pair.candidates.map(c=>c.candidate_id).sort())||
    !CHOICES.includes(record.decision)||!REASONS[record.decision].includes(record.reason)||!Array.isArray(record.auditioned)||
    record.auditioned.some(x=>!["A","B"].includes(x))||new Set(record.auditioned).size!==record.auditioned.length)return null;
  if(!["uncertain","skip"].includes(record.decision)&&record.auditioned.length!==2)return null;
  const pick=record.decision==="preferred_a"?0:record.decision==="preferred_b"?1:null;
  if(record.chosen_id!==(pick===null?null:record.presentation[pick])||record.rejected_id!==(pick===null?null:record.presentation[1-pick]))return null;
  return {decision:record.decision,winner:record.chosen_id};
  }catch{return null}
}
async function evaluate(cases,authority,{hash=digest}={}){
  if(!exact(authority,"bindings,mode,schema")||authority.schema!=="f8-authority-v1"||authority.mode!=="synthetic"||
     !Array.isArray(authority.bindings)||authority.bindings.length>1000||!Array.isArray(cases)||cases.length>1000)throw Error("synthetic_authority_required");
  const totals={cases:cases.length,candidates:cases.length*2,groups:new Set(),eligible:0,eligible_groups:new Set(),better_raw:0,better_eligible:0,better_groups:new Set(),human_groups:new Set(),better_eligible_human:0,missing_decisions:0,neither:0,uncertain:0,skip:0,tie:0,verified_human:0,agent_diagnostics:0};
  const strategies=Object.fromEntries(["keep_original","current_order","fixed_scorer"].map(k=>[k,{error_cs:0,changes:0,improved:0,harmed:0,correct_incumbent_damage:0,review_volume:0,retained_errors:0,preference_hits:0,preference_denominator:0}]));
  const reasons={},seen=new Set(),seenEvents=new Set();
  for(const c of cases){
    if(!exact(c,"agent,human,pair,reference")||!contextOk(c.pair?.context)||!Array.isArray(c.pair.candidates)||c.pair.candidates.length!==2||
       !unitsOk(c.reference,c.pair.context)||seen.has(c.pair.pair_id))throw Error("invalid_synthetic_case");
    const pair=c.pair,group=pair.context.recording_family;totals.groups.add(group);seen.add(pair.pair_id);
    const verified=await verifyPair(pair,authority,{hash}),eligible=verified.status==="eligible";
    const inc=pair.candidates.find(x=>x.candidate_id===pair.incumbent_id),alt=pair.candidates.find(x=>x.candidate_id!==pair.incumbent_id);
    if(!inc||!alt||!unitsOk(inc.units,pair.context)||!unitsOk(alt.units,pair.context))throw Error("invalid_synthetic_candidate");
    const baseError=timingError(inc.units,c.reference),altError=timingError(alt.units,c.reference);
    if(altError<baseError)totals.better_raw++;
    if(eligible){totals.eligible++;totals.eligible_groups.add(group);if(altError<baseError){totals.better_eligible++;totals.better_groups.add(group)}}
    else reasons[verified.reason]=(reasons[verified.reason]||0)+1;
    const human=eligible?verifiedVote(c.human,pair,verified.context_receipt,"human"):null;
    const agent=eligible?verifiedVote(c.agent,pair,verified.context_receipt,"agent"):null;
    for(const [vote,record] of [[human,c.human],[agent,c.agent]])if(vote){if(seenEvents.has(record.event_id))throw Error("duplicate_synthetic_event");seenEvents.add(record.event_id)}
    if(agent)totals.agent_diagnostics++;
    let vote=null;
    if(!human)totals.missing_decisions++;
    else if(["neither","uncertain","skip","tie"].includes(human.decision)){totals[human.decision]++;if(human.decision==="tie")vote="tie"}
    else vote=human.winner;
    if(vote!==null){totals.verified_human++;totals.human_groups.add(group);if(eligible&&altError<baseError)totals.better_eligible_human++;}
    for(const [name,m] of Object.entries(strategies)){
      const chosen=select(pair,name,eligible),error=chosen.id===pair.incumbent_id?baseError:altError;
      m.error_cs+=error;const changed=chosen.id!==pair.incumbent_id;m.changes+=Number(changed);m.review_volume+=Number(changed);m.retained_errors+=Number(error>0);
      m.improved+=Number(error<baseError);m.harmed+=Number(error>baseError);m.correct_incumbent_damage+=Number(baseError===0&&error>0);
      if(vote!==null){m.preference_denominator++;m.preference_hits+=Number(vote==="tie"?chosen.abstain:chosen.id===vote)}
    }
  }
  return {totals:{...totals,groups:totals.groups.size,eligible_groups:totals.eligible_groups.size,better_groups:totals.better_groups.size,human_groups:totals.human_groups.size},abstention_reasons:reasons,strategies};
}
const api=Object.freeze({canonical,digest,verifyPair,createLedger,select,evaluate});
if(typeof module==="object"&&module.exports)module.exports=api;else root.F8PreferenceLab=api;
})(globalThis);
