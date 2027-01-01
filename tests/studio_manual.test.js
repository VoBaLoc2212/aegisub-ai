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
test("retiming scales unit positions and rejects collapsed intervals",()=>{
  const l=ctx.editRetime(line,100,420);
  assert.equal(l.words[1].start,220);assert.ok(ctx.editValid(l));
  assert.equal(line.words[1].start,110);
  assert.ok(!ctx.editValid(ctx.editRetime(line,0,1)));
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
