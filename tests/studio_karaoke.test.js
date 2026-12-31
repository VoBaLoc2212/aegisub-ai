"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
// Load production functions, without bootstrapping the DOM/backend in Node.
const source=fs.readFileSync(require("node:path").join(__dirname,"../frontend/studio.js"),"utf8");
const context=vm.createContext({document:{getElementById:()=>null,querySelector:()=>null}});
vm.runInContext(source.slice(0,source.lastIndexOf("\nwire();")),context);
const {karaokeTimeline,karaokeFraction,previewSafe}=context;
const line={start:20,end:110,text:"kana",words:[
  {start:25,end:55,text:" ka",plain:false},
  {start:65,end:100,text:"na",plain:false}
]};
const units=karaokeTimeline(line);
test("ASS gaps, leading whitespace, and endpoints are preserved",()=>{
  assert.deepEqual(JSON.parse(JSON.stringify(units)),[
    {start:25,end:55,text:"ka"},{start:65,end:100,text:"na"}
  ]);
  assert.equal(previewSafe("a{b}\\\t"),"a（b）＼ ");
});
test("k instantly fills at each onset and retains fill through gaps",()=>{
  for(const [cs,expected] of [[20,[0,0]],[24.99,[0,0]],[25,[1,0]],[55,[1,0]],[64.99,[1,0]],[65,[1,1]],[100,[1,1]]]){
    assert.deepEqual(Array.from(units,u=>karaokeFraction(u,cs,"k")),expected);
  }
});
test("kf sweeps, clamps and supports backward seeks without elapsed timers",()=>{
  for(const [cs,expected] of [[20,[0,0]],[25,[0,0]],[40,[.5,0]],[55,[1,0]],[60,[1,0]],[82.5,[1,.5]],[100,[1,1]],[40,[.5,0]]]){
    assert.deepEqual(Array.from(units,u=>karaokeFraction(u,cs,"kf")),expected);
  }
});
test("any plain or missing units use line-only fallback",()=>{
  assert.equal(karaokeTimeline({...line,words:[]}),null);
  assert.equal(karaokeTimeline({...line,words:[...line.words,{plain:true,start:100,end:110,text:"!"}]}),null);
});
test("clamps overlapping words and zero duration at onset",()=>{
  const actual=karaokeTimeline({...line,words:[{start:0,end:60,text:" a"},{start:55,end:130,text:" b"}]});
  assert.equal(actual[0].start,20);assert.equal(actual[1].start,60);assert.equal(actual[1].end,110);
  assert.equal(karaokeFraction({start:60,end:60},59,"kf"),0);
  assert.equal(karaokeFraction({start:60,end:60},60,"kf"),1);
});
