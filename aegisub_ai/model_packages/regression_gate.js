/* CL12 exact synthetic regression gate shared by local harness and mock demo. */
(function(root){
"use strict";
const SCOPE="synthetic_fixture",sha=/^[a-f0-9]{64}$/;
const FIELDS=["errors","chars","check","lines","hit100","units","severe_unchecked","unchecked","unchecked_misses","reference_lines","review_units","output_units","flagged_duration_cs","duration_cs","runtime_ms","fallback_jobs","jobs"];
const GUARDS=["fixed_reference","paired_groups","split_isolation","holdouts_untouched","equal_budget","withdrawal_current","no_correct_line_harm","locked_boundaries","resource_cap"];
const exact=(x,k)=>x&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join(",")===k.slice().sort().join(",");
const dig=x=>typeof x==="string"&&sha.test(x),n=x=>Number.isSafeInteger(x)&&x>=0&&x<=1_000_000_000;
const fail=code=>{throw Object.assign(Error(code),{code})};
const require=(x,code)=>{if(!x)fail(code)};
function canonical(x){
  if(x===null||typeof x==="string"||typeof x==="boolean")return JSON.stringify(x);
  if(typeof x==="number"){require(Number.isSafeInteger(x),"canonical_number");return JSON.stringify(x)}
  if(Array.isArray(x))return "["+x.map(canonical).join(",")+"]";
  require(x&&Object.getPrototypeOf(x)===Object.prototype,"canonical_object");
  return "{"+Object.keys(x).sort().map(k=>JSON.stringify(k)+":"+canonical(x[k])).join(",")+"}";
}
function validCounts(c){
  require(exact(c,FIELDS)&&FIELDS.every(k=>n(c[k])),"missing_or_invalid_counts");
  require(["chars","lines","units","unchecked","reference_lines","output_units","duration_cs","jobs","runtime_ms"].every(k=>c[k]>0),"undefined_denominator");
  require(c.check<=c.lines&&c.hit100<=c.units&&c.severe_unchecked<=c.lines-c.check&&c.unchecked_misses<=c.unchecked&&
    c.review_units+c.unchecked===c.output_units&&!(c.check===0&&c.review_units!==0)&&!(c.check===c.lines&&c.unchecked>0)&&
    c.flagged_duration_cs<=c.duration_cs&&!(c.check===0&&c.flagged_duration_cs!==0)&&c.fallback_jobs<=c.jobs,"impossible_counts");
  return c;
}
const gcd=(a,b)=>{a=a<0n?-a:a;b=b<0n?-b:b;while(b){const t=a%b;a=b;b=t}return a||1n};
const frac=(n,d=1n)=>{n=BigInt(n);d=BigInt(d);const g=gcd(n,d);return [n/g,d/g]};
const sub=(a,b)=>frac(a[0]*b[1]-b[0]*a[1],a[1]*b[1]),ge=(a,b)=>a[0]*b[1]>=b[0]*a[1];
const zero=frac(0),format=r=>r[1]===1n?String(r[0]):r[0]+"/"+r[1];
const pct=(a,b)=>frac(BigInt(a)*100n,BigInt(b));
function measures(c){
  return {cer:pct(c.errors,c.chars),check_pct:pct(c.check,c.lines),joint100_pct:pct(c.hit100,c.units),
    severe_unchecked:frac(c.severe_unchecked),unchecked_miss_pct:pct(c.unchecked_misses,c.unchecked)};
}
const SPECS={cer:["errors","chars"],check_pct:["check","lines"],joint100_pct:["hit100","units"],severe_unchecked:["severe_unchecked",null],unchecked_miss_pct:["unchecked_misses","unchecked"]};
const GATE_NAMES={cer:"cer_nonregression",check_pct:"check_nonregression",joint100_pct:"joint_nonregression",
  severe_unchecked:"severe_unchecked_nonregression",unchecked_miss_pct:"unchecked_rate_nonregression"};
function compare(a,b,{fixed_windows=false,meaningful_required=true}={}){
  validCounts(a);validCounts(b);
  require(["chars","units","reference_lines","duration_cs","jobs"].every(k=>a[k]===b[k]),"reference_denominator_changed");
  require(!fixed_windows||a.lines===b.lines,"fixed_line_count_changed");
  const x=measures(a),y=measures(b),gates={},meaningful={},metrics={};
  for(const [key,[num,den]] of Object.entries(SPECS)){
    const delta=sub(y[key],x[key]),improve=key==="joint100_pct"?delta:sub(x[key],y[key]);
    gates[GATE_NAMES[key]]=ge(improve,zero);
    metrics[key]={before:{numerator:a[num],denominator:den?a[den]:null,exact:format(x[key]),value:Number(x[key][0])/Number(x[key][1])},
      after:{numerator:b[num],denominator:den?b[den]:null,exact:format(y[key]),value:Number(y[key][0])/Number(y[key][1])},
      numerator_change:b[num]-a[num],denominator_change:den?b[den]-a[den]:null,delta_exact:format(delta),
      percentage_point_change:den?Number(delta[0])/Number(delta[1]):null,improvement_exact:format(improve)};
  }
  for(const [key,threshold] of Object.entries({cer:frac(1,10),check_pct:frac(1),joint100_pct:frac(1,5),severe_unchecked:frac(2)}))
    meaningful[key]=ge(key==="joint100_pct"?sub(y[key],x[key]):sub(x[key],y[key]),threshold);
  gates.meaningful=Object.values(meaningful).some(Boolean);
  // Original v4_eval.eligibility float calculation, not rounded display.
  const f=c=>({cer:100*c.errors/c.chars,check_pct:100*c.check/c.lines,joint100_pct:100*c.hit100/c.units,
    severe_unchecked:c.severe_unchecked,unchecked_miss_pct:100*c.unchecked_misses/c.unchecked});
  const p=f(a),q=f(b),legacy={cer_nonregression:q.cer<=p.cer,check_nonregression:q.check_pct<=p.check_pct,
    joint_nonregression:q.joint100_pct>=p.joint100_pct,severe_unchecked_nonregression:q.severe_unchecked<=p.severe_unchecked,
    unchecked_rate_nonregression:q.unchecked_miss_pct<=p.unchecked_miss_pct,
    meaningful:p.cer-q.cer>=.10||p.check_pct-q.check_pct>=1||q.joint100_pct-p.joint100_pct>=.20||p.severe_unchecked-q.severe_unchecked>=2};
  const conformance=Object.keys(gates).every(k=>gates[k]===legacy[k]),workload={absolute_check:b.check<=a.check,
    review_units:b.review_units<=a.review_units,flagged_duration:b.flagged_duration_cs<=a.flagged_duration_cs,
    runtime:BigInt(b.runtime_ms)*10n<=BigInt(a.runtime_ms)*11n,fallback:b.fallback_jobs<=a.fallback_jobs};
  const pass=conformance&&Object.entries(gates).every(([k,v])=>k==="meaningful"&&!meaningful_required||v)&&Object.values(workload).every(Boolean);
  return {before:{...a},after:{...b},metrics,gates,meaningful,legacy,conformance,workload,pass};
}
function validatePlan(p,expected){
  require(exact(p,["schema","scope","status","task","candidate_digest","parent_digest","dataset_receipt","split_receipt","replay_receipt","frozen_exclusion_receipt","reference_receipt",
    "independent_groups","approved_examples","comparison_budget","storage_cap_bytes","rollback_required","consent_current"])&&
    p.schema==="cl11-mock-proposal-v1"&&p.scope===SCOPE&&p.status==="reviewed"&&p.task==="with_lyrics_fixture"&&
    ["candidate_digest","parent_digest","dataset_receipt","split_receipt","replay_receipt","frozen_exclusion_receipt","reference_receipt"].every(k=>dig(p[k]))&&
    n(p.independent_groups)&&p.independent_groups>=2&&n(p.approved_examples)&&p.approved_examples>=5&&p.comparison_budget===1&&
    n(p.storage_cap_bytes)&&p.storage_cap_bytes>0&&p.rollback_required===true&&p.consent_current===true,"proposal_incomplete_or_unapproved");
  require(p.parent_digest===expected.active_digest,"stale_parent");
  require(p.candidate_digest===expected.candidate_digest,"proposal_candidate_mismatch");
}
function evaluate(receipt,expected){
  try{
    require(exact(expected,["active_digest","candidate_digest","package_evaluation_receipt_sha256"])&&Object.values(expected).every(dig),"invalid_expected_binding");
    require(exact(receipt,["proposal","evaluation"]),"missing_receipt");
    const p=receipt.proposal,e=receipt.evaluation;validatePlan(p,expected);
    require(exact(e,["schema","scope","status","candidate_digest","parent_digest","dataset_receipt","split_receipt","replay_receipt","frozen_exclusion_receipt",
      "package_evaluation_receipt_sha256","reference_receipt","fixed_windows","stable","no_feedback","candidate","older_skill","guards"])&&
      e.schema==="f6-mock-supervised-receipt-v1"&&e.scope===SCOPE&&e.status==="complete"&&dig(e.reference_receipt)&&
      typeof e.fixed_windows==="boolean","evaluation_incomplete");
    require(["candidate_digest","parent_digest","dataset_receipt","split_receipt","replay_receipt","frozen_exclusion_receipt","reference_receipt"].every(k=>e[k]===p[k]),"evaluation_binding_mismatch");
    require(e.package_evaluation_receipt_sha256===expected.package_evaluation_receipt_sha256,"evaluation_receipt_mismatch");
    require(exact(e.guards,GUARDS)&&GUARDS.every(k=>e.guards[k]===true),"task_guard_missing_or_failed");
    require(exact(e.older_skill,["receipt","replay_input_receipt","baseline","candidate"])&&dig(e.older_skill.receipt)&&e.older_skill.replay_input_receipt===p.replay_receipt,"older_skill_missing");
    const stable=compare(e.stable,e.candidate,{fixed_windows:e.fixed_windows}),control=compare(e.no_feedback,e.candidate,{fixed_windows:e.fixed_windows});
    const older=compare(e.older_skill.baseline,e.older_skill.candidate,{meaningful_required:false});
    let reason="synthetic_eligible_for_explicit_confirmation";
    if(!stable.conformance||!control.conformance||!older.conformance)reason="exact_legacy_disagreement";
    else if(!older.pass)reason="older_skill_regression";
    else if(!stable.pass||!control.pass)reason="nonregression_meaningful_or_workload_failed";
    const eligible=stable.pass&&control.pass&&older.pass;
    return {scope:SCOPE,status:eligible?"synthetic_review_only":"blocked",eligible_for_synthetic_confirmation:eligible,
      production_eligible:false,reason,stable,control,older_skill:older,guards:{...e.guards}};
  }catch(error){return {scope:SCOPE,status:"blocked",eligible_for_synthetic_confirmation:false,production_eligible:false,reason:error.code||"invalid_receipt"}}
}
const api=Object.freeze({canonical,compare,evaluate,FIELDS:Object.freeze(FIELDS),GUARDS:Object.freeze(GUARDS)});
if(typeof module==="object"&&module.exports)module.exports=api;else root.StudioSyntheticUpdateGate=api;
})(globalThis);