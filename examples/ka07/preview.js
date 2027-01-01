/* KA07 synthetic prototype; intentionally not a served Studio asset. */
(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  else root.KA07Preview=api;
})(globalThis,function(){
  "use strict";
  const copy=x=>structuredClone(x),same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const integer=n=>Number.isSafeInteger(n);
  const points=s=>Array.from(s);
  function check(ok,code){if(!ok)throw Error(code)}
  function spans(row){
    check(row&&typeof row.text==="string"&&row.text.trim()&&integer(row.start_cs)&&integer(row.end_cs)&&row.start_cs>=0&&row.start_cs<row.end_cs,"row");
    for(const side of ["start","end"]){const lock="locked_"+side+"_cs";check(!(lock in row)||row[lock]===row[side+"_cs"],"anchor")}
    let pos=row.start_cs,n=0;const seen=new Set(),result=[];
    check(Array.isArray(row.units)&&row.units.length>0,"units");
    for(const w of row.units){
      check(typeof w.text==="string"&&typeof w.rest==="boolean"&&w.rest===!w.text.trim()&&typeof w.id==="string"&&!seen.has(w.id)&&
        integer(w.start_cs)&&integer(w.end_cs)&&pos<=w.start_cs&&w.start_cs<w.end_cs&&w.end_cs<=row.end_cs,"unit");
      for(const side of ["start","end"]){const lock="locked_"+side+"_cs";check(!(lock in w)||w[lock]===w[side+"_cs"],"anchor")}
      seen.add(w.id);const end=n+points(w.text).length;result.push({a:n,b:end,w});
      n=end;pos=w.end_cs;
    }
    check(row.units.map(w=>w.text).join("")===row.text,"text");
    return result;
  }
  function cuts(row,ss=spans(row)){return [...new Set(ss.map(s=>s.b).filter(x=>x>0&&x<points(row.text).length))].sort((a,b)=>a-b)}
  function restClock(row){return row.units.filter(w=>w.rest).map(w=>[w.id,w.text,w.start_cs,w.end_cs])}
  function gaps(row){
    let time=row.start_cs;const out=[];
    for(const w of row.units){if(w.start_cs>time)out.push([time,w.start_cs]);time=w.end_cs}
    if(row.end_cs>time)out.push([time,row.end_cs]);
    return out;
  }
  function boundaryClock(ss,i){return ss.filter(s=>s.b===i||s.a===i).map(s=>[s.a===i?s.w.start_cs:null,s.b===i?s.w.end_cs:null])}
  function validate(p){
    check(p?.schema==="ka07-synthetic-proposal-v1"&&p.synthetic_only===true&&p.training_allowed===false&&p.status==="suggested","synthetic_scope");
    const a=p.before,b=p.after,m=p.mapping,old=spans(a),next=spans(b);
    check(a.id===b.id&&a.text===b.text&&a.start_cs===b.start_cs&&a.end_cs===b.end_cs&&a.review===b.review,"line_changed");
    check(m?.reason===null&&m.normalized===a.text&&Array.isArray(m.locked_pipes)&&m.locked_pipes.length===0,"source_map");
    const surface=points(m.surface),normal=points(m.normalized),body=m.body_span;
    check(Array.isArray(body)&&body.length===2&&integer(body[0])&&integer(body[1])&&0<=body[0]&&body[0]<body[1]&&body[1]<=surface.length&&
      surface.slice(...body).join("")===m.normalized,"source_text");
    check(m.segments.length===normal.length&&m.segments.every((s,i)=>same(s.source,[body[0]+i,body[0]+i+1])&&same(s.normalized,[i,i+1])),"source_segments");
    const before=cuts(a,old),after=cuts(b,next),added=after.filter(x=>!before.includes(x)),removed=before.filter(x=>!after.includes(x));
    check(same(before,p.before_cuts)&&same(after,p.after_cuts)&&same(added,p.added)&&same(removed,p.removed)&&added.length+removed.length>0,"cuts");
    check(Array.isArray(p.locked_cuts)&&p.locked_cuts.every(x=>before.includes(x)&&after.includes(x)),"locked_cuts");
    const forbidden=new Set(),digraph=/(?:ky|gy|sh|ch|ts|ny|hy|by|py|my|ry|ty|dy|sy|kw|gw)[aiueoāīūēō]/giu;
    for(const match of m.normalized.matchAll(digraph)){
      const first=points(m.normalized.slice(0,match.index)).length,length=points(match[0]).length;
      for(let i=first+1;i<first+length;i++)forbidden.add(i);
    }
    const letter=/^[A-Za-zāīūēōĀĪŪĒŌ]$/u,legal=[];
    for(let i=1;i<normal.length;i++)if(!forbidden.has(i)&&letter.test(normal[i-1])&&letter.test(normal[i]))legal.push(i);
    check(same(m.legal_cuts,legal)&&[...added,...removed].every(x=>legal.includes(x)),"illegal_cut");
    check(same(restClock(a),restClock(b))&&same(gaps(a),gaps(b)),"rest_or_gap_changed");
    for(const i of before.filter(x=>after.includes(x)))check(same(boundaryClock(old,i),boundaryClock(next,i)),"existing_boundary_changed");
    return copy(p);
  }
  function createSession(proposal){
    const p=validate(proposal);let status="pending";
    const snapshot=()=>({status,row:copy(status==="accepted"?p.after:p.before),training_allowed:false});
    return Object.freeze({snapshot,proposal:()=>copy(p),
      accept(){if(status==="pending")status="accepted";return snapshot()},
      reject(){if(status==="pending")status="rejected";return snapshot()},
      undo(){if(status==="accepted")status="undone";return snapshot()}});
  }
  function render(container,proposal,language="en"){
    const session=createSession(proposal),doc=container.ownerDocument,t=(vi,en)=>language==="vi"?vi:en;
    const make=(tag,text)=>{const n=doc.createElement(tag);if(text!==undefined)n.textContent=text;return n};
    const panel=make("section");panel.className="ka07-preview";panel.setAttribute("aria-label",t("Gợi ý tách karaoke thử nghiệm","Synthetic karaoke split suggestion"));
    const title=make("h3",t("Gợi ý thử nghiệm (bản sao cục bộ)","Synthetic suggestion (local copy)"));
    const warning=make("p",t("Không đổi timeline thật, không gửi feedback hoặc tạo nhãn học.","Does not change the actual timeline, send feedback or create learning labels."));
    const details=make("div");
    function units(label,row){const box=make("div");box.append(make("b",label));const list=make("ul");
      for(const w of row.units)list.append(make("li",(w.rest?t("Nghỉ","Rest"):w.text)+" · "+w.start_cs+"–"+w.end_cs+" cs"));
      box.append(list);return box}
    const p=session.proposal();details.append(units(t("Trước","Before"),p.before),units(t("Sau đề xuất","Proposed"),p.after));
    const current=make("div");current.className="ka07-current";
    const status=make("p");status.setAttribute("role","status");status.setAttribute("aria-live","polite");
    const button=(id,label,action)=>{const b=make("button",label);b.type="button";b.dataset.action=id;b.onclick=()=>{action();update()};return b};
    const accept=button("accept",t("Chấp nhận bản sao","Accept copy"),session.accept);
    const reject=button("reject",t("Từ chối","Reject"),session.reject);
    const undo=button("undo",t("Hoàn tác","Undo"),session.undo);
    const labels={pending:t("Chưa áp dụng","Pending"),accepted:t("Đã áp dụng vào bản sao","Applied to copy"),
      rejected:t("Đã từ chối, giữ nguyên","Rejected; original retained"),undone:t("Đã hoàn tác","Undone")};
    function update(){const s=session.snapshot();status.textContent=labels[s.status];current.replaceChildren(units(t("Bản sao hiện tại","Current copy"),s.row));
      accept.disabled=reject.disabled=s.status!=="pending";undo.disabled=s.status!=="accepted"}
    panel.append(title,warning,details,current,status,accept,reject,undo);container.append(panel);update();
    return Object.freeze({session,remove:()=>panel.remove()});
  }
  return Object.freeze({createSession,render,validate});
});
