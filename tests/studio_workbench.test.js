"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../frontend/studio.js"),"utf8");
const html=fs.readFileSync(path.join(__dirname,"../frontend/index.html"),"utf8");
const elements={timelineZoom:{value:"1"}};
const ctx=vm.createContext({document:{getElementById:id=>elements[id]||null,querySelector:()=>null}});
const entry=source.lastIndexOf("\nwire();");
assert(entry>0,"bootstrap boundary");
vm.runInContext(source.slice(0,entry),ctx);
function audio(channels){
 return {length:channels[0].length,numberOfChannels:channels.length,duration:channels[0].length/8000,getChannelData:i=>channels[i]};
}
test("actual min/max samples, silence and opposite-phase stereo",()=>{
 const result=ctx.waveformEnvelope(audio([[-.5,.3,0,0],[.5,-.2,0,0]]),2);
 assert.deepEqual(Array.from(result.min),[-.5,0]);
 assert.deepEqual(Array.from(result.max),[.5,0]);
});
test("waveform envelope bounded and ignores nonfinite values",()=>{
 const result=ctx.waveformEnvelope(audio([[1,NaN,Infinity,-2]]),3);
 assert.equal(result.min.length,3);
 assert.equal(result.max.length,3);
 assert.equal(Math.min(...result.min),-1);
 assert.equal(Math.max(...result.max),1);
 assert.throws(()=>ctx.waveformEnvelope(audio([[]])));
});
test("zoom viewport follows playhead and clamps to recording",()=>{
 const view=()=>JSON.parse(JSON.stringify(ctx.timelineView(1000)));
 assert.deepEqual(view(),{start:0,end:1000,span:1000});
 elements.timelineZoom.value="4";
 vm.runInContext("state.playhead=500",ctx);
 assert.deepEqual(view(),{start:375,end:625,span:250});
 vm.runInContext("state.playhead=0",ctx);
 assert.deepEqual(view(),{start:0,end:250,span:250});
 vm.runInContext("state.playhead=1000",ctx);
 assert.deepEqual(view(),{start:750,end:1000,span:250});
});
test("all production DOM controls have exactly one ID",()=>{
 const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
 assert.equal(new Set(ids).size,ids.length);
 const referenced=new Set([...source.matchAll(/\$\("([^"]+)"\)/g)].map(m=>m[1]));
 referenced.delete("aegisubKey"); // optional legacy API key fallback
 for(const id of referenced)assert(ids.includes(id),"missing id: "+id);
 assert(/id="lineStart" readonly/.test(html));
 assert(/id="lineText" readonly/.test(html));
 assert(/id="timeline" tabindex="0"/.test(html));
});
