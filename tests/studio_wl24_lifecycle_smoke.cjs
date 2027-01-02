"use strict";
const fs=require("node:fs"),path=require("node:path"),net=require("node:net"),{spawn}=require("node:child_process"),assert=require("node:assert/strict");
const root=path.resolve(__dirname,".."),dir=path.join(root,"outputs",".feedback-browser-"+Date.now());fs.mkdirSync(dir,{recursive:true});
const workspace=fs.existsSync(path.join(root,".venv","Scripts","python.exe"))?root:path.resolve(root,"..","..","..","..");
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function wait(fn,ms=20000){const end=Date.now()+ms;let last;while(Date.now()<end){try{const x=await fn();if(x)return x}catch(e){last=e}await sleep(60)}throw Error("wait timeout: "+(last?.message||""))}
const port=()=>new Promise((r,j)=>{const s=net.createServer();s.on("error",j);s.listen(0,"127.0.0.1",()=>{const p=s.address().port;s.close(()=>r(p))})});
(async()=>{let backend,chrome,ws;const report={synthetic:true,checks:{}};
try{
 // Run the same workspace guard as workspace.bat, without a command shell:
 // every path is a distinct argv element, including names containing metacharacters.
 const python=path.join(workspace,".venv","Scripts","python.exe");
 assert.ok(fs.statSync(python).isFile(),"workspace Python required");
 backend=spawn(python,["-X","utf8","-m","aegisub_ai.workspace_guard","--cuda","--","-B",path.join(root,"tests","feedback_review_browser_fixture.py"),dir],{cwd:workspace,windowsHide:true,stdio:"inherit",shell:false});
 const fixture=await wait(()=>JSON.parse(fs.readFileSync(path.join(dir,"fixture.json"),"utf8"))),url="http://127.0.0.1:"+fixture.port;
 await wait(async()=>{const r=await fetch(url+"/studio");return r.ok});
 const debug=await port();
 chrome=spawn("C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",["--headless=new","--disable-gpu","--autoplay-policy=no-user-gesture-required","--disable-background-networking","--disable-sync","--disable-component-update","--no-first-run","--no-default-browser-check","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost","--remote-debugging-port="+debug,"--user-data-dir="+path.join(dir,"chrome"),"--window-size=1440,1000",url+"/studio"],{stdio:"ignore",windowsHide:true,shell:false});
 const target=await wait(async()=>{const list=await(await fetch("http://127.0.0.1:"+debug+"/json/list")).json();return list.find(x=>x.type==="page"&&x.url.startsWith(url))});
 ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.addEventListener("open",r,{once:true});ws.addEventListener("error",j,{once:true})});
 let serial=0;const pending=new Map(),exceptions=[],requestKinds=[];
 ws.addEventListener("message",e=>{const m=JSON.parse(e.data);if(m.method==="Network.requestWillBeSent"){const u=new URL(m.params.request.url);requestKinds.push(u.origin===url?!u.pathname.includes("contributions")?"studio":"contribution":"other")}if(m.method==="Runtime.exceptionThrown")exceptions.push(m.params.exceptionDetails?.text);if(m.id&&pending.has(m.id)){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}});
 const cdp=(method,params={})=>new Promise((r,j)=>{const id=++serial;pending.set(id,{resolve:r,reject:j});ws.send(JSON.stringify({id,method,params}))});
 const ev=async expression=>{const r=await cdp("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value};
 await cdp("Runtime.enable"); await cdp("Page.enable"); await cdp("Network.enable");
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
 await sleep(200);await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
 for(const locale of ["en","vi"]){
   await setLocale(locale);await ev('$("learningStatus").focus()');await key("Enter","Enter",13);
   await wait(()=>ev('document.querySelector("dialog.learning-status-dialog")?.open'));
   await checkPrivacy();
   assert.ok(await ev('(()=>{const d=document.querySelector("dialog.learning-status-dialog");return d.scrollWidth<=d.clientWidth+1})()'));
   assert.equal(await ev('document.querySelectorAll(".learning-status-dialog button:not([hidden])").length'),2);
   assert.equal(await ev('localInbox.status().enabled'),false);
   await key("Escape","Escape",27);await wait(()=>ev('!document.querySelector("dialog.learning-status-dialog")'));
   assert.equal(await ev('document.activeElement===$("learningStatus")'),true);
   assert.equal(await ev('localInbox.status().enabled'),false);
   await key("Enter","Enter",13);await wait(()=>ev('document.querySelector("dialog.learning-status-dialog")?.open'));
   await key("Tab","Tab",9);
   assert.ok(await ev('document.activeElement.classList.contains("learn-agree")'));
   await key("Enter","Enter",13);await wait(()=>ev('localInbox.status().enabled'));
   await wait(()=>ev('document.activeElement===document.querySelector(".learn-heading button")'));
   const enabledText=await ev('document.querySelector(".learn-state").textContent');
   await key("Tab","Tab",9);
   assert.ok(await ev('document.activeElement.tagName==="BUTTON"&&!document.activeElement.hidden&&!document.activeElement.classList.contains("learn-agree")'));
   // Inject a failed remove, exercise the real UI, then retry. Keep synthetic
   // contributions enabled rather than displaying a false success.
   await ev('window.originalPut=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(v,k){if(this.name==="inboxes"&&v?.raw===null)throw Error("synthetic IDB fault");return originalPut.call(this,v,k)}');
   await key("Enter","Enter",13);await wait(()=>ev('document.activeElement===document.querySelector(".learn-heading button")'));
   assert.equal(await ev('localInbox.status().enabled'),true);
   assert.notEqual(await ev('document.querySelector(".learn-state").textContent'),enabledText);
   await ev('IDBObjectStore.prototype.put=window.originalPut');
   await key("Tab","Tab",9);await key("Enter","Enter",13);
   await wait(()=>ev('!localInbox.status().enabled&&localInbox.status().pending===0'));
   await key("Escape","Escape",27);
   report.checks[locale+"NarrowKeyboardWithdrawal"]=true;
 }
 await setLocale("en");await panel();
 await ev(`(async()=>{const k="studio.karaoke.local-inbox.v1:"+document.querySelector('meta[name="aegisub-feedback-workspace"]').content;
 const db=await new Promise((r,j)=>{const q=indexedDB.open("studio-karaoke-local-inbox",1);q.onsuccess=()=>r(q.result);q.onerror=()=>j(q.error)});
 await navigator.locks.request(k,()=>new Promise((r,j)=>{const tx=db.transaction("inboxes","readwrite");tx.objectStore("inboxes").put({raw:"corrupt-synthetic"},k);tx.oncomplete=r;tx.onerror=()=>j(tx.error)}));db.close();await localInbox.maintain()})()`);
 await closePanel();await panel();
 assert.equal(await ev('localInbox.status().available'),false);
 await press("Withdraw and delete contribution data");
 await wait(()=>ev('!localInbox.status().enabled'));
 await closePanel();report.checks.corruptStateWithdrawable=true;
 await cdp("Emulation.clearDeviceMetricsOverride");
 await ev('openJob('+JSON.stringify(fixture.job)+')');await wait(()=>ev('state.originalResult?.lines.length===2'));
 await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open&&$("meText").value'));
 await ev('$("meB").value="0:00:01.60";$("meB").dispatchEvent(new Event("change",{bubbles:true}));$("meSave").click()');
 await wait(()=>ev('state.editedResult?.lines[0].end===160&&feedbackDrafts.summary().count===0'));
 await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'));
 assert.equal(await ev('localInbox.status().pending'),0);
 const saved=await ev('localStorage.getItem(editTimelineKey(state.job.id))');
 assert.ok(saved);
 assert.ok(await ev('editExportPayload(state.result,"/render?karaoke=true&tag=kf").content'));
 report.checks.offOrdinarySaveAndExport=true;
 assert.ok(await ev('["historyPrivacy","reviewActivitySettings","feedbackDraftSettings","personalProfile"].every(id=>getComputedStyle($(id)).display==="none")'));
 report.checks.legacySettingsHidden=true;
 assert.equal(requestKinds.filter(k=>k==="contribution").length,0);
 assert.equal(requestKinds.filter(k=>k==="other").length,0);
 report.checks.zeroContributionOrExternalTraffic=true;
 assert.deepEqual(exceptions,[]);report.checks.noRuntimeExceptions=true;
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};chrome?.kill();fs.writeFileSync(path.join(dir,"stop"),"");await sleep(1200);backend?.kill()}
})()
