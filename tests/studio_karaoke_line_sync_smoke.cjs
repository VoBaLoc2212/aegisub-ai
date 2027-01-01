"use strict";
const fs=require("node:fs"),path=require("node:path"),net=require("node:net"),{spawn}=require("node:child_process"),assert=require("node:assert/strict");
const root=path.resolve(__dirname,".."),dir=path.join(root,"outputs",".feedback-browser-"+Date.now());fs.mkdirSync(dir,{recursive:true});
const workspace=path.resolve(root,"..","..","..","..");
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function wait(fn,ms=20000){const end=Date.now()+ms;let last;while(Date.now()<end){try{const x=await fn();if(x)return x}catch(e){last=e}await sleep(60)}throw Error("wait timeout: "+(last?.message||""))}
const port=()=>new Promise((r,j)=>{const s=net.createServer();s.on("error",j);s.listen(0,"127.0.0.1",()=>{const p=s.address().port;s.close(()=>r(p))})});
(async()=>{let backend,chrome,ws;const report={synthetic:true,checks:{}};
try{
 backend=spawn("cmd.exe",["/d","/c",path.join(workspace,"workspace.bat"),"--cuda","--","-B",path.join(root,"tests","feedback_review_browser_fixture.py"),dir],{cwd:workspace,windowsHide:true,stdio:"inherit"});
 const fixture=await wait(()=>JSON.parse(fs.readFileSync(path.join(dir,"fixture.json"),"utf8"))),url="http://127.0.0.1:"+fixture.port;
 await wait(async()=>{const r=await fetch(url+"/studio");return r.ok});
 const debug=await port();
 chrome=spawn(process.env.CHROME_EXE||"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",["--headless=new","--disable-gpu","--autoplay-policy=no-user-gesture-required","--disable-background-networking","--disable-sync","--disable-component-update","--no-first-run","--no-default-browser-check","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost","--remote-debugging-port="+debug,"--user-data-dir="+path.join(dir,"chrome"),"--window-size=1440,1000",url+"/studio"],{stdio:"ignore",windowsHide:true});
 const target=await wait(async()=>{const list=await(await fetch("http://127.0.0.1:"+debug+"/json/list")).json();return list.find(x=>x.type==="page"&&x.url.startsWith(url))});
 ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.addEventListener("open",r,{once:true});ws.addEventListener("error",j,{once:true})});
 let serial=0;const pending=new Map(),exceptions=[];
 ws.addEventListener("message",e=>{const m=JSON.parse(e.data);if(m.method==="Runtime.exceptionThrown")exceptions.push(m.params.exceptionDetails?.text);if(m.id&&pending.has(m.id)){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}});
 const cdp=(method,params={})=>new Promise((r,j)=>{const id=++serial;pending.set(id,{resolve:r,reject:j});ws.send(JSON.stringify({id,method,params}))});
 const ev=async expression=>{const r=await cdp("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value};
 await cdp("Runtime.enable"); await cdp("Page.enable"); await cdp("Page.setDownloadBehavior",{behavior:"allow",downloadPath:dir});
 await wait(()=>ev('document.readyState==="complete"&&$("feedbackReview")'));
 await ev('window.feedbackTraffic=[];window.origFetch=window.fetch;window.fetch=(url,options={})=>{if(String(url).includes("/feedback"))feedbackTraffic.push({url:String(url),method:options.method||"GET",body:options.body||null});return origFetch(url,options)}');
 await ev('openJob('+JSON.stringify(fixture.job)+')');
 await wait(()=>ev('state.originalResult?.lines.length===2'));
 await ev('$("manualEdit").click()');
 await wait(()=>ev('$("manualDialog")?.open&&$("meText").value'));
 const same=(a,b)=>assert.deepEqual(a,b);
 const row=()=>ev('JSON.parse(localStorage.getItem(editTimelineKey(state.job.id))).lines[0]');
 const setTime=(id,time)=>ev('(()=>{const field=$('+JSON.stringify(id)+');field.value='+JSON.stringify(time)+';field.dispatchEvent(new Event("change",{bubbles:true}))})()');
 const save=async()=>{await ev('$("meSave").click()');await wait(()=>ev('$("meStatus").textContent==="Timeline saved"||$("meStatus").textContent==="Đã lưu timeline"'));};
 assert.equal(await ev('document.querySelectorAll("#lineRows .karaoke-row-mark.is-karaoke").length'),0);
 await ev('$("meWords").click();$("meConfirmWords").click()');await save();
 const base=await row();assert.equal(base.words.length,2);assert.equal(base.words[0].start,50);assert.equal(base.words[1].end,150);
 assert.equal(await ev('document.querySelectorAll("#lineRows .karaoke-row-mark.is-karaoke").length'),1);
 assert.equal(await ev('document.querySelectorAll("#meRows .karaoke-row-mark.is-karaoke").length'),1);
 assert.ok(await ev('document.querySelector("#lineRows .karaoke-row-mark").getAttribute("aria-label").includes("\\\\kf")'));
 report.checks.karaokeOnlyMark=true;
 await setTime("meA","0:00:00.40");await setTime("meB","0:00:01.70");await save();
 let changed=await row();assert.equal(changed.start,40);assert.equal(changed.end,170);
 assert.equal(changed.words[0].start,40);assert.equal(changed.words[1].end,170);
 assert.equal(changed.words[0].end,base.words[0].end);assert.equal(changed.words[1].start,base.words[1].start);
 report.checks.numericBoundaryPreservesInterior=true;
 await setTime("meA",await ev('editStamp(state.editedResult.lines[0].words[0].end)'));
 assert.equal(await ev('$("meA").value'),"0:00:00.40");
 assert.equal(await ev('$("meHint").dataset.kind'),"error");
 report.checks.collapsedEditRejected=true;
 await ev('$("meA").focus();$("meA").dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowUp",bubbles:true,shiftKey:false}))');
 assert.equal(await ev('$("meA").value'),"0:00:00.41");
 await ev('$("meUndo").click()');assert.equal(await ev('$("meA").value'),"0:00:00.40");
 await ev('$("meRedo").click()');assert.equal(await ev('$("meA").value'),"0:00:00.41");await save();
 changed=await row();assert.equal(changed.words[0].start,41);assert.equal(changed.words[1].start,base.words[1].start);
 report.checks.keyboardUndoRedo=true;
 // Both upper and lower coincident edge hits target the line itself.
 const rect=await ev('(()=>{const c=$("meWave"),r=c.getBoundingClientRect();c.scrollIntoView({block:"center"});const x=c.getBoundingClientRect();return{x:x.x,y:x.y,w:x.width,h:x.height,left:Number($("mePan").value),span:Number($("meZoomInfo").textContent.split(" ")[0])*100}})()');
 const x=cs=>rect.x+(cs-rect.left)*rect.w/rect.span,y=rect.y+rect.h*.78;
 await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",x:x(41),y});
 await cdp("Input.dispatchMouseEvent",{type:"mousePressed",button:"left",clickCount:1,x:x(41),y});
 await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",button:"left",buttons:1,x:x(20),y});
 await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",button:"left",clickCount:1,x:x(20),y});
 await save();changed=await row();
 assert.ok(Math.abs(changed.start-20)<=1,JSON.stringify(changed));
 assert.equal(changed.words[0].start,changed.start);assert.equal(changed.words[1].start,base.words[1].start);
 report.checks.waveCoincidentEdge=true;
 await ev('(()=>{const rate=8000,n=rate*5,b=new ArrayBuffer(44+n*2),v=new DataView(b);const word=(o,s)=>[...s].forEach((c,i)=>v.setUint8(o+i,c.charCodeAt(0)));word(0,"RIFF");v.setUint32(4,36+n*2,true);word(8,"WAVE");word(12,"fmt ");v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,rate,true);v.setUint32(28,rate*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);word(36,"data");v.setUint32(40,n*2,true);const dt=new DataTransfer();dt.items.add(new File([b],"synthetic.wav",{type:"audio/wav"}));$("meLocal").files=dt.files;$("meLocal").dispatchEvent(new Event("change",{bubbles:true}))})()');
 await wait(()=>ev('$("meMedia").duration===5'));
 await ev('$("meMedia").currentTime=.3');await wait(()=>ev('Math.abs($("meMedia").currentTime-.3)<.01&&!$("meMedia").seeking'));
 await ev('$("meMarkA").click()');
 await ev('$("meMedia").currentTime=1.8');await wait(()=>ev('Math.abs($("meMedia").currentTime-1.8)<.01&&!$("meMedia").seeking'));
 await ev('$("meMarkB").click()');await save();
 changed=await row();assert.equal(changed.start,30);assert.equal(changed.end,180);
 assert.equal(changed.words[0].start,30);assert.equal(changed.words[1].end,180);assert.equal(changed.words[1].start,base.words[1].start);
 report.checks.playheadMarkButtons=true;
 await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'));
 await ev('openJob('+JSON.stringify(fixture.job)+')');await wait(()=>ev('state.editedResult?.lines[0].start=== '+changed.start));
 same(await ev('state.editedResult.lines[0].words'),changed.words);
 const preview=await ev('karaokeTimeline(state.result.lines[0])');same(preview.map(w=>[w.start,w.end]),changed.words.map(w=>[w.start,w.end]));
 for(const mode of ["k","kf"]){
  const out=await ev('editReadASS(editExportPayload(state.result,"/render?karaoke=true&tag='+mode+'").content)[0]');
  same(out,changed);
 }
 report.checks.reopenPreviewExportParity=true;
 assert.equal(await ev('feedbackTraffic.length'),0);assert.deepEqual(exceptions,[]);
 report.checks.noImplicitFeedbackOrExceptions=true;
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};chrome?.kill();fs.writeFileSync(path.join(dir,"stop"),"");await sleep(1200);backend?.kill()}
})()
