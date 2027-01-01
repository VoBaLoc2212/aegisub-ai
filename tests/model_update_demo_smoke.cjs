"use strict";
const fs=require("node:fs"),path=require("node:path"),net=require("node:net"),{spawn}=require("node:child_process"),
  {pathToFileURL}=require("node:url"),assert=require("node:assert/strict");
const root=path.resolve(__dirname,".."),dir=path.join(root,"outputs",".model-update-browser-"+Date.now());fs.mkdirSync(dir,{recursive:true});
const url=pathToFileURL(path.join(root,"examples","model_packages","update_demo.html")).href;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function wait(fn,ms=20000){const end=Date.now()+ms;let last;while(Date.now()<end){try{const x=await fn();if(x)return x}catch(e){last=e}await sleep(60)}throw Error("wait timeout: "+(last?.message||""))}
const port=()=>new Promise((r,j)=>{const s=net.createServer();s.on("error",j);s.listen(0,"127.0.0.1",()=>{const p=s.address().port;s.close(()=>r(p))})});
(async()=>{let chrome,ws;const report={synthetic:true,checks:{}};
try{
 const debug=await port();
 chrome=spawn(process.env.CHROME_EXE||"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  ["--headless=new","--disable-gpu","--disable-background-networking","--disable-sync","--disable-component-update","--no-first-run","--no-default-browser-check",
   "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost","--remote-debugging-port="+debug,"--user-data-dir="+path.join(dir,"chrome"),"--window-size=1000,900",url],
  {stdio:"ignore",windowsHide:true});
 const target=await wait(async()=>{const list=await(await fetch("http://127.0.0.1:"+debug+"/json/list")).json();return list.find(x=>x.type==="page"&&x.url===url)});
 ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.addEventListener("open",r,{once:true});ws.addEventListener("error",j,{once:true})});
 let serial=0;const pending=new Map(),exceptions=[];
 ws.addEventListener("message",e=>{const m=JSON.parse(e.data);if(m.method==="Runtime.exceptionThrown")exceptions.push(m.params.exceptionDetails?.text);
   if(m.id&&pending.has(m.id)){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}});
 const cdp=(method,params={})=>new Promise((r,j)=>{const id=++serial;pending.set(id,{resolve:r,reject:j});ws.send(JSON.stringify({id,method,params}))});
 const ev=async expression=>{const r=await cdp("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value};
 await cdp("Runtime.enable");await wait(()=>ev('document.readyState==="complete"&&typeof syntheticUpdateDemoSnapshot==="function"'));
 const snap=()=>ev('syntheticUpdateDemoSnapshot()'),status=()=>ev('document.getElementById("status").textContent');
 const focus=id=>ev('document.getElementById('+JSON.stringify(id)+').focus()');
 const key=async(k,code,vk)=>{for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:k,code,windowsVirtualKeyCode:vk,nativeVirtualKeyCode:vk,...(type==="keyDown"&&k==="Enter"?{text:"\r",unmodifiedText:"\r"}:{})})};
 const press=async(id,k="Enter",code="Enter",vk=13)=>{await focus(id);await key(k,code,vk)};
 const set=(id,value)=>ev('(()=>{const x=document.getElementById('+JSON.stringify(id)+');if(x.type==="checkbox")x.checked='+JSON.stringify(value)+';else x.value='+JSON.stringify(value)+';x.dispatchEvent(new Event("change",{bubbles:true}));return true})()');
 assert.equal((await snap()).checks,0);assert.equal((await snap()).transfers,0);
 assert.ok(await ev('document.getElementById("stage").disabled&&document.getElementById("activate").disabled'));report.checks.idleNoChecksOrTransfers=true;
 await set("offline",true);await press("check");assert.match(await status(),/Offline/);assert.equal((await snap()).transfers,0);await set("offline",false);report.checks.offlineNoTransfer=true;
 await set("scenario","old_skill_regression");await press("check");assert.match(await status(),/older_skill_regression/);
 assert.ok(await ev('document.getElementById("stage").disabled'));report.checks.oldSkillBlocked=true;
 await set("scenario","improved");await press("check");assert.equal(await ev('document.activeElement.id'),"check");
 await key("Tab","Tab",9);assert.equal(await ev('document.activeElement.id'),"stage");await key("Enter","Enter",13);
 assert.ok((await snap()).staged);assert.match(await status(),/Active version unchanged/);
 assert.ok(await ev('document.getElementById("activate").disabled'));report.checks.keyboardCheckStageConfirmationRequired=true;
 await press("confirm"," ","Space",32);assert.ok(await ev('document.getElementById("confirm").checked'));
 await set("activeJob",true);assert.ok(await ev('document.getElementById("activate").disabled'));await set("activeJob",false);
 await set("fault","health_before");await press("activate");assert.match(await status(),/Preactivation health failed/);
 assert.ok((await snap()).staged);assert.equal((await snap()).pending,false);report.checks.pinsAndPrehealthPreserve=true;
 await press("confirm"," ","Space",32);await set("fault","health_after");await press("activate");
 assert.match(await status(),/Rolled back/);assert.match(await ev('document.getElementById("currentVersion").textContent'),/5\.0\.0/);
 report.checks.postHealthRollback=true;
 await set("fault","crash_after_pointer");await press("check");await press("stage");await press("confirm"," ","Space",32);await press("activate");
 assert.ok((await snap()).pending);await set("offline",true);await press("recover");assert.match(await status(),/Offline recovery/);
 assert.match(await ev('document.getElementById("currentVersion").textContent'),/5\.0\.0/);report.checks.offlineInterruptedRecovery=true;
 await set("offline",false);await set("fault","none");await press("check");await press("stage");await press("confirm"," ","Space",32);await press("activate");
 assert.match(await ev('document.getElementById("currentVersion").textContent'),/5\.0\.1/);
 const transferred=(await snap()).transfers;await set("offline",true);await press("rollback");
 assert.match(await ev('document.getElementById("currentVersion").textContent'),/5\.0\.0/);assert.equal((await snap()).transfers,transferred);
 report.checks.successAndOfflineRollback=true;
 assert.equal((await snap()).production_eligible,false);assert.ok(await ev('performance.getEntriesByType("resource").every(x=>x.name.startsWith("file:"))'));
 assert.deepEqual(exceptions,[]);report.checks.noExternalResourcesOrRuntimeExceptions=true;
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};chrome?.kill();await sleep(600)}
})();
