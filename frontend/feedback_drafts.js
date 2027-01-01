/* CL01: optional local correction drafts. No transport or learning API. */
(function(root){
"use strict";
const KEY="studio.feedback.drafts.v1",LOCK="studio.feedback.drafts.lock.v1";
const MAX_BYTES=4*1024*1024,MAX_DRAFT_BYTES=256*1024,MAX_DRAFTS=64,TTL=30*86400*1000;
const SCOPES=["timing","text"],idOk=x=>typeof x==="string"&&/^[0-9a-f]{32}$/.test(x);
const shaOk=x=>typeof x==="string"&&/^[0-9a-f]{64}$/.test(x);
const size=x=>new TextEncoder().encode(JSON.stringify(x)).length;
const obj=x=>x&&typeof x==="object"&&!Array.isArray(x);
const blank=()=>({version:1,enabled:false,generation:null,scopes:[],drafts:[]});
const invalid=()=>Object.assign(Error("draft_storage_unavailable"),{code:"draft_storage_unavailable"});
function validPolicy(s){
 return obj(s)&&s.version===1&&typeof s.enabled==="boolean"&&(s.generation===null||idOk(s.generation))
  &&Array.isArray(s.scopes)&&s.scopes.every(x=>SCOPES.includes(x))&&new Set(s.scopes).size===s.scopes.length
  &&(!s.enabled||s.scopes.length>0&&idOk(s.generation))&&Array.isArray(s.drafts)&&s.drafts.length<=MAX_DRAFTS;
}
function validDraft(d){
 return obj(d)&&idOk(d.job)&&shaOk(d.source)&&shaOk(d.revision)&&
  (d.track===null||Number.isInteger(d.track)&&d.track>=0&&d.track<=255)&&
  (d.retry_parent===null||idOk(d.retry_parent))&&["editor","imported"].includes(d.origin)&&
  Number.isFinite(d.saved_at)&&Array.isArray(d.relations)&&d.relations.length>0&&
  obj(d.payload_scope)&&Object.keys(d.payload_scope).every(k=>SCOPES.includes(k))&&
  d.relations.every(r=>obj(r)&&typeof r.id==="string"&&obj(r.payload)&&
    Object.keys(r.payload).length>0&&Object.keys(r.payload).every(k=>SCOPES.includes(k)&&d.payload_scope[k]===true))&&
  size(d)<=MAX_DRAFT_BYTES;
}
function liveDrafts(s,now){return s.drafts.filter(d=>now-d.saved_at<TTL&&d.saved_at<=now)}
function draftFor(snapshot,comparison,origin,scopes,now){
 const p=snapshot.provenance;
 if(!["editor","imported"].includes(origin)||p.pairing!=="unpaired"||!snapshot.has_correction)return null;
 const relations=[];
 for(const r of comparison.relations){
  if(!r.content_changed||r.ambiguous)continue;
  const payload={};
  if(scopes.includes("timing")&&r.timing_changed&&r.scope_availability.timing){
   const timing=rows=>rows.map(l=>({start_cs:l.start_cs,end_cs:l.end_cs,units:l.units.map(w=>({start_cs:w.start_cs,end_cs:w.end_cs,rest:w.rest}))}));
   payload.timing={before:timing(r.before),after:timing(r.after)};
  }
  if(scopes.includes("text")&&r.text_changed&&r.scope_availability.text){
   const text=rows=>rows.map(l=>({text:l.text,units:l.units.map(w=>({text:w.text,rest:w.rest}))}));
   payload.text={before:text(r.before),after:text(r.after)};
  }
  if(Object.keys(payload).length)relations.push({id:r.id,operation:r.operation,payload});
 }
 if(!relations.length)return null;
 const draft={job:p.job_id,source:p.source_revision,revision:p.edited_revision,
  track:p.audio_track,retry_parent:p.retry_parent_job_id,origin,saved_at:now,
  payload_scope:Object.fromEntries(scopes.map(s=>[s,true])),relations};
 if(!validDraft(draft))throw invalid();
 return draft;
}
function create({storage,storageKey=KEY,withLock,createSnapshot,compare,now=()=>Date.now(),newGeneration=()=>root.crypto.randomUUID().replace(/-/g,"")}){
 let lastError=false;
 function read(){
  const raw=storage.getItem(storageKey);
  if(raw===null)return blank();
  if(new TextEncoder().encode(raw).length>MAX_BYTES)throw invalid();
  let s;try{s=JSON.parse(raw)}catch{throw invalid()}
  if(!validPolicy(s)||!s.drafts.every(validDraft)||new Set(s.drafts.map(d=>d.job)).size!==s.drafts.length)throw invalid();
  return s;
 }
 function write(s){
  if(size(s)>MAX_BYTES||s.drafts.length>MAX_DRAFTS)throw invalid();
  storage.setItem(storageKey,JSON.stringify(s));
 }
 function locked(fn){
  if(typeof withLock!=="function")throw invalid();
  return withLock(fn);
 }
 function safeSummary(){
  try{const s=read(),drafts=liveDrafts(s,now());return {available:true,enabled:s.enabled,scopes:[...s.scopes],
   count:drafts.length,relations:drafts.reduce((n,d)=>n+d.relations.length,0),bytes:size(s),error:lastError,
   drafts:drafts.map(d=>({job:d.job,origin:d.origin,relations:d.relations.length,saved_at:d.saved_at}))}}
  catch{return {available:false,enabled:false,scopes:[],count:0,relations:0,bytes:0,error:true,drafts:[]}}
 }
 async function policy(enabled,scopes){
  if(typeof enabled!=="boolean"||!Array.isArray(scopes)||scopes.some(s=>!SCOPES.includes(s))||
      new Set(scopes).size!==scopes.length||enabled&&!scopes.length)throw invalid();
  const next=SCOPES.filter(s=>scopes.includes(s));
  await locked(()=>{
   const s=read(),changed=JSON.stringify(next)!==JSON.stringify(s.scopes);
   // Changing the scope deletes existing drafts rather than silently reusing
   // or broadening prior capture. Pause with same scopes keeps them.
   write({...s,enabled,generation:newGeneration(),scopes:next,
    drafts:changed?[]:liveDrafts(s,now())});
   lastError=false;
  });
  return safeSummary();
 }
 async function erase(){
  await locked(()=>{
   // Explicit erase remains possible even if the private store is corrupt.
   // Do not preserve the previous scope/enable state or allow a previous
   // in-flight capture to observe a newly reused generation.
   storage.removeItem(storageKey);
   lastError=false;
  });
  return safeSummary();
 }
 async function removeProjects(ids){
  if(!Array.isArray(ids)||!ids.every(idOk)||!ids.length)return;
  try{await locked(()=>{
   const s=read(),kept=s.drafts.filter(d=>!ids.includes(d.job));
   if(kept.length!==s.drafts.length)write({...s,drafts:kept,generation:newGeneration()});
  })}catch{lastError=true}
 }
 async function capture({job,original,saved,previousRows,isCurrent}){
  // Invoked only after actual successful ordinary Save. Policy is checked
  // synchronously before projection; no backfill or adapter/network access.
  let initial;
  try{initial=read()}catch{lastError=true;return {status:"unavailable"}}
  if(!initial.enabled)return {status:"off"};
  if(saved?.status!=="ready"||!["editor","imported"].includes(saved.origin)||
     typeof isCurrent!=="function"||!isCurrent())return {status:"stale"};
  try{
   const snapshot=await createSnapshot({job,original,saved});
   const previous=await createSnapshot({job,original,saved:{...saved,rows:previousRows}});
   const currentDraft=draftFor(snapshot,compare(snapshot),saved.origin,initial.scopes,now());
   const previousDraft=draftFor(previous,compare(previous),saved.origin,initial.scopes,now());
   const fingerprints=d=>new Set((d?.relations||[]).flatMap(r=>Object.entries(r.payload).map(([scope,payload])=>JSON.stringify([scope,payload]))));
   if(!isCurrent())return {status:"stale"};
   return await locked(()=>{
    const s=read();
    // Same policy, same committed bytes, same bound source/job, still current.
    if(!s.enabled||s.generation!==initial.generation||
       JSON.stringify(s.scopes)!==JSON.stringify(initial.scopes)||!isCurrent())return {status:"stale"};
    const kept=liveDrafts(s,now()),prior=kept.find(d=>d.job===job.id);
    const priorIsPrevious=prior&&prior.source===previous.provenance.source_revision&&
      prior.revision===previous.provenance.edited_revision&&prior.track===previous.provenance.audio_track&&
      prior.retry_parent===previous.provenance.retry_parent_job_id&&prior.origin===saved.origin;
    // Suppress unchanged pre-opt-in corrections: only a changed scoped
    // relation or an already captured exact previous relation is included.
    const old=fingerprints(previousDraft),already=fingerprints(priorIsPrevious?prior:null);
    const relations=(currentDraft?.relations||[]).map(r=>({...r,payload:Object.fromEntries(
      Object.entries(r.payload).filter(([scope,payload])=>{
       const key=JSON.stringify([scope,payload]);return !old.has(key)||already.has(key)
      }))})).filter(r=>Object.keys(r.payload).length);
    const draft=relations.length?{...currentDraft,relations}:null;
    if(draft&&prior&&prior.source===draft.source&&prior.revision===draft.revision&&
       prior.track===draft.track&&prior.retry_parent===draft.retry_parent&&prior.origin===draft.origin&&JSON.stringify(prior.relations)===JSON.stringify(draft.relations))
      return {status:"duplicate"};
    if(!draft&&!prior)return {status:"unchanged"};
    // A new committed revision replaces this job's earlier unapproved draft;
    // undo to the immutable original removes it. Never touch F3 receipts.
    const next={...s,drafts:kept.filter(d=>d.job!==job.id)};
    if(draft)next.drafts.push(draft);
    write(next);
    // Ordinary saves do not acquire this lock. If another tab changes the
    // timeline during the local write, discard the just-written candidate.
    // Even a failed cleanup cannot make that stale revision match #101.
    if(!isCurrent()){
      write({...next,drafts:next.drafts.filter(d=>d.job!==job.id)});
      return {status:"stale"};
    }
    lastError=false;
    return {status:draft?"captured":"superseded"};
   });
  }catch{lastError=true;return {status:"unavailable"}}
 }
 function match(snapshot){
  try{
   const p=snapshot.provenance,origin=snapshot.unpaired_reasons?.includes("imported_timeline")?"imported":"editor";
   const d=liveDrafts(read(),now()).find(d=>d.job===p.job_id&&d.source===p.source_revision&&
    d.revision===p.edited_revision&&d.track===p.audio_track&&d.retry_parent===p.retry_parent_job_id&&d.origin===origin);
   // Only count/availability, never replay stored payload or infer a decision.
   return d?{relations:d.relations.length,origin:d.origin}:null;
  }catch{return null}
 }
 return Object.freeze({summary:safeSummary,policy,erase,removeProjects,capture,match,storageKey});
}
function browserController(workspace){
 if(!shaOk(workspace))throw invalid();
 let storage;try{storage=root.localStorage}catch{storage={getItem(){throw invalid()}}}
 const withLock=root.navigator?.locks?fn=>root.navigator.locks.request(LOCK+":"+workspace,fn):null;
 return create({storage,storageKey:KEY+":"+workspace,withLock,createSnapshot:root.StudioFeedbackSnapshot.createSnapshot,compare:root.StudioFeedbackDiff.compare});
}
function install({controller,button,labels,openReview}){
 const t=(en,vi)=>labels(vi,en),node=(tag,txt,cls)=>{const e=document.createElement(tag);if(txt!==undefined)e.textContent=txt;if(cls)e.className=cls;return e};
 const btn=(txt,fn,cls="quiet")=>{const e=node("button",txt,cls);e.type="button";e.onclick=fn;return e};
 let dialog=null;
 function refresh(){button.textContent=t("Local drafts","Bản nháp local")}
 button.onclick=()=>{
  if(dialog)return;
  const d=dialog=node("dialog",undefined,"feedback-review");d.setAttribute("aria-labelledby","draftTitle");
  const title=node("h2",t("Optional local correction drafts","Bản nháp sửa lỗi local tự nguyện"));title.id="draftTitle";
  const info=node("p",t("Off by default. Explicitly enable capture only for future successful changed Saves. Selected fields stay on this browser (up to 30 days, 64 projects, 4 MiB total); no media, cloud, confirmation or learning. Expired drafts are ignored and removed on the next draft write. Pause keeps drafts; changing scopes deletes old drafts; erase pauses and deletes all drafts, not timelines or receipts.",
    "Mặc định tắt. Chỉ bật thu thập cho các lần Lưu có thay đổi thành công sau đây. Trường đã chọn chỉ ở trình duyệt này (tối đa 30 ngày, 64 dự án, 4 MiB); không media, cloud, xác nhận hay huấn luyện. Bản nháp hết hạn bị bỏ qua và xóa khi ghi bản nháp tiếp theo. Tạm dừng giữ bản nháp; đổi phạm vi xóa bản nháp cũ; xóa sẽ tạm dừng và xóa bản nháp, không xóa timeline hay biên nhận."));
  const msg=node("p",undefined,"feedback-status");msg.setAttribute("role","status");
  const summary=controller.summary(),chosen=new Set(summary.scopes);
  const checks=SCOPES.map(scope=>{
   const input=node("input");input.type="checkbox";input.checked=chosen.has(scope);input.value=scope;
   const label=node("label");label.append(input,node("span",scope==="timing"?t("Timing and rests only (no lyrics)","Chỉ timing và nhịp nghỉ (không lời)"):t("Edited text and segmentation","Lời và cách chia âm đã sửa")));return {input,label}
  });
  const list=node("section"),controls=node("div",undefined,"feedback-actions");
  function close(){dialog=null;d.close();d.remove();button.focus()}
  d.oncancel=e=>{e.preventDefault();close()};
  async function change(fn){
   try{await fn();render()}catch{msg.textContent=t("Local draft storage unavailable; Save and export are unaffected.","Kho bản nháp local không khả dụng; lưu và xuất vẫn hoạt động.")}
  }
  const apply=btn(t("Enable / apply selected scopes","Bật / áp dụng phạm vi đã chọn"),()=>{
   const scope=checks.filter(c=>c.input.checked).map(c=>c.input.value);
   if(!scope.length){msg.textContent=t("Choose at least one scope.","Chọn ít nhất một phạm vi.");return}
   void change(()=>controller.policy(true,scope))
  },"primary");
  const pause=btn(t("Pause capture","Tạm dừng thu thập"),()=>void change(()=>controller.policy(false,controller.summary().scopes)));
  const erase=btn(t("Erase all drafts","Xóa toàn bộ bản nháp"),()=>{
   if(d.querySelector("#confirmDraftErase"))return;
   const confirm=btn(t("Confirm erase and pause","Xác nhận xóa và tạm dừng"),()=>void change(async()=>{await controller.erase();checks.forEach(c=>c.input.checked=false);confirm.remove()}),"danger quiet");
   confirm.id="confirmDraftErase";controls.insertBefore(confirm,erase);
  },"danger quiet");
  const closeButton=btn(t("Close","Đóng"),close);
  controls.append(apply,pause,erase,closeButton);d.append(title,info,...checks.map(c=>c.label),msg,list,controls);
  function render(){
   const s=controller.summary();pause.disabled=!s.enabled;
   msg.textContent=(s.enabled?t("Capture enabled.","Đã bật thu thập."):t("Capture paused/off.","Thu thập đã tạm dừng/tắt."))+" "+
     t("Draft projects: ","Dự án có bản nháp: ")+s.count+" · "+t("Review groups: ","Nhóm xem lại: ")+s.relations+" · "+t("Storage: ","Dung lượng: ")+Math.ceil(s.bytes/1024)+"/4096 KiB"+
     (s.error?" · "+t("Storage unavailable; Save/export unaffected.","Kho bản nháp không khả dụng; không ảnh hưởng lưu/xuất."):"");
   list.replaceChildren();
   for(const draft of s.drafts){
    const row=node("div",undefined,"feedback-receipt");
    row.append(node("span",draft.job.slice(0,12)+" · "+(draft.origin==="imported"?t("Imported reference","ASS nhập"):t("Manual editor","Chỉnh sửa thủ công"))+" · "+draft.relations),
      btn(t("Open project for explicit review","Mở dự án để xem xét"),()=>{close();void openReview(draft.job)}));
    list.append(row);
   }
  }
  document.body.append(d);render();d.showModal();
 };
 refresh();
 return Object.freeze({refresh});
}
const api=Object.freeze({KEY,MAX_BYTES,MAX_DRAFT_BYTES,TTL,create,browserController,install,draftFor});
if(typeof module==="object"&&module.exports)module.exports=api;else root.StudioFeedbackDrafts=api;
})(globalThis);
