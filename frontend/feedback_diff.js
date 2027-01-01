/* F1b: pure offline, conservative subtitle alignment and scoped projection. */
(function(root){
  "use strict";
  const contract=typeof module==="object"&&module.exports?require("./feedback_contract.js"):root.StudioFeedbackContract;
  const MAX_CELLS=100000,MAX_GROUP=6,MAX_LINES=64,MAX_UNITS=512,MAX_TEXT=16384;
  const GAP=100,MAX_TIME=3599999;
  class FeedbackDiffError extends Error{constructor(code){super(code);this.name="FeedbackDiffError";this.code=code}}
  const fail=code=>{throw new FeedbackDiffError(code)};
  const object=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  const freeze=x=>{if(object(x)||Array.isArray(x)){Object.values(x).forEach(freeze);Object.freeze(x)}return x};
  const clone=x=>JSON.parse(JSON.stringify(x));
  const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const within=(a,b)=>Number.isSafeInteger(a)&&Number.isSafeInteger(b)&&a>=0&&a<b&&b<=MAX_TIME;
  function readPayload(value){
    if(!object(value)||value.format!=="studio-subtitle-v1"||!Array.isArray(value.lines))fail("invalid_payload");
    return value.lines.map(l=>{
      if(!object(l)||!within(l.start_cs,l.end_cs)||typeof l.text!=="string"||!l.text.trim()||!Array.isArray(l.units))fail("invalid_payload");
      let cursor=l.start_cs;
      const units=l.units.map(w=>{
        if(!object(w)||!within(w.start_cs,w.end_cs)||w.start_cs<cursor||w.end_cs>l.end_cs||
           typeof w.text!=="string"||typeof w.rest!=="boolean"||w.rest!==!w.text.trim())fail("invalid_payload");
        cursor=w.end_cs;return {start_cs:w.start_cs,end_cs:w.end_cs,text:w.text,rest:w.rest};
      });
      if(units.length&&units.map(w=>w.text).join("").trim()!==l.text.trim())fail("invalid_payload");
      return {start_cs:l.start_cs,end_cs:l.end_cs,text:l.text,units};
    });
  }
  function readStatus(status,n){
    if(!Array.isArray(status)||status.length!==n)fail("invalid_status");
    return status.map(s=>{
      if(!object(s)||!["CHECK","EDITED","OK"].includes(s.status)||!Array.isArray(s.reason_codes)||
         s.reason_codes.some(c=>typeof c!=="string"||!/^[A-Z0-9_]{1,64}$/.test(c)))fail("invalid_status");
      return {status:s.status,reason_codes:[...s.reason_codes]};
    });
  }
  const lineKey=l=>JSON.stringify(l);
  const timingRow=l=>({start_cs:l.start_cs,end_cs:l.end_cs,units:l.units.map(w=>({start_cs:w.start_cs,end_cs:w.end_cs,rest:w.rest}))});
  const textRow=l=>({text:l.text,units:l.units.map(w=>({text:w.text,rest:w.rest}))});
  const range=(start,count)=>Array.from({length:count},(_,i)=>start+i);
  function span(rows){
    if(!rows.length)return null;
    return rows.reduce((v,l)=>({start_cs:Math.min(v.start_cs,l.start_cs),end_cs:Math.max(v.end_cs,l.end_cs)}),{start_cs:MAX_TIME,end_cs:0});
  }
  // Whitespace folding is an alignment clue only; projections always use exact rows.
  const folded=s=>s.replace(/\s/gu,"");
  function affinity(a,b){
    if(a===b)return 1;
    const x=Array.from(a),y=Array.from(b);
    if(!x.length||!y.length)return 0;
    // Bounded multiset of codepoint bigrams; never split a UTF-16 surrogate.
    const f=z=>{const m=new Map();for(let k=0;k<Math.min(z.length-1,512);k++){
      const p=z[k]+z[k+1];m.set(p,(m.get(p)||0)+1)}return m};
    if(x.length===1||y.length===1)return 0;
    const p=f(x),q=f(y);let same=0,sum=0;
    for(const n of p.values())sum+=n;for(const n of q.values())sum+=n;
    for(const [k,v] of p)same+=Math.min(v,q.get(k)||0);
    return sum?2*same/sum:0;
  }
  function temporal(a,b){
    const x=span(a),y=span(b),over=Math.max(0,Math.min(x.end_cs,y.end_cs)-Math.max(x.start_cs,y.start_cs));
    const d=Math.max(x.end_cs-x.start_cs,y.end_cs-y.start_cs);
    return {over,ratio:over/d,distance:Math.abs((x.start_cs+x.end_cs)-(y.start_cs+y.end_cs))/2,
      near:Math.abs((x.start_cs+x.end_cs)-(y.start_cs+y.end_cs))/2<=Math.max(100,d)};
  }
  function nearAlternative(other,target,picked){
    const a=temporal([other],[target]),b=temporal([picked],[target]);
    return a.near&&Math.abs(a.distance-b.distance)<=20&&a.ratio>=b.ratio-.15;
  }
  const joined=rows=>rows.map(r=>r.text).join("");
  function candidate(a,b){
    const p=a.length,q=b.length;
    if(p===1&&q===1&&lineKey(a[0])===lineKey(b[0]))return {cost:0,uncertain:false};
    const t=temporal(a,b),x=joined(a),y=joined(b),same=x===y,foldSame=folded(x)===folded(y);
    if(p===1&&q===1){
      // Exact repeated language may still be ambiguous when time gives no support.
      if(same)return {cost:t.near?12+Math.round(18*(1-t.ratio)):75,uncertain:!t.near};
      if(!t.near&&!t.over)return null;
      const score=foldSame?1:affinity(x,y);
      if(t.ratio>=.55)return {cost:score>=.5?45+Math.round(15*(1-score)):86,uncertain:score<.5};
      if(score>=.65&&t.ratio>=.15)return {cost:75,uncertain:true};
      return null;
    }
    // Grouped transitions demand actual shared time and text evidence. 2:2 etc.
    // are represented as ambiguous, not forcibly converted to positive 1:1 labels.
    if(!t.over||t.ratio<.35)return null;
    if((p===1||q===1)&&(same||foldSame))return {cost:32+5*(p+q-3)+Math.round(15*(1-t.ratio)),uncertain:t.ratio<.6};
    if(p>1&&q>1&&(same||foldSame))return {cost:70+5*(p+q-4),uncertain:true};
    if((p===1||q===1)&&affinity(x,y)>=.65&&t.ratio>=.65)return {cost:82+5*(p+q-3),uncertain:true};
    return null;
  }
  // Monotone unique exact-payload anchors are safe hard cuts. Crossing anchors
  // are not imposed; those blocks go through the conservative alignment.
  function anchors(a,b){
    const unique=rows=>{const map=new Map();rows.forEach((r,i)=>{const k=lineKey(r);map.set(k,map.has(k)?-1:i)});return map};
    const l=unique(a),r=unique(b),out=[];
    for(const [k,i] of l){const j=r.get(k);if(i>=0&&j>=0)out.push([i,j])}
    out.sort((x,y)=>x[0]-y[0]);
    if(out.some((v,i)=>i&&v[1]<=out[i-1][1]))return [];
    return out;
  }
  function block(a,b,ai,bi){
    const n=a.length,m=b.length;
    if(!n&&!m)return [];
    if(!n)return b.map((_,j)=>({src:[],dst:[bi+j],ambiguous:false}));
    if(!m)return a.map((_,i)=>({src:[ai+i],dst:[],ambiguous:false}));
    if((n+1)*(m+1)>MAX_CELLS)return [{src:range(ai,n),dst:range(bi,m),ambiguous:true,reason:"bounded_alignment"}];
    const cols=m+1,cells=(n+1)*cols,index=(i,j)=>i*cols+j;
    const best=new Int32Array(cells);
    // Stable transition order: one-to-one, split, merge, many-to-many,
    // then remove/insert. All optimal alternatives are audited independently.
    function moves(i,j){
      const out=[];
      const add=(p,q)=>{if(i+p>n||j+q>m)return;const c=candidate(a.slice(i,i+p),b.slice(j,j+q));
        if(c)out.push({p,q,...c})};
      add(1,1);
      for(let q=2;q<=MAX_GROUP;q++)add(1,q);
      for(let p=2;p<=MAX_GROUP;p++)add(p,1);
      for(let p=2;p<=3;p++)for(let q=2;q<=3;q++)add(p,q);
      if(i<n)out.push({p:1,q:0,cost:GAP,uncertain:false});
      if(j<m)out.push({p:0,q:1,cost:GAP,uncertain:false});
      return out;
    }
    for(let i=n;i>=0;i--)for(let j=m;j>=0;j--){
      if(i===n&&j===m)continue;
      let v=2147483647;
      for(const k of moves(i,j))v=Math.min(v,k.cost+best[index(i+k.p,j+k.q)]);
      best[index(i,j)]=v;
    }
    const optimal=(i,j)=>moves(i,j).filter(k=>k.cost+best[index(i+k.p,j+k.q)]===best[index(i,j)]);
    // Explore the optimal DAG and mark any source/destination row whose relation
    // differs on an equally good complete path. This is not a hidden tie-break.
    const reach=new Uint8Array(cells),sr=Array(n).fill(null),dr=Array(m).fill(null),sa=new Uint8Array(n),da=new Uint8Array(m);
    reach[0]=1;
    const mark=(seen,amb,i,sig)=>{if(seen[i]===null)seen[i]=sig;else if(seen[i]!==sig)amb[i]=1};
    for(let i=0;i<=n;i++)for(let j=0;j<=m;j++){
      if(!reach[index(i,j)]||i===n&&j===m)continue;
      for(const k of optimal(i,j)){
        reach[index(i+k.p,j+k.q)]=1;
        const sig=(k.p?i+":"+k.p:"-")+"|"+(k.q?j+":"+k.q:"-");
        for(let x=i;x<i+k.p;x++)mark(sr,sa,x,sig);
        for(let y=j;y<j+k.q;y++)mark(dr,da,y,sig);
      }
    }
    const result=[];let i=0,j=0;
    while(i<n||j<m){
      const k=optimal(i,j)[0];
      const tied=range(i,k.p).some(x=>sa[x])||range(j,k.q).some(y=>da[y]);
      const repeated=k.p===1&&k.q===1&&a[i].text===b[j].text&&lineKey(a[i])!==lineKey(b[j])&&
        (a.some((row,x)=>x!==i&&row.text===b[j].text&&nearAlternative(row,b[j],a[i]))||
         b.some((row,y)=>y!==j&&row.text===a[i].text&&nearAlternative(row,a[i],b[j])));
      result.push({src:range(ai+i,k.p),dst:range(bi+j,k.q),ambiguous:k.uncertain||tied||repeated,
        reason:tied?"equal_cost_alternative":repeated?"repeated_text_uncertain":k.uncertain?"weak_alignment":null});
      i+=k.p;j+=k.q;
    }
    // Opposite gaps adjacent in one unmatched window can describe an uncertain
    // replacement or restructure; group them visibly rather than label either.
    const merged=[];
    for(let k=0;k<result.length;){
      if(result[k].src.length&&result[k].dst.length){merged.push(result[k++]);continue}
      let end=k;const src=[],dst=[];
      while(end<result.length&&(!result[end].src.length||!result[end].dst.length)){
        src.push(...result[end].src);dst.push(...result[end].dst);end++;
      }
      if(src.length&&dst.length)merged.push({src,dst,ambiguous:true,reason:"unmatched_both_sides"});
      else merged.push(...result.slice(k,end));
      k=end;
    }
    return merged;
  }
  function align(a,b){
    if(eq(a,b))return a.map((_,i)=>({src:[i],dst:[i],ambiguous:false}));
    const cuts=anchors(a,b),out=[];let i=0,j=0;
    for(const [x,y] of [...cuts,[a.length,b.length]]){
      out.push(...block(a.slice(i,x),b.slice(j,y),i,j));
      if(x<a.length&&y<b.length)out.push({src:[x],dst:[y],ambiguous:false});
      i=x+1;j=y+1;
    }
    return out;
  }
  const countUnits=rows=>rows.reduce((n,l)=>n+l.units.length,0);
  const pythonBlank=s=>/^[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]*$/u.test(s);
  function textAvailable(rows){
    return rows.every(l=>Array.from(l.text).length<=MAX_TEXT&&!pythonBlank(l.text)&&
      l.units.every(w=>Array.from(w.text).length<=MAX_TEXT&&(w.rest===pythonBlank(w.text)))&&
      (!l.units.length||l.units.map(w=>w.text).join("")===l.text));
  }
  function delta(a,b){
    return {start_cs:b.start_cs-a.start_cs,end_cs:b.end_cs-a.end_cs,
      duration_cs:(b.end_cs-b.start_cs)-(a.end_cs-a.start_cs)};
  }
  function relation(entry,a,b,as,bs,pairing,i){
    const before=entry.src.map(x=>a[x]),after=entry.dst.map(x=>b[x]);
    const before_status=entry.src.map(x=>as[x]),after_status=entry.dst.map(x=>bs[x]);
    const timingChanged=!eq(before.map(timingRow),after.map(timingRow));
    const textChanged=!eq(before.map(textRow),after.map(textRow));
    const changed=timingChanged||textChanged,statusChanged=!eq(before_status,after_status);
    const p=before.length,q=after.length,changes=[];
    let operation;
    if(!p)operation="insert";
    else if(!q)operation="remove";
    else if(p===1&&q>1)operation="split";
    else if(p>1&&q===1)operation="merge";
    else if(p>1&&q>1)operation="restructure";
    else if(!changed)operation=statusChanged?"status_only":"unchanged";
    else if(textChanged)operation="text";
    else operation="timing";
    const bu=before.flatMap(l=>l.units),au=after.flatMap(l=>l.units);
    const sameLabels=bu.length===au.length&&bu.every((w,x)=>w.text===au[x].text&&w.rest===au[x].rest);
    const restChanged=!eq(bu.flatMap((w,index)=>w.rest?[{index,...timingRowUnit(w)}]:[]),au.flatMap((w,index)=>w.rest?[{index,...timingRowUnit(w)}]:[]));
    if(p===1&&q===1&&changed&&restChanged&&operation==="timing")operation="rest";
    const ambiguous=entry.ambiguous||operation==="restructure";
    if(["insert","remove","split","merge","restructure"].includes(operation))changes.push(operation);
    if(textChanged)changes.push("text_changed");
    if(!sameLabels&&changed){if(bu.length!==au.length||joined(before)===joined(after))changes.push("unit_segmentation");else changes.push("unit_text_changed");}
    if(restChanged)changes.push("rest_changed");
    const envelope=p&&q?delta(span(before),span(after)):null;
    if(envelope?.start_cs)changes.push("start_shift");
    if(envelope?.end_cs)changes.push("end_shift");
    const unit_deltas=sameLabels?bu.map((w,x)=>({index:x,rest:w.rest,...delta(w,au[x])})):null;
    if(unit_deltas?.some(w=>w.start_cs||w.end_cs))changes.push("unit_timing");
    if(timingChanged&&p===1&&q===1&&!changes.includes("unit_timing"))changes.push("timing_changed");
    if(statusChanged)changes.push("status_changed");
    const bounded=p<=MAX_LINES&&q<=MAX_LINES&&[...before,...after].every(l=>l.units.length<=MAX_UNITS);
    const scope_availability={statistics:bounded,timing:bounded,text:bounded&&textAvailable([...before,...after])};
    const decisions=["uncertain","skip"];
    if(!ambiguous&&bounded){
      if(changed&&timingChanged)decisions.push("corrected_timing");
      if(changed&&textChanged&&scope_availability.text)decisions.push("corrected_text");
      if(changed&&p&&q)decisions.push("intentional_style");
      if(operation==="unchanged")decisions.push("confirmed_unchanged");
    }
    return {id:"r"+(i+1),source_indices:entry.src,edited_indices:entry.dst,before,after,before_status,after_status,
      operation,changes,content_changed:changed,status_changed:statusChanged,timing_changed:timingChanged,text_changed:textChanged,
      deltas:{envelope,units:unit_deltas},ambiguous,ambiguity_reason:entry.reason||null,
      default_included:false,training_eligible:false,scope_availability,decisions,
      relation_status:pairing==="unpaired"?"unpaired":ambiguous?"ambiguous":"certain"};
  }
  function timingRowUnit(w){return {start_cs:w.start_cs,end_cs:w.end_cs,rest:w.rest}}
  function compare(snapshot){
    if(!contract)fail("feedback_unavailable");
    if(!object(snapshot)||!object(snapshot.provenance)||!["paired","unpaired"].includes(snapshot.provenance.pairing))fail("invalid_snapshot");
    const a=readPayload(snapshot.source),b=readPayload(snapshot.edited);
    const as=readStatus(snapshot.source_status,a.length),bs=readStatus(snapshot.edited_status,b.length);
    const relations=align(a,b).map((entry,i)=>relation(entry,a,b,as,bs,snapshot.provenance.pairing,i));
    const counts={source_rows:a.length,edited_rows:b.length,covered_source:relations.reduce((n,r)=>n+r.source_indices.length,0),
      covered_edited:relations.reduce((n,r)=>n+r.edited_indices.length,0),relations:relations.length,
      changed_relations:relations.filter(r=>r.content_changed).length,ambiguous_relations:relations.filter(r=>r.ambiguous).length,
      status_only:relations.filter(r=>r.operation==="status_only").length,
      correction_candidates:relations.filter(r=>r.decisions.some(x=>x==="corrected_timing"||x==="corrected_text")).length};
    return freeze({relations,counts,has_correction:!eq(a,b)});
  }
  function projectRelation(diff,relationId,scopes,decision){
    const r=diff?.relations?.find(x=>x.id===relationId);
    if(!r||r.ambiguous||!r.decisions.includes(decision)||["skip","uncertain"].includes(decision))fail("relation_not_approved");
    if(!Array.isArray(scopes)||!scopes.length||new Set(scopes).size!==scopes.length||
      scopes.some(x=>!["timing","text","statistics"].includes(x)||!r.scope_availability[x]))fail("invalid_scope");
    if(decision==="corrected_timing"&&!scopes.includes("timing")||
       decision==="corrected_text"&&!scopes.includes("text"))fail("decision_scope_mismatch");
    const payload={};
    for(const scope of scopes){
      if(scope==="timing")payload.timing={before:r.before.map(timingRow),after:r.after.map(timingRow)};
      if(scope==="text")payload.text={before:r.before.map(textRow),after:r.after.map(textRow)};
      if(scope==="statistics")payload.statistics={before_lines:r.before.length,after_lines:r.after.length,
        before_units:countUnits(r.before),after_units:countUnits(r.after)};
    }
    let operation=r.operation,event_kind="explicit_confirmation";
    if(decision==="intentional_style"){operation="style";event_kind="personal_style"}
    else if(decision==="confirmed_unchanged")operation="unchanged";
    else if(r.before.length===1&&r.after.length===1)
      operation=decision==="corrected_text"?"text":r.operation==="rest"?"rest":"timing";
    // Reserve headroom for the F0 envelope, provenance and consent metadata.
    let encoded;try{encoded=contract.canonicalJson(payload)}catch{fail("invalid_projection")}
    if(new TextEncoder().encode(encoded).length>120*1024)fail("projection_too_large");
    return freeze({event_kind,operation,decision,relation_status:r.relation_status,payload});
  }
  const api=Object.freeze({FeedbackDiffError,compare,projectRelation});
  if(typeof module==="object"&&module.exports)module.exports=api;else root.StudioFeedbackDiff=api;
})(globalThis);
