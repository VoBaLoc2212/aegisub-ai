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

 await ev('openJob('+JSON.stringify(fixture.job)+')');
 await wait(()=>ev('state.originalResult?.lines.length===2'));
 await ev('$("feedbackDraftSettings").click()');
 await wait(()=>ev('$("draftTitle")'));
 await ev('document.querySelector("dialog.feedback-review input[value=timing]").click();document.querySelector("dialog.feedback-review .feedback-actions button:first-child").click()');
 await wait(()=>ev('feedbackDrafts.summary().enabled'));
 await ev('document.querySelector("dialog.feedback-review .feedback-actions button:last-child").click()');
 assert.equal(await ev('feedbackDrafts.summary().count'),0);
 await ev('$("manualEdit").click()');
 await wait(()=>ev('$("manualDialog")?.open&&$("meText").value'));
 const baseline=await ev('JSON.stringify({rows:$("meRows").textContent,text:$("meText").value,stored:localStorage.getItem(editTimelineKey(state.job.id))})');
 const fmt="Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text";
 const src="[Events]\nFormat: "+fmt+"\nDialogue: 0,0:00:00.00,0:00:01.00,Romaji,,0,0,0,,{\\k10}{\\k20}Hi,{\\ko15} {\\kf25}ru{\\k30}\n"+
  "Dialogue: 0,0:00:00.00,0:00:01.00,Japanese,,0,0,0,,{\\k100}かな\n"+
  "Dialogue: 0,0:00:00.00,0:00:01.00,Translation,,0,0,0,,synthetic translation\n"+
  "Comment: unused\nDialogue: 4,0:00:00.00,0:00:01.00,Drawing,,0,0,0,,{\\p1}m 0 0\n";
 const upload=async(text)=>ev('(()=>{const dt=new DataTransfer();dt.items.add(new File(['+JSON.stringify(text)+'],"synthetic.ass",{type:"text/plain"}));$("meFile").files=dt.files;$("meFile").dispatchEvent(new Event("change",{bubbles:true}));return true})()');
 const preview=()=>wait(()=>ev('document.querySelector(".ass-track-preview")?.open'));
 const close=()=>ev('document.querySelector(".ass-track-actions button:first-child").click()');
 const intact=async()=>assert.equal(await ev('JSON.stringify({rows:$("meRows").textContent,text:$("meText").value,stored:localStorage.getItem(editTimelineKey(state.job.id))})'),baseline);
 await upload(src);await preview();
 assert.equal(await ev('document.querySelectorAll(".ass-track-option").length'),3);
 assert.equal(await ev('document.querySelectorAll(".ass-track-option input:checked").length'),0);
 assert.ok(await ev('document.querySelector(".ass-track-actions button:last-child").disabled'));
 assert.ok(await ev('document.querySelector(".ass-track-preview details").textContent.includes("2")'));
 await close();await wait(()=>ev('!document.querySelector(".ass-track-preview")'));await intact();
 report.checks.ambiguousCancelIntact=true;
 await upload("[Events]\nDialogue: malformed");await wait(()=>ev('!$("meImport").disabled'));
 assert.equal(await ev('$("meHint").dataset.kind'),"error");await intact();report.checks.malformedIntact=true;
 await ev('(()=>{const dt=new DataTransfer();dt.items.add(new File(["x".repeat(5*1024*1024+1)],"oversize.ass"));$("meFile").files=dt.files;$("meFile").dispatchEvent(new Event("change",{bubbles:true}));return true})()');await wait(()=>ev('!$("meImport").disabled'));
 assert.equal(await ev('$("meHint").dataset.kind'),"error");await intact();report.checks.oversizeIntact=true;
 await ev('StudioI18n.setLocale("en")');await wait(()=>ev('document.documentElement.lang==="en"'));
 // The already open editor snapshots language at each manualLabel invocation.
 await upload(src);await preview();
 assert.equal(await ev('document.querySelector("#assTrackTitle").textContent'),"Preview ASS tracks");
 await ev('document.querySelector(".ass-track-option input").click()');
 assert.ok(await ev('!document.querySelector(".ass-track-actions button:last-child").disabled'));
 assert.ok(await ev('document.querySelector(".ass-track-preview [role=status]").textContent.includes("Rows to import: 1")'));
 await ev('document.querySelector(".ass-track-actions button:last-child").click()');
 await wait(()=>ev('document.querySelector(".studio-confirm")?.open'));
 await ev('document.querySelector(".studio-confirm-actions button:last-child").click()');
 await wait(()=>ev('!document.querySelector(".ass-track-preview")&&$("meText").value.replace(/\\{\\\\(?:kf|k)\\d+\\}/g,"")==="Hi, ru"'));
 assert.equal(await ev('$("meRows").querySelectorAll("tr").length'),1);
 assert.equal(await ev('localStorage.getItem(editTimelineKey(state.job.id))'),null);
 assert.equal(await ev('state.originalResult.lines.length'),2);
 assert.equal(await ev('feedbackDrafts.summary().count'),0);
 report.checks.explicitImportNoAutoSave=true;
 await ev('$("meUndo").click()');await wait(()=>ev('$("meRows").querySelectorAll("tr").length===2'));
 assert.equal(await ev('$("meText").value'),JSON.parse(baseline).text);report.checks.undoRows=true;
 // Undo restores provenance as well as content; a later manual Save
 // cannot be attributed to the discarded imported track.
 await ev('$("meB").value="0:00:01.60";$("meB").dispatchEvent(new Event("change",{bubbles:true}));$("meSave").click()');
 await wait(()=>ev('feedbackDrafts.summary().count===1'));
 assert.equal(await ev('feedbackDrafts.summary().drafts[0].origin'),"editor");
 report.checks.importUndoKeepsManualProvenance=true;
 const exact="[Events]\nFormat: "+fmt+"\nDialogue: 0,0:00:00.50,0:00:01.70,Romaji,,0,0,0,,{\\k50}synthetic {\\k70}alpha\n"+
   "Dialogue: 0,0:00:02.00,0:00:03.00,Romaji,,0,0,0,,{\\k100}unselected secret beta\n";
 await upload(exact);await preview();
 await ev('(()=>{const input=document.querySelector(".ass-track-option input");if(!input.checked)input.click();document.querySelector(".ass-track-actions button:last-child").click()})()');
 await wait(()=>ev('document.querySelector(".studio-confirm")?.open'));
 await ev('document.querySelector(".studio-confirm-actions button:last-child").click()');
 await wait(()=>ev('!document.querySelector(".ass-track-preview")&&$("meB").value==="0:00:01.70"'));
 assert.equal(await ev('feedbackDrafts.summary().drafts[0].origin'),"editor");
 await ev('$("meSave").click()');
 await wait(()=>ev('feedbackDrafts.summary().drafts[0]?.origin==="imported"'));
 assert.equal(await ev('feedbackDrafts.summary().count'),1);
 assert.ok(await ev('!localStorage.getItem(feedbackDrafts.storageKey).includes("synthetic alpha")'));
 report.checks.onlyCommittedScopedImportDraft=true;
 assert.deepEqual(exceptions,[]);report.checks.noRuntimeExceptions=true;
 console.log(JSON.stringify(report,null,2));

}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};chrome?.kill();fs.writeFileSync(path.join(dir,"stop"),"");await sleep(1200);backend?.kill()}
})()
