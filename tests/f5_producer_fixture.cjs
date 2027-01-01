/* Fixed invented cross-workflow fixture. No live storage, media, or network. */
"use strict";
const assert=require("node:assert/strict");
const Draft=require("../frontend/feedback_drafts.js"),Activity=require("../frontend/review_activity.js"),
      Snapshot=require("../frontend/feedback_snapshot.js"),Diff=require("../frontend/feedback_diff.js"),
      UI=require("../frontend/feedback_ui.js");
const uid=n=>"000000000000400080000000"+n.toString(16).padStart(8,"0");
const cp=x=>JSON.parse(JSON.stringify(x));let seq=200;
const makeId=()=>uid(++seq);
const job={id:process.argv[2]||uid(1),kind:"subtitles",status:"succeeded",
           params:{mode:"align_romaji",track:1,timing_model:"timing-default",
                   original_filename:"invented-private-name-CANARY.wav"}};
const original={lines:[
 {start:100,end:200,text:"ka na",review:true,words:[{start:100,end:140,text:"ka "},{start:140,end:200,text:"na"}]},
 {start:300,end:400,text:"tu na",review:true,words:[]}
],checkpoints:{timing:{id:"synthetic",sha256:"b".repeat(64)}}};
const rows=cp(original.lines);rows[0].end=210;rows[0].words[0].end=150;rows[0].words[1].start=150;rows[0].words[1].end=210;
rows[1].text="tu ma";
const input=origin=>({job,original,previousRows:cp(original.lines),saved:{status:"ready",job_id:job.id,key:"fixture",raw:"saved",rows,origin},isCurrent:()=>true});
function store(){const values=new Map();return {values,storage:{getItem:k=>values.get(k)??null,setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)}}}
async function draft(origin){
 const {values,storage}=store(),c=Draft.create({storage,storageKey:"fixture",withLock:fn=>Promise.resolve(fn()),
 createSnapshot:Snapshot.createSnapshot,compare:Diff.compare,now:()=>1000000,newGeneration:makeId});
 assert.equal((await c.capture(input(origin))).status,"off");
 await c.policy(true,["timing"]);
 assert.equal(c.summary().count,0);
 assert.equal((await c.capture(input(origin))).status,"captured");
 let repeats=0;for(let i=0;i<10;i++){const same={...input(origin),previousRows:rows};repeats+=((await c.capture(same)).status==="duplicate")}
 const record=JSON.parse(values.get("fixture")).drafts[0];
 assert.deepEqual(Object.keys(record.relations[0].payload),["timing"]);
 assert.ok(!("consent" in record)&&!("training_eligible" in record));
 return {origin:record.origin,relations:c.summary().relations,repeats,count:c.summary().count};
}
(async()=>{
 const manualDraft=await draft("editor"),importDraft=await draft("imported");
 const {values,storage}=store(),activity=Activity.create({storage,storageKey:"activity",withLock:fn=>Promise.resolve(fn()),makeId});
 assert.equal(activity.begin(job,original,"export"),null);
 await activity.setEnabled(true);
 for(const kind of Activity.KINDS)assert.equal((await activity.complete(activity.begin(job,original,kind))).status,"recorded");
 let duplicateActivity=0;for(let i=0;i<10;i++)duplicateActivity+=((await activity.complete(activity.begin(job,original,"export"))).status==="duplicate");
 const raw=values.get("activity");assert.ok(!raw.includes("CANARY")&&!raw.includes("ka na"));
 const m=await Snapshot.createSnapshot(input("editor")),i=await Snapshot.createSnapshot(input("imported"));
 assert.equal(m.provenance.pairing,"unpaired");assert.equal(i.provenance.pairing,"unpaired");
 const dm=Diff.compare(m),di=Diff.compare(i);
 const rel=(d,n)=>d.relations.find(r=>r.source_indices.length===1&&r.source_indices[0]===n);
 const timing=Diff.projectRelation(dm,rel(dm,0).id,["timing"],"corrected_timing");
 const imported=Diff.projectRelation(di,rel(di,0).id,["timing"],"corrected_timing");
 const text=Diff.projectRelation(dm,rel(dm,1).id,["text"],"corrected_text");
 const personal=Diff.projectRelation(dm,rel(dm,0).id,["timing"],"intentional_style");
 const now=()=>"2027-01-01T00:00:01.000Z";
 const localEvents=[UI.eventFor(m,timing,["timing"],makeId,now),UI.eventFor(i,imported,["timing"],makeId,now),
                    UI.eventFor(m,text,["text"],makeId,now),UI.eventFor(m,personal,["timing"],makeId,now)];
 assert.ok(localEvents.every(r=>r.consent.destination==="local_only"&&r.consent.purposes[0]==="local_review"&&!r.consent.rights_confirmed));
 process.stdout.write(JSON.stringify({job,original,source:m.source,corrected:m.edited,model:m.provenance.model_receipt,
   manualDraft,importDraft,activity:{count:activity.summary().count,counts:activity.summary().counts,duplicateActivity},
   localEvents,timing,imported,text,personal}));
})().catch(e=>{console.error(e);process.exitCode=1});
