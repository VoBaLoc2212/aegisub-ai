/* Local mock presentation only. No network, persistence, model or filesystem. */
(function(){
"use strict";
const G=globalThis.StudioSyntheticUpdateGate,M=globalThis.StudioSyntheticUpdateFixtures;
const LEGACY="72a5cd97043b7032473dc8347dd9f96cfce1011635504e75a60453057a985759";
const CANDIDATE="d50e277bf76fc4f007bb9df325fe8e47d37c9d2df4369ae482bcd717ca3ba70f";
const EVAL="78a43f1bfcf19e005fb94d4783319da177ea66355c46cc6ca80468834cc83cd5";
const $=id=>document.getElementById(id),state={active:LEGACY,previous:null,pending:null,transfer:false,staged:false,checked:null,checks:0,transfers:0};
const names=d=>d===LEGACY?"5.0.0 (known-good mock)":"5.0.1 (signed-fixture mock)";
const say=text=>$("status").textContent=text;
const expected=()=>({active_digest:state.active,candidate_digest:CANDIDATE,package_evaluation_receipt_sha256:EVAL});
const blocked=()=>state.pending||state.transfer;
function render(){
  $("currentVersion").textContent=names(state.active)+(state.pending?" · health pending":"");
  $("stage").disabled=!state.checked?.eligible_for_synthetic_confirmation||!!state.staged||!!blocked()||$("offline").checked||$("lowSpace").checked||state.active===CANDIDATE;
  $("check").disabled=!!blocked();$("activeJob").disabled=!!state.pending;
  $("confirm").disabled=!state.staged||!!blocked();
  $("activate").disabled=!state.staged||!!blocked()||!$("confirm").checked||$("activeJob").checked||$("lowSpace").checked;
  $("cancel").disabled=!state.staged&&!state.transfer;
  $("recover").disabled=!blocked();
  $("rollback").disabled=!state.previous||!!blocked()||$("activeJob").checked;
  $("counts").textContent="Explicit checks "+state.checks+" · mock transfers "+state.transfers+". Saved edit and receipt examples remain unchanged.";
}
function clearCheck(){state.checked=null;if(!state.staged){$("evaluation").textContent="Not checked";$("compatibility").textContent="Not verified"}render()}
$("check").onclick=()=>{
  state.checks++;$("confirm").checked=false;
  if($("offline").checked){state.checked=null;say("Offline. Continue with known-good mock; no transfer.");render();return}
  if(state.staged){say("Cancel the current stage before checking again.");render();return}
  const receipt=M.fixture(expected(),$("scenario").value),result=G.evaluate(receipt,expected());state.checked=result;
  $("proposedVersion").textContent="5.0.1 (mock)";$("compatibility").textContent="Declared fixture compatibility; real verification belongs to the Node harness";
  $("evaluation").textContent=result.status+" · "+result.reason;
  $("gateDetails").textContent=JSON.stringify(result,null,2);
  say(state.active===CANDIDATE?"Current mock already matches the available version.":$("lowSpace").checked?"Insufficient disk space. No transfer.":result.eligible_for_synthetic_confirmation?"Mock candidate eligible only for explicit stage and confirmation.":"Candidate blocked: "+result.reason);
  render();
};
$("stage").onclick=()=>{
  if($("stage").disabled)return;state.transfers++;const fault=$("fault").value;
  if(fault==="bad_transfer"||fault==="cancel_transfer"){state.staged=false;say("Mock transfer failed or canceled. Active version unchanged; check again.");clearCheck();return}
  if(fault==="crash_stage"){state.transfer=true;say("Mock staging interrupted. Recover offline; active version unchanged.");render();return}
  state.staged=true;$("confirm").checked=false;$("compatibility").textContent="Simulated verified stage; Node harness tests actual Ed25519 verification";
  say("Mock staged. Active version unchanged. Explicitly confirm pointer switch.");render();
};
$("activate").onclick=()=>{
  if($("activate").disabled)return;
  const fault=$("fault").value;
  if(fault==="health_before"){say("Preactivation health failed. Keep current version; cancel or retry.");$("confirm").checked=false;render();return}
  const old=state.active;state.active=CANDIDATE;state.pending=old;state.staged=false;$("confirm").checked=false;
  if(fault==="health_after"){state.active=old;state.pending=null;say("Startup health failed. Rolled back to known good offline.");clearCheck();return}
  if(fault==="crash_after_pointer"){say("Mock startup interrupted. Jobs blocked pending offline recovery.");render();return}
  state.previous=old;state.pending=null;say("Disposable mock pointer activated after simulated health pass. No production change.");clearCheck();
};
$("recover").onclick=()=>{
  if(state.pending){state.active=state.pending;state.pending=null;state.staged=false;say("Offline recovery restored known-good mock.")}
  else if(state.transfer){state.transfer=false;say("Abandoned mock transfer canceled; current version preserved.")}
  $("confirm").checked=false;clearCheck();
};
$("cancel").onclick=()=>{state.staged=false;state.transfer=false;$("confirm").checked=false;say("Mock stage canceled. Known-good version and edits preserved.");clearCheck()};
$("rollback").onclick=()=>{
  if($("rollback").disabled)return;const previous=state.previous;state.previous=state.active;state.active=previous;
  say("Explicit offline rollback restored known-good mock. No download.");clearCheck();
};
$("scenario").onchange=()=>{if(state.staged){state.staged=false;say("Evidence changed. Mock stage canceled; check again.")}clearCheck()};
for(const id of ["offline","activeJob","lowSpace","confirm","fault"])$(id).onchange=render;
globalThis.syntheticUpdateDemoSnapshot=()=>({active:state.active,previous:state.previous,staged:state.staged,pending:!!state.pending,transfer:state.transfer,
  checks:state.checks,transfers:state.transfers,production_eligible:false});
render();
})();