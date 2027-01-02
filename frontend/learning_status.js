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
// Local-only receiver. No endpoint, remote credentials, sync or model access.
function createLocalInbox({storage,key,lock,uuid=()=>root.crypto.randomUUID(),now=()=>Date.now()}){
  const ttl=30*86400000,limit=2*1024*1024;
  let failed=false;
  function read(){
    const raw=storage.getItem(key);
    if(raw===null)return null;
    const s=JSON.parse(raw);
    if(s.version!==1||!Array.isArray(s.items)||typeof s.session!=="string"||
       s.policy!=="timing-only-local-v1"||!Number.isFinite(s.accepted))throw Error("invalid inbox");
    const time=now();
    s.items=s.items.filter(i=>i.at<=time&&i.at>=s.accepted&&i.at>time-ttl);
    return s;
  }
  function write(s){
    const raw=JSON.stringify(s);
    if(new TextEncoder().encode(raw).length>limit||s.items.length>500)throw Error("inbox full");
    storage.setItem(key,raw);failed=false;
  }
  function status(){
    try{
      const s=read();
      return {enabled:!!s,pending:s?.items.length||0,failed,available:!!lock};
    }catch{return {available:false}}
  }
  function start(){
    try{return read()?.session||null}catch{return null}
  }
  async function accept(){
    await lock(()=>{if(!read())write({version:1,policy:"timing-only-local-v1",session:uuid(),accepted:now(),items:[]})});
  }
  async function withdraw(){
    await lock(()=>{storage.removeItem(key);failed=false});
  }
  async function record(session,job,kind,result,changes=[]){
    if(!session||!job?.id||!Array.isArray(result?.lines)||!result.lines.length)return;
    if(!["generate","retry","regeneration","export","save","import"].includes(kind))return;
    try{
      await lock(()=>{
        const s=read();
        if(!s||session!==s.session)return;
        const item={at:now(),job:job.id,kind,lines:result.lines.length,
          checks:result.lines.filter(l=>l.review===true).length,changes};
        s.items.push(item);write(s);
      });
    }catch{failed=true}
  }
  async function removeProjects(ids){
    try{await lock(()=>{const s=read();if(s){s.items=s.items.filter(i=>!ids.includes(i.job));write(s)}})}catch{failed=true}
  }
  async function maintain(){
    try{await lock(()=>{const s=read();if(s&&JSON.parse(storage.getItem(key)).items.length!==s.items.length)write(s)})}catch{failed=true}
  }
  return {status,start,accept,withdraw,record,removeProjects,maintain};
}
function timingChanges(before,after){
  // Only pair rows with the same normalized lyric sequence and stable row count.
  if(before.length!==after.length)return [];
  const changes=[];
  for(let i=0;i<before.length&&changes.length<64;i++){
    const a=before[i],b=after[i];
    if(a.text!==b.text||a.words.length>128||b.words.length>128)continue;
    const units=l=>l.words.map(w=>[w.start-l.start,w.end-l.start,w.rest?1:0]);
    const old=units(a),updated=units(b);
    if(a.start===b.start&&a.end===b.end&&JSON.stringify(old)===JSON.stringify(updated))continue;
    const change=[a.end-a.start,b.start-a.start,b.end-b.start,old,updated];
    if(JSON.stringify(changes).length+JSON.stringify(change).length>48000)break;
    changes.push(change);
  }
  return changes;
}
function install({button,labels,sharing,document=root.document}){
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
    const intro=node("p",t("Bạn có muốn giúp AI căn karaoke chính xác hơn?","Help improve karaoke timing?"));intro.id="learningStatusNote";
    const rules=node("ul",undefined,"learn-rules");
    for(const line of [
      t("Sau khi đồng ý, Studio ghi nhận các lần tạo, lưu bản sửa, lưu ASS đã nhập, thử lại và xuất karaoke từ bây giờ.","After you agree, Studio records new generation, saved edits, saved ASS imports, retries and exports."),
      t("Dữ liệu gồm số câu, số câu CHECK, thay đổi thời gian và cách chia âm tiết có thể đối chiếu. Không gửi lời, tên tệp, tài khoản, audio, video hay tệp ASS.","Includes line and CHECK counts, comparable timing changes and syllable splits. No lyrics, filenames, accounts, audio, video or ASS files are sent."),
      t("Chỉ đóng góp khi bạn có quyền. Dữ liệu chờ tối đa 30 ngày, 500 sự kiện hoặc 2 MiB trên trình duyệt này. Bản ghi hết hạn được bỏ qua và dọn khi mở Studio.","Only contribute if authorized. This browser queues up to 500 events or 2 MiB for 30 days. Expired items are ignored and cleared on startup."),
      t("Studio sẽ hỏi lại trước khi gửi dữ liệu đến máy chủ chung.","No shared server is connected. Studio stores data here only and will ask again before any transfer."),
      t("Bạn có thể từ chối hoặc rút lại bất kỳ lúc nào. Rút lại sẽ xóa toàn bộ phần đóng góp đang chờ, không xóa dự án hay phụ đề.","Participation is optional. Withdrawing clears pending contributions without deleting projects or subtitles.")
    ])rules.append(node("li",line));
    const consent=node("div",undefined,"learn-consent"),stateNote=node("p",undefined,"learn-state");
    stateNote.setAttribute("role","status");stateNote.setAttribute("aria-live","polite");
    const agree=btn("Tôi đồng ý sử dụng dữ liệu làm karaoke của mình để train model AI","I agree to use my karaoke editing data to train the AI model",()=>change("accept"));
    agree.className="primary learn-agree";
    const revoke=btn("Rút lại đồng ý và xóa dữ liệu đóng góp","Withdraw and delete contribution data",()=>change("withdraw"));
    const destination=node("p",undefined,"learn-foot");
    function update(){
      const s=sharing?.status();
      agree.hidden=!!s?.enabled;
      revoke.hidden=!s?.enabled;
      agree.disabled=!s?.available;
      destination.textContent=t("Dữ liệu chỉ lưu trên máy, chưa gửi đi hoặc dùng để huấn luyện.","Local only · Nothing sent · No training");
      stateNote.textContent=!s?.available?t("Không thể đọc bộ nhớ trình duyệt.","Browser storage unavailable."):
        !s.enabled?t("Chưa bật đóng góp","Contributions off"):
        t("Đã bật lưu tự động trên máy","Automatic local saving is on")+
        (s.failed?t(" · Không lưu được một số hoạt động."," · Some events could not be saved."):"");
    }
    async function change(method){
      agree.disabled=revoke.disabled=true;
      try{await sharing[method]();update()}
      catch{update();stateNote.textContent=t("Không thể lưu lựa chọn. Vui lòng thử lại.","Could not save your choice. Please retry.")}
      finally{revoke.disabled=false;if(active===d)close.focus()}
    }
    consent.append(intro,destination,rules,stateNote,agree,revoke);
    const finish=()=>{if(active!==d)return;active=null;if(d.open)d.close();d.remove();button.focus()};
    const close=btn("Đóng","Close",finish);
    const header=node("div",undefined,"learn-heading");header.append(h,close);
    d.append(header,consent);update();
    d.oncancel=e=>{e.preventDefault();finish()};d.onclose=()=>finish();
    document.body.append(d);d.showModal();close.focus();
  };
  refresh();return Object.freeze({refresh});
}
const api=Object.freeze({summarize,view,install,createLocalInbox,timingChanges});
if(typeof module==="object"&&module.exports)module.exports=api;else root.StudioLearningStatus=api;
})(globalThis);
