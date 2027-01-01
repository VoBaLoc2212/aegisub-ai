"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../frontend/studio.js"),"utf8");
const ctx=vm.createContext({document:{getElementById:()=>null,querySelector:()=>null}});
vm.runInContext(source.slice(0,source.lastIndexOf("\nwire();")),ctx);
const line={start:50,end:210,text:"A, B",review:true,words:[
  {text:"A, ",start:60,end:96},{text:"B",start:110,end:200}
]};
test("manual timestamps round-trip centiseconds and reject invalid minutes",()=>{
  for(const n of [0,1,5999,6000,359999,360000,3599999])
    assert.equal(ctx.editTime(ctx.editStamp(n)),n);
  assert.ok(Number.isNaN(ctx.editTime("0:60:00.00")));
  assert.ok(Number.isNaN(ctx.editTime("0:01:99.00")));
});
test("ASS round trips preserve CHECK, comma, gaps and karaoke units",()=>{
  for(const mode of ["k","kf"]){
    const ass=ctx.editASS([line],mode);
    assert.ok(ass.includes("{\\k10}{\\"+mode+"36}A, {\\k14}"));
    assert.deepEqual(JSON.parse(JSON.stringify(ctx.editReadASS(ass))),[line]);
  }
  const plain=ctx.editReadASS(ctx.editASS([line],"plain"))[0];
  assert.equal(plain.text,line.text);assert.equal(plain.words.length,0);
});
test("Aegisub-style line retiming preserves absolute unit edges and explicit gaps",()=>{
  const l=ctx.editRetime(line,80,420);
  assert.deepEqual(JSON.parse(JSON.stringify(l.words)),[
    {text:"A, ",start:80,end:96},{text:"B",start:110,end:200}
  ]);
  assert.ok(ctx.editValid(l));assert.equal(line.words[1].start,110);
  assert.equal(ctx.editRetime(line,100,420),null);
  assert.equal(ctx.editRetime(line,0,1),null);
  const expanded=ctx.editRetime(line,20,420);
  assert.deepEqual(JSON.parse(JSON.stringify(expanded.words)),line.words); // preserve implicit lead/trail
});
test("touching line and unit edges stay synchronized with positive durations",()=>{
  const base={start:100,end:300,text:"a b",review:true,words:[
    {text:"a",start:100,end:150},{text:" ",start:150,end:200,rest:true},{text:"b",start:200,end:300}
  ]};
  let l=ctx.editRetime(base,80,330);
  assert.deepEqual(JSON.parse(JSON.stringify(l.words.map(w=>[w.start,w.end]))),[[80,150],[150,200],[200,330]]);
  l=ctx.editRetime(l,120,250);
  assert.deepEqual(JSON.parse(JSON.stringify(l.words.map(w=>[w.start,w.end]))),[[120,150],[150,200],[200,250]]);
  assert.equal(ctx.editRetime(l,150,250),null);
  assert.equal(ctx.editRetime(l,120,200),null);
  assert.equal(ctx.editRetime(l,NaN,250),null);
  assert.equal(ctx.editRetime(l,120,120),null);
  assert.equal(ctx.editRetime(l,120,3600000),null);
  assert.equal(ctx.editStatus(ctx.editCommittedLine(base,l)),"EDITED");
  assert.equal(base.start,100);assert.equal(base.end,300);assert.equal(l.words[1].rest,true);
  for(const mode of ["k","kf"]){
    const exported=ctx.editASS([l],mode),back=ctx.editReadASS(exported)[0];
    assert.deepEqual(JSON.parse(JSON.stringify(back)),JSON.parse(JSON.stringify(l)));
    assert.equal([...exported.matchAll(/\{\\k(?:f)?(\d+)\}/g)].reduce((n,m)=>n+Number(m[1]),0),l.end-l.start);
    assert.deepEqual(JSON.parse(JSON.stringify(ctx.karaokeTimeline(l))),JSON.parse(JSON.stringify(l.words.map(({text,start,end})=>({text,start,end})))));
  }
  const single={start:50,end:100,text:"a",words:[{text:"a",start:50,end:100}]};
  assert.deepEqual(JSON.parse(JSON.stringify(ctx.editRetime(single,60,110).words)),[{text:"a",start:60,end:110}]);
  const plain={...single,words:[]};assert.deepEqual(JSON.parse(JSON.stringify(ctx.editRetime(plain,100,150).words)),[]);
});
test("manual ASS rejects malformed or styled dialogue and escapes override syntax",()=>{
  assert.throws(()=>ctx.editReadASS("Dialogue: 0,0:00:00.00,0:00:02.00,Lyrics,,0,0,0,,{\\pos(0,0)}Test"));
  assert.throws(()=>ctx.editASS([{...line,end:0}],"kf"));
  assert.throws(()=>ctx.editASS([],"plain"));
  assert.ok(!ctx.editASS([{...line,words:[],text:"{\\b1}Example\nDialogue:"}],"plain").includes("{\\b1}"));
});
test("word allocation preserves Unicode text and the last centisecond",()=>{
  const words=ctx.editUnits("một hai ba",5,105);
  assert.equal(words.map(w=>w.text).join(""),"một hai ba");
  assert.equal(words.at(-1).end,105);
  assert.ok(words.every((w,i)=>w.start<w.end&&(!i||words[i-1].end===w.start)));
});
test("CHECK transitions to EDITED only on a committed correction or explicit CHECK clearance",()=>{
  const copy=()=>structuredClone(line);
  assert.equal(ctx.editStatus(line),"CHECK");
  assert.equal(ctx.editStatus(ctx.editCommittedLine(line,copy())),"CHECK");
  const metadata=copy();metadata.words[0].rest=false;
  assert.equal(ctx.editStatus(ctx.editCommittedLine(line,metadata)),"CHECK");
  for(const edited of [
    {...copy(),text:"C, B",words:[{...line.words[0],text:"C, "},line.words[1]]},
    ctx.editRetime(line,50,220),
    {...copy(),words:[{...line.words[0],end:100},line.words[1]]},
    {...copy(),words:[]},
    {...copy(),review:false}
  ]){
    assert.ok(ctx.editValid(edited));
    const result=ctx.editCommittedLine(line,edited);
    assert.equal(ctx.editStatus(result),"EDITED");assert.equal(result.review,false);assert.equal(result.edited,true);
    assert.equal(line.review,true);assert.equal(line.edited,undefined);
  }
});
test("explicit re-check and further edits preserve meaningful status",()=>{
  const edited=ctx.editCommittedLine(line,{...line,review:false});
  assert.equal(ctx.editStatus(ctx.editCommittedLine(edited,{...edited,end:220})),"EDITED");
  const flagged=ctx.editCommittedLine(edited,{...edited,review:true});
  assert.equal(ctx.editStatus(flagged),"CHECK");assert.equal(flagged.edited,undefined);
  const ok={...line,review:false};
  assert.equal(ctx.editStatus(ctx.editCommittedLine(ok,{...ok,end:220})),"OK");
  assert.equal(ctx.editStatus(ctx.editCommittedLine(undefined,ok)),"OK");
});
test("EDITED Name round-trips in k, kf and plain without upgrading untouched rows",()=>{
  const edited=ctx.editCommittedLine(line,{...line,review:false}),ok={...line,review:false};
  for(const mode of ["k","kf","plain"]){
    const ass=ctx.editASS([line,edited,ok],mode),rows=ctx.editReadASS(ass);
    assert.match(ass,/,Lyrics,EDITED,0,0,0,,/);
    assert.deepEqual(Array.from(rows,ctx.editStatus),["CHECK","EDITED","OK"]);
    assert.equal(rows[1].review,false);assert.equal(rows[1].edited,true);
    assert.equal(rows[1].text,line.text);assert.equal(ctx.editASS(rows,mode),ass);
  }
});
test("fine horizontal waveform zoom reaches 10 cs and stays monotonic",()=>{
  assert.equal(ctx.editZoomSpan(0),6000);assert.equal(ctx.editZoomSpan(100),10);
  let previous=6000;
  for(let n=0;n<=100;n++){
    const width=ctx.editZoomSpan(n);
    assert.ok(width<=previous&&width>=10);previous=width;
    assert.ok(Math.abs(ctx.editZoomLevel(width)-n)<=1);
  }
  assert.deepEqual(JSON.parse(JSON.stringify(ctx.editWaveViewport(10,250,1000))),{left:245,right:255});
  assert.deepEqual(JSON.parse(JSON.stringify(ctx.editWaveViewport(10,0,1000))),{left:0,right:10});
  assert.deepEqual(JSON.parse(JSON.stringify(ctx.editWaveViewport(10,1000,1000))),{left:990,right:1000});
  assert.deepEqual(JSON.parse(JSON.stringify(ctx.editWaveViewport(800,250,500))),{left:0,right:500});
  assert.deepEqual(JSON.parse(JSON.stringify(ctx.editWaveViewport(10,1,3))),{left:0,right:3});
  assert.equal(ctx.editWaveGain(0),.25);assert.equal(ctx.editWaveGain(50),1);assert.equal(ctx.editWaveGain(100),4);
});
test("AI Manual Editor stays result-only; standalone ASS entry is outside Section 01",()=>{
  assert.ok(!source.includes('manualNew'));
  assert.match(source,/\$\("retryControls"\)\.insertAdjacentElement\("beforebegin",b\)/);
  assert.match(source,/b.onclick=\(\)=>openManual\(true\)/);
  assert.match(source,/\$\("resultEmpty"\)\.append\(standalone\);standalone.onclick=\(\)=>openManual\(false\)/);
});
test("saved manual timeline updates edited rows and preserves unchanged AI metadata",()=>{
  const untouched={start:250,end:350,text:"demo",words:[],review:false,confidence:.9,recovered:true};
  const base={duration:400,lines:[{...line,confidence:.22,review_reasons:["timing"]},untouched],export:{stale:true}};
  const before=JSON.stringify(base),rows=ctx.editResultRows(base);
  rows[0]=ctx.editCommittedLine(rows[0],ctx.editRetime(rows[0],50,230));
  const result=ctx.editBuildResult(base,rows,"job-a");
  assert.equal(result.manual_edited,true);assert.equal(result.source_job_id,"job-a");
  assert.equal(ctx.editStatus(result.lines[0]),"EDITED");assert.equal(result.lines[0].confidence,undefined);
  assert.equal(result.lines[1].confidence,.9);assert.equal(result.lines[1].recovered,true);
  assert.equal(result.export,undefined);assert.equal(JSON.stringify(base),before);
  const units=ctx.karaokeTimeline(result.lines[0]);
  assert.equal(units[1].start,110);assert.equal(ctx.karaokeFraction(units[1],110,"kf"),0);
  assert.equal(ctx.karaokeFraction(units[1],units[1].end,"kf"),1);
  assert.equal(ctx.editStatus(ctx.editReadASS(ctx.editExportPayload(result,"/render?karaoke=true&tag=kf").content)[0]),"EDITED");
  assert.equal(ctx.editReadASS(ctx.editExportPayload(result,"/render?karaoke=false&tag=kf").content)[0].words.length,0);
  assert.equal(JSON.parse(ctx.editExportPayload(result,"/artifacts/result.json").content).lines[0].end,230);
  assert.equal(JSON.parse(ctx.editExportPayload(result,"/artifacts/words.json").content).words.at(-1).plain,true);
  assert.equal(ctx.editExportPayload(result,"/artifacts/lyrics.txt").content,"A, B\ndemo");
});
test("per-job timeline restoration is isolated, validates rows and retains legacy saved data",()=>{
  const base={duration:400,lines:[line]},rows=ctx.editResultRows(base);
  rows[0]=ctx.editCommittedLine(rows[0],ctx.editRetime(rows[0],50,230));
  const storage=new Map([[ctx.editTimelineKey("a"),JSON.stringify({version:1,lines:rows})],["studio.manual.v1:b",JSON.stringify({lines:rows})]]);
  ctx.window={localStorage:{getItem:k=>storage.get(k)??null}};
  assert.equal(ctx.editLoadSavedResult("a",base).lines[0].end,230);
  assert.equal(ctx.editLoadSavedResult("b",base).lines[0].end,230);
  assert.equal(ctx.editLoadSavedResult("c",base),null);
  storage.set(ctx.editTimelineKey("b"),JSON.stringify({version:1,lines:ctx.editResultRows(base)}));
  assert.equal(ctx.editLoadSavedResult("b",base),null);
  storage.set(ctx.editTimelineKey("a"),'{"lines":[{"text":"invalid"}]}');
  assert.equal(ctx.editLoadSavedResult("a",base),null);
});
test("editor uses one Save changes action, no clear-draft action",()=>{
  assert.match(source,/btn\("Save",t\("Lưu thay đổi","Save changes"\)/);
  assert.ok(!source.includes('q("Clear")'));
  assert.match(source,/state\.editedResult=updated;state\.result=updated\|\|base/);
});
test("wheel pan moves forward/back proportionally, clamped to the same viewport",()=>{
  assert.equal(ctx.editWheelPanTarget(100,400,1000,100,0),200);
  assert.equal(ctx.editWheelPanTarget(100,400,1000,-100,0),0);
  assert.equal(ctx.editWheelPanTarget(100,400,1000,3,1),200);
  assert.equal(ctx.editWheelPanTarget(100,400,1000,1,2),500);
  assert.equal(ctx.editWheelPanTarget(5,10,500,-100,0),2);
  assert.equal(ctx.editWheelPanTarget(5,10,500,1,0),6);
  assert.equal(ctx.editWheelPanTarget(490,100,500,1000,0),500);
  assert.equal(ctx.editWheelPanTarget(0,100,0,120,0),0);
  assert.equal(ctx.editWheelPanTarget(300,100,500,0,0),300);
  assert.equal(ctx.editWheelPanTarget(300,100,500,NaN,0),300);
});
test("waveform click selects without invoking autoplay, wheel is scoped to canvas",()=>{
  const click=source.slice(source.indexOf("function finishWaveClick"),source.indexOf("canvas.onpointerup"));
  assert.match(click,/clearPlayback\(\);media\.pause\(\);selectedUnit=c\.unit;units\(\);paint\(\)/);
  assert.doesNotMatch(click,/auditionUnit\(/);
  assert.match(source,/canvas\.addEventListener\("wheel",e=>\{/);
  assert.match(source,/if\(e\.ctrlKey\|\|e\.metaKey\)return;/);
  assert.match(source,/if\(drag\|\|waveClick\)return;/);
  assert.match(source,/\},\{passive:false\}\);/);
});

test("saved import provenance survives identical source rows, while normal identical edits stay original",()=>{
  const base={duration:400,lines:[line]},store=new Map();
  const storage={getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v)};
  ctx.window={localStorage:storage};
  const token=ctx.editStorageRevision("job");
  ctx.editWriteRevision("job",base.lines,"imported",token);
  assert.equal(ctx.editReadSavedTimeline("job",true).origin,"imported");
  assert.equal(ctx.editLoadSavedResult("job",base).manual_edited,true);
  assert.equal(ctx.editSameRows(ctx.editResultRows(base),ctx.editResultRows(ctx.editLoadSavedResult("job",base))),true);
  ctx.editWriteRevision("job",base.lines,"editor",ctx.editStorageRevision("job"));
  assert.equal(ctx.editLoadSavedResult("job",base),null);
});
test("storage failure and stale revision cannot overwrite last saved bytes",()=>{
  const map=new Map(),storage={getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,v)};
  const id="revision",token=ctx.editStorageRevision(id,storage);
  const saved=ctx.editWriteRevision(id,[line],"editor",token,storage);
  const old=storage.getItem(ctx.editTimelineKey(id));
  const failing={...storage,setItem(){throw Error("quota")}};
  assert.throws(()=>ctx.editWriteRevision(id,[line],"imported",saved,failing),/quota/);
  assert.equal(storage.getItem(ctx.editTimelineKey(id)),old);
  assert.throws(()=>ctx.editWriteRevision(id,[line],"imported",token,storage),/saved_revision_changed/);
  assert.equal(storage.getItem(ctx.editTimelineKey(id)),old);
  const imported=ctx.editWriteRevision(id,[line],"imported",saved,storage);
  assert.equal(JSON.parse(imported.current).origin,"imported");
});
