"use strict";
/* Actual Chrome smoke for the standalone synthetic file demo only. */
const fs=require("node:fs"),path=require("node:path"),net=require("node:net"),{spawn}=require("node:child_process"),{pathToFileURL}=require("node:url"),assert=require("node:assert/strict");
const root=path.resolve(__dirname,".."),outputs=path.join(root,"outputs");fs.mkdirSync(outputs,{recursive:true});
const dir=fs.mkdtempSync(path.join(outputs,".f8-browser-"));
const url=pathToFileURL(path.join(root,"examples","feedback","f8_preference_demo.html")).href;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function wait(fn,ms=20000){const end=Date.now()+ms;let last;while(Date.now()<end){try{const x=await fn();if(x)return x}catch(e){last=e}await sleep(60)}throw Error("wait timeout: "+(last?.message||""))}
const port=()=>new Promise((r,j)=>{const s=net.createServer();s.on("error",j);s.listen(0,"127.0.0.1",()=>{const p=s.address().port;s.close(()=>r(p))})});
(async()=>{let chrome,ws;const report={synthetic:true,checks:{}};
try{
 const debug=await port();
 chrome=spawn(process.env.CHROME_EXE||"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",["--headless=new","--disable-gpu","--autoplay-policy=no-user-gesture-required","--disable-background-networking","--disable-sync","--disable-component-update","--no-first-run","--no-default-browser-check","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost","--remote-debugging-port="+debug,"--user-data-dir="+path.join(dir,"chrome"),"--window-size=1000,850","about:blank"],{stdio:"ignore",windowsHide:true});
 const target=await wait(async()=>{const x=await(await fetch("http://127.0.0.1:"+debug+"/json/list")).json();return x.find(t=>t.type==="page")});
 ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.addEventListener("open",r,{once:true});ws.addEventListener("error",j,{once:true})});
 let serial=0;const pending=new Map(),exceptions=[],requests=[];
 ws.addEventListener("message",e=>{const m=JSON.parse(e.data);if(m.method==="Runtime.exceptionThrown")exceptions.push(m.params.exceptionDetails?.text);if(m.method==="Network.requestWillBeSent")requests.push(m.params.request.url);if(m.id&&pending.has(m.id)){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}});
 const cdp=(method,params={})=>new Promise((r,j)=>{const id=++serial;pending.set(id,{resolve:r,reject:j});ws.send(JSON.stringify({id,method,params}))});
 const ev=async expression=>{const r=await cdp("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value};
 await cdp("Runtime.enable");await cdp("Page.enable");await cdp("Network.enable");
 // Fail closed before any demo script can call persistence or outbound APIs.
 await cdp("Page.addScriptToEvaluateOnNewDocument",{source:
  'window.__f8IO={storage:0,network:0};(()=>{const deny=k=>function(){__f8IO[k]++;throw Error("unexpected synthetic IO")};for(const m of ["getItem","setItem","removeItem","clear"]){Storage.prototype[m]=deny("storage")}try{if(window.indexedDB)indexedDB.open=deny("storage")}catch{};window.fetch=deny("network");XMLHttpRequest.prototype.open=deny("network");try{Object.defineProperty(navigator,"sendBeacon",{value:deny("network")})}catch{}})()'});
 await cdp("Page.navigate",{url});
 const ready=()=>wait(()=>ev('document.readyState==="complete"&&!!window.F8PreferenceLab&&!!document.getElementById("start")'));
 await ready();
 assert.equal(await ev('location.protocol'),"file:");
 assert.equal(await ev('document.querySelectorAll("audio").length'),1);
 assert.ok(await ev('document.querySelector("main").textContent.includes("not part of Studio")'));
 report.checks.standaloneLocalFile=true;
 const key=async(key,code,vk)=>{for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key,code,windowsVirtualKeyCode:vk,nativeVirtualKeyCode:vk,...(type==="keyDown"&&key==="Enter"?{text:"\r",unmodifiedText:"\r"}:{})})};
 const focus=id=>ev('document.getElementById('+JSON.stringify(id)+').focus()');
 const space=async id=>{await focus(id);await key(" ","Space",32)};
 const enter=async id=>{await focus(id);await key("Enter","Enter",13)};
 const select=async(id,n)=>{await focus(id);await key("Home","Home",36);for(let i=0;i<n;i++)await key("ArrowDown","ArrowDown",40);await key("Tab","Tab",9)};
 const start=async()=>{await space("start");await wait(()=>ev('!document.getElementById("comparison").hidden&&!document.getElementById("playA").disabled'))};
 const choose=async(n,decision)=>{await select("decision",n);await wait(()=>ev('document.getElementById("decision").value==='+JSON.stringify(decision)+'&&document.getElementById("reason").options.length>1'));await select("reason",1);assert.ok(await ev('!!document.getElementById("reason").value'))};
 await start();
 assert.ok(await ev('document.getElementById("interval").textContent.includes("0–200 cs")'));
 assert.ok(await ev('!/[a-f0-9]{64}/.test(document.getElementById("comparison").textContent)'));
 assert.ok(await ev('document.getElementById("record").disabled'));
 const commonSrc=await ev('document.getElementById("player").src');
 report.checks.blindCommonInterval=true;
 // Interrupt A early; even an approved tie must stay blocked without both listens.
 await space("playA");await wait(()=>ev('!document.getElementById("player").paused'));
 await space("stop");await wait(()=>ev('document.getElementById("player").paused'));
 await choose(3,"tie");await space("approval");
 assert.ok(await ev('document.getElementById("record").disabled'));
 assert.ok(await ev('document.getElementById("receipt").hidden'));
 report.checks.interruptedAuditionNoChoice=true;
 // Complete A and B on the same player/object, exactly the common bounds.
 await space("playA");await wait(()=>ev('document.getElementById("status").textContent.includes("Completed common interval: A")'));
 assert.ok(await ev('document.getElementById("player").paused&&Math.abs(document.getElementById("player").currentTime-2)<.06'));
 await space("playB");await wait(()=>ev('document.getElementById("status").textContent.includes("Completed common interval: A, B")'));
 assert.equal(await ev('document.getElementById("player").src'),commonSrc);
 assert.ok(await ev('document.getElementById("player").paused&&Math.abs(document.getElementById("player").currentTime-2)<.06'));
 report.checks.equalBoundedAuditions=true;
 // Explicit approval is independent and must still be checked at confirmation.
 await space("approval");assert.ok(await ev('document.getElementById("record").disabled'));
 await space("approval");assert.ok(await ev('!document.getElementById("record").disabled'));
 await enter("record");await wait(()=>ev('!document.getElementById("receipt").hidden'));
 const tie=await ev('JSON.parse(document.getElementById("receiptText").textContent)');
 assert.equal(tie.decision,"tie");assert.equal(tie.chosen_id,null);assert.equal(tie.rejected_id,null);
 assert.deepEqual(tie.auditioned,["A","B"]);assert.equal(tie.approved,true);assert.equal(tie.training_eligible,false);
 assert.equal(tie.presentation.length,2);assert.notEqual(...tie.presentation);
 report.checks.keyboardSeparateApprovalTie=true;
 assert.ok(await ev('document.getElementById("withdraw").disabled'));
 await space("withdrawApproval");await enter("withdraw");
 await wait(()=>ev('JSON.parse(document.getElementById("receiptText").textContent).state==="withdrawn"'));
 const tombstone=await ev('JSON.parse(document.getElementById("receiptText").textContent)');
 assert.deepEqual(Object.keys(tombstone).sort(),["event_id","mode","schema","state","training_eligible"]);
 report.checks.explicitWithdrawRedacts=true;
 await start();await choose(5,"uncertain");await space("approval");await enter("record");
 await wait(()=>ev('document.getElementById("status").textContent.includes("duplicate_or_withdrawn")'));
 assert.equal(await ev('JSON.parse(document.getElementById("receiptText").textContent).state'),"withdrawn");
 report.checks.duplicateAfterWithdrawalBlocked=true;
 // Full reload resets only the in-memory mock. Uncertain can be explicitly
 // observed without audition, never a chosen/rejected candidate.
 assert.deepEqual(await ev('window.__f8IO'),{storage:0,network:0});
 await ev('window.__f8ReloadMarker=true');await cdp("Page.reload");await wait(()=>ev('typeof window.__f8ReloadMarker==="undefined"&&document.readyState==="complete"&&!!window.F8PreferenceLab'));await ready();await start();await choose(5,"uncertain");
 assert.ok(await ev('document.getElementById("record").disabled'));
 await space("approval");await enter("record");await wait(()=>ev('!document.getElementById("receipt").hidden'));
 const uncertain=await ev('JSON.parse(document.getElementById("receiptText").textContent)');
 assert.equal(uncertain.decision,"uncertain");assert.equal(uncertain.reason,"insufficient_evidence");
 assert.equal(uncertain.chosen_id,null);assert.equal(uncertain.rejected_id,null);assert.deepEqual(uncertain.auditioned,[]);
 assert.equal(uncertain.training_eligible,false);
 report.checks.keyboardUncertainNoVote=true;
 assert.deepEqual(await ev('window.__f8IO'),{storage:0,network:0});
 assert.ok(requests.every(u=>u.startsWith("file:")||u.startsWith("blob:")||u.startsWith("data:")||u==="about:blank"));
 assert.ok(!requests.some(u=>/\/api\/v1|\/studio\/assets/.test(u)));
 report.checks.noStorageOrNetworkOrProductionRoute=true;
 assert.deepEqual(exceptions,[]);report.checks.noRuntimeExceptions=true;
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};chrome?.kill();await sleep(1000);try{fs.rmSync(dir,{recursive:true,force:true})}catch{console.error("Disposable local browser profile retained for cleanup: "+path.basename(dir))}}
})()
