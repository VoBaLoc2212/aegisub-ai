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

 await wait(()=>ev('document.readyState==="complete"&&$("feedbackDraftSettings")'));
 await ev('StudioI18n.setLocale("en")');await wait(()=>ev('document.documentElement.lang==="en"&&$("feedbackDraftSettings").textContent==="Local drafts"'));
 const job=JSON.stringify(fixture.job),other=JSON.stringify(fixture.other_job);
 await ev('window.feedbackTraffic=[];window.origFetch=window.fetch;window.fetch=(url,options={})=>{if(String(url).includes("/feedback"))feedbackTraffic.push({url:String(url),method:options.method||"GET"});return origFetch(url,options)}');
 const key='feedbackDrafts.storageKey',draft=()=>ev('JSON.parse(localStorage.getItem('+key+'))');
 const open=async id=>{await ev('openJob('+id+')');await wait(()=>ev('state.job?.id==='+id+'&&state.originalResult?.lines.length===2'))};
 const manual=async()=>{await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open&&$("meText").value'))};
 const close=async()=>{await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'))};
 const setTime=(id,time)=>ev('(()=>{const field=$('+JSON.stringify(id)+');field.value='+JSON.stringify(time)+';field.dispatchEvent(new Event("change",{bubbles:true}))})()');
 const save=async()=>{await ev('$("meSave").click()');await wait(()=>ev('$("meStatus").textContent==="Timeline saved"'))};
 await open(job);await manual();await setTime("meB","0:00:01.60");await save();await close();
 assert.equal(await draft(),null);assert.equal(await ev("feedbackTraffic.length"),0);
 report.checks.offIdenticalEditNoDraft=true;
 // Explicit EN/VI settings, off default, separate scopes and opt-in.
 await ev('StudioI18n.setLocale("vi")');await wait(()=>ev('document.documentElement.lang==="vi"'));
 await ev('$("feedbackDraftSettings").click()');await wait(()=>ev('$("draftTitle")'));
 assert.ok(await ev('$("draftTitle").textContent.includes("local")'));
 assert.equal(await ev('document.querySelectorAll("dialog.feedback-review input:checked").length'),0);
 await ev('document.querySelector("dialog.feedback-review .feedback-actions button:last-child").click()');
 await ev('StudioI18n.setLocale("en")');await wait(()=>ev('document.documentElement.lang==="en"'));
 await ev('$("feedbackDraftSettings").click()');
 assert.ok(await ev('$("draftTitle").textContent.includes("Optional local correction drafts")'));
 const settingsButton=label=>ev('Array.from(document.querySelectorAll("dialog.feedback-review button")).find(b=>b.textContent==='+JSON.stringify(label)+').click()');
 await ev('document.querySelector("dialog.feedback-review input[value=timing]").click()');
 await settingsButton("Enable / apply selected scopes");await wait(()=>ev('JSON.parse(localStorage.getItem('+key+'))?.enabled'));
 assert.equal((await draft()).drafts.length,0);await settingsButton("Close");
 report.checks.explicitBilingualOptInNoBackfill=true;
 await open(other);await manual();
 // CHECK-only save does not create a candidate.
 await ev('$("meCheck").click()');await save();await sleep(150);
 assert.equal((await draft()).drafts.length,0);
 report.checks.checkOnlyNoDraft=true;
 await setTime("meB","0:00:01.60");await save();
 await wait(()=>ev('JSON.parse(localStorage.getItem('+key+'))?.drafts.length===1'));
 const first=await draft();assert.equal(first.drafts[0].job,fixture.other_job);
 assert.equal(first.drafts[0].relations[0].payload.timing.after[0].end_cs,160);
 assert.ok(!JSON.stringify(first).includes("synthetic alpha"));assert.ok(!JSON.stringify(first).includes("unselected secret beta"));
 assert.equal(await ev('feedbackTraffic.length'),0);
 report.checks.onIdenticalEditOneTimingDraft=true;
 for(let n=0;n<10;n++){await save();await sleep(30)}
 assert.deepEqual(await draft(),first);
 report.checks.tenDuplicateSavesOneDraft=true;
 await ev('$("meWords").click();$("meCancelWords").click()');await save();await sleep(150);
 assert.deepEqual(await draft(),first);report.checks.canceledSplitNoDraft=true;
 // Test a failed ordinary storage write versus a failed draft write.
 await ev('window.nativeSet=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(k.startsWith("studio.manual.timeline.v1:"))throw new DOMException("fixture","QuotaExceededError");return nativeSet.call(this,k,v)}');
 await setTime("meB","0:00:01.70");await ev('$("meSave").click()');
 await wait(()=>ev('$("meHint").dataset.kind==="error"'));
 assert.deepEqual(await draft(),first);assert.equal(await ev('state.editedResult.lines[0].end'),160);
 report.checks.failedSaveNoDraftNoTimelineChange=true;
 await ev('Storage.prototype.setItem=function(k,v){if(k===feedbackDrafts.storageKey)throw new DOMException("fixture","QuotaExceededError");return nativeSet.call(this,k,v)}');
 await save();await wait(()=>ev('state.editedResult.lines[0].end===170'));
 await wait(()=>ev('feedbackDrafts.summary().error'));
 assert.deepEqual(await draft(),first);
 await ev('Storage.prototype.setItem=nativeSet');await close();
 const expected=await ev('editExportPayload(state.result,"/render?karaoke=true&tag=kf").content');
 assert.ok(expected.includes("0:00:01.70"));assert.equal(await ev("feedbackTraffic.length"),0);
 report.checks.draftQuotaSavePreviewExportIndependent=true;
 await ev('$("exportAss").click()');await wait(()=>fs.readdirSync(dir).some(f=>f.endsWith(".ass")));
 // Restore and supersede the latest successful draft from a committed edit.
 await manual();await setTime("meB","0:00:01.80");await save();
 await wait(()=>ev('JSON.parse(localStorage.getItem('+key+')).drafts[0].relations[0].payload.timing.after[0].end_cs===180'));
 await close();
 // Explicit Review corrections consumes current verified source and leaves
 // all decisions/scopes unchecked; never submits the draft automatically.
 await ev('$("feedbackReview").click()');await wait(()=>ev('document.querySelector(".feedback-draft-match")&&!document.querySelector(".feedback-draft-match").hidden'));
 assert.ok(await ev('document.querySelector(".feedback-draft-match").textContent.includes("Current local draft")'));
 assert.equal(await ev('document.querySelectorAll(".feedback-options input:checked").length'),0);
 assert.equal(await ev('feedbackTraffic.filter(x=>x.method==="POST").length'),0);
 await ev('document.querySelector(".feedback-actions button:last-child").click()');
 report.checks.explicitBatchReviewNoImplicitConsent=true;
 await manual();await setTime("meB","0:00:01.50");await save();await wait(()=>ev('JSON.parse(localStorage.getItem('+key+')).drafts.length===0'));
 await close();report.checks.revertToSourceSupersedesDraft=true;
 await manual();await setTime("meB","0:00:01.60");await save();await wait(()=>ev('JSON.parse(localStorage.getItem('+key+')).drafts.length===1'));await close();
 await ev('$("feedbackDraftSettings").click()');await settingsButton("Pause capture");await wait(()=>ev('!JSON.parse(localStorage.getItem('+key+')).enabled'));
 const paused=await draft();await settingsButton("Close");
 await manual();await setTime("meB","0:00:01.65");await save();await close();await sleep(150);assert.deepEqual(await draft(),paused);
 await ev('$("feedbackDraftSettings").click()');await settingsButton("Erase all drafts");await settingsButton("Confirm erase and pause");
 await wait(()=>ev('localStorage.getItem('+key+')===null'));
 assert.equal(await ev('JSON.parse(localStorage.getItem(editTimelineKey(state.job.id))).lines[0].end'),165);
 await settingsButton("Close");report.checks.pauseEraseKeepTimeline=true;
 assert.equal(await ev('feedbackTraffic.filter(x=>x.method==="POST").length'),0);
 assert.deepEqual(exceptions,[]);report.checks.noNetworkContributionOrExceptions=true;
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};chrome?.kill();fs.writeFileSync(path.join(dir,"stop"),"");await sleep(1200);backend?.kill()}
})()
