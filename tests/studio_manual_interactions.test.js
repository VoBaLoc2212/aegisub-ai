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
  assert.equal(ctx.editSplitWords(plain,text,[1]).words[0].rest,true);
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
  assert.equal(ctx.editHandleAt(contiguous,50,2,true).kind,"line");
  assert.equal(ctx.editHandleAt(contiguous,50,2,true,-1,false),null);
  assert.equal(ctx.editMoveUnitEdge(contiguous,0,"start",60),null);
  assert.equal(ctx.editMoveUnitEdge(contiguous,1,"end",195),null);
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

test("unified karaoke transaction repartitions current provisional timings, not original",()=>{
  const original={start:50,end:150,text:"kana",review:true,words:[{text:"ka",start:50,end:100},{text:"na",start:100,end:150}]};
  const session=ctx.editKaraokeSession(original);
  Object.assign(session,ctx.editToggleKaraokeCut(session,1));
  assert.deepEqual(json(session.working.words),[{text:"k",start:50,end:75},{text:"a",start:75,end:100},{text:"na",start:100,end:150}]);
  session.working=ctx.editMoveUnitEdge(session.working,1,"end",115);
  Object.assign(session,ctx.editToggleKaraokeCut(session,1));
  assert.deepEqual(json(session.working.words),[{text:"ka",start:50,end:115},{text:"na",start:115,end:150}]);
  Object.assign(session,ctx.editToggleKaraokeCut(session,3));
  assert.deepEqual(json(session.working.words),[{text:"ka",start:50,end:115},{text:"n",start:115,end:133},{text:"a",start:133,end:150}]);
  assert.equal(session.working.review,true);
  assert.deepEqual(original.words,[{text:"ka",start:50,end:100},{text:"na",start:100,end:150}]);
});
test("invalid provisional split retains exact working line and cut set",()=>{
  const l={start:50,end:51,text:"ka",review:false,words:[{text:"ka",start:50,end:51}]};
  const session=ctx.editKaraokeSession(l),before=json(session.working);
  assert.equal(ctx.editToggleKaraokeCut(session,1),null);
  assert.deepEqual(json(session.working),before);assert.equal(session.cuts.size,0);
  assert.equal(ctx.editHandleAt(line,50,0,false,-1,false),null); // outer line edge disabled
});
test("karaoke focused Space auditions unit while text and row Space keep their scope",()=>{
  const editor={matches:()=>true},row={matches:()=>false};
  const e={key:" ",target:row,ctrlKey:false,metaKey:false,altKey:false};
  assert.equal(ctx.editKeyboardAction(e,editor,false,true),"ListenUnit");
  assert.equal(ctx.editKeyboardAction(e,editor,false,false),"Listen");
  assert.equal(ctx.editKeyboardAction({...e,target:editor},editor,false,true),undefined);
  assert.equal(ctx.editKeyboardAction({...e,key:"p",ctrlKey:true},editor,false,true),"Play");
});

test("explicit whitespace rest has positive timing and round-trips ASS k/kf without fake lyrics",()=>{
  const l={start:0,end:100,text:"Hi | | ru",words:[],review:false};
  const session=ctx.editKaraokeSession(l);assert.equal(session.working.text,"Hi   ru");
  assert.equal(session.working.words.length,3);assert.equal(session.working.words[1].text," ");
  assert.equal(session.working.words[1].rest,true);
  assert.ok(session.working.words[1].end>session.working.words[1].start);
  for(const mode of ["k","kf"]){
    const back=ctx.editReadASS(ctx.editASS([session.working],mode))[0];
    assert.deepEqual(json(back),json(session.working));
  }
  session.working=ctx.editMoveUnitEdge(session.working,1,"end",70);
  assert.ok(session.working.words[1].end>session.working.words[1].start);
  assert.equal(session.working.words[1].rest,true);
  assert.equal(ctx.editIsRest(session.working.words[1]),true);
});
test("local waveform response validation refuses invalid clocks and magnitudes",()=>{
  const ok={duration_cs:3,step_cs:1,sample_rate:16000,peaks:[0,.5,1]};
  assert.equal(ctx.editValidWaveform(ok),true);
  for(const d of [{...ok,peaks:[0,.5]},{...ok,step_cs:2},{...ok,peaks:[0,Infinity,1]},{...ok,peaks:[0,-.1,1]},{...ok,duration_cs:0}])
    assert.equal(ctx.editValidWaveform(d),false);
});

test("Kara summary excludes rests from spoken count and distinguishes plain",()=>{
  assert.deepEqual(json(ctx.editKaraokeSummary({words:[]})),{karaoke:false,spoken:0,rests:0});
  assert.deepEqual(json(ctx.editKaraokeSummary({words:[{text:"plain",plain:true}]})),{karaoke:false,spoken:0,rests:0});
  assert.deepEqual(json(ctx.editKaraokeSummary({words:[{text:"Hi "},{text:" ",rest:true},{text:"ru"}]})),{karaoke:true,spoken:2,rests:1});
});

test("bare empty ASS karaoke tag canonicalizes to implicit gap without filler lyric",()=>{
  for(const mode of ["k","kf"]){
    const tag=n=>"{"+String.fromCharCode(92)+mode+n+"}";
    const source="Dialogue: 0,0:00:00.00,0:00:01.00,Lyrics,,0,0,0,,"+
      tag(30)+"Hi"+tag(20)+tag(50)+"ru";
    const imported=ctx.editReadASS(source);
    assert.equal(imported[0].text,"Hiru");
    assert.deepEqual(json(imported[0].words),[{text:"Hi",start:0,end:30},{text:"ru",start:50,end:100}]);
    assert.equal(imported[0].words.some(w=>w.rest),false);
    const exported=ctx.editASS(imported,mode);
    assert.ok(exported.includes("{"+String.fromCharCode(92)+"k20}"+tag(50)+"ru"));
    const again=ctx.editReadASS(exported);
    assert.deepEqual(json(again),json(imported));
    assert.equal(ctx.editASS(again,mode),exported);
  }
});

test("KA07 synthetic preview accept/reject/undo restores exact timing and rests without labels",()=>{
  const prototype=require("../examples/ka07/preview.js"),p=require("../examples/ka07/proposal.json"),original=structuredClone(p);
  const rejected=prototype.createSession(p);
  assert.deepEqual(rejected.snapshot().row,p.before);assert.deepEqual(rejected.reject().row,p.before);
  assert.equal(rejected.accept().status,"rejected");
  const session=prototype.createSession(p),accepted=session.accept();
  assert.deepEqual(accepted.row,p.after);assert.equal(accepted.training_allowed,false);
  assert.deepEqual(accepted.row.units[0],p.before.units[0]);assert.deepEqual(session.undo().row,p.before);
  assert.deepEqual(p,original);
  const modified=session.snapshot();modified.row.units[0].end_cs=999;assert.deepEqual(session.snapshot().row,p.before);
});
test("KA07 prototype rejects altered source, lock, rest, gap and unauthorized scope",()=>{
  const prototype=require("../examples/ka07/preview.js"),p=require("../examples/ka07/proposal.json");
  for(const change of [x=>x.training_allowed=true,x=>x.after.text+="x",x=>x.locked_cuts=[2],x=>x.after.units[0].end_cs--,
    x=>x.mapping.surface="kano",x=>x.mapping.legal_cuts=[],x=>x.after.units[1].start_cs++,x=>x.after.end_cs++]){
    const bad=structuredClone(p);change(bad);assert.throws(()=>prototype.createSession(bad));
  }
});

test("raw karaoke text displays actual per-unit durations and all gaps, without changing payload",()=>{
  const original={start:50,end:200,text:"Hi  ru",review:true,words:[
    {text:"Hi",start:55,end:100},{text:"  ",start:105,end:120,rest:true},{text:"ru",start:125,end:195}]};
  const raw=ctx.editTaggedText(original,"kf");
  assert.equal(raw,"{\\k5}{\\kf45}Hi{\\k5}{\\kf15}  {\\k5}{\\kf70}ru{\\k5}");
  assert.deepEqual(json(ctx.editParseTaggedText(original,raw)),original);
  assert.equal(ctx.editTaggedText({...original,words:[]},"k"),original.text);
  assert.equal(ctx.editParseTaggedText(original,raw.replace("kf45","kf44")),null);
  assert.equal(ctx.editParseTaggedText(original,raw.replace("kf45","bord45")),null);
  assert.equal(ctx.editParseTaggedText(original,raw.replace("kf45","kf0")),null);
  assert.equal(ctx.editParseTaggedText(original,raw.replace("Hi","{\\pos(4,2)}Hi")),null);
  const edited=json(ctx.editParseTaggedText(original,raw.replace("kf45","kf46").replace("kf70","kf69")));
  assert.equal(edited.end,original.end);assert.equal(edited.text,original.text);
  assert.equal(edited.words[0].end,101);assert.equal(edited.words[2].end,195);
});
test("raw tag caret maps to literal lyric positions, not tag characters",()=>{
  const raw="{\\k38}A{\\k22}na";
  assert.equal(ctx.editTaggedCaret(raw,1),null);
  assert.equal(ctx.editTaggedCaret(raw,7),1);
  assert.equal(ctx.editTaggedCaret(raw,13),1);
  assert.equal(ctx.editTaggedCaret(raw,raw.length),3);
});
