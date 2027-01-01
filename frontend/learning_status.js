/* CL13 aggregate local status. Opening is read-only and never calls the server. */
(function(root){
"use strict";
const num=x=>Number.isSafeInteger(x)&&x>=0;
const flag=x=>typeof x==="boolean";
const keys=(o,k)=>!!o&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).sort().join(",")===k.slice().sort().join(",");
const states=["pending","confirmed-local","queued","acknowledged","quarantined","withdrawn","deleted"];
const scopes=["statistics","timing","text"];
const decisions=["corrected_timing","corrected_text","confirmed_unchanged","intentional_style"];
const activities=["export","retry","regeneration","edited_save"];
function read(fn){try{return fn?.()??null}catch{return null}}
function numbers(obj,fields){if(!keys(obj,fields)||!fields.every(k=>num(obj[k])))return null;return Object.fromEntries(fields.map(k=>[k,obj[k]]))}
function draftSummary(s){
  if(!s?.available||s.error||!flag(s.enabled)||!Array.isArray(s.scopes)||!s.scopes.every(x=>["timing","text"].includes(x))||
     new Set(s.scopes).size!==s.scopes.length||!Array.isArray(s.drafts)||!num(s.count)||s.count!==s.drafts.length||s.count>64||
     !num(s.bytes)||!num(s.relations))return null;
  const seen=new Set();let imported=0,relations=0;
  for(const d of s.drafts){if(!d||typeof d.job!=="string"||!/^[a-f0-9]{32}$/.test(d.job)||seen.has(d.job)||
       !["editor","imported"].includes(d.origin)||!num(d.relations)||!d.relations)return null;
    seen.add(d.job);if(d.origin==="imported")imported++;relations+=d.relations}
  if(relations!==s.relations)return null;
  return {enabled:s.enabled,scopes:s.scopes.slice(),revisions:s.count,imported,relations,bytes:s.bytes};
}
function activitySummary(s){
  const counts=numbers(s?.counts,activities);
  if(!s||s.error||!counts||!flag(s.enabled)||!num(s.count)||s.count>200||activities.some(k=>counts[k]>s.count))return null;
  return {enabled:s.enabled,projects:s.count,counts};
}
function personalSummary(s){
  if(!s||!flag(s.enabled)||!flag(s.ready)||!num(s.support)||s.support>256||!num(s.groups)||s.groups>s.support)return null;
  return {enabled:s.enabled,examples:s.support,groups:s.groups,ready:s.ready};
}
function historySummary(h){
  if(!keys(h,["enabled","projects","pending_projects","project_limit","lines","check_lines"])||!flag(h.enabled)||
    !["projects","pending_projects","project_limit","lines","check_lines"].every(k=>num(h[k]))||
    h.projects+h.pending_projects>h.project_limit||h.check_lines>h.lines)return null;
  return {enabled:h.enabled,projects:h.projects,pending:h.pending_projects,lines:h.lines,checks:h.check_lines,limit:h.project_limit};
}
function queueSummary(q){
  if(!keys(q,["states","active_local_records","active_local_revisions","superseded_records","active_decisions","active_scopes","usage"]))return null;
  const st=numbers(q.states,states),dec=numbers(q.active_decisions,decisions),n=q.active_local_records,r=q.active_local_revisions,s=q.superseded_records;
  if(!st||!dec||![n,r,s].every(num)||r>n||n+s!==st["confirmed-local"]||Object.values(dec).reduce((a,b)=>a+b,0)!==n||
    !keys(q.active_scopes,scopes)||!keys(q.usage,["records","charged_bytes","budget"])||!num(q.usage.records)||!num(q.usage.charged_bytes)||
    q.usage.records!==Object.values(st).reduce((a,b)=>a+b,0))return null;
  const scope={};for(const k of scopes){const v=numbers(q.active_scopes[k],["records","revisions"]);
    if(!v||v.records>n||v.revisions>r||v.revisions>v.records)return null;scope[k]=v}
  const budget=q.usage.budget===null?null:numbers(q.usage.budget,["queue_bytes","queue_records"]);
  if(q.usage.budget!==null&&!budget)return null;
  return {states:st,active:n,revisions:r,superseded:s,decisions:dec,scope,usage:{records:q.usage.records,charged_bytes:q.usage.charged_bytes,budget}};
}
function summarize(readers,remote=null){
  const valid=remote?.schema==="cl13-local-status-v1";
  // Never reflect arbitrary returned strings, paths, raw identifiers, receipt
  // tokens, body text, or synthetic research counts. Actual producer status is
  // unavailable until independently attested real evidence is implemented.
  return {drafts:draftSummary(read(readers.drafts)),activity:activitySummary(read(readers.activity)),
    personal:personalSummary(read(readers.personal)),history:valid?historySummary(remote.history):null,
    queue:valid?queueSummary(remote.queue):null,admission:null,community:null,verifiedReferences:null,
    trained:null,released:null,proposal:null};
}
function view(s,t){
  const unknown=t("Không khả dụng / chưa tải","Unavailable / not loaded");
  const yn=v=>v?t("Bật","On"):t("Tắt / tạm dừng","Off / paused");
  const mib=n=>(n/1048576).toFixed(2)+" MiB";
  const count=(n,vi,en)=>String(n)+" "+t(vi,en);
  const one=(x,fn)=>x?fn(x):unknown;
  const d=s.drafts,a=s.activity,p=s.personal,h=s.history,q=s.queue;
  return [
    {title:t("Bản nháp · trình duyệt này","Drafts · this browser"),rows:[
      [t("Thu thập nháp","Draft capture"),one(d,x=>yn(x.enabled))],
      [t("Nháp chưa duyệt","Unapproved drafts"),one(d,x=>count(x.revisions,"revision dự án hiện tại","current project revisions"))],
      [t("Nháp từ nhập ASS (chưa xác minh)","Imported ASS drafts (unverified)"),one(d,x=>count(x.imported,"revision nháp","draft revisions"))],
      [t("Nhóm sửa đã lưu nháp","Captured relation groups"),one(d,x=>count(x.relations,"nhóm","groups"))],
      [t("Phạm vi nháp","Draft scope"),one(d,x=>x.scopes.length?x.scopes.map(k=>k==="timing"?t("Timing","Timing"):t("Lời","Text")).join(", "):t("Không","None"))],
      [t("Dung lượng logic (gồm phần chờ dọn)","Logical draft storage (includes pending cleanup)"),one(d,x=>mib(x.bytes)+" / 4 MiB")]]},
    {title:t("Lịch sử · không phải nhãn học","History · not learning labels"),rows:[
      [t("Thống kê cục bộ máy chủ","Local server statistics"),one(h,x=>yn(x.enabled))],
      [t("Chỉ có thống kê","Count-only signals"),one(h,x=>count(x.projects,"dự án","projects")+" / "+x.limit+"; "+count(x.pending,"dự án đang chờ","pending projects"))],
      [t("Lời / CHECK thống kê","Line / CHECK counts"),one(h,x=>count(x.lines,"câu","lines")+" · "+count(x.checks,"câu CHECK","CHECK lines"))],
      [t("Chỉ báo trình duyệt","Browser activity indicators"),one(a,x=>yn(x.enabled)+"; "+count(x.projects,"dự án","projects"))],
      [t("Lưu sửa / thử lại / tạo lại / xuất","Edited Save / retry / regenerate / export"),one(a,x=>[x.counts.edited_save,x.counts.retry,x.counts.regeneration,x.counts.export].join(" / ")+" "+t("dự án có cờ (có thể trùng)","flagged projects (may overlap)"))]]},
    {title:t("Duyệt cục bộ · hàng đợi máy chủ","Local review · server queue"),rows:[
      [t("Đã duyệt cục bộ đang hiệu lực (không học)","Active local approvals (not learning)"),one(q,x=>count(x.active,"biên nhận","receipts")+" · "+count(x.revisions,"revision dự án riêng biệt","distinct project revisions"))],
      [t("Sửa timing / lời / không đổi / kiểu cá nhân","Timing / text / unchanged / personal style"),one(q,x=>decisions.map(k=>x.decisions[k]).join(" / ")+" "+t("biên nhận","receipts"))],
      ...scopes.map(k=>[t("Phạm vi: ","Scope: ")+(k==="statistics"?t("Thống kê","Statistics"):k==="timing"?"Timing":t("Lời","Text")),one(q,x=>count(x.scope[k].records,"biên nhận","receipts")+" · "+count(x.scope[k].revisions,"revision","revisions"))]),
      [t("Cách ly / rút lại / xóa","Quarantined / withdrawn / deleted"),one(q,x=>[x.states.quarantined,x.states.withdrawn,x.states.deleted].join(" / ")+" "+t("biên nhận","receipts"))],
      [t("Máy chủ đang chờ / bị thay thế","Server pending / superseded"),one(q,x=>[x.states.pending,x.superseded].join(" / ")+" "+t("biên nhận","receipts"))],
      [t("Gửi gián đoạn / chưa rõ biên nhận","Interrupted submission / uncertain receipt"),t("Mở Duyệt để tra biên nhận; không tự thử lại","Open Review to inspect receipts; no automatic retry")],
      [t("Dung lượng tính phí hàng đợi","Queue policy-charged storage"),one(q,x=>mib(x.usage.charged_bytes)+" / "+(x.usage.budget?mib(x.usage.budget.queue_bytes):unknown)+" · "+count(x.usage.records,"biên nhận gồm tombstone","receipts including tombstones"))]]},
    {title:t("Cá nhân · chỉ hiển thị","Personal · display only"),rows:[
      [t("Hồ sơ timing cá nhân","Personal display profile"),one(p,x=>yn(x.enabled)+"; "+count(x.examples,"ví dụ kiểu hiển thị","display examples")+" · "+count(x.groups,"nhóm dự án","project groups"))],
      [t("Trạng thái xem thử","Preview state"),one(p,x=>x.ready?t("Có tùy chọn hiển thị","Display preference ready"):t("Trung tính","Neutral"))]]},
    {title:t("Bằng chứng và phát hành","Evidence and release"),rows:[
      [t("Tham chiếu đã xác minh","Verified references"),unknown],
      [t("Ví dụ đủ điều kiện học (#105)","Admitted learning examples (#105)"),unknown],
      [t("Đóng góp cộng đồng","Community contributions"),unknown],
      [t("Đề xuất (#128)","Proposal (#128)"),unknown],
      [t("Đã huấn luyện / phát hành","Trained / released"),t("Chưa có biên nhận xác minh","No verified receipt")]]}
  ];
}
function install({button,labels,readers,request,actions,document=root.document}){
  const t=(vi,en)=>labels(vi,en),title=()=>t("Hoạt động học","Learning activity");
  const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
  const btn=(vi,en,fn)=>{const b=node("button",t(vi,en),"quiet");b.type="button";b.onclick=fn;return b};
  let active=null;
  function refresh(){button.textContent=title()}
  button.onclick=()=>{
    if(active)return;
    const d=node("dialog",undefined,"history-privacy-dialog learning-status-dialog");active=d;
    d.setAttribute("aria-labelledby","learningStatusTitle");d.setAttribute("aria-describedby","learningStatusNote");
    const h=node("h2",title());h.id="learningStatusTitle";
    const note=node("p",t("Lưu, Generate, CHECK và duyệt local không phải huấn luyện. Chỉ xem số đếm; không hiển thị tên, ID hoặc lời. Mở bảng không gọi máy chủ.","Save, Generate, CHECK and local review are not training. Aggregate counts only: no names, IDs or lyrics. Opening this panel makes no server request."));note.id="learningStatusNote";
    const info=node("p",t("Chưa tải số đếm máy chủ. Dữ liệu trình duyệt là trạng thái hiện tại.","Server counts not loaded. Browser state is current."));info.setAttribute("role","status");info.setAttribute("aria-live","polite");
    const body=node("div"),controls=node("div",undefined,"history-privacy-actions"),settings=node("section");
    let remote=null,busy=false;
    function render(){
      body.replaceChildren();
      for(const group of view(summarize(readers,remote),t)){
        const section=node("section"),dl=node("dl");section.append(node("h3",group.title),dl);
        for(const [k,v] of group.rows)dl.append(node("dt",k),node("dd",v));
        body.append(section);
      }
    }
    const finish=(restore=true)=>{if(active!==d)return;active=null;if(d.open)d.close();d.remove();if(restore)button.focus()};
    const close=btn("Đóng","Close",()=>finish()),load=btn("Tải số đếm local","Load local counts",async()=>{
      if(busy)return;busy=true;load.disabled=true;remote=null;render();
      info.textContent=t("Đang tải số đếm tổng hợp…","Loading aggregate counts…");
      try{const result=await request();if(active!==d)return;remote=result;render();
        info.textContent=t("Đã tải ảnh chụp local; làm mới để xem thay đổi. Các mục không khả dụng vẫn là không rõ.","Local snapshot loaded; refresh to see changes. Unavailable items remain unknown.");
      }catch{if(active===d){remote=null;render();info.textContent=t("Không tải được số đếm. Không tự thử lại; thao tác dự án không bị ảnh hưởng.","Counts unavailable. No automatic retry; project work is unaffected.")}}
      finally{if(active===d){busy=false;load.disabled=false}}
    });
    controls.append(load,close);
    settings.append(node("h3",t("Quyền và xóa dữ liệu","Permissions and erase controls")),
      node("p",t("Mở công cụ hiện có để tắt, đặt lại hoặc rút biên nhận có xác nhận riêng. Không xóa dự án, bản xuất hay model ở đây.","Open the existing controls to pause, reset or withdraw with separate confirmation. No project, export or model is deleted here.")));
    const actionBox=node("div",undefined,"history-privacy-actions");
    for(const [name,vi,en] of [["drafts","Nháp: tạm dừng / xóa","Drafts: pause / erase"],["history","Thống kê: tắt / xóa","Statistics: opt out / erase"],
      ["activity","Hoạt động: tạm dừng / đặt lại","Activity: pause / reset"],["review","Duyệt dự án hiện tại / rút lại","Current project review / withdraw"],
      ["personal","Hồ sơ cá nhân / đặt lại","Personal profile / reset"]]){
      const b=btn(vi,en,()=>{if(!actions[name]?.available())return;finish(false);actions[name].open()});
      b.disabled=!actions[name]?.available();actionBox.append(b);
    }
    settings.append(actionBox);d.append(h,note,info,controls,body,settings);
    d.oncancel=e=>{e.preventDefault();finish()};d.onclose=()=>finish();
    document.body.append(d);render();d.showModal();close.focus();
  };
  refresh();return Object.freeze({refresh});
}
const api=Object.freeze({summarize,view,install});
if(typeof module==="object"&&module.exports)module.exports=api;else root.StudioLearningStatus=api;
})(globalThis);
