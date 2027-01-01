/* Invented #107/#128 mock receipts: no real proposals, consent or scores. */
(function(root){
"use strict";
const makeCounts=()=>({errors:100,chars:1000,check:20,lines:100,hit100:450,units:500,severe_unchecked:5,
  unchecked:400,unchecked_misses:40,reference_lines:50,review_units:100,output_units:500,flagged_duration_cs:2000,
  duration_cs:10000,runtime_ms:100,fallback_jobs:0,jobs:4});
function fixture(expected,variant="improved"){
  const baseline=makeCounts(),candidate={...baseline,errors:90,check:18,hit100:455,severe_unchecked:3,
    unchecked:410,unchecked_misses:36,review_units:90,flagged_duration_cs:1800,runtime_ms:105};
  const p={schema:"cl11-mock-proposal-v1",scope:"synthetic_fixture",status:"reviewed",task:"with_lyrics_fixture",
    candidate_digest:expected.candidate_digest,parent_digest:expected.active_digest,dataset_receipt:"a".repeat(64),split_receipt:"b".repeat(64),
    replay_receipt:"c".repeat(64),frozen_exclusion_receipt:"d".repeat(64),independent_groups:4,approved_examples:8,
    reference_receipt:"e".repeat(64),comparison_budget:1,storage_cap_bytes:1048576,rollback_required:true,consent_current:true};
  const e={schema:"f6-mock-supervised-receipt-v1",scope:"synthetic_fixture",status:"complete",candidate_digest:p.candidate_digest,
    parent_digest:p.parent_digest,dataset_receipt:p.dataset_receipt,split_receipt:p.split_receipt,replay_receipt:p.replay_receipt,
    frozen_exclusion_receipt:p.frozen_exclusion_receipt,package_evaluation_receipt_sha256:expected.package_evaluation_receipt_sha256,
    reference_receipt:p.reference_receipt,fixed_windows:false,stable:baseline,no_feedback:makeCounts(),candidate,
    older_skill:{receipt:"f".repeat(64),replay_input_receipt:p.replay_receipt,baseline:makeCounts(),candidate:makeCounts()},
    guards:Object.fromEntries(["fixed_reference","paired_groups","split_isolation","holdouts_untouched","equal_budget","withdrawal_current",
      "no_correct_line_harm","locked_boundaries","resource_cap"].map(k=>[k,true]))};
  switch(variant){
    case "improved":break;
    case "identical":e.candidate=makeCounts();break;
    case "regressed":e.candidate.errors=101;break;
    case "stale_parent":p.parent_digest=e.parent_digest="0".repeat(64);break;
    case "incomplete":delete e.older_skill;break;
    case "reference_mismatch":e.reference_receipt="0".repeat(64);break;
    case "replay_mismatch":e.older_skill.replay_input_receipt="0".repeat(64);break;
    case "old_skill_regression":e.older_skill.candidate.errors=101;break;
    case "absolute_review_drift":Object.assign(e.candidate,{check:21,lines:120,review_units:110,unchecked:390,unchecked_misses:35});break;
    case "unchecked_rate_drift":Object.assign(e.candidate,{unchecked:300,unchecked_misses:39,review_units:90,output_units:390});break;
    case "zero_denominator":Object.assign(e.candidate,{unchecked:0,unchecked_misses:0,review_units:500,output_units:500});break;
    case "exact_float_disagreement":e.candidate={...baseline,errors:99};break;
    case "guard_failed":e.guards.no_correct_line_harm=false;break;
    case "withdrawn":p.consent_current=false;e.guards.withdrawal_current=false;break;
    case "fixed_lines_changed":e.fixed_windows=true;e.candidate.lines=101;break;
    default:throw Error("unknown_fixture");
  }
  return {proposal:p,evaluation:e};
}
const api=Object.freeze({fixture,makeCounts});
if(typeof module==="object"&&module.exports)module.exports=api;else root.StudioSyntheticUpdateFixtures=api;
})(globalThis);