"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const p=require("../frontend/history_privacy.js");
const job={id:"a".repeat(32),params:{original_filename:"IDENTIFYING_PERSON_CANARY.wav",media_file:"media.wav"}};
test("neutral defaults ignore source filenames and raw names; optional ASS base only affects ASS",()=>{
  assert.equal(p.displayTitle(job),"Project aaaaaaaaaa");
  assert.equal(p.exportBase(job,true),"project-aaaaaaaaaa");
  const named={...job,studio_display:{song_title:"PERSONAL_SONG_CANARY",ass_basename:"PRIVATE_ASS_CANARY"}};
  assert.equal(p.displayTitle(named),"PERSONAL_SONG_CANARY");
  assert.equal(p.exportBase(named,false),"project-aaaaaaaaaa");
  assert.equal(p.exportBase(named,true),"PRIVATE_ASS_CANARY");
  const other={...named,id:"b".repeat(32)};
  assert.equal(p.displayTitle(other),p.displayTitle(named));
  assert.notEqual(p.exportBase(other,false),p.exportBase(named,false));
});
test("unsafe ASS base falls back without path or source name",()=>{
  for(const name of ["C:\\private\\file.ass","../file","CON","bad.", "bad\n","/root","bad|"]){
    assert.equal(p.exportBase({...job,studio_display:{ass_basename:name}},true),"project-aaaaaaaaaa");
  }
  assert.equal(p.exportBase(undefined,true),"project-local");
});
const item={project_key:"a".repeat(12)+"4"+"b".repeat(3)+"8"+"c".repeat(15),
            model_version:"timing-v2-default",line_count:3,check_count:1};
const stats={enabled:true,limit:200,retained:1,pending:1,records:[item]};
test("statistics summary aggregates allowlisted counts only",()=>{
  assert.deepEqual(p.summary(stats),{enabled:true,records:1,pending:1,limit:200,lines:3,checks:1});
  assert.deepEqual(p.summary({enabled:false,limit:200,retained:0,pending:0,records:[]}),
                    {enabled:false,records:0,pending:0,limit:200,lines:0,checks:0});
});
test("unexpected fields, nonrandom keys and unbounded counts rejected",()=>{
  for(const bad of [{...item,job_id:job.id},{...item,model_version:"PRIVATE_CANARY"},
                     {...item,project_key:job.id},{...item,line_count:-1},{...item,check_count:4},
                     {...item,line_count:1.5}]){
    assert.throws(()=>p.summary({...stats,records:[bad]}));
  }
  assert.throws(()=>p.summary({...stats,job_id:job.id}));
  assert.throws(()=>p.summary({...stats,pending:200}));
  assert.throws(()=>p.summary({...stats,retained:2,records:[item,item]}));
});
test("Studio hook reserves only direct generate and uses neutral export names",()=>{
  const source=fs.readFileSync(path.join(__dirname,"../frontend/studio.js"),"utf8");
  assert.equal((source.match(/form\.append\("studio_statistics","true"\)/g)||[]).length,1);
  assert.match(source,/safeBase\(true\)\+\(mode==="plain"/);
  assert.match(source,/link\.download=\(fromJob\?safeBase\(true\)/);
  assert.doesNotMatch(source,/function jobName\(job\).*original_filename/);
});
