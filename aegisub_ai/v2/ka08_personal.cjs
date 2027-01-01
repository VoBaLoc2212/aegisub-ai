"use strict";
/* KA08 synthetic-only personal unit prototype; never imported by Studio. */
const crypto=require("node:crypto");
const P=require("../../frontend/personal_profile.js"),C=require("../../frontend/feedback_contract.js");
const LOCK=Object.freeze({version:1,scope:"synthetic_only",contexts:["short-long","long-short","balanced"],
  min_examples:5,min_families:3,max_delta_cs:8,max_observed_cs:15,min_agreement_num:3,min_agreement_den:4,
  max_family_mad_cs:4,expiry_days:30,max_examples:128,max_bytes:65536,
  context_margin_cs:5,minimum_residual_edit_reduction_percent:10});
const sha=/^[a-f0-9]{64}$/;
const int=(n,min,max)=>Number.isSafeInteger(n)&&n>=min&&n<=max;
const hash=x=>crypto.createHash("sha256").update(C.canonicalJson(x)).digest("hex");
const fail=code=>{throw Object.assign(Error(code),{code})};
const exact=(x,keys)=>!!x&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join(",")===keys.slice().sort().join(",");
const dig=x=>typeof x==="string"&&sha.test(x);
const eq=(a,b)=>a===undefined||b===undefined?a===b:C.canonicalJson(a)===C.canonicalJson(b);
const clamp=(x,lo,hi)=>Math.min(hi,Math.max(lo,x));
const median=P.median;
const empty=()=>({version:LOCK.version,evidence:LOCK.scope,enabled:false,last_day:0,examples:[]});
function validExample(e){
  return exact(e,["key","family","source_revision","revision","context","delta_cs","confirmed_day","admission_receipt"])&&
    ["key","family","source_revision","revision","admission_receipt"].every(k=>dig(e[k]))&&LOCK.contexts.includes(e.context)&&
    int(e.delta_cs,-LOCK.max_observed_cs,LOCK.max_observed_cs)&&e.delta_cs!==0&&int(e.confirmed_day,0,100000);
}
function validate(profile){
  if(!exact(profile,["version","evidence","enabled","last_day","examples"])||profile.version!==LOCK.version||
     profile.evidence!==LOCK.scope||typeof profile.enabled!=="boolean"||!int(profile.last_day,0,100000)||
     !Array.isArray(profile.examples)||profile.examples.length>LOCK.max_examples||profile.examples.some(e=>!validExample(e)||e.confirmed_day>profile.last_day)||
     new Set(profile.examples.map(e=>e.key)).size!==profile.examples.length)fail("invalid_profile_version_or_shape");
  const families=new Map();
  for(const e of profile.examples){if(families.has(e.family)&&families.get(e.family)!==e.source_revision)fail("source_conflict");families.set(e.family,e.source_revision)}
  const p={...profile,examples:profile.examples.map(e=>({...e})).sort((a,b)=>a.key.localeCompare(b.key))};
  if(Buffer.byteLength(JSON.stringify(p))>LOCK.max_bytes)fail("profile_byte_budget");
  return p;
}
function load(raw){
  if(raw==null)return empty();
  if(typeof raw!=="string"||Buffer.byteLength(raw)>LOCK.max_bytes)fail("profile_byte_budget");
  try{return validate(JSON.parse(raw))}catch(e){fail(e.code||"invalid_profile_version_or_shape")}
}
function dayState(profile,day){
  const p=validate(profile);if(!int(day,p.last_day,100000))fail("clock_regression");
  return {...p,last_day:day,examples:p.examples.filter(e=>day-e.confirmed_day<LOCK.expiry_days)};
}
const span=(r,a,b)=>r&&int(r.start_cs,a,b)&&int(r.end_cs,r.start_cs+1,b);
function anchorsValid(r){
  return ["start","end"].every(s=>!("locked_"+s+"_cs" in r)||r["locked_"+s+"_cs"]===r[s+"_cs"]);
}
function validLine(l,duration){
  if(!span(l,0,duration)||!anchorsValid(l)||typeof l.id!=="string"||typeof l.text!=="string"||!l.text.trim()||typeof l.review!=="boolean"||
    !Array.isArray(l.units)||!l.units.length||l.units.length>128)return false;
  let pos=l.start_cs;const ids=new Set();
  for(const u of l.units){
    if(typeof u.id!=="string"||ids.has(u.id)||!span(u,pos,l.end_cs)||!anchorsValid(u)||typeof u.text!=="string"||
      typeof u.rest!=="boolean"||Boolean(u.text.trim())===u.rest)return false;
    ids.add(u.id);pos=u.end_cs;
  }
  if(l.units.map(u=>u.text).join("")!==l.text)return false;
  return !("locked_cuts" in l)||Array.isArray(l.locked_cuts)&&new Set(l.locked_cuts).size===l.locked_cuts.length&&
    l.locked_cuts.every(x=>int(x,0,Array.from(l.text).length));
}
function context(l,i){
  const a=l.units[i],b=l.units[i+1];
  if(!a||!b||a.rest||b.rest||a.end_cs!==b.start_cs||"locked_end_cs" in a||"locked_start_cs" in b)return null;
  const cut=l.units.slice(0,i+1).reduce((n,u)=>n+Array.from(u.text).length,0);
  if(l.locked_cuts?.includes(cut))return null;
  const delta=(b.end_cs-b.start_cs)-(a.end_cs-a.start_cs);
  return delta>=LOCK.context_margin_cs?"short-long":delta<=-LOCK.context_margin_cs?"long-short":"balanced";
}
function projectConfirmation(c,day){
  if(!exact(c,["evidence","classification","source_kind","decision","profile_generated","family","source_revision","revision","admission_receipt","key","before","after"])||
    c.evidence!=="synthetic_only"||c.classification!=="personal_style"||c.source_kind!=="confirmed_personal"||
    c.decision!=="intentional_style"||c.profile_generated!==false||!["family","source_revision","revision","admission_receipt","key"].every(k=>dig(c[k])))fail("not_explicit_personal_fixture");
  const a=c.before,b=c.after;
  if(a?.ka08_personal_copy||b?.ka08_personal_copy)fail("profile_generated_example");
  if(!validLine(a,1800000)||!validLine(b,1800000)||a.review||b.review||a.id!==b.id||a.text!==b.text||a.start_cs!==b.start_cs||a.end_cs!==b.end_cs||
     !eq(a.locked_cuts,b.locked_cuts)||a.units.length!==b.units.length)fail("unsupported_unit_relation");
  // Exactly one contiguous internal boundary may differ; all other bytes,
  // including IDs, rest flags and optional anchor fields, must be unchanged.
  const choices=[];
  for(let i=0;i<a.units.length-1;i++){
    const ctx=context(a,i);if(!ctx)continue;
    const delta=b.units[i].end_cs-a.units[i].end_cs;
    if(!int(delta,-LOCK.max_observed_cs,LOCK.max_observed_cs)||delta===0||b.units[i+1].start_cs-a.units[i+1].start_cs!==delta)continue;
    const expected=structuredClone(a);expected.units[i].end_cs+=delta;expected.units[i+1].start_cs+=delta;
    if(eq(expected,b))choices.push({context:ctx,delta_cs:delta,left:a.units[i].id,right:a.units[i+1].id});
  }
  if(choices.length!==1)fail("unsupported_unit_relation");
  const chosen=choices[0],key=hash({purpose:"ka08-personal-boundary-v1",family:c.family,line:a.id,left:chosen.left,right:chosen.right});
  if(c.key!==key)fail("source_key_mismatch");
  return {key,family:c.family,source_revision:c.source_revision,revision:c.revision,context:chosen.context,delta_cs:chosen.delta_cs,
    confirmed_day:day,admission_receipt:c.admission_receipt};
}
function reduce(profile,action,day){
  const p=dayState(profile,day);
  if(action.type==="enable"){
    if(typeof action.enabled!=="boolean")fail("invalid_switch");return {...p,enabled:action.enabled};
  }
  if(action.type==="reset")return {...empty(),last_day:day};
  if(action.type==="withdraw"){if(!dig(action.key))fail("invalid_key");return {...p,examples:p.examples.filter(e=>e.key!==action.key)}}
  if(action.type==="expire")return p;
  if(action.type!=="confirm")return p; // history, Save, export and generated copies cannot vote
  if(!p.enabled)fail("profile_off");
  if(!Array.isArray(action.confirmations)||action.confirmations.length<1||action.confirmations.length>LOCK.max_examples)fail("confirmation_batch");
  const projected=action.confirmations.map(c=>projectConfirmation(c,day));
  if(new Set(projected.map(e=>e.key)).size!==projected.length)fail("duplicate_batch");
  const familySources=new Map();
  for(const e of projected){if(familySources.has(e.family)&&familySources.get(e.family)!==e.source_revision)fail("source_conflict");familySources.set(e.family,e.source_revision)}
  const map=new Map(p.examples.filter(e=>!familySources.has(e.family)||familySources.get(e.family)===e.source_revision).map(e=>[e.key,e]));
  for(const e of projected){
    const old=map.get(e.key);
    if(old&&(old.family!==e.family||old.source_revision!==e.source_revision))fail("key_conflict");
    if(old?.revision===e.revision){
      if(old.context!==e.context||old.delta_cs!==e.delta_cs||old.admission_receipt!==e.admission_receipt)fail("revision_conflict");
      continue; // duplicate Save/review must not extend lifetime
    }
    map.set(e.key,e);
  }
  return validate({...p,examples:[...map.values()]});
}
function summarize(profile,day){
  const p=dayState(profile,day),table={};
  for(const ctx of LOCK.contexts){
    const rows=p.examples.filter(e=>e.context===ctx),families=new Map();
    for(const e of rows){if(!families.has(e.family))families.set(e.family,[]);families.get(e.family).push(e.delta_cs)}
    const votes=[...families.values()].map(median),middle=median(votes),mad=median(votes.map(v=>Math.abs(v-middle)));
    const agreement=votes.filter(v=>Math.sign(v)===Math.sign(middle)&&v!==0).length;
    const supported=p.enabled&&rows.length>=LOCK.min_examples&&votes.length>=LOCK.min_families;
    const ready=supported&&middle!==0&&agreement*LOCK.min_agreement_den>=votes.length*LOCK.min_agreement_num&&mad<=LOCK.max_family_mad_cs;
    table[ctx]={support:rows.length,families:votes.length,ready,offset_cs:ready?clamp(middle,-LOCK.max_delta_cs,LOCK.max_delta_cs):0,
      reason:!p.enabled?"off":!supported?"insufficient":!ready?"conflict":"ready",agreement,mad_cs:mad};
  }
  return {version:LOCK.version,enabled:p.enabled,active_examples:p.examples.length,table,bytes:Buffer.byteLength(JSON.stringify(p))};
}
function validRecord(r){
  return r&&!r.ka08_personal_copy&&typeof r.recording_id==="string"&&r.recording_id.startsWith("synthetic-ka08-")&&typeof r.family_id==="string"&&r.family_id.startsWith("synthetic-ka08-")&&
    int(r.duration_cs,1,1800000)&&Array.isArray(r.lines)&&r.lines.length<=128&&r.lines.every(l=>validLine(l,r.duration_cs))&&
    new Set(r.lines.map(l=>l.id)).size===r.lines.length&&new Set(r.lines.flatMap(l=>l.units.map(u=>u.id))).size===r.lines.reduce((n,l)=>n+l.units.length,0);
}
function noOverlap(r){return r.lines.every((l,i)=>!i||r.lines[i-1].end_cs<=l.start_cs)}
function lineComparator(base,summary){
  if(!validRecord(base))fail("synthetic_record_required");
  if(!noOverlap(base))return {record:structuredClone(base),guarded:base.lines.length,reason:"overlap"};
  const rows=base.lines.map(l=>({start:l.start_cs,end:l.end_cs,text:l.text,review:l.review,words:l.units.map(u=>({start:u.start_cs,end:u.end_cs,text:u.text,...(u.rest?{rest:true}:{})}))}));
  // #106 handles whitespace rests but not zero-character rests; no change to
  // its production implementation. Treat unsupported lines as unchanged in a
  // shared guard, preserving all original clock/identity metadata.
  const unsupported=rows.map((r,i)=>r.words.some(w=>!w.text.length)||!anchorsValid(base.lines[i]));
  const prepared=rows.map((r,i)=>unsupported[i]?{...r,review:true,words:[]}:r);
  const p=P.propose({kind:"saved_timeline",rows:prepared},summary,base.duration_cs),out=structuredClone(base);let guarded=0;
  for(let i=0;i<out.lines.length;i++){
    const l=out.lines[i],q=p.rows[i];
    if(unsupported[i]||"locked_start_cs" in l&&q.start!==l.start_cs||"locked_end_cs" in l&&q.end!==l.end_cs){guarded++;continue}
    l.start_cs=q.start;l.end_cs=q.end;
  }
  if(!validRecord(out)||!noOverlap(out))return {record:structuredClone(base),guarded:base.lines.length,reason:"unsafe_line_copy"};
  return {record:out,guarded,reason:"ok"};
}
function proposeUnits(base,summary){
  if(!validRecord(base)||!summary||summary.version!==LOCK.version)fail("unsupported_base_or_profile");
  const out=structuredClone(base),counts={changed_boundaries:0,locked_or_rest:0,unsupported_context:0,check_lines:0,overlap_lines:0,unsafe_lines:0,clamped:0};
  if(!summary.enabled)return {record:out,counts};
  if(!noOverlap(base)){counts.overlap_lines=base.lines.length;return {record:out,counts}}
  for(let li=0;li<base.lines.length;li++){
    const l=base.lines[li];if(l.review){counts.check_lines++;continue}
    const n=structuredClone(l);let moved=0,clamped=0;
    for(let i=0;i<l.units.length-1;i++){
      const ctx=context(l,i);if(!ctx){counts.locked_or_rest++;continue}
      const rule=summary.table[ctx];if(!rule?.ready||!int(rule.offset_cs,-LOCK.max_delta_cs,LOCK.max_delta_cs)){counts.unsupported_context++;continue}
      const a=l.units[i],b=l.units[i+1],next=clamp(a.end_cs+rule.offset_cs,a.start_cs+1,b.end_cs-1);
      if(next!==a.end_cs+rule.offset_cs)clamped++;
      if(next!==a.end_cs){n.units[i].end_cs=next;n.units[i+1].start_cs=next;moved++}
    }
    if(!validLine(n,base.duration_cs)){counts.unsafe_lines++;continue}
    out.lines[li]=n;counts.changed_boundaries+=moved;counts.clamped+=clamped;
  }
  if(!validRecord(out)||!noOverlap(out))fail("proposal_integrity");
  return {record:out,counts};
}
function begin(base){
  if(!validRecord(base))fail("synthetic_record_required");
  return {version:LOCK.version,kind:"ka08_session",base:structuredClone(base),base_digest:hash(base),applied:null};
}
function preview(session,profile,day,lineSummary){
  if(session?.kind!=="ka08_session"||session.version!==LOCK.version||hash(session.base)!==session.base_digest)fail("invalid_session");
  const summary=summarize(profile,day),a=structuredClone(session.base),l=lineComparator(a,lineSummary),u=proposeUnits(summary.enabled?l.record:a,summary);
  const material={kind:"ka08_preview",base_digest:session.base_digest,profile_digest:hash(dayState(profile,day)),
    line_summary_digest:hash(lineSummary),day,original:a,line:l.record,unit:u.record,counts:u.counts,line_guards:l.guarded};
  return {...material,preview_digest:hash(material)};
}
function apply(session,proposal,profile,day,lineSummary,confirmed){
  if(confirmed!==true)fail("explicit_apply_required");
  const expected=preview(session,profile,day,lineSummary);
  if(!eq(expected,proposal))fail("stale_or_modified_preview");
  if(session.applied===proposal.preview_digest)return structuredClone(session);
  if(session.applied)fail("undo_before_apply");
  const copy=structuredClone(proposal.unit);
  copy.ka08_personal_copy=true;
  for(const row of copy.lines)row.ka08_personal_copy=true;
  return {...session,applied:proposal.preview_digest,copy};
}
function undo(s){
  if(s?.kind!=="ka08_session"||hash(s.base)!==s.base_digest)fail("invalid_session");
  return begin(s.base);
}
function updateProfile(session,profile,action,day){
  return {profile:reduce(profile,action,day),session:undo(session)};
}
module.exports=Object.freeze({LOCK,empty,load,validate,context,projectConfirmation,reduce,summarize,lineComparator,proposeUnits,begin,preview,apply,undo,updateProfile});