"use strict";
const fs=require("node:fs"),path=require("node:path"),net=require("node:net"),{spawn}=require("node:child_process"),assert=require("node:assert/strict");
const root=path.resolve(__dirname,".."),dir=path.join(root,"outputs",".feedback-browser-"+Date.now());fs.mkdirSync(dir,{recursive:true});
const workspace=path.resolve(root,"..","..","..","..");
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function wait(fn,ms=20000){const end=Date.now()+ms;let last;while(Date.now()<end){try{const x=await fn();if(x)return x}catch(e){last=e}await sleep(60)}throw Error("wait timeout: "+(last?.message||""))}
const port=()=>new Promise((r,j)=>{const s=net.createServer();s.on("error",j);s.listen(0,"127.0.0.1",()=>{const p=s.address().port;s.close(()=>r(p))})});
(async()=>{let backend,chrome,ws;const report={synthetic:true,checks:{}};
try{
 backend=spawn("cmd.exe",["/d","/c",path.join(workspace,"workspace.bat"),"--cuda","--","-B",path.join(root,"tests","personal_profile_browser_fixture.py"),dir],{cwd:workspace,windowsHide:true,stdio:"inherit"});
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

 await ev('window.profileTraffic=[];window.origFetch=window.fetch;window.fetch=(url,options={})=>{if(String(url).includes("/feedback")||String(url).includes("/profile"))profileTraffic.push(String(url));return origFetch(url,options)}');
 const read=()=>ev('StudioPersonalProfile.load(localStorage.getItem(StudioPersonalProfile.KEY))');
 const open=async(id)=>{await ev('openJob('+JSON.stringify(id)+')');await wait(()=>ev('state.job?.id==='+JSON.stringify(id)+'&&state.originalResult?.lines.length===3'))};
 const edit=async()=>{
   await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open&&$("meText").value'));
   for(let i=0;i<3;i++){
     await ev('$("meRows").querySelectorAll("tr")['+i+'].click()');
     await wait(()=>ev('$("meText").value.endsWith(" '+i+'")'));
     await ev('$("meA").value=editStamp(editTime($("meA").value)-10);$("meB").value=editStamp(editTime($("meB").value)+20);$("meA").dispatchEvent(new Event("change",{bubbles:true}));$("meApply").click()');
     await sleep(80);
   }
   await ev('$("meSave").click()');await wait(()=>ev('state.editedResult?.lines.every((r,i)=>r.start===90+225*i&&r.end===220+225*i)'));
   await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'));
 };
 const panel=async()=>{await ev('$("personalProfile").click()');await wait(()=>ev('document.querySelector(".personal-profile")?.open&&$("personalEnable")'))};
 const btn=label=>ev('Array.from(document.querySelectorAll(".personal-profile button")).find(b=>b.textContent==='+JSON.stringify(label)+')?.click()');
 const close=async()=>{await btn("Close");await wait(()=>ev('!document.querySelector(".personal-profile")'))};
 await ev('StudioI18n.setLocale("en")');await wait(()=>ev('document.documentElement.lang==="en"'));
 await open(fixture.job);const aiOriginal=await ev('JSON.stringify(state.originalResult)');
 await edit();assert.equal(await ev('localStorage.getItem(StudioPersonalProfile.KEY)'),null);report.checks.normalSaveNoCollection=true;
 await panel();assert.equal(await ev('$("personalEnable").checked'),false);
 assert.equal(await ev('document.querySelectorAll(".personal-profile .personal-section input:checked").length'),0);
 await ev('$("personalEnable").click()');await wait(()=>ev('StudioPersonalProfile.load(localStorage.getItem(StudioPersonalProfile.KEY)).enabled'));
 await wait(()=>ev('document.querySelectorAll(".personal-section .personal-example input").length===3'));
 assert.equal(await ev('document.querySelectorAll(".personal-section .personal-example input:checked").length'),0);
 const select=async()=>{
   await ev('document.querySelectorAll(".personal-section .personal-example input").forEach(x=>x.click())');
   await ev('document.querySelector(".personal-section .personal-switch input").click()');
   await btn("Confirm selected personal examples");
 };
 await select();await wait(()=>ev('StudioPersonalProfile.load(localStorage.getItem(StudioPersonalProfile.KEY)).examples.length===3'));
 assert.equal((await read()).examples.length,3);assert.equal(await ev('StudioPersonalProfile.summarize(StudioPersonalProfile.load(localStorage.getItem(StudioPersonalProfile.KEY))).ready'),false);
 report.checks.explicitConfirmNeutral=true;
 await select();await sleep(150);assert.equal((await read()).examples.length,3);report.checks.duplicateNoInflation=true;
 await close();assert.equal(await ev('JSON.stringify(state.originalResult)'),aiOriginal);
 await open(fixture.other_job);await edit();
 // Enable draft capture after the existing edits (no backfill), then
 // exercise all profile operations with draft opt-in active.
 await ev('$("feedbackDraftSettings").click()');
 await wait(()=>ev('$("draftTitle")'));
 await ev('document.querySelector("dialog.feedback-review input[value=timing]").click();document.querySelector("dialog.feedback-review .feedback-actions button:first-child").click()');
 await wait(()=>ev('feedbackDrafts.summary().enabled'));
 await ev('document.querySelector("dialog.feedback-review .feedback-actions button:last-child").click()');
 const draftsBefore=await ev('localStorage.getItem(feedbackDrafts.storageKey)');
 assert.equal(await ev('feedbackDrafts.summary().count'),0);
 await panel();await wait(()=>ev('document.querySelectorAll(".personal-section .personal-example input").length===3'));
 await select();await wait(()=>ev('StudioPersonalProfile.load(localStorage.getItem(StudioPersonalProfile.KEY)).examples.length===6'));
 assert.equal(await ev('StudioPersonalProfile.summarize(StudioPersonalProfile.load(localStorage.getItem(StudioPersonalProfile.KEY))).start_cs'),-10);
 assert.equal(await ev('StudioPersonalProfile.summarize(StudioPersonalProfile.load(localStorage.getItem(StudioPersonalProfile.KEY))).end_cs'),20);
 const base=await ev('JSON.stringify({original:state.originalResult,edited:state.editedResult,stored:localStorage.getItem(editTimelineKey(state.job.id))})');
 await btn("Apply to copy");assert.equal(await ev('Array.from(document.querySelectorAll(".personal-profile button")).find(b=>b.textContent==="Export ASS copy").disabled'),false);
 await btn("Undo copy");assert.equal(await ev('Array.from(document.querySelectorAll(".personal-profile button")).find(b=>b.textContent==="Export ASS copy").disabled'),true);
 await btn("Apply to copy");await btn("Export ASS copy");await wait(()=>fs.readdirSync(dir).includes("personal-display-copy.ass"));
 assert.ok(fs.readFileSync(path.join(dir,"personal-display-copy.ass"),"utf8").includes("AST-Personal-Display"));
 assert.equal(await ev('JSON.stringify({original:state.originalResult,edited:state.editedResult,stored:localStorage.getItem(editTimelineKey(state.job.id))})'),base);
 report.checks.copyUndoMarkedExportNoMutation=true;
 await btn("Withdraw");await wait(()=>ev('StudioPersonalProfile.load(localStorage.getItem(StudioPersonalProfile.KEY)).examples.length===5'));
 await btn("Withdraw");await wait(()=>ev('StudioPersonalProfile.load(localStorage.getItem(StudioPersonalProfile.KEY)).examples.length===4'));
 assert.equal(await ev('StudioPersonalProfile.summarize(StudioPersonalProfile.load(localStorage.getItem(StudioPersonalProfile.KEY))).ready'),false);
 report.checks.withdrawRecomputeNeutral=true;
 await btn("Delete all and reset");await btn("Confirm deletion");await wait(()=>ev('localStorage.getItem(StudioPersonalProfile.KEY)===null'));
 assert.equal(await ev('$("personalEnable").checked'),false);assert.equal(await ev('JSON.stringify({original:state.originalResult,edited:state.editedResult,stored:localStorage.getItem(editTimelineKey(state.job.id))})'),base);
 report.checks.resetOriginal=true;
 await close();
 await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open&&$("meText").value'));
 const beforeRows=await ev('$("meRows").textContent');
 const marked=fs.readFileSync(path.join(dir,"personal-display-copy.ass"),"utf8");
 await ev('(()=>{const dt=new DataTransfer();dt.items.add(new File(['+JSON.stringify(marked)+'],"personal-display-copy.ass"));$("meFile").files=dt.files;$("meFile").dispatchEvent(new Event("change",{bubbles:true}));return true})()');
 await wait(()=>ev('$("meHintText").textContent.includes("not acoustic corrections")'));
 assert.equal(await ev('$("meRows").textContent'),beforeRows);report.checks.markedCopyCannotBecomeCorrection=true;
 await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'));
 assert.equal(await ev('localStorage.getItem(feedbackDrafts.storageKey)'),draftsBefore);
 assert.equal(await ev('feedbackDrafts.summary().count'),0);report.checks.optedDraftsIgnorePersonalProfileAndMarkedCopy=true;
 assert.equal(await ev('profileTraffic.length'),0);report.checks.noFeedbackOrProfileNetwork=true;
 assert.deepEqual(exceptions,[]);report.checks.noRuntimeExceptions=true;
 console.log(JSON.stringify(report,null,2));

}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};chrome?.kill();fs.writeFileSync(path.join(dir,"stop"),"");await sleep(1200);backend?.kill()}
})()
