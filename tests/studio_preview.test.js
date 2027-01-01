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
  const transport=html.slice(html.indexOf('<div id="mediaTransport"'),html.indexOf('<section class="preview-style"'));
  assert.match(transport,/<div id="karaokePreviewControls"[^>]*hidden>/);
  assert.match(transport,/<select id="karaokePreviewMode"/);
  assert.match(transport,/<span id="karaokePreviewStatus"/);
  assert.equal((html.match(/id="karaokePreviewControls"/g)||[]).length,1);
});
