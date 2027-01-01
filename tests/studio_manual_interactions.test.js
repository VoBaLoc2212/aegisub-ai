"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../frontend/studio.js"),"utf8");
const ctx=vm.createContext({document:{getElementById:()=>null,querySelector:()=>null}});
vm.runInContext(source.slice(0,source.lastIndexOf("\nwire();")),ctx);
const json=x=>JSON.parse(JSON.stringify(x));
const line={start:50,end:200,text:"ka\u0301na",review:true,words:[{text:"ka\u0301",start:55,end:110},{text:"na",start:120,end:195}]};
test("manual keyboard dispatch reserves Ctrl+P and Space only in editor scope",()=>{
  const editor={matches:()=>true},row={matches:()=>false};
  const event=(key,target=row,extra={})=>({key,target,ctrlKey:false,metaKey:false,altKey:false,shiftKey:false,...extra});
  assert.equal(ctx.editKeyboardAction(event(" "),editor,false),"Listen");
  assert.equal(ctx.editKeyboardAction(event(" ",editor),editor,false),undefined);
  assert.equal(ctx.editKeyboardAction(event("p",editor,{ctrlKey:true}),editor,false),"Play");
  assert.equal(ctx.editKeyboardAction(event("p",row,{metaKey:true}),editor,false),"Play");
  assert.equal(ctx.editKeyboardAction(event(" ",row,{isComposing:true}),editor,false),undefined);
  assert.equal(ctx.editKeyboardAction(event("Enter",editor),editor,false),"Apply");
  assert.equal(ctx.editKeyboardAction(event("Enter",editor,{ctrlKey:true}),editor,false),"Listen");
});
test("scoped end boundary never advances to next line and loop returns to start",()=>{
  assert.equal(ctx.editPlaybackRange(50,200,300),true);
  for(const args of [[50,50,300],[-1,50,300],[50,310,300],[50.5,200,300]])assert.equal(ctx.editPlaybackRange(...args),false);
  const r={start:50,end:200};
  assert.equal(ctx.editPlaybackBoundary(r,1.999,false),null);
  assert.deepEqual(json(ctx.editPlaybackBoundary(r,2.005,false)),{seek:2,pause:true});
  assert.deepEqual(json(ctx.editPlaybackBoundary(r,2.005,true)),{seek:.5,pause:false});
  assert.equal(ctx.editPlaybackBoundary(null,4,false),null);
});
test("grapheme-safe split, merge and old gaps are preserved",()=>{
  assert.deepEqual(json(ctx.editGraphemes(line.text)).map(x=>x.text),["k","a\u0301","n","a"]);
  assert.deepEqual(Array.from(ctx.editSplitDraft(line).cuts),[3]);
  assert.equal(ctx.editSplitWords(line,line.text,[2]),null); // inside combining cluster
  const split=json(ctx.editSplitWords(line,line.text,[1,3]));
  assert.equal(split.text,line.text);assert.equal(split.review,true);
  assert.deepEqual(split.words,[{text:"k",start:55,end:83},{text:"a\u0301",start:83,end:110},{text:"na",start:120,end:195}]);
  const merged=json(ctx.editSplitWords(line,line.text,[]));
  assert.deepEqual(merged.words,[{text:line.text,start:55,end:195}]);
  assert.equal(line.words.length,2);
});
test("custom split plain text preserves whitespace and rejects collapsed or empty units",()=>{
  const text="  a👩‍💻 b ",plain={start:0,end:100,text,words:[],review:false};
  const plan=ctx.editSplitDraft(plain);
  const parts=json(ctx.editSplitWords(plain,plan.text,plan.cuts));
  assert.equal(parts.words.map(w=>w.text).join(""),text);
  assert.equal(parts.words.at(-1).end,100);
  assert.ok(ctx.editGraphemes(text).some(g=>g.text==="👩‍💻"));
  assert.equal(ctx.editSplitWords({...plain,end:1},text,plan.cuts),null);
  assert.equal(ctx.editSplitWords(plain,text,[1]),null);
  const piped=ctx.editSplitDraft({...plain,text:"ka|na"});
  assert.equal(piped.text,"kana");assert.deepEqual(Array.from(piped.cuts),[2]);
});
test("wave unit boundaries preserve positive integer timing, gaps and touching neighbors",()=>{
  const contiguous={...line,words:[{text:"ka\u0301",start:50,end:110},{text:"na",start:110,end:200}]};
  const moved=json(ctx.editMoveUnitEdge(contiguous,0,"end",130));
  assert.equal(moved.words[0].end,130);assert.equal(moved.words[1].start,130);
  const clamped=json(ctx.editMoveUnitEdge(contiguous,1,"start",1000));
  assert.equal(clamped.words[1].start,199);assert.equal(clamped.words[0].end,199);
  const gap=json(ctx.editMoveUnitEdge(line,0,"end",160));
  assert.equal(gap.words[0].end,120);assert.equal(gap.words[1].start,120);
  assert.equal(ctx.editMoveUnitEdge(line,0,"start",1.5),null);
  assert.equal(line.words[0].end,110);
  assert.equal(ctx.editHandleAt(contiguous,50,2,false).kind,"line");
  assert.equal(ctx.editHandleAt(contiguous,50,2,true).kind,"unit");
  assert.equal(ctx.editHandleAt(contiguous,110,2,true,1).index,1);
  assert.equal(ctx.editHandleAt(contiguous,150,2,true),null);
});
test("in-app confirmation protects destructive action and restores focus",async()=>{
  function element(tag){
    const n={tag,children:[],attrs:{},isConnected:true,open:false,textContent:"",append(...children){this.children.push(...children)},setAttribute(k,v){this.attrs[k]=v},focus(){focused=this},remove(){this.isConnected=false},showModal(){this.open=true},close(){this.open=false;this.onclose?.()}};
    return n;
  }
  let focused;const old=element("button"),body=element("body");
  const document={documentElement:{lang:"en"},activeElement:old,body,getElementById:()=>null,querySelector:()=>null,createElement:element};
  const local=vm.createContext({document});
  vm.runInContext(source.slice(0,source.lastIndexOf("\nwire();")),local);
  let promise=local.confirmInApp("Confirm removal",{destructive:true});
  let dialog=body.children.at(-1),actions=dialog.children.at(-1);
  assert.equal(dialog.attrs["aria-describedby"],"studioConfirmMessage");
  assert.equal(focused,actions.children[0]);assert.equal(actions.children[1].className,"danger");
  actions.children[0].onclick();assert.equal(await promise,false);assert.equal(focused,old);
  promise=local.confirmInApp("Confirm removal");dialog=body.children.at(-1);dialog.oncancel({preventDefault(){}});
  assert.equal(await promise,false);
  promise=local.confirmInApp("Confirm removal");body.children.at(-1).children.at(-1).children[1].onclick();
  assert.equal(await promise,true);
  assert.doesNotMatch(source,/\b(?:window\.)?(?:alert|confirm)\s*\(/);
});

test("nearest split cuts have deterministic geometry and no illegal endpoints",()=>{
  const points=[{offset:1,x:10},{offset:3,x:22},{offset:4,x:40}];
  assert.equal(ctx.editNearestCut(points,11),1);
  assert.equal(ctx.editNearestCut(points,16),1); // equal distance chooses the earlier boundary
  assert.equal(ctx.editNearestCut([{offset:1,x:10},{offset:2,x:12}],10.5,new Set([2])),2); // nearby existing cut takes precedence
  assert.equal(ctx.editNearestCut(points,39),4);
  assert.equal(ctx.editNearestCut([],30),null);
  assert.equal(ctx.editNearestCut(points,NaN),null);
  assert.deepEqual(points.map(p=>p.offset),[1,3,4]);
});
test("wave click identifies only a true word region, not gaps or end boundary",()=>{
  assert.equal(ctx.editUnitAt(line,55),0);
  assert.equal(ctx.editUnitAt(line,109),0);
  assert.equal(ctx.editUnitAt(line,110),-1);
  assert.equal(ctx.editUnitAt(line,119),-1);
  assert.equal(ctx.editUnitAt(line,120),1);
  assert.equal(ctx.editUnitAt(line,195),-1);
});
test("native karaoke strip uses one duration control and no spacer buttons",()=>{
  assert.match(source,/id="meUnitCs" type="number"/);
  assert.match(source,/const ch=el\("span",g.text,"me-grapheme"\)/);
  assert.doesNotMatch(source,/el\("button",splitSession.cuts.has/);
  assert.match(source,/strip.onpointermove/);
  assert.match(source,/ctx.textBaseline="top"/);assert.match(source,/ctx.textAlign=wide\?"center":"left"/);
});
