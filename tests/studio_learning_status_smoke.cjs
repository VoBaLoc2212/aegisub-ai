"use strict";
const fs=require("node:fs"),path=require("node:path"),net=require("node:net"),{spawn}=require("node:child_process"),assert=require("node:assert/strict");
const root=path.resolve(__dirname,".."),dir=path.join(root,"outputs",".feedback-browser-"+Date.now());fs.mkdirSync(dir,{recursive:true});
const workspace=fs.existsSync(path.join(root,".venv","Scripts","python.exe"))?root:path.resolve(root,"..","..","..","..");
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
 await cdp("Runtime.enable"); await cdp("Page.enable");
 await wait(()=>ev('document.readyState==="complete"&&$("learningStatus")'));
 await ev('window.statusTraffic=[];window.originalFetch=window.fetch;window.fetch=(url,options={})=>{statusTraffic.push({path:new URL(typeof url==="string"?url:url.url||url,location.href).pathname,method:options.method||"GET"});return originalFetch(url,options)}');
 const key=async (key,code,vk)=>{for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key,code,windowsVirtualKeyCode:vk,nativeVirtualKeyCode:vk,...(type==="keyDown"&&key==="Enter"?{text:"\r",unmodifiedText:"\r"}:{})})};
 const panel=async()=>{await ev('$("learningStatus").click()');await wait(()=>ev('document.querySelector("dialog.learning-status-dialog")?.open'))};
 const selector="dialog.learning-status-dialog";
 const press=(label,which=selector)=>ev('(()=>{const b=[...document.querySelectorAll('+JSON.stringify(which+" button")+')].find(b=>b.textContent==='+JSON.stringify(label)+');if(!b||b.disabled)throw Error("unavailable button");b.click();return true})()');
 const counts=()=>ev('statusTraffic.filter(x=>x.path!=="/health")');
 const closePanel=()=>press("Close");
 const checkPrivacy=async()=>{
   const html=await ev('document.querySelector("dialog.learning-status-dialog").innerHTML');
   for(const forbidden of [fixture.job,fixture.other_job,"synthetic alpha","unselected secret beta","synthetic changed lyric"])assert.ok(!html.includes(forbidden));
 };
 const setLocale=async loc=>{await ev('StudioI18n.setLocale('+JSON.stringify(loc)+')');await wait(()=>ev('document.documentElement.lang==='+JSON.stringify(loc)))};
 await setLocale("en");await wait(()=>ev('$("learningStatus").textContent==="AI training"&&state.jobs.length===2'));
 await sleep(200);await ev('statusTraffic=[];$("learningStatus").focus()');await key("Enter","Enter",13);
 await wait(()=>ev('document.querySelector("dialog.learning-status-dialog")?.open'));
 assert.equal(await ev('document.querySelector("dialog.learning-status-dialog").getAttribute("aria-labelledby")'),"learningStatusTitle");
 assert.equal(await ev('document.querySelector("dialog.learning-status-dialog").getAttribute("aria-describedby")'),"learningStatusNote");
 assert.equal(await ev('document.activeElement.textContent'),"Close");
 assert.ok(await ev('document.querySelector("dialog.learning-status-dialog [role=status]")?.getAttribute("aria-live")==="polite"'));
 await checkPrivacy();
 assert.equal(await ev('document.querySelectorAll(".learning-status-dialog :is(details,dl,[role=tab])").length'),0);
 assert.equal(await ev('document.querySelectorAll(".learning-status-dialog button:not([hidden])").length'),2);
 await key("Escape","Escape",27);await wait(()=>ev('!document.querySelector("dialog.learning-status-dialog")'));
 assert.equal(await ev('document.activeElement===$("learningStatus")'),true);
 assert.deepEqual(await counts(),[]);report.checks.openKeyboardCancelNoRequests=true;
 // Verify language and responsive layout in actual DOM without real data.
 await setLocale("vi");await panel();assert.equal(await ev('$("learningStatusTitle").textContent'),"Huấn luyện AI");
 await key("Escape","Escape",27);await setLocale("en");
 await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
 await panel();assert.ok(await ev('(()=>{const d=document.querySelector("dialog.learning-status-dialog");return d.scrollWidth<=d.clientWidth+1})()'));
 await closePanel();await cdp("Emulation.clearDeviceMetricsOverride");
 report.checks.bilingualNarrowDialog=true;
 assert.ok(await ev('["historyPrivacy","reviewActivitySettings","feedbackDraftSettings","personalProfile"].every(id=>getComputedStyle($(id)).display==="none")'));
 report.checks.singleLauncher=true;
 await panel();await ev('statusTraffic=[]');
 await press("I agree to use my karaoke editing data to train the AI model");
 await wait(()=>ev('localInbox.status().enabled'));
 assert.deepEqual(await counts(),[]);await closePanel();
 await ev('openJob('+JSON.stringify(fixture.job)+')');await wait(()=>ev('state.originalResult?.lines.length===2'));
 await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open&&$("meText").value'));
 await ev('$("meB").value="0:00:01.60";$("meB").dispatchEvent(new Event("change",{bubbles:true}));$("meSave").click()');
 await wait(()=>ev('state.editedResult?.lines[0].end===160&&feedbackDrafts.summary().count===0'));
 await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'));
 const saved=await ev('localStorage.getItem(editTimelineKey(state.job.id))');
 const exportBefore=await ev('editExportPayload(state.result,"/render?karaoke=true&tag=kf").content');
 await panel();await checkPrivacy();
 assert.equal(await ev('document.querySelector(".learn-state").textContent'),"Automatic local saving is on");
 await wait(()=>ev('localInbox.status().pending===1'));
 await ev('statusTraffic=[]');
 await press("Withdraw and delete contribution data");
 await wait(()=>ev('!localInbox.status().enabled&&localInbox.status().pending===0'));
 assert.deepEqual(await counts(),[]);
 assert.equal(await ev('localStorage.getItem(editTimelineKey(state.job.id))'),saved);
 report.checks.localConsentSaveWithdrawNoTransfer=true;
 await closePanel();
 assert.equal(await ev('editExportPayload(state.result,"/render?karaoke=true&tag=kf").content'),exportBefore);
 report.checks.exportUnchanged=true;
 // Same scripted edit with capture disabled on a distinct identical job.
 const onRows=await ev('JSON.stringify(editResultRows(state.result))');
 await ev('openJob('+JSON.stringify(fixture.other_job)+')');
 await wait(()=>ev('state.originalResult?.lines.length===2'));
 await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open&&$("meText").value'));
 await ev('$("meB").value="0:00:01.60";$("meB").dispatchEvent(new Event("change",{bubbles:true}));$("meSave").click()');
 await wait(()=>ev('state.editedResult?.lines[0].end===160'));
 await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'));
 assert.equal(await ev('JSON.stringify(editResultRows(state.result))'),onRows);
 assert.equal(await ev('editExportPayload(state.result,"/render?karaoke=true&tag=kf").content'),exportBefore);
 assert.equal(await ev('localInbox.status().pending'),0);
 report.checks.identicalOffOnTimelineASS=true;
 await panel();await press("I agree to use my karaoke editing data to train the AI model");
 await wait(()=>ev('localInbox.status().enabled'));await closePanel();
 // Exercise actual Save and export with inbox storage quota failure.
 await ev('window.nativeSet=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(k.startsWith("studio.karaoke.local-inbox"))throw new DOMException("quota","QuotaExceededError");return nativeSet.call(this,k,v)}');
 await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open'));
 await ev('$("meB").value="0:00:01.65";$("meB").dispatchEvent(new Event("change",{bubbles:true}));$("meSave").click()');
 await wait(()=>ev('state.editedResult?.lines[0].end===165&&localInbox.status().failed'));
 await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'));
 assert.ok(await ev('editExportPayload(state.result,"/render?karaoke=true&tag=kf").content'));
 await ev('Storage.prototype.setItem=window.nativeSet');
 await panel();await press("Withdraw and delete contribution data");await wait(()=>ev('!localInbox.status().enabled'));await closePanel();
 report.checks.quotaDoesNotBreakSaveExport=true;
 // Synthetic controllable result loads: use actual submit, retry and regeneration functions,
 // but replace only the job producer and artifact transport. Nothing is fitted or sent.
 await panel();await press("I agree to use my karaoke editing data to train the AI model");
 await wait(()=>ev('localInbox.status().enabled'));await closePanel();
 await ev('window.syntheticSource=structuredClone(state.originalResult);window.syntheticJob=structuredClone(state.jobs.find(j=>j.id==='+JSON.stringify(fixture.job)+'));window.nativeUpload=upload;window.nativeJSON=json;window.nativeRefresh=refreshJobs;refreshJobs=async()=>{};upload=async()=>syntheticJob;localStorage.removeItem(editTimelineKey(syntheticJob.id));state.file=new File(["fixture"],"fixture.wav",{type:"audio/wav"});state.ready=true;$("lyrics").value="synthetic line";');
 await ev('submit({preventDefault(){}})');
 await wait(()=>ev('localInbox.status().pending===1'));
 await ev('window.retryJob={...syntheticJob,id:"synthetic-retry",kind:"retry_check",params:{...syntheticJob.params,source_job_id:syntheticJob.id}};window.applyJob={...syntheticJob,id:"synthetic-apply",params:{...syntheticJob.params,operation:"apply_retry",source_job_id:syntheticJob.id}};json=async(path,opts)=>{if(path.endsWith("/retry-check"))return retryJob;if(path.endsWith("/apply-retry"))return applyJob;if(path.endsWith("/artifacts/retry.json"))return {source_job_id:syntheticJob.id,candidates:[{index:0,original:syntheticSource.lines[0],candidate:{...syntheticSource.lines[0],end:145}}]};if(path.endsWith("/artifacts/result.json"))return syntheticSource;return nativeJSON(path,opts)};');
 await ev('startRetry([0])');
 await wait(()=>ev('localInbox.status().pending===2&&state.retry'));
 await ev('state.retrySelection.add(0);applyRetry()');
 await wait(()=>ev('localInbox.status().pending===3&&!state.retry'));
 // Only a successful ASS action counts; artifact export does not count as karaoke.
 await ev('state.editedResult=state.result=editBuildResult(syntheticSource,editResultRows(syntheticSource),state.job.id);$("exportAss").click()');
 await wait(()=>ev('localInbox.status().pending===4'));
 assert.deepEqual(await ev('localInbox.summary()'),{observed:4,duplicates:0,dropped:0,expired:0,deleted:0,incomplete:0,legacy:0,retained:4,admitted:0});
 // Reload/reopen is not an operation and does not backfill.
 await ev('openJob(syntheticJob.id,syntheticJob)');
 await wait(()=>ev('state.result?.lines.length===2'));
 assert.equal(await ev('localInbox.status().pending'),4);
 await ev('upload=async()=>{throw Error("synthetic upload failure")};state.file=new File(["fixture"],"fixture.wav");state.ready=true;$("lyrics").value="synthetic line";submit({preventDefault(){}})');
 assert.equal(await ev('localInbox.status().pending'),4);
 await ev('upload=window.nativeUpload;json=window.nativeJSON;refreshJobs=window.nativeRefresh');
 assert.ok(!(await counts()).some(x=>x.path.includes("contributions")));
 report.checks.actualGenerateRetryRegenerateExportHooks=true;
 // Imported ASS is merely a draft until successful Save; cancellation must not count.
 await ev('openJob('+JSON.stringify(fixture.job)+')');
 await wait(()=>ev('state.originalResult?.lines.length===2'));
 await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open'));
 const imported=await ev('editASS(editResultRows(state.originalResult).map((r,i)=>i===0?{...r,end:155}:r),"kf")');
 const selectImport=()=>ev('(()=>{const dt=new DataTransfer();dt.items.add(new File(['+JSON.stringify(imported)+'],"synthetic.ass",{type:"text/plain"}));$("meFile").files=dt.files;$("meFile").dispatchEvent(new Event("change",{bubbles:true}))})()');
 await selectImport();await wait(()=>ev('document.querySelector(".ass-track-preview")?.open'));
 await ev('document.querySelector(".ass-track-actions button:first-child").click()');
 await wait(()=>ev('!$("meImport").disabled'));assert.equal(await ev('localInbox.status().pending'),4);
 await selectImport();await wait(()=>ev('document.querySelector(".ass-track-preview")?.open'));
 await ev('document.querySelector(".ass-track-option input").click();document.querySelector(".ass-track-actions button:last-child").click()');
 await wait(()=>ev('document.querySelector(".studio-confirm")?.open'));
 await ev('document.querySelector(".studio-confirm-actions button:last-child").click()');
 await wait(()=>ev('$("meB").value==="0:00:01.55"'));assert.equal(await ev('localInbox.status().pending'),4);
 await ev('$("meSave").click()');await wait(()=>ev('localInbox.status().pending===5'));
 await ev('$("meSave").click()');await sleep(100);assert.equal(await ev('localInbox.status().pending'),5);
 await ev('$("meB").value="0:00:01.56";$("meB").dispatchEvent(new Event("change",{bubbles:true}));$("meSave").click()');
 await wait(()=>ev('localInbox.status().pending===6'));
 assert.deepEqual(await ev('localInbox.kindCounts()'),{generate:1,retry:1,regeneration:1,export:1,import:1,save:1});
 await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'));
 report.checks.savedImportOnlyAndSubsequentSave=true;
 // A reload keeps retained records but does not replay anything.
 await ev("window.preReloadMark=true");await cdp("Page.reload");await wait(()=>ev('!window.preReloadMark&&document.readyState==="complete"&&typeof localInbox!=="undefined"&&localInbox?.status().enabled'));
 assert.equal(await ev('localInbox.status().pending'),6);
 report.checks.reloadNoReplay=true;
 // Real second browser tab on the same origin with native Web Locks.
 const otherTarget=await cdp("Target.createTarget",{url:url+"/studio"});
 const other=await wait(async()=>{const list=await(await fetch("http://127.0.0.1:"+debug+"/json/list")).json();return list.find(x=>x.id===otherTarget.targetId)});
 const second=new WebSocket(other.webSocketDebuggerUrl);
 await new Promise((r,j)=>{second.addEventListener("open",r,{once:true});second.addEventListener("error",j,{once:true})});
 let otherSerial=0;const otherPending=new Map();
 second.addEventListener("message",e=>{const m=JSON.parse(e.data);if(m.id&&otherPending.has(m.id)){const p=otherPending.get(m.id);otherPending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}});
 const ev2=expression=>new Promise((resolve,reject)=>{
  const id=++otherSerial;otherPending.set(id,{resolve:r=>r.exceptionDetails?reject(Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text)):resolve(r.result.value),reject});
  second.send(JSON.stringify({id,method:"Runtime.evaluate",params:{expression,returnByValue:true,awaitPromise:true}}));
 });
 try{
   await wait(()=>ev2('document.readyState==="complete"&&typeof localInbox!=="undefined"&&localInbox?.status().enabled'));
   const expr='(async()=>{for(let i=0;i<20;i++)await localInbox.record(localInbox.begin(),{id:"synthetic-tab" },"export",{lines:[{review:false}]})})()';
   await Promise.all([ev(expr),ev2(expr)]);
   await wait(()=>ev('localInbox.status().pending===46'));
   await wait(()=>ev2('localInbox.status().pending===46'));
   const old=await ev2('localInbox.begin()');
   await ev('localInbox.removeProjects(["synthetic-tab"])');
   await ev2('localInbox.record('+JSON.stringify(old)+',{id:"synthetic-tab"},"export",{lines:[{review:false}]})');
   assert.equal(await ev('localInbox.status().pending'),6);
   const withdrawnToken=await ev2('localInbox.begin()');
   await ev('localInbox.withdraw()');await ev('localInbox.accept()');
   await ev2('localInbox.record('+JSON.stringify(withdrawnToken)+',{id:"synthetic-tab"},"export",{lines:[{review:false}]})');
   await wait(()=>ev2('localInbox.status().enabled&&localInbox.status().pending===0'));
   assert.equal(await ev('localInbox.status().pending'),0);
   // A tab without locks cannot accept or start capture; ordinary UI still opens.
   await ev2('Object.defineProperty(navigator,"locks",{value:undefined,configurable:true});localInbox=null;installLocalInbox()');
   assert.equal(await ev2('localInbox'),null);
   await ev2('openJob('+JSON.stringify(fixture.other_job)+')');
   await wait(()=>ev2('state.editedResult?.lines[0].end===165'));
   await ev2('$("manualEdit").click()');await wait(()=>ev2('$("manualDialog")?.open'));
   await ev2('$("meB").value="0:00:01.66";$("meB").dispatchEvent(new Event("change",{bubbles:true}));$("meSave").click()');
   await wait(()=>ev2('state.editedResult?.lines[0].end===166'));
   assert.ok(await ev2('editExportPayload(state.result,"/render?karaoke=true&tag=kf").content'));
   assert.equal(await ev('localInbox.status().pending'),0);
 }finally{second.close();await cdp("Target.closeTarget",{targetId:otherTarget.targetId})}
 report.checks.twoTabsLockDeleteAndNoLocks=true;
 // Use a new, fixture-only key to test pre-upgrade localStorage migration.
 await ev('(async()=>{const key="synthetic-inbox-migration";localStorage.setItem(key,JSON.stringify({version:1,policy:"timing-only-local-v1",session:"synthetic-session",accepted:Date.now()-1000,items:[{at:Date.now()-500,job:"fixture",kind:"save",lines:1,checks:0,changes:[[70,0,65,[],[]]]}]}));window.migrated=StudioLearningStatus.createLocalInbox({storage:localStorage,key,authority:StudioLearningStatus.browserInboxAuthority({key,storage:localStorage}),lock:f=>navigator.locks.request(key,f)});await migrated.maintain()})()');
 assert.equal(await ev('migrated.summary().retained'),1);assert.equal(await ev('migrated.summary().legacy'),1);
 assert.equal(await ev('localStorage.getItem("synthetic-inbox-migration")'),null);
 await ev('migrated.withdraw()');
 // A stale legacy mirror cannot override committed withdrawal tombstone.
 await ev('localStorage.setItem("synthetic-inbox-migration",JSON.stringify({version:1,policy:"timing-only-local-v1",session:"old",accepted:Date.now(),items:[]}));migrated.maintain()');
 assert.equal(await ev('migrated.status().enabled'),false);
 await ev('localStorage.removeItem("synthetic-inbox-migration")');
 report.checks.atomicAuthorityMigrationNoResurrection=true;




 assert.deepEqual(exceptions,[]);report.checks.noRuntimeExceptions=true;
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};chrome?.kill();fs.writeFileSync(path.join(dir,"stop"),"");await sleep(1200);backend?.kill()}
})()
