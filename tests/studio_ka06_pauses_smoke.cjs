"use strict";
const fs=require("node:fs"),path=require("node:path"),net=require("node:net"),{spawn}=require("node:child_process"),assert=require("node:assert/strict");
const root=path.resolve(__dirname,".."),dir=path.join(root,"outputs",".ka06-browser-"+Date.now());fs.mkdirSync(dir,{recursive:true});
const workspace=path.resolve(root,"..","..","..","..");
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function wait(fn,ms=20000){const end=Date.now()+ms;let last;while(Date.now()<end){try{const x=await fn();if(x)return x}catch(e){last=e}await sleep(60)}throw Error("wait timeout: "+(last?.message||""))}
const port=()=>new Promise((r,j)=>{const s=net.createServer();s.on("error",j);s.listen(0,"127.0.0.1",()=>{const p=s.address().port;s.close(()=>r(p))})});
(async()=>{let backend,chrome,ws,browserWs;const report={synthetic:true,checks:{}};
try{
 backend=spawn("cmd.exe",["/d","/c",path.join(workspace,"workspace.bat"),"--cuda","--","-B",path.join(root,"tests","ka06_browser_fixture.py"),dir],{cwd:workspace,windowsHide:true,stdio:"inherit"});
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
 await cdp("Runtime.enable"); await cdp("Page.enable");
 // Browser-scoped download events identify each real download by GUID.
 // Never poll a reused filename or read a zero-byte placeholder before
 // Chrome reports completion. Keep all captures in the synthetic run dir.
 const browserTarget=await (await fetch("http://127.0.0.1:"+debug+"/json/version")).json();
 browserWs=new WebSocket(browserTarget.webSocketDebuggerUrl);
 await new Promise((resolve,reject)=>{browserWs.addEventListener("open",resolve,{once:true});browserWs.addEventListener("error",reject,{once:true})});
 let browserSerial=0;const browserPending=new Map(),downloads=new Map();
 browserWs.addEventListener("message",e=>{
   const m=JSON.parse(e.data);
   if(m.method==="Browser.downloadWillBegin")downloads.set(m.params.guid,{...m.params,state:"inProgress"});
   if(m.method==="Browser.downloadProgress"){
     const d=downloads.get(m.params.guid);if(d)Object.assign(d,m.params);
   }
   if(m.id&&browserPending.has(m.id)){const p=browserPending.get(m.id);browserPending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}
 });
 const browserCdp=(method,params={})=>new Promise((resolve,reject)=>{const id=++browserSerial;browserPending.set(id,{resolve,reject});browserWs.send(JSON.stringify({id,method,params}))});
 await browserCdp("Browser.setDownloadBehavior",{behavior:"allowAndName",downloadPath:dir,eventsEnabled:true});

 await wait(()=>ev('document.readyState==="complete"&&$("manualEdit")'));
 await ev('StudioI18n.setLocale("en")');await wait(()=>ev('document.documentElement.lang==="en"'));
 await ev('window.feedbackTraffic=[];window.origFetch=window.fetch;window.fetch=(url,options={})=>{if(String(url).includes("/feedback"))feedbackTraffic.push(String(url));return origFetch(url,options)}');
 await ev('openJob('+JSON.stringify(fixture.job)+')');
 await wait(()=>ev('state.originalResult?.lines.length===2'));
 const original=await ev('JSON.stringify(state.originalResult)');
 const clean=rows=>rows.map(r=>({start:r.start,end:r.end,text:r.text,words:r.words.map(w=>({start:w.start,end:w.end,text:w.text,rest:!!w.rest}))}));
 const expected=clean(fixture.candidate),base=clean(fixture.baseline);
 const sourceRows=()=>ev('editResultRows(state.result)');
 assert.deepEqual(clean(await sourceRows()),base);
 const upload=async text=>ev('(()=>{const dt=new DataTransfer();dt.items.add(new File(['+JSON.stringify(text)+'],"synthetic-ka06-preview.ass",{type:"text/plain"}));$("meFile").files=dt.files;$("meFile").dispatchEvent(new Event("change",{bubbles:true}));return true})()');
 const previewOpen=()=>wait(()=>ev('document.querySelector(".ass-track-preview")?.open'));
 const chooseSelected=async()=>{
   await ev('(()=>{const input=document.querySelector(".ass-track-option input");if(!input.checked)input.click();document.querySelector(".ass-track-actions button:last-child").click()})()');
   await wait(()=>ev('document.querySelector(".studio-confirm")?.open'));
   assert.equal(await ev('localStorage.getItem(editTimelineKey(state.job.id))'),null);
   assert.equal(await ev('JSON.stringify(state.originalResult)'),original);
   assert.deepEqual(clean(await sourceRows()),base);
   assert.equal(await ev('feedbackTraffic.length'),0);
 };
 const settleReplacement=async confirm=>{
   await ev('document.querySelector(".studio-confirm-actions button:'+ (confirm?"last":"first") +'-child").click()');
   await wait(()=>ev('!document.querySelector(".ass-track-preview")&&!document.querySelector(".studio-confirm")&&!$("meImport").disabled'));
 };
 const getDownload=async button=>{
   const old=new Set(downloads.keys());
   assert.equal(await ev('!$(' + JSON.stringify(button) + ').disabled'),true);
   await ev('$('+JSON.stringify(button)+').click()');
   let d;
   try {
     d=await wait(()=>[...downloads.values()].find(x=>!old.has(x.guid)),45000);
     assert.ok(d.suggestedFilename.endsWith(".ass"),"expected actual ASS download");
     await wait(()=>d.state==="completed"||d.state==="canceled",45000);
     assert.equal(d.state,"completed","Chrome canceled ASS download");
     const generated=path.join(dir,d.guid);
     await wait(()=>fs.existsSync(generated)&&fs.statSync(generated).size>0,15000);
     assert.ok(d.receivedBytes>0,"downloaded zero bytes");
     assert.equal(fs.statSync(generated).size,d.receivedBytes,"download size does not match Chrome receipt");
     const text=fs.readFileSync(generated,"utf8");
     assert.ok(text.includes("[Events]"),"ASS Events section missing");
     return text;
   } catch(error) {
     throw Error("download "+button+" failed: "+(d?.state||"no start event")+"; "+error.message);
   }
 };
 const readAss=async text=>clean(await ev('editReadASS('+JSON.stringify(text)+')'));
 await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open&&$("meText").value'));
 // Cancel the explicit track preview first. No stored timeline mutation.
 await upload(fixture.ass.k);await previewOpen();
 await ev('document.querySelector(".ass-track-actions button:first-child").click()');
 await wait(()=>ev('!document.querySelector(".ass-track-preview")&&!$("meImport").disabled'));
 assert.equal(await ev('localStorage.getItem(editTimelineKey(state.job.id))'),null);
 assert.equal(await ev('JSON.stringify(state.originalResult)'),original);
 // #124 adds a second explicit replacement confirmation; cancel it too.
 await upload(fixture.ass.kf);await previewOpen();await chooseSelected();await settleReplacement(false);
 assert.equal(await ev('localStorage.getItem(editTimelineKey(state.job.id))'),null);
 assert.equal(await ev('JSON.stringify(state.originalResult)'),original);
 assert.deepEqual(clean(await sourceRows()),base);
 assert.deepEqual(await readAss(await getDownload("meExport")),base);
 assert.equal(await ev('feedbackTraffic.length'),0);
 report.checks.cancelPreviewNoMutation=true;
 // Import the exact suggested gap only after both explicit steps.
 await upload(fixture.ass.kf);await previewOpen();await chooseSelected();await settleReplacement(true);
 assert.equal(await ev('localStorage.getItem(editTimelineKey(state.job.id))'),null);
 assert.equal(await ev('JSON.stringify(state.originalResult)'),original);
 await ev('$("meMode").value="kf"');
 assert.deepEqual(await readAss(await getDownload("meExport")),expected);
 report.checks.explicitPreviewCopyPreservesCs=true;
 // Undo reverts to the touching-unit source; redo restores the proposed gap.
 await ev('$("meUndo").click()');await sleep(100);
 assert.deepEqual(await readAss(await getDownload("meExport")),base);
 await ev('$("meRedo").click()');await sleep(100);
 assert.deepEqual(await readAss(await getDownload("meExport")),expected);
 report.checks.undoRedoExactRestPositions=true;
 assert.equal(await ev('localStorage.getItem(editTimelineKey(state.job.id))'),null);
 await ev('$("meSave").click()');
 await wait(()=>ev('state.editedResult?.lines[0].words[0].end===44'));
 assert.deepEqual(clean(await sourceRows()),expected);
 assert.equal(await ev('JSON.stringify(state.originalResult)'),original);
 assert.equal(await ev('JSON.parse(localStorage.getItem(editTimelineKey(state.job.id))).origin'),"imported");
 report.checks.commitOnlyAfterSave=true;
 await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'));
 await ev('openJob('+JSON.stringify(fixture.job)+')');await wait(()=>ev('state.editedResult?.lines[0].words[0].end===44'));
 assert.deepEqual(clean(await sourceRows()),expected);
 assert.equal(await ev('JSON.stringify(state.originalResult)'),original);
 const preview=await ev('karaokeTimeline(state.result.lines[0])');
 assert.deepEqual(preview.map(x=>[x.start,x.end]),[[20,44],[70,120]]);
 assert.equal(await ev('karaokeFraction(karaokeTimeline(state.result.lines[0])[1],50,"kf")'),0);
 const authored=await ev('karaokeTimeline(state.result.lines[1])');
 assert.deepEqual(authored.map(x=>[x.text,x.start,x.end]),[["ka",160,190],[" ",190,206],["na",206,240]]);
 report.checks.reopenPreviewGapAndAuthoredRest=true;
 for(const tag of ["k","kf"]){
   await ev('document.querySelector(\'input[name="exportMode"][value="'+tag+'"]\').click()');
   const text=await getDownload("exportAss");
   assert.ok(text.includes("{\\k26}"));
   assert.ok(text.includes("{\\"+tag+"16} "));
   assert.deepEqual(await readAss(text),expected);
   // Exact supported tags from the original backend renderer also round-trip.
   assert.deepEqual(await readAss(fixture.ass[tag]),expected);
 }
 report.checks.kAndKfExactCsRoundTrip=true;
 assert.equal(await ev('feedbackTraffic.length'),0);
 assert.deepEqual(exceptions,[]);
 report.checks.noImplicitFeedbackOrExceptions=true;
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};try{browserWs?.close()}catch{};chrome?.kill();fs.writeFileSync(path.join(dir,"stop"),"");await sleep(1200);backend?.kill()}
})()
