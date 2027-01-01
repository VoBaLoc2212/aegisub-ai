/* Synthetic, memory-only demonstration; no Studio integration or network. */
(function(){
"use strict";
const $=id=>document.getElementById(id),lab=F8PreferenceLab,ledger=lab.createLedger();
const reasonOptions={preferred_a:[["timing","Timing closer"],["rest","Rest boundary"],["other","Other (no free text)"]],preferred_b:[["timing","Timing closer"],["rest","Rest boundary"],["other","Other (no free text)"]],tie:[["equal","Equally suitable"]],neither:[["both_poor","Neither suitable"]],uncertain:[["insufficient_evidence","Insufficient evidence"]],skip:[["skipped","Skip"]]};
let session=null,active=null,timer=null,heard=new Set(),receipt=null,url=null;
const player=$("player");
function status(text){$("status").textContent=text}
function silentWav(){
  const rate=8000,n=rate*2,buffer=new ArrayBuffer(44+n*2),v=new DataView(buffer);
  const word=(o,s)=>[...s].forEach((c,i)=>v.setUint8(o+i,c.charCodeAt(0)));
  word(0,"RIFF");v.setUint32(4,36+n*2,true);word(8,"WAVE");word(12,"fmt ");v.setUint32(16,16,true);
  v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,rate,true);v.setUint32(28,rate*2,true);
  v.setUint16(32,2,true);v.setUint16(34,16,true);word(36,"data");v.setUint32(40,n*2,true);
  return new Blob([buffer],{type:"audio/wav"});
}
function refresh(){
  const ready=!!session&&Number.isFinite(player.duration);
  for(const side of ["A","B"])$("play"+side).disabled=!ready;
  const choice=$("decision").value,abstain=["skip","uncertain"].includes(choice);
  $("record").disabled=!session||!choice||!$("reason").value||!$("approval").checked||(!abstain&&heard.size!==2);
  $("withdraw").disabled=!receipt||receipt.state!=="mock-confirmed"||!$("withdrawApproval").checked;
}
function stop(completed=false){
  const a=active;active=null;if(timer!==null)clearInterval(timer);timer=null;player.pause();
  if(completed&&a&&session?.session_id===a.session_id){
    const ok=ledger.audition(a.session_id,a.side,{context_receipt:session.context_receipt,interval_cs:session.interval_cs,completed:true});
    if(ok){heard.add(a.side);status("Completed common interval: "+[...heard].sort().join(", ")+" (synthetic only).")}
  }
  refresh();
}
async function play(side){
  if(!session||!Number.isFinite(player.duration))return;
  stop();const [start,end]=session.interval_cs.map(cs=>cs/100);
  if(end>player.duration+.001||end<=start){status("Common interval unavailable.");return}
  const a={session_id:session.session_id,side,start,end};active=a;
  try{player.currentTime=start;await player.play();if(active!==a)return;
    status("Playing "+side+" on the common synthetic interval.");
    timer=setInterval(()=>{if(active!==a)return;if(!player.seeking&&(player.currentTime>=end||player.ended)){player.currentTime=end;stop(true)}},25);
  }catch{if(active===a)stop();status("Audition unavailable. No completed evidence.")}
}
function renderTiming(id,units){
  const box=$(id);box.replaceChildren();
  for(const u of units){const span=document.createElement("span");span.style.flexGrow=String(u.end_cs-u.start_cs);span.style.flexBasis="0";span.textContent=u.unit_id+" "+u.start_cs+"–"+u.end_cs+" cs";box.append(span)}
}
function cancel(){
  stop();if(session)ledger.cancel(session.session_id);session=null;heard.clear();$("comparison").hidden=true;$("approval").checked=false;
  status("Comparison canceled. No choice recorded.");refresh();
}
$("start").onclick=async()=>{
  $("start").disabled=true;try{
    if(session)cancel();
    const {pair,authority}=await F8SyntheticCases.makeDemoPair();
    const next=await ledger.begin(pair,authority,"human");
    if(next.status!=="ready"){status("Comparison abstained: "+next.reason);return}
    session=next;heard.clear();$("decision").value="";$("reason").replaceChildren(new Option("Choose…",""));$("approval").checked=false;
    renderTiming("timingA",session.sides.A);renderTiming("timingB",session.sides.B);
    $("interval").textContent="Common interval: "+session.interval_cs.join("–")+" cs";
    if(!url){url=URL.createObjectURL(silentWav());player.src=url;player.load()}
    $("comparison").hidden=false;status("Blinded sides ready. Audition both before a decisive choice.");refresh();
  }catch{status("Synthetic verification unavailable. No comparison.");}finally{$("start").disabled=false}
};
for(const side of ["A","B"])$("play"+side).onclick=()=>play(side);
$("stop").onclick=()=>{stop();status("Audition stopped; incomplete listen adds no evidence.")};
player.addEventListener("loadedmetadata",refresh);
player.addEventListener("ended",()=>{if(active&&player.currentTime>=active.end-.001)stop(true);else stop()});
player.addEventListener("error",()=>{stop();status("Synthetic playback unavailable.")});
$("decision").onchange=()=>{
  $("reason").replaceChildren(new Option("Choose…",""));
  for(const [v,label] of reasonOptions[$("decision").value]||[])$("reason").append(new Option(label,v));
  $("approval").checked=false;refresh();
};
$("reason").onchange=()=>{$("approval").checked=false;refresh()};
$("approval").onchange=refresh;$("withdrawApproval").onchange=refresh;
$("record").onclick=()=>{
  if(!session)return;stop();
  const result=ledger.approve(session.session_id,{decision:$("decision").value,reason:$("reason").value,approved:$("approval").checked});
  if(result.status!=="recorded"){status("No choice recorded: "+result.reason);return}
  receipt=result.record;session=null;$("comparison").hidden=true;$("receipt").hidden=false;$("receiptText").textContent=JSON.stringify(receipt,null,2);
  $("withdrawApproval").checked=false;status("Mock choice recorded; no label, upload or storage.");refresh();
};
$("cancel").onclick=cancel;
$("withdraw").onclick=()=>{
  if(!receipt||!ledger.withdraw(receipt.event_id,$("withdrawApproval").checked))return;
  receipt=ledger.list().find(r=>r.event_id===receipt.event_id);$("receiptText").textContent=JSON.stringify(receipt,null,2);
  $("withdrawApproval").checked=false;status("Mock receipt withdrawn; details erased in memory.");refresh();
};
window.addEventListener("beforeunload",()=>{stop();if(url)URL.revokeObjectURL(url)});
refresh();
})();
