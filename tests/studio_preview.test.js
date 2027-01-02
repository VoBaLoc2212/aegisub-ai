"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../frontend/studio.js"),"utf8");
function fixture(saved=null,{blocked=false}={}){
  let store=saved, writes=0, seeks=[];
  const nodes=new Map();
  const node=id=>{if(!nodes.has(id))nodes.set(id,{value:"",disabled:false,textContent:"",style:{values:{},setProperty(k,v){this.values[k]=v}},attrs:{},setAttribute(k,v){this.attrs[k]=v},events:{},addEventListener(e,f){this.events[e]=f}});return nodes.get(id)};
  const document={getElementById:node,querySelector:()=>null,addEventListener(){},fullscreenEnabled:true,fullscreenElement:null,exitFullscreen(){this.fullscreenElement=null;return Promise.resolve()}};
  node("previewPlayer").requestFullscreen=()=>{document.fullscreenElement=node("previewPlayer");return Promise.resolve()};
  const window={localStorage:{getItem(k){assert.equal(k,"aegisub-studio-preview-colors");if(blocked)throw Error("blocked");return store},setItem(k,v){assert.equal(k,"aegisub-studio-preview-colors");if(blocked)throw Error("blocked");store=v;writes++}}};
  const context=vm.createContext({document,window,onSeek(v){seeks.push(v)}});
  vm.runInContext(source.slice(0,source.lastIndexOf("\nwire();"))+"\nseekTo=onSeek;globalThis.setPlayer=p=>state.player=p;",context);
  const media=node("video");Object.assign(media,{duration:30,currentTime:12,readyState:1,paused:true,ended:false,error:null,volume:.6,muted:false,play(){this.paused=false;return Promise.resolve()},pause(){this.paused=true}});
  return {context,node,media,document,seeks,read:()=>store,writes:()=>writes,click(id){return node(id).events.click()},input(id,value){node(id).value=value;node(id).events.input({target:node(id)})}};
}
test("ASS opaque BGR conversion, invalid color fallback, and per-field validation",()=>{
  const {context:c}=fixture();
  assert.equal(c.previewAssColor("#ffe849"),"&H0049E8FF");
  assert.equal(c.previewAssColor("#1234ab"),"&H00AB3412");
  assert.equal(c.previewAssColor("#notrgb"),"&H0049E8FF");
  assert.equal(JSON.stringify(c.normalizePreviewColors({primary:"#AA0033",secondary:"#fff"})),JSON.stringify({primary:"#AA0033",secondary:"#FFFFFF"}));
});
test("colors are live preview variables, persist on change, and reset to ASS defaults",()=>{
  const f=fixture('{"primary":"#aabbcc","secondary":"#100020"}');f.context.initPreviewColors();
  assert.equal(f.node("playerStage").style.values["--preview-primary"],"#AABBCC");
  assert.equal(f.node("secondaryAss").textContent,"&H00200010");assert.equal(f.writes(),0);
  f.input("previewPrimary","#223344");assert.equal(f.node("primaryAss").textContent,"&H00443322");
  assert.deepEqual(JSON.parse(f.read()),{primary:"#223344",secondary:"#100020"});
  f.click("resetPreviewColors");assert.deepEqual(JSON.parse(f.read()),{primary:"#FFE849",secondary:"#FFFFFF"});
});
test("malformed or blocked storage does not prevent live colors",()=>{
  for(const f of [fixture("bad json"),fixture(null,{blocked:true})]){
    f.context.initPreviewColors();assert.equal(f.node("previewPrimary").value,"#FFE849");
    assert.doesNotThrow(()=>f.input("previewSecondary","#abcdef"));assert.equal(f.node("secondaryAss").textContent,"&H00EFCDAB")
  }
});
test("transport only enables playable media; seek and duration respect metadata",()=>{
  const f=fixture(),c=f.context;c.wireTransport();
  assert.equal(f.node("transportPlay").disabled,true);assert.equal(f.node("transportSeek").disabled,true);
  c.setPlayer(f.media);c.updateTransport();
  assert.equal(f.node("transportPlay").disabled,false);assert.equal(f.node("transportSeek").value,12);
  assert.equal(f.node("transportDuration").textContent,"00:30");
  f.media.duration=Infinity;c.updateTransport();assert.equal(f.node("transportSeek").disabled,true);
  f.media.error={code:4};c.updateTransport();assert.equal(f.node("transportPlay").disabled,true);
  assert.equal(c.transportTime(3661.99),"1:01:01");
});
test("transport dispatches actual media controls and reflects actual events",async()=>{
  const f=fixture(),c=f.context;c.setPlayer(f.media);c.wireTransport();
  assert.equal(f.node("transportPlay").attrs["aria-label"],"Phát");f.click("transportPlay");c.updateTransport();
  assert.equal(f.media.paused,false);assert.equal(f.node("transportPlayIcon").textContent,"Ⅱ");
  f.click("transportPlay");c.updateTransport();assert.equal(f.media.paused,true);
  f.input("transportSeek","2.5");f.click("transportBack");f.click("transportForward");
  assert.deepEqual(f.seeks,[250,700,1700]);
  f.media.currentTime=29;f.click("transportForward");f.media.currentTime=2;f.click("transportBack");assert.deepEqual(f.seeks.slice(-2),[3000,0]);
  f.click("transportMute");assert.equal(f.media.muted,true);assert.equal(f.node("transportVolume").value,0);
  f.click("transportMute");assert.equal(f.media.muted,false);assert.equal(f.node("transportVolume").value,.6);
  f.input("transportVolume",".2");assert.equal(f.media.volume,.2);
  await f.click("transportFullscreen");assert.equal(f.document.fullscreenElement,f.node("previewPlayer"));await f.click("transportFullscreen");assert.equal(f.document.fullscreenElement,null);
});
test("markup uses separate accessible controls; CSS colors are preview-scoped",()=>{
  const html=fs.readFileSync(path.join(__dirname,"../frontend/index.html"),"utf8"),css=fs.readFileSync(path.join(__dirname,"../frontend/studio.css"),"utf8");
  assert.match(html,/<video id="video" playsinline preload=/);assert.match(html,/<audio id="audio" preload=/);
  assert.match(html,/<div id="mediaTransport"[^>]*dir="ltr"/);assert.match(html,/<input id="transportSeek"[^>]*type="range"[^>]*disabled/);
  assert.match(html,/<input id="previewPrimary" type="color" value="#FFE849"/);assert.match(html,/<input id="previewSecondary" type="color" value="#FFFFFF"/);
  assert.match(css,/\.karaoke-unit\{color:var\(--preview-secondary\)\}/);assert.match(css,/\.karaoke-ink\{color:var\(--preview-primary\)\}/);
  assert.match(css,/\.preview-caption\.plain-caption\{color:var\(--preview-primary\)\}/);
});
test("karaoke mode and status share the video transport surface",()=>{
  const html=fs.readFileSync(path.join(__dirname,"../frontend/index.html"),"utf8");
  const transport=html.slice(html.indexOf('<div id="mediaTransport"'),html.indexOf('<input id="previewSource"'));
  assert.match(transport,/<div id="karaokePreviewControls"[^>]*hidden>/);
  assert.match(transport,/<select id="karaokePreviewMode"/);
  assert.match(transport,/<span id="karaokePreviewStatus"/);
  assert.equal((html.match(/id="karaokePreviewControls"/g)||[]).length,1);
  assert.ok(transport.indexOf('id="reattachPreview"')<transport.indexOf('id="transportBack"'));
  assert.match(transport,/<input id="previewPrimary"[^>]+data-i18n-aria-label/);
  assert.match(transport,/<input id="previewSecondary"[^>]+data-i18n-aria-label/);
  assert.ok(!html.includes('<section class="preview-style"'));
});

test("playback interval index uses exact half-open spans and deterministic original order",()=>{
  const c=fixture().context,lines=[{start:150,end:300},{start:50,end:150},{start:100,end:200},{start:300,end:350},
    {start:200,end:200},{start:-1,end:90},{start:400,end:450},{start:29,end:50}];
  const index=c.buildPlaybackIndex(lines),hit=cs=>Array.from(c.playbackHits(index,cs),s=>s.index);
  assert.deepEqual(hit(29),[7]);assert.deepEqual(hit(49.999),[7]);assert.deepEqual(hit(50),[1]);
  assert.deepEqual(hit(99.999),[1]);assert.deepEqual(hit(100),[1,2]);
  assert.deepEqual(hit(150),[0,2]);assert.deepEqual(hit(200),[0]);
  assert.deepEqual(hit(300),[3]);assert.deepEqual(hit(350),[]);assert.deepEqual(hit(400),[6]);
  assert.deepEqual(hit(450),[]);assert.deepEqual(hit(null),[]);assert.deepEqual(hit(NaN),[]);
  // Unsorted, nested, overlapping intervals compare against a brute oracle.
  const large=Array.from({length:2048},(_,i)=>{const start=(i*137)%4000;return {start,end:start+1+(i*17)%250}});
  const tree=c.buildPlaybackIndex(large);
  for(let t=0;t<4300;t+=7)assert.deepEqual(Array.from(c.playbackHits(tree,t),s=>s.index),
    large.flatMap((s,i)=>s.start<=t&&t<s.end?[i]:[]));
});
test("media clock rejects missing/error/unready state but preserves exact centisecond boundaries",()=>{
  const c=fixture().context,media={currentTime:.29,readyState:1,paused:true};
  assert.equal(c.currentMediaPosition(media),29);
  assert.equal(c.currentMediaPosition({...media,currentTime:1.499999}),149.9999);
  for(const bad of [null,{...media,readyState:0},{...media,error:{code:4}},{...media,currentTime:Infinity},{...media,currentTime:-1}])
    assert.equal(c.currentMediaPosition(bad),null);
});
test("visible playback rows update only changed nodes, preserve selection and clear gaps/ended",()=>{
  const c=fixture().context;
  vm.runInContext("globalThis.bindPlayback=(lines,rows,player)=>{state.result={lines};state.player=player;resetPlaybackRows();playbackVisibleRows=new Map(rows)};globalThis.setEnded=v=>state.player.ended=v;",c);
  const createRow=selected=>{
    const attrs={},classes=new Set(selected?["selected"]:[]),css={},writes=[];
    const row={classList:{add:k=>{classes.add(k);writes.push(k)},remove:k=>{classes.delete(k);writes.push(k)}},
      style:{setProperty:(k,v)=>{css[k]=v;writes.push(k)},removeProperty:k=>{delete css[k];writes.push(k)}},
      setAttribute:(k,v)=>{attrs[k]=v;writes.push(k)},removeAttribute:k=>{delete attrs[k];writes.push(k)}};
    const marker={attrs:{"aria-hidden":"true"},setAttribute(k,v){this.attrs[k]=v;writes.push(k)}};
    return {row,pointer:marker,attrs,classes,css,writes};
  };
  const lines=[{start:50,end:150},{start:100,end:200},{start:300,end:400}];
  const a=createRow(false),b=createRow(true),d=createRow(false);
  c.bindPlayback(lines,[[0,a],[1,b],[2,d]],{paused:true,ended:false});
  c.updatePlaybackRows(125);
  assert.ok(a.classes.has("playback-active"));assert.ok(b.classes.has("playback-active"));assert.ok(b.classes.has("selected"));
  assert.equal(a.attrs["aria-current"],"time");assert.equal(b.attrs["aria-current"],undefined);
  assert.equal(a.css["--playback-progress"],"75.00%");assert.equal(b.css["--playback-progress"],"25.00%");
  assert.equal(b.pointer.attrs["aria-hidden"],"false");assert.equal(d.writes.length,0);
  const count=a.writes.length+b.writes.length;c.updatePlaybackRows(125);assert.equal(a.writes.length+b.writes.length,count);
  c.updatePlaybackRows(150);assert.ok(!a.classes.has("playback-active"));assert.equal(b.attrs["aria-current"],"time");
  c.updatePlaybackRows(200);assert.ok(!b.classes.has("playback-active"));assert.ok(b.classes.has("selected"));assert.equal(b.attrs["aria-current"],undefined);
  c.updatePlaybackRows(300);assert.ok(d.classes.has("playback-active"));c.setEnded(true);c.updatePlaybackRows(301);assert.ok(!d.classes.has("playback-active"));
  // Filter rebuild: only visible row participates; no implicit selected change.
  const filtered=createRow(true);c.bindPlayback(lines,[[1,filtered]],{paused:true,ended:false});c.updatePlaybackRows(125);
  assert.equal(filtered.attrs["aria-current"],"time");assert.ok(filtered.classes.has("selected"));
  c.updatePlaybackRows(null);assert.ok(!filtered.classes.has("playback-active"));assert.ok(filtered.classes.has("selected"));
});
test("playback animation is not disabled when karaoke caption preview is off",()=>{
  const f=fixture(),c=f.context,scheduled=[];
  c.requestAnimationFrame=callback=>{scheduled.push(callback);return scheduled.length};
  c.cancelAnimationFrame=()=>{};
  vm.runInContext("globalThis.preparePlayback=player=>{state.player=player;state.result={lines:[]};};updatePlaybackPosition=()=>{};updateCaption=()=>{};",c);
  const media={currentTime:1.2,readyState:1,paused:false,ended:false};
  c.preparePlayback(media);f.node("karaokePreviewMode").value="off";
  c.requestCaptionFrame();assert.equal(scheduled.length,1);
  scheduled[0]();assert.equal(scheduled.length,2);
  media.paused=true;scheduled[1]();assert.equal(scheduled.length,2);
});

test("local preview object URLs use a fixed inert MIME rather than File.type",()=>{
  for(const [file,variable] of [["../index.html","f"],["../frontend/studio.js","f"],
      ["../frontend/studio.js","file"],["../frontend/feedback_ui.js","ctx.file"],["../frontend/personal_profile_ui.js","initial.file"]]){
    const text=fs.readFileSync(path.join(__dirname,file),"utf8");
    assert.ok(text.includes('URL.createObjectURL(new Blob(['+variable+'],{type:"application/octet-stream"}))'),file+" "+variable);
    assert.ok(!text.includes('URL.createObjectURL('+variable+')'),file+" raw File URL");
  }
});