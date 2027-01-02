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
// Local-only activity adapter. This is NOT a receiver envelope or review receipt.
const kinds=["generate","retry","regeneration","export","save","import"];
const integer=(x,lo=0,hi=30000)=>Number.isSafeInteger(x)&&x>=lo&&x<=hi;
const blankEvidence=()=>({status:"not-compared",compared:0,unchanged:0,skipped:0,truncated:0,changes:[]});
function timingEvidence(before,after){
  // Comparisons pair only corresponding rows with equal text. No text leaves this function.
  const out={...blankEvidence(),status:"complete"};
  if(!Array.isArray(before)||!Array.isArray(after)||before.length!==after.length){
    return {...out,status:"incomplete",skipped:Math.max(before?.length||0,after?.length||0)};
  }
  function units(l){
    if(!integer(l?.start,0,8640000)||!integer(l.end,l.start+1,8640000)||!Array.isArray(l.words)||l.words.length>128)return null;
    let end=l.start;
    const result=[];
    for(const w of l.words){
      if(!integer(w.start,end,l.end)||!integer(w.end,w.start+1,l.end))return null;
      result.push([w.start-l.start,w.end-l.start,w.rest?1:0]);end=w.end;
    }
    return result;
  }
  for(let i=0;i<before.length;i++){
    const a=before[i],b=after[i],old=units(a),updated=units(b);
    if(!old||!updated||typeof a.text!=="string"||a.text!==b.text){out.skipped++;continue}
    out.compared++;
    if(a.start===b.start&&a.end===b.end&&JSON.stringify(old)===JSON.stringify(updated)){out.unchanged++;continue}
    const change=[a.end-a.start,b.start-a.start,b.end-b.start,old,updated];
    if(out.changes.length>=64||JSON.stringify(out.changes).length+JSON.stringify(change).length>48000){out.truncated++;continue}
    out.changes.push(change);
  }
  if(out.skipped||out.truncated)out.status="incomplete";
  return out;
}
function timingChanges(before,after){return timingEvidence(before,after).changes}
function validActivity(event){
  const exact=(value,fields)=>value&&typeof value==="object"&&Object.keys(value).length===fields.length&&fields.every(k=>Object.hasOwn(value,k));
  if(!exact(event,["schema","kind","lines","checks","evidence"])||event.schema!=="karaoke-activity-v1"||!kinds.includes(event.kind)||
     !integer(event.lines,1)||!integer(event.checks,0,event.lines))return false;
  const e=event.evidence;
  if(!exact(e,["status","compared","unchanged","skipped","truncated","changes"]))return false;
  const changes=e.changes;
  if(!["not-compared","complete","incomplete"].includes(e.status)||
     ![e.compared,e.unchanged,e.skipped,e.truncated].every(x=>integer(x,0,60000))||
     !Array.isArray(changes)||changes.length>Math.min(64,event.lines)||e.compared!==e.unchanged+e.truncated+changes.length||
     e.compared>event.lines||JSON.stringify(changes).length>48000)return false;
  if(e.status==="complete"&&(e.compared!==event.lines||e.skipped||e.truncated))return false;
  if(e.status==="incomplete"&&(!e.skipped&&!e.truncated||e.compared+e.skipped<event.lines))return false;
  if(e.status==="not-compared"&&(e.compared||e.unchanged||e.skipped||e.truncated||changes.length))return false;
  if(!["save","import"].includes(event.kind)&&e.status!=="not-compared")return false;
  function validUnits(rows,duration){
    let end=0;
    return Array.isArray(rows)&&rows.length<=128&&rows.every(row=>{
      if(!Array.isArray(row)||row.length!==3||!integer(row[0],end,duration)||!integer(row[1],row[0]+1,duration)||!integer(row[2],0,1))return false;
      end=row[1];return true;
    });
  }
  return changes.every(row=>Array.isArray(row)&&row.length===5&&integer(row[0],1,8640000)&&integer(row[1],-8640000,8640000)&&integer(row[2],1,8640000)&&validUnits(row[3],row[0])&&validUnits(row[4],row[2]));
}
function activityEvent(kind,result,evidence){
  if(!kinds.includes(kind)||!Array.isArray(result?.lines)||!integer(result.lines.length,1))return null;
  // Rebuild from allowlisted numeric fields only; legacy arrays are not evidence.
  const e=["save","import"].includes(kind)&&evidence?.status?evidence:blankEvidence();
  const event={schema:"karaoke-activity-v1",kind,lines:result.lines.length,checks:result.lines.filter(l=>l?.review===true).length,
    evidence:{status:e.status,compared:e.compared,unchanged:e.unchanged,skipped:e.skipped,truncated:e.truncated,changes:e.changes}};
  return validActivity(event)?JSON.parse(JSON.stringify(event)):null;
}
function createLocalInbox({storage,key,lock,authority=null,uuid=()=>root.crypto.randomUUID(),now=()=>Date.now()}){
  const ttl=30*86400000,limit=2*1024*1024;
  let failed=false,unaccounted=false,cachedRaw=null,loaded=!authority;
  const zero=()=>({observed:0,duplicates:0,dropped:0,expired:0,deleted:0,incomplete:0,legacy:0});
  function read(){return decode(authority?cachedRaw:storage.getItem(key))}
  async function current(){
    if(authority){cachedRaw=await authority.get();loaded=true}
    return read();
  }
  function decode(raw){
    if(raw===null)return null;
    if(new TextEncoder().encode(raw).length>limit)throw Error("oversize inbox");
    const s=JSON.parse(raw);
    if(s.version!==1||!Array.isArray(s.items)||s.items.length>500||typeof s.session!=="string"||
       s.policy!=="timing-only-local-v1"||!Number.isFinite(s.accepted))throw Error("invalid inbox");
    // Older rows are retained only as activity counts; their comparison coverage is unknown.
    if(!s.ledger){
      s.ledger=zero();s.epoch=0;
      s.items=s.items.map((i,index)=>{
        if(typeof i.job!=="string"||!kinds.includes(i.kind)||!integer(i.lines,1)||!integer(i.checks,0,i.lines))throw Error("invalid legacy");
        const event={schema:"karaoke-activity-v1",kind:i.kind,lines:i.lines,checks:i.checks,evidence:blankEvidence()};
        s.ledger.observed++;s.ledger.legacy++;s.ledger.incomplete++;
        return {at:i.at,lookup:i.job,operation:"legacy-"+index,event};
      });
    }
    if(!integer(s.epoch,0,Number.MAX_SAFE_INTEGER)||Object.keys(zero()).some(k=>!integer(s.ledger[k],0,Number.MAX_SAFE_INTEGER)))throw Error("invalid ledger");
    if(s.items.some(i=>!i||Object.keys(i).length!==4||typeof i.lookup!=="string"||!i.lookup||i.lookup.length>128||
      typeof i.operation!=="string"||!i.operation||i.operation.length>128||!validActivity(i.event)||!Number.isFinite(i.at))||
      new Set(s.items.map(i=>i.operation)).size!==s.items.length||
      s.ledger.observed!==s.items.length+s.ledger.duplicates+s.ledger.dropped+s.ledger.expired+s.ledger.deleted)throw Error("invalid item");
    const time=now(),count=s.items.length;
    s.items=s.items.filter(i=>i.at<=time&&i.at>=s.accepted&&i.at>time-ttl);
    s.ledger.expired+=count-s.items.length;
    return {version:1,policy:s.policy,session:s.session,epoch:s.epoch,accepted:s.accepted,items:s.items,ledger:Object.fromEntries(Object.keys(zero()).map(k=>[k,s.ledger[k]]))};
  }
  async function write(s){
    const raw=JSON.stringify(s);
    if(new TextEncoder().encode(raw).length>limit||s.items.length>500)throw Error("inbox full");
    if(authority){await authority.set(raw);cachedRaw=raw;loaded=true}else storage.setItem(key,raw);failed=false;
  }
  function status(){
    try{
      if(!loaded)return {enabled:false,available:false,failed};
      const s=read();
      return {enabled:!!s,pending:s?.items.length||0,failed,paused:unaccounted,available:!!lock};
    }catch{
      let enabled=false;try{enabled=(authority?cachedRaw:storage.getItem(key))!==null}catch{}
      return {enabled,available:false,failed:true};
    }
  }
  function summary(){
    try{const s=read();return !s||unaccounted?null:{...s.ledger,retained:s.items.length,admitted:0}}catch{return null}
  }
  const session=s=>s?JSON.stringify([s.session,s.epoch]):null;
  function start(){try{return lock&&loaded&&!unaccounted?session(read()):null}catch{return null}}
  function begin(){try{const token=start();return token?{session:token,operation:uuid()}:null}catch{return null}}
  async function accept(){
    await lock(async()=>{if(!await current()){await write({version:1,policy:"timing-only-local-v1",session:uuid(),epoch:0,accepted:now(),items:[],ledger:zero()});unaccounted=false}});
  }
  async function withdraw(){await lock(async()=>{
    if(authority){await authority.clear();cachedRaw=null;loaded=true}else storage.removeItem(key);
    failed=false;unaccounted=false;
  })}
  async function record(token,job,kind,result,evidence){
    if(!token||typeof job?.id!=="string"||!job.id||job.id.length>128||!lock)return;
    const operation=typeof token==="object"?token.operation:uuid();
    const expected=typeof token==="object"?token.session:token;
    try{
      await lock(async()=>{
        const s=await current();
        if(!s||expected!==session(s)||unaccounted)return;
        if(typeof operation!=="string"||operation.length>128)return;
        s.ledger.observed++;
        if(s.items.some(i=>i.operation===operation)){s.ledger.duplicates++;await write(s);return}
        const event=activityEvent(kind,result,evidence);
        if(!event){s.ledger.dropped++;await write(s);return}
        if(event.evidence.status==="incomplete"||(["save","import"].includes(kind)&&event.evidence.status==="not-compared"))s.ledger.incomplete++;
        const item={at:now(),lookup:job.id,operation,event};
        s.items.push(item);
        if(s.items.length>500||new TextEncoder().encode(JSON.stringify(s)).length>limit){
          s.items.pop();s.ledger.dropped++;await write(s);failed=true;return;
        }
        await write(s);
      });
    }catch{failed=true;unaccounted=true}
  }
  async function removeProjects(ids){
    if(!lock)return;
    try{await lock(async()=>{const s=await current();if(s){
      const n=s.items.length;s.items=s.items.filter(i=>!ids.includes(i.lookup));
      s.ledger.deleted+=n-s.items.length;s.epoch++;try{await write(s)}catch{if(authority){await authority.clear();cachedRaw=null}else storage.removeItem(key);throw Error("inbox withdrawn after deletion failure")}
    }})}catch{failed=true;unaccounted=true}
  }
  async function maintain(){
    try{await lock(async()=>{const s=await current();if(s&&(authority?.needsMigration?.()||JSON.stringify(s)!==(authority?cachedRaw:storage.getItem(key))))await write(s)})}catch{failed=true;unaccounted=true}
  }
  function kindCounts(){
    try{const s=read();return !s||unaccounted?null:Object.fromEntries(kinds.map(k=>[k,s.items.filter(i=>i.event.kind===k).length]))}catch{return null}
  }
  return {status,summary,start,begin,accept,withdraw,record,removeProjects,maintain,kindCounts};
}

// Browser storage uses a single IndexedDB value per workspace. LocalStorage
// is only the legacy source and a small invalidation signal, never the
// authoritative cross-tab payload. Calls to this adapter are under Web Locks.
function browserInboxAuthority({key,storage,indexedDB=root.indexedDB,uuid=()=>root.crypto.randomUUID(),onChange}){
  if(!indexedDB)throw Error("IndexedDB unavailable");
  let database=null,migrationPending=false;
  const signalKey=key+":signal";
  async function db(){
    if(!database)database=new Promise((resolve,reject)=>{
      const q=indexedDB.open("studio-karaoke-local-inbox",1);
      q.onupgradeneeded=()=>q.result.createObjectStore("inboxes");
      q.onsuccess=()=>resolve(q.result);q.onerror=()=>reject(q.error);
      q.onblocked=()=>reject(Error("inbox database blocked"));
    });
    return database;
  }
  async function transaction(mode,fn){
    const d=await db();
    return new Promise((resolve,reject)=>{
      const tx=d.transaction("inboxes",mode),store=tx.objectStore("inboxes");
      let request;
      try{request=fn(store)}catch(e){tx.abort();reject(e);return}
      tx.oncomplete=()=>resolve(request.result);
      tx.onerror=()=>reject(tx.error||Error("inbox transaction failed"));
      tx.onabort=()=>reject(tx.error||Error("inbox transaction aborted"));
    });
  }
  // Signal before mutation while holding Web Lock. Listener queues a refresh
  // behind that lock, so it reads IDB's committed value rather than a stale cache.
  const signal=()=>storage.setItem(signalKey,uuid());
  async function get(){
    const value=await transaction("readonly",s=>s.get(key));
    if(value!==undefined){
      migrationPending=false;
      // Once a canonical value/tombstone exists, an obsolete mirror cannot win.
      try{storage.removeItem(key)}catch{}
      return value.raw;
    }
    const legacy=storage.getItem(key);
    // Do not copy arbitrary corrupt/oversized legacy content into the database.
    // The inbox decoder validates and normalizes first, then maintain commits.
    migrationPending=legacy!==null;
    return legacy;
  }
  async function set(raw){
    signal(); // A storage/notification quota failure must not commit new data.
    await transaction("readwrite",s=>s.put({raw},key));migrationPending=false;
    try{storage.removeItem(key)}catch{}
  }
  async function clear(){
    // A failed notification cannot block withdrawal; the committed null
    // authority rejects all stale tokens even if another tab has a stale view.
    try{signal()}catch{}
    await transaction("readwrite",s=>s.put({raw:null},key));migrationPending=false;
    try{storage.removeItem(key)}catch{}
  }
  root.addEventListener?.("storage",e=>{if(e.key===signalKey)onChange?.()});
  return {get,set,clear,needsMigration:()=>migrationPending};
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
        (s.paused?t("Tạm dừng lưu cục bộ. Hãy rút lại và đồng ý lại.","Local capture paused. Withdraw and consent again."):t("Đã bật lưu tự động trên máy","Automatic local saving is on"))+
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
const api=Object.freeze({summarize,view,install,createLocalInbox,browserInboxAuthority,timingChanges,timingEvidence,activityEvent});
if(typeof module==="object"&&module.exports)module.exports=api;else root.StudioLearningStatus=api;
})(globalThis);
