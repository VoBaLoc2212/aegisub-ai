/* Explicit local correction review. No work is initiated until a user opens it. */
(function(root){
"use strict";
const scopes=["statistics","timing","text"];
const uuid=()=>root.crypto.randomUUID().replace(/-/g,"");
function eventFor(snapshot,projection,selected,makeId=uuid,now=()=>new Date().toISOString()){
  const at=now();
  return {schema_version:1,event_id:makeId(),idempotency_key:makeId(),parent_event_ids:[],
    supersedes_event_id:null,created_at:at,provenance:snapshot.provenance,...projection,
    consent:{version:1,destination:"local_only",scopes:[...selected],purposes:["local_review"],
      granted_at:at,withdrawn_at:null,rights_confirmed:false}};
}
function createQueue({review,diff,request,makeId=uuid,now}){
  // In-memory only; scoped by immutable job id; never store payload in localStorage.
  const pending=new Map();
  const key=(id)=>"/jobs/"+id+"/feedback";
  const getPending=id=>[...pending.values()].filter(p=>p.job===id);
  async function receipts(id){let offset=0,head=null,items=[];
    for(;;){const page=await request(key(id)+"?limit=100&offset="+offset);
      if(!offset)head=page.current_edited_revision;
      else if(head!==page.current_edited_revision)throw Error("stale_receipts");
      items.push(...page.items); if(page.items.length<100){for(const r of items)pending.delete(r.event_id);return {head,items}}offset+=100;}
  }
  async function write(p,head){
    const headers={"Content-Type":"application/json"};
    if(head)headers["X-Feedback-Previous-Revision"]=head;
    p.state="pending";
    try{const receipt=await request(key(p.job),{method:"POST",headers,body:p.body});
      pending.delete(p.event.event_id);return {receipt};
    }catch(err){
      p.state=err.status?"failed":"pending";
      p.status=err.status||null;return {pending:p};
    }
  }
  async function send(snapshot,comparison,selections,observedHead,update=()=>{}){
    const results=[];let head=observedHead;
    // Build every projection before performing the first irreversible write.
    const prepared=selections.map(s=>({s,projection:diff.projectRelation(comparison,s.id,s.scopes,s.decision)}));
    for(const {s,projection} of prepared){
      try{await review.check(snapshot)}catch{results.push({id:s.id,stale:true});break}
      const event=eventFor(snapshot,projection,s.scopes,makeId,now);
      const p={job:snapshot.provenance.job_id,revision:snapshot.review_revision,head,event,body:JSON.stringify(event),relation:s.id};
      pending.set(event.event_id,p);
      const result={id:s.id,...await write(p,head)};
      results.push(result);update(result);
      if(!result.receipt)break;
      head=snapshot.provenance.edited_revision;
    }
    return results;
  }
  async function usage(id){return request("/jobs/"+id+"/feedback-usage")}
  async function lookup(id,eventId){
    const receipt=await request(key(id)+"/"+eventId);
    pending.delete(eventId);return receipt;
  }
  async function retry(snapshot,eventId){
    const p=pending.get(eventId);
    if(!p||p.job!==snapshot?.provenance.job_id||p.revision!==snapshot.review_revision)throw Error("stale_review");
    await review.check(snapshot);
    // Exact original identity, body and CAS header; never rebase consent.
    return write(p,p.head);
  }
  async function withdraw(id,eventId){
    const receipt=await request(key(id)+"/"+eventId+"/withdraw",{method:"POST"});
    pending.delete(eventId);return receipt;
  }
  return Object.freeze({receipts,send,lookup,retry,withdraw,getPending,usage});
}
function install({review,diff,request,context,button,labels,draftMatch}){
  const queue=createQueue({review,diff,request});
  const t=(en,vi)=>labels(vi,en);
  const node=(tag,txt,cls)=>{const e=document.createElement(tag);if(txt!==undefined)e.textContent=txt;if(cls)e.className=cls;return e};
  const btn=(txt,fn,cls="quiet")=>{const b=node("button",txt,cls);b.type="button";b.onclick=fn;return b};
  const title=()=>t("Review corrections","Xem xét bản sửa");
  const decisions={corrected_text:["Corrected text","Sửa lời"],corrected_timing:["Corrected timing","Sửa timing"],intentional_style:["Personal style","Phong cách cá nhân"],confirmed_unchanged:["Confirmed unchanged","Xác nhận không đổi"],uncertain:["Uncertain","Không chắc"],skip:["Skip","Bỏ qua"]};
  const scopeNames={statistics:["Statistics","Thống kê"],timing:["Timing","Timing"],text:["Text","Lời"]};
  const label=(table,k)=>table[k]?t(...table[k]):k;
  let active=null;
  button.textContent=title();
  button.onclick=async()=>{
    if(active)return;
    const ctx=context();if(!ctx.id)return;ctx.pause?.();
    const a={job:ctx.id,dialog:node("dialog",undefined,"feedback-review"),stale:false,busy:false,rows:[],receipts:new Map()};
    active=a;
    const d=a.dialog;d.setAttribute("aria-labelledby","feedbackTitle");
    const h=node("h2",title());h.id="feedbackTitle";
    const note=node("p",t("Optional, private local review. Saving or EDITED does not approve any contribution. No media upload. Training is not enabled.","Xem xét riêng tư, tự nguyện, chỉ trên máy này. Lưu hoặc EDITED không đồng nghĩa đồng ý đóng góp. Không tải media lên. Chưa bật huấn luyện."));
    const msg=node("p",t("Loading saved comparison…","Đang tải bản so sánh đã lưu…"),"feedback-status");msg.setAttribute("role","status");
    const content=node("div");const receiptBox=node("section");const controls=node("div",undefined,"feedback-actions");
    const draftBox=node("p",undefined,"feedback-draft-match");draftBox.hidden=true;
    const usageBox=node("p",undefined,"feedback-status");usageBox.setAttribute("role","status");
    async function refreshUsage(){
      try{
        const u=await queue.usage(a.job),fmt=n=>Number.isFinite(n)?(n/1048576).toFixed(2)+" MiB":"—";
        if(active!==a||!u?.queue||!u?.limits)return;
        usageBox.textContent=t("Feedback storage (charged / budget): ","Dung lượng feedback (đã tính / giới hạn): ")+
          fmt(u.queue.charged_bytes)+" / "+fmt(u.limits.queue_bytes)+" · "+
          t("Project: ","Dự án: ")+fmt(u.project.charged_bytes)+" / "+fmt(u.limits.project_bytes)+" · "+
          t("Browser timeline: ","Timeline trình duyệt: ")+fmt(ctx.timelineBytes?.(a.job))+" · "+
          t("Managed files: ","File feedback: ")+fmt(u.managed_files.logical_bytes)+" · "+
          t("Eligible abandoned files (project): ","File bỏ dở có thể dọn (dự án): ")+fmt(u.managed_files.reclaimable_bytes)+
          (u.collection_blocked?" · "+t("Collection paused; saving and exporting remain available.","Tạm ngừng thu thập; vẫn có thể lưu và xuất."):"");
      }catch{/* Usage is optional and never blocks review/save/export. */}
    }
    const approval=node("section",undefined,"feedback-approval");approval.hidden=true;
    const prepare=btn(t("Preview approved fields","Xem các trường sẽ gửi"),showApproval);prepare.disabled=true;
    const closeButton=btn(t("Close","Đóng"),close);
    controls.append(prepare,closeButton);d.append(h,note,msg,usageBox,draftBox,content,approval,receiptBox,controls);
    document.body.append(d);d.showModal();void refreshUsage();
    let player,timer,url,unsubscribe;
    function stop(){if(timer)clearInterval(timer);timer=null;player?.pause()}
    function close(){if(a.busy)return;stop();if(player){player.removeAttribute("src");player.load()}if(url)URL.revokeObjectURL(url);
      unsubscribe?.();active=null;review.invalidate("review_closed");d.close();d.remove();button.focus()}
    d.oncancel=e=>{e.preventDefault();close()};
    function invalidate(){a.stale=true;stop();prepare.disabled=true;approval.hidden=true;content.querySelectorAll("input,select,button").forEach(e=>e.disabled=true);
      msg.textContent=t("Saved data changed. Close and reopen before submitting. Existing receipts are unaffected.","Dữ liệu đã lưu thay đổi. Đóng và mở lại trước khi gửi. Biên nhận cũ không bị ảnh hưởng.")}
    unsubscribe=review.onInvalidate(invalidate);
    function audition(rows){
      stop();if(!player||!Number.isFinite(player.duration)||!rows.length)return;
      const start=rows[0].start_cs/100,end=Math.min(rows.at(-1).end_cs/100,player.duration);
      if(start>=end)return;
      player.currentTime=start;player.play().catch(()=>stop());
      timer=setInterval(()=>{if(!player.seeking&&(player.currentTime>=end||player.ended)){stop();player.currentTime=end}},25);
    }
    if(ctx.file){player=node("audio");player.preload="metadata";player.hidden=true;d.append(player);url=URL.createObjectURL(new Blob([ctx.file],{type:"application/octet-stream"}));player.src=url;player.load();player.addEventListener("ended",stop);}
    else content.append(node("p",t("No media attached; review is still available without audition.","Chưa gắn media; vẫn có thể xem xét mà không nghe."),"muted"));
    // No text from unselected relations is passed to the request functions.
    function side(rows,statuses,name){
      const box=node("section",undefined,"feedback-side");box.append(node("h4",name));
      rows.forEach((r,i)=>{
        const line=node("p",r.text);line.dir="auto";box.append(line,node("small",r.start_cs*10+" – "+r.end_cs*10+" ms"));
        if(statuses[i])box.append(node("p",(statuses[i].status||"")+" "+(statuses[i].reason_codes||[]).join(" · "),"muted"));
        const units=node("div",undefined,"feedback-units");
        r.units.forEach(u=>units.append(node("span",(u.rest?t("[rest]","[nghỉ]"):u.text)+" · "+u.start_cs*10+"–"+u.end_cs*10+" ms")));
        box.append(units);
      });
      if(rows.length&&player){const play=btn(t("Audition","Nghe"),()=>audition(rows));play.disabled=!Number.isFinite(player.duration);player.addEventListener("loadedmetadata",()=>{play.disabled=a.stale||a.busy||!Number.isFinite(player.duration)});player.addEventListener("error",()=>{play.disabled=true});box.append(play)}
      return box;
    }
    const signed=n=>(n>0?"+":"")+n*10+" ms";
    function addRelation(r){
      const card=node("article",undefined,"feedback-relation");
      const hdr=node("h3",r.id+" · "+r.operation+" · "+t("Source","Gốc")+" "+r.source_indices.map(i=>i+1).join(",")+" / "+t("Edited","Đã sửa")+" "+r.edited_indices.map(i=>i+1).join(","));
      const compare=node("div",undefined,"feedback-compare");compare.append(side(r.before,r.before_status,t("AI source","AI gốc")),side(r.after,r.after_status,t("Saved edit","Bản lưu")));
      const delta=r.deltas.envelope;
      const changes=node("p",r.changes.join(" · ")+(delta?" | Start "+signed(delta.start_cs)+" / End "+signed(delta.end_cs)+" / Duration "+signed(delta.duration_cs):""));
      const detail=node("details");detail.append(node("summary",t("Unit deltas","Thay đổi đơn vị")));
      if(r.deltas.units)for(const u of r.deltas.units)if(u.start_cs||u.end_cs||u.duration_cs)detail.append(node("p","#"+(u.index+1)+" "+signed(u.start_cs)+" / "+signed(u.end_cs)+" / "+signed(u.duration_cs)));
      // No label matching is manufactured for resegmentation.
      if(!r.deltas.units)detail.append(node("p",t("Unit labels changed; inspect before and after.","Đơn vị đã thay đổi; xem bản gốc và bản sửa.")));
      const options=node("div",undefined,"feedback-options");
      const include=node("input");include.type="checkbox";include.disabled=r.ambiguous||queue.getPending(a.job).some(p=>p.revision===a.snapshot.review_revision&&p.relation===r.id)||!r.decisions.some(x=>!["skip","uncertain"].includes(x));
      const incl=node("label");incl.append(include,node("span",t("Select this relation","Chọn nhóm này")));
      const choose=node("select");choose.setAttribute("aria-label",t("Decision","Quyết định"));
      for(const k of ["",...r.decisions]){const o=node("option",k?label(decisions,k):t("Choose a decision","Chọn quyết định"));o.value=k;choose.append(o)}
      const checks={};options.append(incl,choose);
      for(const k of scopes){const c=node("input");c.type="checkbox";c.disabled=!r.scope_availability[k];checks[k]=c;
        const l=node("label");l.append(c,node("span",label(scopeNames,k)));options.append(l)}
      function changed(){approval.hidden=true;prepare.disabled=a.stale||a.busy||!a.rows.some(x=>x.include.checked);choose.disabled=!include.checked;for(const k of scopes)checks[k].disabled=!include.checked||!r.scope_availability[k]}
      include.onchange=choose.onchange=changed;for(const c of Object.values(checks))c.onchange=changed;
      card.append(hdr,compare,changes,detail,options);if(r.ambiguous||r.operation==="status_only")card.append(node("p",t("Not eligible for submission.","Không đủ điều kiện gửi."),"muted"));
      content.append(card);a.rows.push({r,include,choose,checks});changed();
    }
    function selected(){return a.rows.filter(x=>x.include.checked&&!["skip","uncertain"].includes(x.choose.value)).map(x=>({id:x.r.id,decision:x.choose.value,scopes:scopes.filter(k=>x.checks[k].checked)}))}
    function showApproval(){
      if(a.stale||a.busy)return;approval.replaceChildren();const selections=selected();
      if(!selections.length){msg.textContent=t("Select an eligible relation and explicit decision.","Chọn nhóm đủ điều kiện và quyết định rõ ràng.");return}
      try{
        approval.append(node("h3",t("Confirm local contribution","Xác nhận đóng góp local")));
        for(const s of selections){
          const projected=diff.projectRelation(a.diff,s.id,s.scopes,s.decision);
          const p=node("pre",JSON.stringify(projected,null,2));p.dir="ltr";approval.append(node("b",s.id),p)
        }
      }catch{approval.hidden=true;msg.textContent=t("Choose an applicable decision and at least one valid scope per selected item.","Chọn quyết định phù hợp và ít nhất một phạm vi hợp lệ cho mỗi mục.");return}
      approval.append(node("p",t("Only the displayed fields will be recorded with opaque job/revision provenance, local-only consent, and event metadata. This is not training consent.","Chỉ các trường hiển thị sẽ được ghi cùng mã công việc/phiên bản, đồng ý local và metadata sự kiện. Đây không phải đồng ý huấn luyện.")));
      const consent=node("input");consent.type="checkbox";const l=node("label");l.append(consent,node("span",t("I approve these exact fields for local review.","Tôi đồng ý các trường này để xem xét local.")));
      const confirm=btn(t("Confirm & record locally","Xác nhận và ghi local"),async()=>{if(!consent.checked||a.stale||a.busy)return;
        await locked(async()=>{
          const results=await queue.send(a.snapshot,a.diff,selections,a.head,r=>{if(r.receipt)a.receipts.set(r.receipt.event_id,r.receipt)});
          const count=results.filter(r=>r.receipt).length;
          if(count)a.head=a.snapshot.provenance.edited_revision;
          approval.hidden=true;
          for(const r of results){if(r.receipt){const row=a.rows.find(x=>x.r.id===r.id);row.include.checked=false;row.include.disabled=true}}
          msg.textContent=t("Confirmed "+count+"/"+selections.length+". Unsent items were not recorded. Check receipts below; reopen to approve another batch.","Đã xác nhận "+count+"/"+selections.length+". Các mục chưa gửi không được ghi. Xem biên nhận bên dưới; mở lại để duyệt lượt khác.");
          if(results.some(r=>r.pending?.status===507)){
            msg.textContent=t("Feedback storage is full. Recorded "+count+"/"+selections.length+". Saving and exporting are unaffected; review again after freeing capacity.","Dung lượng feedback đã đầy. Đã ghi "+count+"/"+selections.length+". Vẫn có thể lưu và xuất; xem lại khi có dung lượng.");
          }
          if(results.some(r=>r.stale||r.pending?.status===409))invalidate();
        });
      },"primary");confirm.disabled=true;consent.onchange=()=>confirm.disabled=!consent.checked;
      approval.append(l,confirm);approval.hidden=false;approval.scrollIntoView({block:"nearest"});
    }
    async function locked(fn){
      if(a.busy)return;a.busy=true;closeButton.disabled=true;prepare.disabled=true;
      content.querySelectorAll("input,select,button").forEach(e=>e.disabled=true);
      approval.querySelectorAll("button,input").forEach(e=>e.disabled=true);
      receiptBox.querySelectorAll("button").forEach(e=>e.disabled=true);
      try{await fn()}catch{msg.textContent=t("Local review request failed. No automatic retries; inspect receipts.","Yêu cầu local thất bại. Không tự thử lại; kiểm tra biên nhận.")}
      finally{a.busy=false;closeButton.disabled=false;renderReceipts();void refreshUsage();
        // Reopening is required for another consent batch after any attempt.
        if(!a.stale){content.querySelectorAll("button").forEach(e=>e.disabled=false);prepare.disabled=true;}
      }
    }
    function renderReceipts(){
      receiptBox.replaceChildren(node("h3",t("Local receipts","Biên nhận local")+" · "+a.job.slice(0,12)));
      for(const r of a.receipts.values()){
        const line=node("div",undefined,"feedback-receipt");line.append(node("span",r.event_id+" · "+r.state+" · "+(r.scopes||[]).join(", ")));
        if(r.active)line.append(btn(t("Withdraw","Rút lại"),()=>{line.append(btn(t("Confirm withdrawal","Xác nhận rút lại"),()=>locked(async()=>{const result=await queue.withdraw(a.job,r.event_id);a.receipts.set(result.event_id,result)}),"danger quiet"))}));
        receiptBox.append(line);
      }
      for(const p of queue.getPending(a.job)){
        const line=node("div",undefined,"feedback-receipt");line.append(node("span",p.event.event_id+" · "+p.state+(p.status?" (HTTP "+p.status+")":"")));
        line.append(btn(t("Look up receipt","Tra biên nhận"),()=>locked(async()=>{const r=await queue.lookup(a.job,p.event.event_id);a.receipts.set(r.event_id,r)})));
        if(!a.stale&&a.snapshot?.review_revision===p.revision)line.append(btn(t("Retry exact approved event","Thử lại đúng sự kiện đã duyệt"),()=>locked(async()=>{const result=await queue.retry(a.snapshot,p.event.event_id);if(result.receipt)a.receipts.set(result.receipt.event_id,result.receipt)})));
        receiptBox.append(line);
      }
    }
    try{
      a.snapshot=await review.begin();
      if(active!==a)return;
      a.diff=diff.compare(a.snapshot);
      const draft=draftMatch?.(a.snapshot);
      if(draft){draftBox.hidden=false;draftBox.textContent=t("Current local draft: ","Bản nháp local hiện tại: ")+draft.relations+
        t(" groups. Review the current verified comparison below; nothing is preselected or confirmed."," nhóm. Xem bản so sánh đã xác minh bên dưới; không mục nào được chọn hay xác nhận sẵn.")}
      const listed=await queue.receipts(a.job);
      if(active!==a)return;
      a.head=listed.head;for(const r of listed.items)a.receipts.set(r.event_id,r);
      if(!a.stale){for(const r of a.diff.relations)addRelation(r);msg.textContent=t("Choose individual rows or groups. All scopes start unchecked.","Chọn từng câu hoặc nhóm. Mọi phạm vi mặc định bỏ chọn.")}
    }catch{
      if(active===a){msg.textContent=t("Saved comparison unavailable. Reopen the project and review again.","Không thể so sánh bản lưu. Mở lại dự án và xem lại.");
        try{const listed=await queue.receipts(a.job);for(const r of listed.items)a.receipts.set(r.event_id,r)}catch{/* unavailable */}}
    }
    if(active===a)renderReceipts();
  };
  return Object.freeze({refresh(){button.textContent=title();button.hidden=!context().available}});
}
const api=Object.freeze({eventFor,createQueue,install});
if(typeof module==="object"&&module.exports)module.exports=api;else root.StudioFeedbackUI=api;
})(globalThis);
