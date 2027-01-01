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
 await ev('StudioI18n.setLocale("en")');await wait(()=>ev('$("reviewActivitySettings").textContent==="Review priority"'));
 const job=JSON.stringify(fixture.job),other=JSON.stringify(fixture.other_job);
 const open=async id=>{await ev('openJob('+id+')');await wait(()=>ev('state.job?.id==='+id+'&&state.originalResult?.lines.length===2'))};
 const manual=async()=>{await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open&&$("meText").value'))};
 const close=async()=>{await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'))};
 const save=async()=>{await ev('$("meSave").click()');await wait(()=>ev('$("meStatus").textContent==="Timeline saved"'))};
 const setEnd=value=>ev('$("meB").value='+JSON.stringify(value)+';$("meB").dispatchEvent(new Event("change",{bubbles:true}))');
 const summary=()=>ev('reviewActivity.summary()');
 const panel=async()=>{await ev('$("reviewActivitySettings").click()');await wait(()=>ev('$("activityTitle")'))};
 const click=label=>ev('(()=>{const b=[...document.querySelectorAll("dialog.feedback-review button")].find(b=>b.textContent==='+JSON.stringify(label)+');if(!b)throw Error("missing button");b.click()})()');
 const accept=async()=>{await wait(()=>ev('document.querySelector(".studio-confirm")?.open'));await ev('document.querySelector(".studio-confirm-actions button:last-child").click()')};
 await open(job);await manual();await setEnd("0:00:01.60");await save();await close();
 await ev('$("exportAss").click()');await wait(()=>fs.readdirSync(dir).some(f=>f.endsWith(".ass")));
 assert.equal(await ev('localStorage.getItem(reviewActivity.storageKey)'),null);
 assert.equal(await ev('feedbackTraffic.length'),0);report.checks.offSaveExportNoSignals=true;
 await ev('StudioI18n.setLocale("vi")');await wait(()=>ev('$("reviewActivitySettings").textContent==="Ưu tiên xem lại"'));
 await panel();assert.ok(await ev('$("activityTitle").textContent.includes("tự nguyện")'));
 await ev('document.querySelector("dialog.feedback-review .feedback-actions button:last-child").click()');
 await ev('StudioI18n.setLocale("en")');await wait(()=>ev('$("reviewActivitySettings").textContent==="Review priority"'));
 await panel();await click("Enable activity");await accept();await wait(async()=>(await summary()).enabled);
 assert.equal((await summary()).count,0);assert.equal(await ev('feedbackDrafts.summary().enabled'),false);
 assert.equal((await ev('json("/studio/local-statistics")')).enabled,false);await click("Close");
 report.checks.bilingualSeparateOptInNoBackfill=true;
 // A failed export must not collect, even with activity enabled.
 await ev('window.anchorClick=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){throw Error("synthetic failure")};$("exportAss").click()');
 await sleep(200);assert.equal((await summary()).count,0);
 await ev('HTMLAnchorElement.prototype.click=anchorClick');
 report.checks.failedExportNoSignal=true;
 await open(other);await manual();await ev('$("meCheck").click()');await save();await sleep(120);
 assert.equal((await summary()).count,0);
 await setEnd("0:00:01.60");await save();await wait(async()=>(await summary()).counts.edited_save===1);
 for(let i=0;i<10;i++)await save();
 await close();report.checks.checkOnlyAndTenSavesDedup=true;
 for(let i=0;i<4;i++){await ev('$("exportAss").click()');await sleep(100)}
 await wait(async()=>(await summary()).counts.export===1);
 assert.equal((await summary()).count,1);
 assert.equal((await summary()).counts.edited_save,1);
 const raw=await ev('localStorage.getItem(reviewActivity.storageKey)');
 assert.ok(!raw.includes("synthetic alpha")&&!raw.includes("unselected secret beta"));
 assert.equal(await ev('feedbackTraffic.length'),0);
 report.checks.successfulExportDedupScopePrivacy=true;
 await panel();assert.ok(await ev('document.querySelector("dialog.feedback-review").textContent.includes("Changed saved edit")'));
 await click("Open explicit review");await wait(()=>ev('document.querySelectorAll(".feedback-relation").length===2'));
 assert.equal(await ev('document.querySelectorAll(".feedback-options input:checked").length'),0);
 assert.equal(await ev('feedbackTraffic.filter(x=>x.method==="POST").length'),0);
 await ev('document.querySelector(".feedback-actions button:last-child").click()');
 report.checks.priorityOpensExplicitReviewNoConsent=true;
 // Fake only retry/apply worker responses; actual browser handlers and local
 // store remain real. No model, media, provider or worker is involved.
 await open(other);await ev('$("manualOriginal").click()');
 await ev('window.activityMode="fail";window.activitySource='+other+';window.retryId="aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa";window.applyId="bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb";window.mockOriginal=structuredClone(state.originalResult);window.preMockFetch=window.fetch;window.fetch=async(u,o={})=>{const p=String(u);const response=(v,status=200)=>new Response(JSON.stringify(v),{status,headers:{"Content-Type":"application/json"}});const params={mode:"align_romaji",track:0,timing_model:"timing-default",source_job_id:activitySource};if(p.endsWith("/retry-check")){if(activityMode==="fail")return response({detail:"synthetic failure"},500);return response({id:retryId,kind:"retry_check",status:activityMode==="canceled"?"cancelled":"succeeded",params,result:{artifacts:[]}})}if(p.endsWith("/"+retryId+"/artifacts/retry.json"))return response({source_job_id:activitySource,candidates:[{index:0,original:mockOriginal.lines[0],candidate:{...mockOriginal.lines[0],end:155,review:false}}]});if(p.endsWith("/"+retryId+"/apply-retry"))return response({id:applyId,kind:"subtitles",status:"succeeded",params:{...params,operation:"apply_retry",retry_job_id:retryId},result:{artifacts:[]}});if(p.endsWith("/"+applyId+"/artifacts/result.json"))return response(mockOriginal);return preMockFetch(u,o)}');
 await ev('startRetry([0])');assert.equal((await summary()).counts.retry,0);
 await ev('activityMode="canceled";startRetry([0])');assert.equal((await summary()).counts.retry,0);
 await open(other);await ev('$("manualOriginal").click();activityMode="success";startRetry([0])');
 await wait(async()=>(await summary()).counts.retry===1);
 assert.equal((await summary()).counts.regeneration,0);
 await ev('state.retrySelection.add(0);applyRetry()');
 await wait(async()=>(await summary()).counts.regeneration===1);
 assert.equal(await ev('feedbackTraffic.filter(x=>x.method==="POST").length'),0);
 report.checks.scriptedRetryApplySuccessOnly=true;
 await ev('window.fetch=preMockFetch');await open(other);
 await ev('$("deleteProject").click()');await accept();await wait(async()=>(await summary()).count===0);
 await panel();assert.ok(await ev('document.querySelector("dialog.feedback-review").textContent.includes("Abstain: no actionable evidence")'));
 await click("Reset activity and disable");await accept();await wait(()=>ev('localStorage.getItem(reviewActivity.storageKey)===null'));
 await click("Close");assert.equal((await summary()).enabled,false);
 report.checks.deletionResetAbstain=true;
 assert.deepEqual(exceptions,[]);report.checks.noRuntimeExceptions=true;
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};chrome?.kill();fs.writeFileSync(path.join(dir,"stop"),"");await sleep(1200);backend?.kill()}
})()
