"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const D=require("../frontend/feedback_diff.js"),C=require("../frontend/feedback_contract.js"),S=require("../frontend/feedback_snapshot.js");
const fixture=require("../examples/feedback/v1-diff.json");
const projected=require("../examples/feedback/v1-diff-projections.json");
const clone=x=>JSON.parse(JSON.stringify(x));
const get=name=>fixture.find(x=>x.name===name);
const snapshot=(name,pairing="unpaired")=>({...clone(get(name)),provenance:{pairing}});
const fail=code=>e=>e instanceof D.FeedbackDiffError&&e.code===code;
const account=(data,diff)=>{
  const a=diff.relations.flatMap(r=>r.source_indices),b=diff.relations.flatMap(r=>r.edited_indices);
  assert.deepEqual(a,Array.from({length:data.source.lines.length},(_,i)=>i));
  assert.deepEqual(b,Array.from({length:data.edited.lines.length},(_,i)=>i));
  assert.equal(diff.counts.covered_source,a.length);assert.equal(diff.counts.covered_edited,b.length);
};
test("synthetic matrix gives exact accounting and deterministic coverage/ambiguity",()=>{
  for(const f of fixture){
    const s={...clone(f),provenance:{pairing:"unpaired"}};
    const diff=D.compare(s);account(f,diff);
    assert.deepEqual(D.compare(s),diff,f.name);
    const e=f.expected,c=diff.counts;
    if(e.operations)assert.deepEqual(diff.relations.map(r=>r.operation),e.operations,f.name);
    if(e.changed!=null)assert.equal(c.changed_relations,e.changed,f.name);
    if(e.ambiguous!=null)assert.equal(c.ambiguous_relations,e.ambiguous,f.name);
    if(e.changed_min!=null)assert.ok(c.changed_relations>=e.changed_min,f.name);
    if(e.ambiguous_min!=null)assert.ok(c.ambiguous_relations>=e.ambiguous_min,f.name);
    assert.ok(diff.relations.every(r=>r.default_included===false&&!r.training_eligible&&r.relation_status==="unpaired"));
    assert.ok(Object.isFrozen(diff)&&Object.isFrozen(diff.relations));
  }
});
test("signed centisecond shifts include unit duration and preserve gap; no stale source mutation",()=>{
  const s=snapshot("signed_timing_unit_gap"),before=clone(s);
  const diff=D.compare(s),r=diff.relations[0];
  assert.deepEqual(r.deltas.envelope,{start_cs:-2,end_cs:10,duration_cs:12});
  assert.deepEqual(r.deltas.units.map(({start_cs,end_cs,duration_cs})=>({start_cs,end_cs,duration_cs})),[
    {start_cs:0,end_cs:5,duration_cs:5},{start_cs:2,end_cs:8,duration_cs:6}
  ]);
  assert.ok(r.changes.includes("unit_timing"));
  assert.equal(r.before[0].units[1].start_cs-r.before[0].units[0].end_cs,10);
  assert.deepEqual(s,before);
});
test("timing-only projection excludes all lyrics, unselected rows, and UI flags",()=>{
  const diff=D.compare(snapshot("signed_timing_unit_gap"));
  const p=D.projectRelation(diff,"r1",["timing","statistics"],"corrected_timing");
  assert.deepEqual(Object.keys(p.payload).sort(),["statistics","timing"]);
  assert.deepEqual(p.payload.statistics,{before_lines:1,after_lines:1,before_units:2,after_units:2});
  const serialized=JSON.stringify(p);
  for(const needle of ["ka na","demo","text","source_indices","reason_codes","CHECK"])assert.ok(!serialized.includes(needle),needle);
  assert.equal(p.relation_status,"unpaired");
  assert.equal(p.payload.timing.before.length,1);
  assert.equal(p.payload.timing.before[0].units[1].start_cs,60);
  assert.throws(()=>D.projectRelation(diff,"r1",["statistics"],"corrected_timing"),fail("decision_scope_mismatch"));
  assert.throws(()=>D.projectRelation(diff,"r1",["timing","timing"],"corrected_timing"),fail("invalid_scope"));
  assert.throws(()=>D.projectRelation(diff,"r1",["timing","audio"],"corrected_timing"),fail("invalid_scope"));
});
test("text-only exact Unicode graphemes, emoji and spacing; never timing metadata",()=>{
  const r=D.compare(snapshot("unicode_text_replacement")).relations[0];
  assert.equal(r.before[0].text,"音か\u0301 😀");
  assert.equal(r.after[0].text,"音か\u0301 😃");
  assert.equal(r.deltas.units,null); // changed label, no fabricated match
  const d=D.compare(snapshot("unicode_text_replacement"));
  const p=D.projectRelation(d,"r1",["text"],"corrected_text");
  assert.equal(p.payload.text.before[0].units[0].text,"音か\u0301 ");
  assert.equal(p.payload.text.after[0].units[1].text,"😃");
  assert.ok(!JSON.stringify(p).includes("start_cs")&&!JSON.stringify(p).includes("end_cs"));
  assert.equal(p.operation,"text");
});
test("whitespace-mismatched source is never silently normalized into a text label",()=>{
  const d=D.compare(snapshot("source_unit_whitespace_mismatch")),r=d.relations[0];
  assert.equal(r.before[0].units[0].text," ka ");
  assert.equal(r.scope_availability.text,false);
  assert.equal(r.scope_availability.timing,true);
  assert.throws(()=>D.projectRelation(d,"r1",["timing","text"],"corrected_timing"),fail("invalid_scope"));
  assert.equal(D.projectRelation(d,"r1",["timing"],"corrected_timing").operation,"timing");
});
test("rest and unit segmentation deltas preserve literal space and scope",()=>{
  const d=D.compare(snapshot("literal_timed_rest")),r=d.relations[0];
  assert.equal(r.operation,"rest");assert.ok(r.changes.includes("rest_changed"));
  assert.deepEqual(r.deltas.units[1],{index:1,rest:true,start_cs:0,end_cs:10,duration_cs:10});
  const p=D.projectRelation(d,"r1",["timing","text"],"corrected_timing");
  assert.equal(p.operation,"rest");assert.equal(p.payload.text.before[0].units[1].text," ");
  assert.equal(p.payload.timing.after[0].units[1].rest,true);
});
test("ambiguous repeats, restructures and reorder cannot be projected as positive labels",()=>{
  for(const name of ["repeated_text_tie","many_to_many_restructure","reordered_rows","different_text_uncertain"]){
    const d=D.compare(snapshot(name));
    assert.ok(d.counts.ambiguous_relations>=1);
    for(const r of d.relations.filter(r=>r.ambiguous)){
      assert.deepEqual(r.decisions,["uncertain","skip"]);
      assert.throws(()=>D.projectRelation(d,r.id,["timing"],"corrected_timing"),fail("relation_not_approved"));
    }
  }
  const d=D.compare(snapshot("repeated_text_tie","paired"));
  assert.ok(d.relations.filter(r=>r.ambiguous).every(r=>r.relation_status==="ambiguous"));
});
test("status-only, no-op and repeated identical rows are not corrections",()=>{
  for(const name of ["identical_payload","duplicate_identical_noop","check_only"]){
    const d=D.compare(snapshot(name));
    assert.equal(d.has_correction,false);assert.equal(d.counts.changed_relations,0);
    assert.equal(d.counts.correction_candidates,0);
  }
  const d=D.compare(snapshot("check_only"));
  assert.equal(d.relations[0].before_status[0].status,"CHECK");
  assert.deepEqual(d.relations[0].before_status[0].reason_codes,["UNIT_DURATION"]);
  assert.deepEqual(d.relations[0].decisions,["uncertain","skip"]);
  const noop=D.compare(snapshot("identical_payload"));
  assert.throws(()=>D.projectRelation(noop,"r1",["statistics"],"skip"),fail("relation_not_approved"));
  assert.equal(D.projectRelation(noop,"r1",["statistics"],"confirmed_unchanged").operation,"unchanged");
});
test("style stays deliberate local style; mixed timing/text chooses requested operation",()=>{
  const d=D.compare(snapshot("signed_timing_unit_gap"));
  const style=D.projectRelation(d,"r1",["timing"],"intentional_style");
  assert.equal(style.event_kind,"personal_style");assert.equal(style.operation,"style");
  const s=snapshot("unicode_text_replacement");
  s.edited.lines[0].end_cs=110;
  const mixed=D.compare(s);
  assert.equal(D.projectRelation(mixed,"r1",["timing"],"corrected_timing").operation,"timing");
  assert.equal(D.projectRelation(mixed,"r1",["text"],"corrected_text").operation,"text");
});
test("ASS k/kf import maps exact canonical gaps without fabricating changes",()=>{
  const source=fs.readFileSync(path.join(__dirname,"../frontend/studio.js"),"utf8");
  const ctx=vm.createContext({document:{getElementById:()=>null,querySelector:()=>null}});
  vm.runInContext(source.slice(0,source.lastIndexOf("\nwire();")),ctx);
  const line={start:10,end:110,text:"ta na",review:true,words:[
    {text:"ta ",start:10,end:40},{text:"na",start:50,end:100}
  ]};
  const a=S.projectRows({lines:clone(ctx.editReadASS(ctx.editASS([line],"k")))});
  const b=S.projectRows({lines:clone(ctx.editReadASS(ctx.editASS([line],"kf")))});
  const d=D.compare({source:a.payload,edited:b.payload,source_status:a.statuses,edited_status:b.statuses,provenance:{pairing:"unpaired"}});
  assert.equal(d.has_correction,false);assert.equal(d.counts.changed_relations,0);
  assert.equal(d.relations[0].before[0].units[1].start_cs,50);
});
test("bounded large unmatched block fails closed while retaining exact index coverage",()=>{
  const n=320,make=prefix=>Array.from({length:n},(_,i)=>({start_cs:i*20,end_cs:i*20+10,text:prefix+i,units:[]}));
  const s={source:{format:"studio-subtitle-v1",lines:make("x")},edited:{format:"studio-subtitle-v1",lines:make("z")},
    source_status:Array.from({length:n},()=>({status:"OK",reason_codes:[]})),
    edited_status:Array.from({length:n},()=>({status:"OK",reason_codes:[]})),provenance:{pairing:"unpaired"}};
  const d=D.compare(s);account(s,d);
  assert.equal(d.relations.length,1);assert.equal(d.relations[0].ambiguity_reason,"bounded_alignment");
  assert.equal(d.counts.correction_candidates,0);
});
test("fresh projected synthetic fixtures match persisted cross-language receipts",async()=>{
  for(const p of projected){
    const s=snapshot(p.fixture),d=D.compare(s);
    const projection=D.projectRelation(d,p.relation_id,p.scopes,p.decision);
    for(const key of ["event_kind","operation","decision","relation_status","payload"])assert.deepEqual(projection[key],p.record[key],p.fixture);
    assert.equal(await C.canonicalDigest(s.source),p.record.provenance.source_revision);
    assert.equal(await C.canonicalDigest(s.edited),p.record.provenance.edited_revision);
  }
});
