"use strict";
/* stdin-only synthetic harness. The evaluator does not send target times. */
const U=require("./ka08_personal.cjs"),P=require("../../frontend/personal_profile.js");
const {performance}=require("node:perf_hooks");
const cap=1024*1024;
async function main(){
  const chunks=[];let n=0;for await(const chunk of process.stdin){n+=chunk.length;if(n>cap)throw Error("request_budget");chunks.push(chunk)}
  const request=JSON.parse(Buffer.concat(chunks).toString("utf8"));
  if(!request||Object.keys(request).sort().join(",")!=="day,evaluation_baselines,evidence,fit_families,line_snapshots,unit_confirmations"||
     request.evidence!=="synthetic_only"||!Array.isArray(request.fit_families)||!Array.isArray(request.evaluation_baselines)||
     !request.fit_families.every(f=>typeof f==="string"&&f.startsWith("synthetic-ka08-fit-"))||
     request.evaluation_baselines.some(r=>!r.family_id?.startsWith("synthetic-ka08-eval-")||request.fit_families.includes(r.family_id)))
    throw Error("synthetic_split_required");
  const day=request.day;
  let local=U.reduce(U.empty(),{type:"enable",enabled:true},day);
  for(const c of request.unit_confirmations)local=U.reduce(local,{type:"confirm",confirmations:[c]},day);
  let line=P.reduce(P.empty(),{type:"enable",enabled:true});
  for(const snapshot of request.line_snapshots){
    const choices=await P.candidates(snapshot);
    if(choices.items.length!==1)throw Error("line_profile_projection");
    line=P.reduce(line,{type:"confirm",examples:choices.items.map(x=>x.example)});
  }
  const ls=P.summarize(line),us=U.summarize(local,day),outputs=[],elapsed=[];
  for(const base of request.evaluation_baselines){
    const original=JSON.stringify(base),started=performance.now(),session=U.begin(base),proposal=U.preview(session,local,day,ls);
    const applied=U.apply(session,proposal,local,day,ls,true);
    const duration=Math.round((performance.now()-started)*1000);
    if(original!==JSON.stringify(base)||JSON.stringify(U.undo(applied).base)!==original||applied.applied!==proposal.preview_digest)
      throw Error("copy_integrity");
    // Fixture runtime is the same declared 100ms base + 1ms toy adapter
    // budget for all personalized arms. Real host overhead separately measured.
    outputs.push({original:proposal.original,line:{...proposal.line,runtime_ms:base.runtime_ms+1},
      unit:{...applied.copy,runtime_ms:base.runtime_ms+1},counts:proposal.counts,line_guards:proposal.line_guards});
    elapsed.push(duration);
  }
  process.stdout.write(JSON.stringify({scope:"synthetic_only",lock:U.LOCK,line_summary:ls,unit_summary:us,
    line_profile_bytes:Buffer.byteLength(JSON.stringify(line)),unit_profile_bytes:Buffer.byteLength(JSON.stringify(local)),
    elapsed_microseconds:elapsed,outputs})+"\n");
}
main().catch(e=>{process.stderr.write("KA08 synthetic harness rejected: "+(e.code||"invalid_fixture")+"\n");process.exitCode=1});
