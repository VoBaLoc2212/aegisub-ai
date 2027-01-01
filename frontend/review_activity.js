/* Optional, browser-local workflow activity. Never a feedback label. */
(function(root){
"use strict";
const KINDS=Object.freeze(["export","retry","regeneration","edited_save"]),LIMIT=200,MAX_BYTES=256*1024;
const MODELS=new Set(["timing-v2-default","timing-v2-default+manual-acoustic-fusion-1","timing-v2-default-fallback","timing-v2-custom"]);
const uuid=()=>root.crypto.randomUUID().replace(/-/g,"");
const idOk=x=>typeof x==="string"&&/^[0-9a-f]{32}$/.test(x);
const uuidOk=x=>idOk(x)&&/^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$/.test(x);
const exact=(x,keys)=>x&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join(",")===keys;
const countsOk=r=>MODELS.has(r.model_version)&&Number.isInteger(r.line_count)&&r.line_count>=1&&r.line_count<=30000&&Number.isInteger(r.check_count)&&r.check_count>=0&&r.check_count<=r.line_count;
const empty=()=>({version:1,enabled:false,epoch:null,links:[],records:[]});
function eligible(job){return idOk(job?.id)&&job.kind==="subtitles"&&job.status==="succeeded"&&job.params?.mode==="align_romaji"&&!job.params.operation&&!job.params.source_job_id&&!job.params.retry_job_id}
function project(job,result){
  if(!eligible(job)||!Array.isArray(result?.lines)||result.lines.length<1||result.lines.length>30000||!result.lines.every(x=>x&&typeof x==="object"))return null;
  let model_version="timing-v2-default";
  if(job.params.timing_model!=="timing-default")model_version="timing-v2-custom";
  else if(result.manual_fusion?.status==="applied"&&result.manual_fusion.version==="manual-acoustic-fusion-1")model_version+="+manual-acoustic-fusion-1";
  else if(["fallback","unavailable","incompatible","mixed"].includes(result.manual_fusion?.status))model_version+="-fallback";
  const out={model_version,line_count:result.lines.length,check_count:result.lines.filter(x=>x.review===true).length};
  return countsOk(out)?out:null;
}
function validate(s){
  if(!exact(s,"enabled,epoch,links,records,version")||s.version!==1||typeof s.enabled!=="boolean"||!uuidOk(s.epoch)||
    !Array.isArray(s.links)||!Array.isArray(s.records)||s.links.length!==s.records.length||s.links.length>LIMIT)throw Error("invalid_activity");
  const ids=new Set(),keys=new Set();
  for(const l of s.links){
    if(!exact(l,"job_id,project_key")||!idOk(l.job_id)||!uuidOk(l.project_key)||l.project_key===l.job_id||ids.has(l.job_id)||keys.has(l.project_key))throw Error("invalid_activity");
    ids.add(l.job_id);keys.add(l.project_key);
  }
  for(const r of s.records){
    if(!exact(r,"activity,check_count,line_count,model_version,project_key")||!keys.delete(r.project_key)||!countsOk(r)||
      !exact(r.activity,"edited_save,export,regeneration,retry")||KINDS.some(k=>r.activity[k]!==0&&r.activity[k]!==1)||!KINDS.some(k=>r.activity[k]))throw Error("invalid_activity");
  }
  if(keys.size)throw Error("invalid_activity");return s;
}
function prioritize(entries){
  // Input is the existing review/history order. Never mutate it.
  return entries.map((x,index)=>{
    const a=x.activity||{}, reasons=[];
    if(a.retry===1)reasons.push("retry");
    if(a.regeneration===1)reasons.push("regeneration");
    if(a.edited_save===1)reasons.push("edited_save");
    const score=3*(a.retry===1)+2*(a.regeneration===1)+2*(a.edited_save===1);
    return {index,score,reasons,abstain:score===0};
  }).sort((a,b)=>b.score-a.score||a.index-b.index);
}
function create({storage,storageKey,withLock,makeId=uuid}){
  const tokens=new WeakSet();
  function read(){const raw=storage.getItem(storageKey);if(raw===null)return empty();if(new TextEncoder().encode(raw).length>MAX_BYTES)throw Error("invalid_activity");return validate(JSON.parse(raw))}
  function write(s){validate(s);const raw=JSON.stringify(s);if(new TextEncoder().encode(raw).length>MAX_BYTES)throw Error("activity_capacity");storage.setItem(storageKey,raw)}
  async function locked(fn){if(!withLock)return {status:"unavailable"};try{return await withLock(fn)}catch{return {status:"unavailable"}}}
  function begin(job,result,kind){
    try{if(!KINDS.includes(kind)||!withLock)return null;const s=read();if(!s.enabled)return null;const p=project(job,result);if(!p)return null;
      const token=Object.freeze({epoch:s.epoch,job:job.id,kind,projection:Object.freeze(p)});tokens.add(token);return token
    }catch{return null}
  }
  async function complete(token){
    if(!token||!tokens.has(token))return {status:"ignored"};tokens.delete(token);
    return locked(()=>{
      const s=read();if(!s.enabled||s.epoch!==token.epoch)return {status:"ignored"};
      let link=s.links.find(x=>x.job_id===token.job),r=link&&s.records.find(x=>x.project_key===link.project_key);
      if(r?.activity[token.kind])return {status:"duplicate"};
      if(!r){
        if(s.records.length>=LIMIT)return {status:"capacity"};
        const project_key=makeId();if(!uuidOk(project_key))throw Error("invalid_key");
        link={job_id:token.job,project_key};r={project_key,...token.projection,activity:Object.fromEntries(KINDS.map(k=>[k,0]))};
        s.links.push(link);s.records.push(r);
      }
      r.activity[token.kind]=1;write(s);return {status:"recorded"};
    });
  }
  async function setEnabled(enabled){return locked(()=>{const s=read();if(typeof enabled!=="boolean")throw Error("invalid_policy");
    if(s.enabled===enabled)return {status:"unchanged"};s.enabled=enabled;s.epoch=makeId();write(s);return {status:"changed"}})}
  async function reset(){return locked(()=>{storage.removeItem(storageKey);return {status:"reset"}})}
  async function removeProjects(ids){return locked(()=>{const s=read();if(s.epoch===null||!Array.isArray(ids)||!ids.every(idOk)||!ids.length)return {status:"ignored"};
    const removed=new Set(s.links.filter(x=>ids.includes(x.job_id)).map(x=>x.project_key));
    // Revoke in-flight tokens even if no prior record existed for deleted job.
    s.epoch=makeId();s.links=s.links.filter(x=>!removed.has(x.project_key));s.records=s.records.filter(r=>!removed.has(r.project_key));write(s);return {status:"removed"}})}
  function summary(){
    try{const s=read();const counts=Object.fromEntries(KINDS.map(k=>[k,s.records.reduce((n,r)=>n+r.activity[k],0)]));
      return {enabled:s.enabled,count:s.records.length,counts,error:false}
    }catch{return {enabled:false,count:0,counts:Object.fromEntries(KINDS.map(k=>[k,0])),error:true}}
  }
  function suggestions(jobs){
    try{const s=read(),eligibleJobs=jobs.filter(eligible),entries=eligibleJobs.map(j=>{
      const key=s.links.find(x=>x.job_id===j.id)?.project_key,r=s.records.find(x=>x.project_key===key);
      return {job:j.id,activity:r?.activity,check_count:r?.check_count||0};
    });
      return prioritize(entries).map(x=>({...x,job:entries[x.index].job,check_count:entries[x.index].check_count,activity:entries[x.index].activity?{...entries[x.index].activity}:null}))
    }catch{return []}
  }
  return Object.freeze({begin,complete,setEnabled,reset,removeProjects,summary,suggestions,storageKey});
}
function browserController(workspace){
  if(typeof workspace!=="string"||!/^[a-f0-9]{64}$/.test(workspace))throw Error("activity_unavailable");
  return create({storage:root.localStorage,storageKey:"studio.review-activity.v1:"+workspace,
    withLock:root.navigator?.locks?fn=>root.navigator.locks.request("studio.review-activity.v1:"+workspace,fn):null});
}
function install({controller,button,labels,jobs,openReview,confirm}){
  const t=(en,vi)=>labels(vi,en),node=(tag,txt,cls)=>{const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;if(cls)n.className=cls;return n};
  let dialog=null;function refresh(){button.textContent=t("Review priority","Ưu tiên xem lại")}
  function btn(txt,fn,cls="quiet"){const b=node("button",txt,cls);b.type="button";b.onclick=fn;return b}
  button.onclick=()=>{
    if(dialog)return;
    const d=dialog=node("dialog",undefined,"feedback-review");d.setAttribute("aria-labelledby","activityTitle");
    const title=node("h2",t("Optional local review priority","Ưu tiên xem lại local tự nguyện"));title.id="activityTitle";
    const msg=node("p",undefined,"feedback-status");msg.setAttribute("role","status");
    const list=node("section"),actions=node("div",undefined,"feedback-actions");
    const reason={export:t("Export dispatch","Xuất tệp"),retry:t("Successful CHECK retry","Thử lại CHECK thành công"),
      regeneration:t("Applied regeneration","Áp dụng tạo lại"),edited_save:t("Changed saved edit","Lưu bản sửa có thay đổi")};
    function close(){dialog=null;d.close();d.remove();button.focus()}
    d.oncancel=e=>{e.preventDefault();close()};
    async function change(fn){for(const b of actions.querySelectorAll("button"))b.disabled=true;
      try{const result=await fn();render(result.status==="unavailable")}finally{for(const b of actions.querySelectorAll("button"))b.disabled=false}}
    const toggle=btn("",async()=>{const enabled=controller.summary().enabled;
      if(!enabled&&!await confirm(t("Enable local activity indicators for future successful actions only? They never prove correctness or consent.","Bật chỉ báo hoạt động local cho các thao tác thành công từ nay? Không chứng minh đúng hay đồng ý đóng góp.")))return;
      await change(()=>controller.setEnabled(!enabled))},"primary");
    const erase=btn(t("Reset activity and disable","Xóa hoạt động và tắt"),async()=>{
      if(await confirm(t("Erase all local activity indicators? Saved timelines, drafts, statistics and feedback receipts remain.","Xóa mọi chỉ báo hoạt động local? Timeline, bản nháp, thống kê và biên nhận feedback được giữ."),{destructive:true}))await change(()=>controller.reset())
    },"danger quiet");
    function render(failed=false){
      const s=controller.summary();toggle.textContent=s.enabled?t("Pause activity","Tạm dừng hoạt động"):t("Enable activity","Bật hoạt động");
      msg.textContent=(s.enabled?t("Enabled.","Đã bật."):t("Off / paused.","Đã tắt / tạm dừng."))+" "+s.count+"/200 · "+KINDS.map(k=>reason[k]+": "+s.counts[k]).join(" · ")+(failed||s.error?t(" · Storage unavailable; normal work unaffected."," · Kho không khả dụng; không ảnh hưởng thao tác thường."):"");
      list.replaceChildren(node("h3",t("Suggested projects (loaded history only)","Dự án gợi ý (lịch sử đã tải)")));
      const suggestions=controller.suggestions(jobs()),ranked=suggestions.filter(r=>!r.abstain).slice(0,20);
      if(!ranked.length)list.append(node("p",t("Abstain: no actionable evidence. Existing review order is unchanged.","Không đủ căn cứ: giữ nguyên thứ tự xem lại hiện tại.")));
      for(const r of ranked){
        const row=node("div",undefined,"feedback-receipt");
        row.append(node("span",t("Project","Dự án")+" "+r.job.slice(0,10)+" · "+r.reasons.map(k=>reason[k]).join(" · ")),
          btn(t("Open explicit review","Mở xem lại rõ ràng"),()=>{close();void openReview(r.job)}));list.append(row);
      }
      const captured=suggestions.filter(r=>r.activity).sort((a,b)=>a.index-b.index);
      if(captured.length){
        list.append(node("h3",t("Recorded indicators (not decisions)","Chỉ báo đã ghi (không phải quyết định)")));
        for(const r of captured)list.append(node("p",t("Project","Dự án")+" "+r.job.slice(0,10)+" · "+
          KINDS.map(k=>reason[k]+": "+r.activity[k]).join(" · ")+(r.abstain?t(" · Abstain"," · Không đủ căn cứ"):"")));
      }
    }
    actions.append(toggle,erase,btn(t("Close","Đóng"),close));
    d.append(title,node("p",t("Off by default, independent of drafts and Generate statistics. Only one successful event of each kind per eligible job; no lyrics, filenames, media, keystrokes, uploads, feedback labels or learning. Export alone is not a suggestion. Pausing keeps counts; reset clears them.","Mặc định tắt, độc lập bản nháp và thống kê Generate. Mỗi loại chỉ ghi một lần thành công mỗi dự án hợp lệ; không lời, tên tệp, media, phím bấm, tải lên, nhãn hay học. Chỉ xuất tệp không tạo gợi ý. Tạm dừng giữ số đếm; xóa sẽ đặt lại.")),msg,list,actions);
    document.body.append(d);render();d.showModal();
  };
  refresh();return {refresh};
}
const api=Object.freeze({KINDS,LIMIT,eligible,project,prioritize,create,browserController,install});
if(typeof module==="object"&&module.exports)module.exports=api;else root.StudioReviewActivity=api;
})(globalThis);
