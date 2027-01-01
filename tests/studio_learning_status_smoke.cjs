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
 await cdp("Runtime.enable"); await cdp("Page.enable");
 await wait(()=>ev('document.readyState==="complete"&&$("learningStatus")'));
 await ev('window.statusTraffic=[];window.originalFetch=window.fetch;window.fetch=(url,options={})=>{statusTraffic.push({path:new URL(typeof url==="string"?url:url.url||url,location.href).pathname,method:options.method||"GET"});return originalFetch(url,options)}');
 const key=async (key,code,vk)=>{for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key,code,windowsVirtualKeyCode:vk,nativeVirtualKeyCode:vk,...(type==="keyDown"&&key==="Enter"?{text:"\r",unmodifiedText:"\r"}:{})})};
 const panel=async()=>{await ev('$("learningStatus").click()');await wait(()=>ev('document.querySelector("dialog.learning-status-dialog")?.open'))};
 const selector="dialog.learning-status-dialog";
 const press=(label,which=selector)=>ev('(()=>{const b=[...document.querySelectorAll('+JSON.stringify(which+" button")+')].find(b=>b.textContent==='+JSON.stringify(label)+');if(!b||b.disabled)throw Error("unavailable button");b.click();return true})()');
 const value=label=>ev('(()=>{const e=[...document.querySelectorAll("dialog.learning-status-dialog dt")].find(e=>e.textContent==='+JSON.stringify(label)+');return e?.nextElementSibling.textContent})()');
 const counts=()=>ev('statusTraffic.filter(x=>x.path!=="/health")');
 const load=async()=>{await press("Load local counts");await wait(()=>ev('document.querySelector("dialog.learning-status-dialog [role=status]")?.textContent.startsWith("Local snapshot loaded")'))};
 const closePanel=()=>press("Close");
 const checkPrivacy=async()=>{
   const html=await ev('document.querySelector("dialog.learning-status-dialog").innerHTML');
   for(const forbidden of [fixture.job,fixture.other_job,"synthetic alpha","unselected secret beta","synthetic changed lyric"])assert.ok(!html.includes(forbidden));
 };
 const setLocale=async loc=>{await ev('StudioI18n.setLocale('+JSON.stringify(loc)+')');await wait(()=>ev('document.documentElement.lang==='+JSON.stringify(loc)))};
 await setLocale("en");await wait(()=>ev('$("learningStatus").textContent==="Learning activity"&&state.jobs.length===2'));
 await sleep(200);await ev('statusTraffic=[];$("learningStatus").focus()');await key("Enter","Enter",13);
 await wait(()=>ev('document.querySelector("dialog.learning-status-dialog")?.open'));
 assert.equal(await ev('document.querySelector("dialog.learning-status-dialog").getAttribute("aria-labelledby")'),"learningStatusTitle");
 assert.equal(await ev('document.querySelector("dialog.learning-status-dialog").getAttribute("aria-describedby")'),"learningStatusNote");
 assert.equal(await ev('document.activeElement.textContent'),"Close");
 assert.ok(await ev('document.querySelector("dialog.learning-status-dialog [role=status]")?.getAttribute("aria-live")==="polite"'));
 assert.match(await value("Active local approvals (not learning)"),/Unavailable/);
 assert.equal(await value("Trained / released"),"No verified receipt");await checkPrivacy();
 await key("Escape","Escape",27);await wait(()=>ev('!document.querySelector("dialog.learning-status-dialog")'));
 assert.equal(await ev('document.activeElement===$("learningStatus")'),true);
 assert.deepEqual(await counts(),[]);report.checks.openKeyboardCancelNoRequests=true;
 await panel();await ev('document.querySelector("dialog.learning-status-dialog button").focus()');await key("Enter","Enter",13);
 await wait(()=>ev('document.querySelector("dialog.learning-status-dialog [role=status]")?.textContent.startsWith("Local snapshot loaded")'));
 assert.deepEqual(await counts(),[{path:"/api/v1/studio/learning-status",method:"GET"}]);
 assert.equal(await value("Active local approvals (not learning)"),"0 receipts · 0 distinct project revisions");
 assert.match(await value("Admitted learning examples (#105)"),/Unavailable/);
 assert.match(await value("Verified references"),/Unavailable/);
 assert.match(await value("Community contributions"),/Unavailable/);
 assert.match(await value("Proposal (#128)"),/Unavailable/);await checkPrivacy();await closePanel();
 report.checks.explicitOnlyLoadAndUnknownEvidence=true;
 // Verify language and responsive layout in actual DOM without real data.
 await setLocale("vi");await panel();assert.equal(await ev('$("learningStatusTitle").textContent'),"Hoạt động học");
 await key("Escape","Escape",27);await setLocale("en");
 await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
 await panel();assert.ok(await ev('(()=>{const d=document.querySelector("dialog.learning-status-dialog");return d.scrollWidth<=d.clientWidth+1})()'));
 await closePanel();await cdp("Emulation.clearDeviceMetricsOverride");
 report.checks.bilingualNarrowDialog=true;
 // Dashboard delegates capture settings; actual Save uses existing controller.
 await ev('openJob('+JSON.stringify(fixture.job)+')');await wait(()=>ev('state.originalResult?.lines.length===2'));
 await panel();await press("Drafts: pause / erase");await wait(()=>ev('$("draftTitle")'));
 await ev('document.querySelector("dialog.feedback-review input[value=timing]").click()');
 await press("Enable / apply selected scopes","dialog.feedback-review");await wait(()=>ev('feedbackDrafts.summary().enabled'));
 await press("Close","dialog.feedback-review");
 await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open&&$("meText").value'));
 await ev('$("meB").value="0:00:01.60";$("meB").dispatchEvent(new Event("change",{bubbles:true}));$("meSave").click()');
 await wait(()=>ev('state.editedResult?.lines[0].end===160&&feedbackDrafts.summary().count===1'));
 await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'));
 const saved=await ev('localStorage.getItem(editTimelineKey(state.job.id))');
 const exportBefore=await ev('editExportPayload(state.result,"/render?karaoke=true&tag=kf").content');
 await panel();assert.equal(await value("Unapproved drafts"),"1 current project revisions");
 assert.equal(await value("Imported ASS drafts (unverified)"),"0 draft revisions");
 assert.match(await value("Active local approvals (not learning)"),/Unavailable/);
 await checkPrivacy();await load();assert.equal(await value("Active local approvals (not learning)"),"0 receipts · 0 distinct project revisions");
 report.checks.actualSaveOneDraftNoApproval=true;
 // Existing explicit F2 workflow remains the only route to approval.
 await press("Current project review / withdraw");await wait(()=>ev('document.querySelectorAll(".feedback-relation").length===2'));
 assert.equal(await ev('document.querySelectorAll(".feedback-options input:checked").length'),0);
 await ev('(()=>{const o=document.querySelector(".feedback-options");o.querySelector("input").click();const s=o.querySelector("select");s.value="corrected_timing";s.dispatchEvent(new Event("change",{bubbles:true}));o.querySelectorAll("input")[2].click();document.querySelector(".feedback-actions button").click()})()');
 assert.ok(await ev('!document.querySelector(".feedback-approval").hidden'));
 await ev('document.querySelector(".feedback-approval input").click();document.querySelector(".feedback-approval button").click()');
 await wait(()=>ev('document.querySelector(".feedback-receipt")?.textContent.includes("confirmed-local")'));
 await press("Close","dialog.feedback-review");await panel();await load();
 assert.equal(await value("Active local approvals (not learning)"),"1 receipts · 1 distinct project revisions");
 assert.equal(await value("Scope: Timing"),"1 receipts · 1 revisions");await checkPrivacy();
 report.checks.actualAuthoritativeApprovalAggregate=true;
 // Cancel an actual withdrawal prompt, then confirm separately.
 await press("Current project review / withdraw");await wait(()=>ev('document.querySelector(".feedback-receipt")?.textContent.includes("confirmed-local")'));
 await press("Withdraw","dialog.feedback-review");await wait(()=>ev('[...document.querySelectorAll("dialog.feedback-review button")].some(b=>b.textContent==="Confirm withdrawal")'));
 await key("Escape","Escape",27);await wait(()=>ev('!document.querySelector("dialog.feedback-review")'));
 await panel();await load();assert.equal(await value("Active local approvals (not learning)"),"1 receipts · 1 distinct project revisions");
 await press("Current project review / withdraw");await wait(()=>ev('document.querySelector(".feedback-receipt")?.textContent.includes("confirmed-local")'));
 await press("Withdraw","dialog.feedback-review");await press("Confirm withdrawal","dialog.feedback-review");
 await wait(()=>ev('document.querySelector(".feedback-receipt")?.textContent.includes("withdrawn")'));
 await press("Close","dialog.feedback-review");await panel();await load();
 assert.equal(await value("Active local approvals (not learning)"),"0 receipts · 0 distinct project revisions");
 assert.equal(await value("Quarantined / withdrawn / deleted"),"0 / 1 / 0 receipts");
 report.checks.cancelAndConfirmedWithdrawal=true;
 // Cancel then confirm local draft erase via existing settings.
 await press("Drafts: pause / erase");await wait(()=>ev('$("draftTitle")'));await press("Erase all drafts","dialog.feedback-review");
 await wait(()=>ev('$("confirmDraftErase")'));await key("Escape","Escape",27);await wait(()=>ev('!$("draftTitle")'));
 assert.equal(await ev('feedbackDrafts.summary().count'),1);
 await panel();await press("Drafts: pause / erase");await wait(()=>ev('$("draftTitle")'));
 await press("Erase all drafts","dialog.feedback-review");await press("Confirm erase and pause","dialog.feedback-review");
 await wait(()=>ev('feedbackDrafts.summary().count===0&&!feedbackDrafts.summary().enabled'));await press("Close","dialog.feedback-review");
 assert.equal(await ev('localStorage.getItem(editTimelineKey(state.job.id))'),saved);
 assert.equal(await ev('editExportPayload(state.result,"/render?karaoke=true&tag=kf").content'),exportBefore);
 report.checks.draftEraseCancelAndPreserveTimeline=true;
 // Simulate a failed aggregate load only; no automatic retry.
 await panel();await ev('window.previousStatusFetch=window.fetch;window.fetch=(u,o={})=>{if(String(u).endsWith("/studio/learning-status")){statusTraffic.push({path:"/api/v1/studio/learning-status",method:"GET"});return Promise.resolve(new Response("synthetic failure",{status:503}))}return previousStatusFetch(u,o)};statusTraffic=[]');
 await press("Load local counts");await wait(()=>ev('document.querySelector("dialog.learning-status-dialog [role=status]")?.textContent.startsWith("Counts unavailable")'));
 assert.match(await value("Active local approvals (not learning)"),/Unavailable/);
 await sleep(150);assert.deepEqual(await counts(),[{path:"/api/v1/studio/learning-status",method:"GET"}]);await checkPrivacy();await closePanel();await ev('window.fetch=previousStatusFetch');
 report.checks.failedReadUnknownNoRetry=true;
 assert.deepEqual(exceptions,[]);report.checks.noRuntimeExceptions=true;
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};chrome?.kill();fs.writeFileSync(path.join(dir,"stop"),"");await sleep(1200);backend?.kill()}
})()
