"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
const {attempt}=require("./wl04_import_audit.cjs");
const header="[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n";
const row=(txt,effect="",style="Romaji",end="0:00:02.00")=>"Dialogue: 0,0:00:01.00,"+end+","+style+",,0,0,0,"+effect+","+txt;
const ref=(number)=>({number,start:100,end:200,text:"a b",words:[
  {start:110,end:130,text:"a"},{start:130,end:150,text:" ",rest:true},{start:150,end:180,text:"b"}]});
const text="{\\k10}{\\K20}a{\\ko20} {\\kf30}b{\\k20}";
const choice={style:"Romaji",layer:0,karaoke:true};
test("WL04 selected exact track retains k/K/ko/kf, whitespace rests and leading/trailing gaps",()=>{
 const r=attempt(header+row(text)+"\n"+row("{\\k100}other","","Japanese")+"\n"+row("translation","","English"),[ref(3)],choice);
 assert.equal(r.status,"exact");assert.deepEqual([r.totalEvents,r.validEvents,r.selectedEvents,r.unselectedEvents,r.excludedEvents],[3,3,1,2,0]);
 assert.deepEqual([r.referenceUnits,r.exactUnits,r.missingUnits,r.extraUnits],[3,3,0,0]);
});
test("WL04 a partial selected track retains supported units but counts each omitted event and unit",()=>{
 const r=attempt(header+row(text)+"\n"+row(text,"karaoke")+"\n"+row(text,"Scroll up;0;480;20")+"\n"+row("{\\k101}x"),[ref(3),ref(4),ref(5),ref(6)],choice);
 assert.equal(r.status,"partial");assert.deepEqual([r.referenceEvents,r.exactEvents,r.missingEvents,r.extraEvents],[4,1,3,0]);
 assert.deepEqual([r.referenceUnits,r.exactUnits,r.missingUnits,r.extraUnits],[12,3,9,0]);
 assert.deepEqual(r.reasons,{event_effect:2,invalid_karaoke_duration:1});
});
test("WL04 explicit choice required for ambiguity; unavailable choice and malformed source reject",()=>{
 const src=header+row(text)+"\n"+row(text,"","Japanese");
 assert.equal(attempt(src,[ref(3)]).status,"ambiguous");
 assert.equal(attempt(src,[ref(3)],{...choice,style:"missing"}).status,"rejected");
 assert.equal(attempt("[Events]\nDialogue: malformed",[ref(3)],choice).reason,"missing_events_format");
});
test("WL04 duplicate text cannot upgrade wrong identity, synthetic exact vs unsupported units counted",()=>{
 const r=attempt(header+row(text),[ref(4)],choice);
 assert.equal(r.status,"partial");assert.deepEqual([r.exactEvents,r.missingEvents,r.extraEvents,r.exactUnits,r.missingUnits,r.extraUnits],[0,1,1,0,3,3]);
 assert.throws(()=>attempt(header,[ref(3),ref(3)]),/invalid_oracle_event/);
});
test("WL04 all six fixture attempts reconcile by project, event and unit with no omitted failure",()=>{
 const src=header+row(text)+"\n"+row(text,"","Japanese");
 const runs=[
   attempt(header+row(text)+"\n"+row("{\\k100}other","","Japanese")+"\n"+row("translation","","English"),[ref(3)],choice),
   attempt(header+row(text)+"\n"+row(text,"karaoke")+"\n"+row(text,"Scroll up;0;480;20")+"\n"+row("{\\k101}x"),[ref(3),ref(4),ref(5),ref(6)],choice),
   attempt(src,[ref(3)]),attempt(src,[ref(3)],{...choice,style:"missing"}),
   attempt("[Events]\nDialogue: malformed",[ref(3)],choice),
   attempt(header+row(text),[ref(4)],choice)
 ];
 const statuses={};for(const r of runs){statuses[r.status]=(statuses[r.status]||0)+1;
   assert.equal(r.exactEvents+r.missingEvents,r.referenceEvents);
   assert.equal(r.exactEvents+r.extraEvents,r.selectedEvents);
   assert.equal(r.exactUnits+r.missingUnits,r.referenceUnits);
   assert.equal(r.exactUnits+r.extraUnits,r.selectedUnits);
   if(r.totalEvents!==null)assert.equal(r.validEvents+r.excludedEvents,r.totalEvents);
 }
 assert.deepEqual(statuses,{exact:1,partial:2,ambiguous:1,rejected:2});
 const sums=["referenceEvents","exactEvents","missingEvents","extraEvents","referenceUnits","exactUnits","missingUnits","extraUnits"].map(k=>runs.reduce((n,r)=>n+r[k],0));
 assert.deepEqual(sums,[9,2,7,1,27,6,21,3]);
});
