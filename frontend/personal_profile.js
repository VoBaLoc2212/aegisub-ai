/* #106: bounded personal display preferences. No acoustic labels or transport. */
(function(root){
"use strict";
const C=typeof module==="object"&&module.exports?require("./feedback_contract.js"):root.StudioFeedbackContract;
const D=typeof module==="object"&&module.exports?require("./feedback_diff.js"):root.StudioFeedbackDiff;
const KEY="studio.personal.display.v1",MARKER="; AST-Personal-Display: v1 (display only; not acoustic evidence)";
const LIMITS=Object.freeze({examples:256,bytes:100*1024,support:5,groups:2,offset:50,observed:200});
const sha=/^[a-f0-9]{64}$/;
const validDigest=x=>typeof x==="string"&&sha.test(x);
const int=(n,min,max)=>Number.isSafeInteger(n)&&n>=min&&n<=max;
const exact=(x,keys)=>!!x&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join(",")===keys.slice().sort().join(",");
const fail=code=>{throw Object.assign(Error(code),{code})};
const empty=()=>({version:1,enabled:false,examples:[]});
const validExample=e=>exact(e,["key","group","source","revision","start_cs","end_cs"])&&
  ["key","group","source","revision"].every(k=>validDigest(e[k]))&&int(e.start_cs,-LIMITS.observed,LIMITS.observed)&&
  int(e.end_cs,-LIMITS.observed,LIMITS.observed)&&(e.start_cs!==0||e.end_cs!==0);
function validate(p){
  if(!exact(p,["version","enabled","examples"])||p.version!==1||typeof p.enabled!=="boolean"||
    !Array.isArray(p.examples)||p.examples.length>LIMITS.examples||p.examples.some(e=>!validExample(e))||
    new Set(p.examples.map(e=>e.key)).size!==p.examples.length)fail("invalid_profile");
  const groups=new Map();
  for(const e of p.examples){if(groups.has(e.group)&&groups.get(e.group)!==e.source)fail("invalid_profile");groups.set(e.group,e.source)}
  return {version:1,enabled:p.enabled,examples:p.examples.map(e=>({...e})).sort((a,b)=>a.key.localeCompare(b.key))};
}
function load(raw){
  if(raw===null||raw===undefined)return empty();
  if(typeof raw!=="string"||raw.length>LIMITS.bytes)fail("invalid_profile");
  try{return validate(JSON.parse(raw))}catch{fail("invalid_profile")}
}
function reduce(profile,action){
  const p=validate(profile);
  switch(action.type){
    case "enable":if(typeof action.enabled!=="boolean")fail("invalid_switch");return {...p,enabled:action.enabled};
    case "withdraw":if(!validDigest(action.key))fail("invalid_key");return {...p,examples:p.examples.filter(e=>e.key!==action.key)};
    case "reset":return empty();
    case "confirm":{
      if(!p.enabled)fail("profile_off");
      if(!Array.isArray(action.examples)||!action.examples.length||action.examples.some(e=>!validExample(e))||
        new Set(action.examples.map(e=>e.key)).size!==action.examples.length)fail("invalid_examples");
      const groups=new Map();
      for(const e of action.examples){if(groups.has(e.group)&&groups.get(e.group)!==e.source)fail("invalid_examples");groups.set(e.group,e.source)}
      // Same job changed source: remove the old group's incompatible receipts.
      const active=p.examples.filter(e=>!groups.has(e.group)||groups.get(e.group)===e.source);
      const map=new Map(active.map(e=>[e.key,e]));
      for(const e of action.examples){
        const old=map.get(e.key);
        if(old&&(old.group!==e.group||old.source!==e.source))fail("key_conflict");
        if(old&&old.revision===e.revision&&(old.start_cs!==e.start_cs||old.end_cs!==e.end_cs))fail("revision_conflict");
        map.set(e.key,e);
      }
      if(map.size>LIMITS.examples)fail("profile_full");
      return validate({...p,examples:[...map.values()]});
    }
    default:return p; // Generate/retry/export/import alone are not events.
  }
}
const median=xs=>{if(!xs.length)return 0;const a=xs.slice().sort((x,y)=>x-y),i=Math.floor(a.length/2);return a.length%2?a[i]:Math.trunc((a[i-1]+a[i])/2)};
const clamp=(x,lo,hi)=>Math.max(lo,Math.min(hi,x));
function summarize(profile){
  const p=validate(profile),support=p.examples.length,groups=new Set(p.examples.map(e=>e.group)).size;
  const ready=p.enabled&&support>=LIMITS.support&&groups>=LIMITS.groups;
  return {enabled:p.enabled,ready,support,groups,start_cs:ready?clamp(median(p.examples.map(e=>e.start_cs)),-LIMITS.offset,LIMITS.offset):0,
    end_cs:ready?clamp(median(p.examples.map(e=>e.end_cs)),-LIMITS.offset,LIMITS.offset):0};
}
function eligible(r){
  if(!r||r.ambiguous||r.before.length!==1||r.after.length!==1||r.source_indices.length!==1||
    !r.decisions.includes("intentional_style")||r.operation!=="timing"||r.text_changed||!r.timing_changed)return false;
  const a=r.before[0],b=r.after[0],s=b.start_cs-a.start_cs,e=b.end_cs-a.end_cs;
  // Profile examples may only modify display boundaries, not sung/rest units.
  return a.text===b.text&&C.canonicalJson(a.units)===C.canonicalJson(b.units)&&
    int(s,-LIMITS.observed,LIMITS.observed)&&int(e,-LIMITS.observed,LIMITS.observed)&&(s!==0||e!==0);
}
async function candidates(snapshot){
  const relations=D.compare(snapshot).relations;
  const {job_id,source_revision:source,edited_revision:revision}=snapshot.provenance;
  if(!validDigest(source)||!validDigest(revision))fail("invalid_revision");
  const group=await C.canonicalDigest({purpose:"personal-display-group-v1",job:job_id});
  const items=[];
  for(const r of relations){
    if(!eligible(r))continue;
    if(items.length>=LIMITS.examples)break;
    const key=await C.canonicalDigest({purpose:"personal-display-example-v1",group,source,row:r.source_indices[0]});
    items.push({id:r.id,row:r.edited_indices[0],example:{key,group,source,revision,
      start_cs:r.after[0].start_cs-r.before[0].start_cs,end_cs:r.after[0].end_cs-r.before[0].end_cs}});
  }
  return {items,skipped:relations.length-items.length};
}
function validRow(l,max){
  if(!l||!int(l.start,0,max)||!int(l.end,l.start+1,max)||typeof l.text!=="string"||!l.text.trim()||!Array.isArray(l.words))return false;
  let c=l.start;for(const w of l.words){if(!w||!int(w.start,c,l.end)||!int(w.end,w.start+1,l.end)||typeof w.text!=="string"||!w.text.length||w.plain)return false;c=w.end}
  return !l.words.length||l.words.map(w=>w.text).join("").trim()===l.text.trim();
}
function propose(base,summary,mediaEnd){
  if(!base||base.kind!=="saved_timeline"||!Array.isArray(base.rows))fail("original_required");
  if(!int(mediaEnd,1,3599999)||!base.rows.every(l=>validRow(l,3599999)))fail("invalid_timeline");
  if(!int(summary.start_cs,-LIMITS.offset,LIMITS.offset)||!int(summary.end_cs,-LIMITS.offset,LIMITS.offset))fail("invalid_offsets");
  const rows=structuredClone(base.rows);
  const details=rows.map((row,i)=>{
    const prev=base.rows[i-1],next=base.rows[i+1];
    let reason="",start=row.start,end=row.end;
    if(!summary.ready)reason="neutral";
    else if(row.review)reason="check";
    else if(row.end>mediaEnd||prev&&prev.end>mediaEnd||next&&next.end>mediaEnd)reason="outside_media";
    else if(prev&&prev.end>row.start||next&&row.end>next.start)reason="overlap";
    else{
      // Split each original inter-line gap deterministically. Both proposed
      // rows can expand without ever invading or crossing one another.
      const lo=prev?Math.floor((prev.end+row.start)/2):0;
      const hi=next?Math.floor((row.end+next.start)/2):mediaEnd;
      const maxStart=row.words.length?row.words[0].start:hi-1;
      const minEnd=row.words.length?row.words.at(-1).end:lo+1;
      start=clamp(row.start+summary.start_cs,lo,Math.min(maxStart,hi-1));
      end=clamp(row.end+summary.end_cs,Math.max(lo+1,minEnd),hi);
      if(start>=end){start=row.start;end=row.end;reason="inverted"}
      else if(start===row.start&&end===row.end)reason="locked";
      else{row.start=start;row.end=end;if(!validRow(row,mediaEnd)){row.start=base.rows[i].start;row.end=base.rows[i].end;start=row.start;end=row.end;reason="unsupported"}}
    }
    const before=base.rows[i];
    return {index:i,before_start:before.start,before_end:before.end,after_start:start,after_end:end,
      changed:before.start!==start||before.end!==end,reason:reason||((start!==before.start+summary.start_cs||end!==before.end+summary.end_cs)?"clamped":"applied")};
  });
  return {kind:"personal_display_copy",rows,details,changed:details.filter(x=>x.changed).length,
    skipped:details.filter(x=>!x.changed).length};
}
function markASS(source){return source.replace("[Script Info]","[Script Info]\n"+MARKER)}
function isMarkedASS(source){return /^\s*;\s*AST-Personal-Display\s*:/im.test(source)}
const api=Object.freeze({KEY,MARKER,LIMITS,empty,validate,load,reduce,summarize,eligible,candidates,propose,markASS,isMarkedASS,median});
if(typeof module==="object"&&module.exports)module.exports=api;else root.StudioPersonalProfile=api;
})(globalThis);