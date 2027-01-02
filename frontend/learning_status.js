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
      [t("Nháp chưa duyệt","Unapproved drafts"),one(d,x=>count(x.revisions,"bản sửa dự án","current project revisions"))],
      [t("Nháp từ nhập ASS (chưa xác minh)","Imported ASS drafts (unverified)"),one(d,x=>count(x.imported,"bản nháp","draft revisions"))],
      [t("Nhóm sửa đã lưu nháp","Captured relation groups"),one(d,x=>count(x.relations,"nhóm","groups"))],
      [t("Phạm vi nháp","Draft scope"),one(d,x=>x.scopes.length?x.scopes.map(k=>k==="timing"?t("Timing","Timing"):t("Lời","Text")).join(", "):t("Không","None"))],
      [t("Dung lượng logic (gồm phần chờ dọn)","Logical draft storage (includes pending cleanup)"),one(d,x=>mib(x.bytes)+" / 4 MiB")]]},
    {title:t("Lịch sử dự án","History · not learning labels"),rows:[
      [t("Thống kê cục bộ máy chủ","Local server statistics"),one(h,x=>yn(x.enabled))],
      [t("Chỉ có thống kê","Count-only signals"),one(h,x=>count(x.projects,"dự án","projects")+" / "+x.limit+"; "+count(x.pending,"dự án đang chờ","pending projects"))],
      [t("Lời / CHECK thống kê","Line / CHECK counts"),one(h,x=>count(x.lines,"câu","lines")+" · "+count(x.checks,"câu CHECK","CHECK lines"))],
      [t("Chỉ báo trình duyệt","Browser activity indicators"),one(a,x=>yn(x.enabled)+"; "+count(x.projects,"dự án","projects"))],
      [t("Lưu sửa / thử lại / tạo lại / xuất","Edited Save / retry / regenerate / export"),one(a,x=>[x.counts.edited_save,x.counts.retry,x.counts.regeneration,x.counts.export].join(" / ")+" "+t("dự án có cờ (có thể trùng)","flagged projects (may overlap)"))]]},
    {title:t("Bản sửa đã duyệt trên máy","Local review · server queue"),rows:[
      [t("Đã duyệt cục bộ đang hiệu lực (không học)","Active local approvals (not learning)"),one(q,x=>count(x.active,"biên nhận","receipts")+" · "+count(x.revisions,"phiên bản riêng biệt","distinct project revisions"))],
      [t("Sửa timing / lời / không đổi / kiểu cá nhân","Timing / text / unchanged / personal style"),one(q,x=>decisions.map(k=>x.decisions[k]).join(" / ")+" "+t("biên nhận","receipts"))],
      ...scopes.map(k=>[t("Phạm vi: ","Scope: ")+(k==="statistics"?t("Thống kê","Statistics"):k==="timing"?"Timing":t("Lời","Text")),one(q,x=>count(x.scope[k].records,"biên nhận","receipts")+" · "+count(x.scope[k].revisions,"phiên bản","revisions"))]),
      [t("Cách ly / rút lại / xóa","Quarantined / withdrawn / deleted"),one(q,x=>[x.states.quarantined,x.states.withdrawn,x.states.deleted].join(" / ")+" "+t("biên nhận","receipts"))],
      [t("Máy chủ đang chờ / bị thay thế","Server pending / superseded"),one(q,x=>[x.states.pending,x.superseded].join(" / ")+" "+t("biên nhận","receipts"))],
      [t("Gửi gián đoạn / chưa rõ biên nhận","Interrupted submission / uncertain receipt"),t("Mở Duyệt để tra biên nhận; không tự thử lại","Open Review to inspect receipts; no automatic retry")],
      [t("Dung lượng đã dùng","Queue policy-charged storage"),one(q,x=>mib(x.usage.charged_bytes)+" / "+(x.usage.budget?mib(x.usage.budget.queue_bytes):unknown)+" · "+count(x.usage.records,"biên nhận, kể cả dấu vết đã xóa","receipts including tombstones"))]]},
    {title:t("Cá nhân · chỉ hiển thị","Personal · display only"),rows:[
      [t("Hồ sơ timing cá nhân","Personal display profile"),one(p,x=>yn(x.enabled)+"; "+count(x.examples,"ví dụ kiểu hiển thị","display examples")+" · "+count(x.groups,"nhóm dự án","project groups"))],
      [t("Trạng thái xem thử","Preview state"),one(p,x=>x.ready?t("Có tùy chọn hiển thị","Display preference ready"):t("Trung tính","Neutral"))]]},
    {title:t("Trạng thái huấn luyện","Evidence and release"),rows:[
      [t("Tham chiếu đã xác minh","Verified references"),unknown],
      [t("Bản sửa đủ điều kiện huấn luyện","Admitted learning examples (#105)"),unknown],
      [t("Đóng góp cộng đồng","Community contributions"),unknown],
      [t("Đề xuất huấn luyện","Proposal (#128)"),unknown],
      [t("Đã huấn luyện / phát hành","Trained / released"),t("Chưa có biên nhận xác minh","No verified receipt")]]}
  ];
}
function install({button,labels,readers,request,actions,document=root.document}){
  const t=(vi,en)=>labels(vi,en),title=()=>t("Huấn luyện AI","AI training");
  const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
  const btn=(vi,en,fn)=>{const b=node("button",t(vi,en),"quiet");b.type="button";b.onclick=fn;return b};
  let active=null;
  function refresh(){button.textContent=title()}
  button.onclick=()=>{
    if(active)return;
    const d=node("dialog",undefined,"history-privacy-dialog learning-status-dialog");active=d;
    d.setAttribute("aria-labelledby","learningStatusTitle");d.setAttribute("aria-describedby","learningStatusNote");
    const h=node("h2",title());h.id="learningStatusTitle";
    const note=node("p",t("Bạn có thể căn lời và xuất ASS mà không cần thiết lập gì ở đây.","You can time lyrics and export ASS without configuring anything here."));note.id="learningStatusNote";
    const info=node("p",t("Chỉ tải số liệu trên máy khi bạn yêu cầu.","Local counts load only on request."));
    info.setAttribute("role","status");info.setAttribute("aria-live","polite");
    const bar=node("div",undefined,"learn-tabs");
    bar.setAttribute("role","tablist");bar.setAttribute("aria-label",title());
    const tabs=[],panels=[];
    function select(index,focus=true){
      tabs.forEach((tab,i)=>{
        tab.tabIndex=i===index?0:-1;
        tab.setAttribute("aria-selected",String(i===index));
        panels[i].hidden=i!==index;
      });
      if(focus)tabs[index].focus();
    }
    function addTab(vi,en){
      const i=tabs.length,tab=btn(vi,en,()=>select(i)),panel=node("div",undefined,"learn-panel");
      tab.id="learn-tab-"+i;panel.id="learn-panel-"+i;
      tab.setAttribute("role","tab");tab.setAttribute("aria-controls",panel.id);
      panel.setAttribute("role","tabpanel");panel.setAttribute("aria-labelledby",tab.id);
      tab.onkeydown=e=>{
        const step=document.documentElement?.dir==="rtl"?-1:1;
        const next={ArrowLeft:i-step,ArrowRight:i+step,Home:0,End:tabs.length-1}[e.key];
        if(next===undefined)return;
        e.preventDefault();select((next+tabs.length)%tabs.length);
      };
      tabs.push(tab);panels.push(panel);bar.append(tab);return panel;
    }
    const start=addTab("Bắt đầu","Start"),edits=addTab("Bản sửa","Corrections"),
      personal=addTab("Cá nhân","Personal"),privacy=addTab("Riêng tư","Privacy"),stats=addTab("Thống kê","Counts");
    const local=summarize(readers,null);
    function card(panel,heading,description){
      const box=node("div",undefined,"learn-card");
      box.append(node("h3",heading),node("p",description));panel.append(box);return box;
    }
    const guide=card(start,t("AI học từ đâu?","How does learning work?"),
      t("Bạn quyết định bản sửa nào được giữ để xem lại. Lưu phụ đề không tự huấn luyện hay thay đổi model.","You choose which edits to keep for review. Saving subtitles never trains or replaces the model."));
    const steps=node("ol",undefined,"learn-steps");
    for(const step of [
      t("Dán lời bài hát và bấm Bắt đầu căn timing.","Paste your lyrics and start timing."),
      t("Mở trình chỉnh sửa, sửa timing hoặc lời rồi nhấn Ctrl + S.","Open the editor, adjust timing or text, then press Ctrl + S."),
      t("Vào Bản sửa để so sánh với bản AI và chọn phần muốn giữ trên máy.","Open Corrections to compare with the AI result and choose what to keep locally.")
    ])steps.append(node("li",step));
    guide.append(steps);
    const go=btn("Xem bản sửa","View corrections",()=>select(1));go.className="primary";guide.append(go);
    start.append(node("p",t("Studio chưa hỗ trợ chạy huấn luyện model trong cửa sổ này.","Model training cannot be started from this window."),"learn-foot"));
    const body=node("div");
    let remote=null,busy=false;
    function render(){
      body.replaceChildren();
      for(const group of view(summarize(readers,remote),t)){
        const section=node("details"),dl=node("dl");
        section.append(node("summary",group.title),dl);
        for(const [k,v] of group.rows)dl.append(node("dt",k),node("dd",v));
        body.append(section);
      }
    }
    const finish=(restore=true)=>{if(active!==d)return;active=null;if(d.open)d.close();d.remove();if(restore)button.focus()};
    const close=btn("Đóng","Close",()=>finish()),load=btn("Tải số liệu trên máy","Load local counts",async()=>{
      if(busy)return;busy=true;load.disabled=true;remote=null;render();
      info.textContent=t("Đang tải thống kê…","Loading aggregate counts…");
      try{const result=await request();if(active!==d)return;remote=result;render();
        info.textContent=t("Đã tải thống kê. Bấm tải lại để cập nhật.","Local snapshot loaded; refresh to see changes. Unavailable items remain unknown.");
      }catch{if(active===d){remote=null;render();info.textContent=t("Chưa tải được thống kê. Bạn vẫn có thể sửa và xuất phụ đề.","Counts unavailable. No automatic retry; project work is unaffected.")}}
      finally{if(active===d){busy=false;load.disabled=false}}
    });
    function action(panel,name,heading,description,vi,en){
      const box=card(panel,heading,description);
      const b=btn(vi,en,()=>{
        if(!actions[name]?.available())return;
        finish(false);actions[name].open();
      });
      b.disabled=!actions[name]?.available();box.append(b);
      if(b.disabled)box.append(node("p",name==="review"||name==="personal"?
        t("Hãy mở dự án đã có kết quả và lưu bản sửa trước.","Open a completed project and save an edit first."):
        t("Công cụ hiện chưa khả dụng.","This tool is currently unavailable."),"learn-foot"));
    }
    action(edits,"review",t("So sánh với bản AI","Compare with the AI result"),
      t("Chọn từng phần sửa lời hoặc timing để xác nhận trên máy. Bạn có thể rút lại sau.","Choose text or timing changes to confirm locally. You can withdraw them later."),
      "Duyệt bản sửa","Review corrections");
    const draftState=!local.drafts?t("Chưa rõ","Unknown"):local.drafts.enabled?t("Đang bật","On"):t("Đang tắt","Off");
    action(edits,"drafts",t("Lưu nháp tự động","Automatic drafts")+" · "+draftState,
      t("Nếu bật, mỗi lần lưu sẽ giữ các thay đổi đã chọn trong trình duyệt để bạn duyệt sau.","When enabled, saving keeps selected changes in this browser for later review."),
      "Quản lý bản nháp","Manage drafts");
    action(personal,"personal",t("Timing theo thói quen của bạn","Your timing preferences"),
      t("Xem thử cách hiện lời sớm hơn hoặc muộn hơn theo các ví dụ bạn chọn. Bạn có thể đặt lại mà không đổi bản AI gốc.","Preview earlier or later lyrics from examples you choose. Reset anytime without changing the original AI result."),
      "Mở hồ sơ timing","Open timing profile");
    action(privacy,"history",t("Lịch sử dự án","Project history"),
      t("Chọn cách hiển thị tên dự án và quản lý số liệu lưu trên máy.","Choose how project names appear and manage local statistics."),
      "Cài đặt lịch sử","History settings");
    action(privacy,"activity",t("Gợi ý cần xem lại","Review suggestions"),
      t("Quản lý việc dùng các lần sửa, thử lại và xuất file để gợi ý dự án cần kiểm tra.","Control how edits, retries and exports help prioritize projects for review."),
      "Quản lý gợi ý","Manage suggestions");
    stats.append(info,load,body);
    const header=node("div",undefined,"learn-heading");header.append(h,close);
    d.append(header,note,bar,...panels);select(0,false);
    d.oncancel=e=>{e.preventDefault();finish()};d.onclose=()=>finish();
    document.body.append(d);render();d.showModal();close.focus();
  };
  refresh();return Object.freeze({refresh});
}
const api=Object.freeze({summarize,view,install});
if(typeof module==="object"&&module.exports)module.exports=api;else root.StudioLearningStatus=api;
})(globalThis);
