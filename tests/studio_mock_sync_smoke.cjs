"use strict";
const fs=require("node:fs"),path=require("node:path"),net=require("node:net"),assert=require("node:assert/strict"),{spawn}=require("node:child_process");
const root=path.resolve(__dirname,".."),dir=path.join(root,"outputs",".f4b-browser-"+Date.now());
fs.mkdirSync(dir,{recursive:true});
const workspace=path.resolve(root,"..","..","..","..");
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function wait(fn,ms=20000){const until=Date.now()+ms;let last;while(Date.now()<until){try{const x=await fn();if(x)return x}catch(e){last=e}await sleep(70)}throw Error("wait timeout: "+(last?.message||""))}
const port=()=>new Promise((r,j)=>{const s=net.createServer();s.on("error",j);s.listen(0,"127.0.0.1",()=>{const p=s.address().port;s.close(()=>r(p))})});
(async()=>{let backend,chrome,ws,idle;const report={synthetic:true,checks:{}};
try{
 backend=spawn("cmd.exe",["/d","/c",path.join(workspace,"workspace.bat"),"--cuda","--","-B",path.join(root,"tests","mock_sync_browser_fixture.py"),dir],{cwd:workspace,windowsHide:true,stdio:"inherit"});
 const fixture=await wait(()=>JSON.parse(fs.readFileSync(path.join(dir,"fixture.json"),"utf8"))),url="http://127.0.0.1:"+fixture.port;
 // Verify the fixture responds before opening the isolated browser.
 await wait(async()=>{const r=await fetch(url+"/health",{signal:AbortSignal.timeout(3000)});return r.ok&&(await r.json()).synthetic_mock_ready===true});
 // Deliberate preconnect regression: an idle accepted TCP connection must
 // not starve actual navigation/history. Keep it open until history loads.
 idle=net.createConnection({host:"127.0.0.1",port:fixture.port});
 await new Promise((resolve,reject)=>{idle.once("connect",resolve);idle.once("error",reject)});
 const debug=await port();
 chrome=spawn(process.env.CHROME_EXE||"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",["--headless=new","--disable-gpu","--disable-background-networking","--disable-sync","--disable-component-update","--no-first-run","--no-default-browser-check","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost","--remote-debugging-port="+debug,"--user-data-dir="+path.join(dir,"chrome"),"about:blank"],{stdio:"ignore",windowsHide:true});
 const target=await wait(async()=>{const list=await(await fetch("http://127.0.0.1:"+debug+"/json/list")).json();return list.find(x=>x.type==="page"&&x.url==="about:blank")});
 ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.addEventListener("open",r,{once:true});ws.addEventListener("error",j,{once:true})});
 const pending=new Map(),exceptions=[];let seq=0;
 ws.addEventListener("message",e=>{const m=JSON.parse(e.data);if(m.method==="Runtime.exceptionThrown")exceptions.push(m.params.exceptionDetails?.text);if(m.id&&pending.has(m.id)){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}});
 const call=(method,params={})=>new Promise((r,j)=>{const id=++seq;pending.set(id,{resolve:r,reject:j});ws.send(JSON.stringify({id,method,params}))});
 const ev=async expression=>{const r=await call("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value};
 await call("Runtime.enable");await call("Page.enable");
 // Capture early JS exceptions before the first and only navigation.
 const navigation=await call("Page.navigate",{url:url+"/"});
 assert.ok(!navigation.errorText,"initial navigation failed: "+navigation.errorText);
 const history=()=>ev('JSON.parse($("history").textContent)');
 const state=async()=> (await history()).records.at(-1)?.state;
 const click=async id=>{await ev('$('+JSON.stringify(id)+').click()');await wait(()=>ev('!busy'))};
 // Readiness is not a retry of sharing or navigation. If initial history
 // reports an error, fail explicitly with only the synthetic status.
 try{
   await wait(()=>ev('location.origin==='+JSON.stringify(url)+'&&document.readyState==="complete"&&typeof mockRequestCount==="function"&&!busy&&($("history").textContent||$("message").textContent)'),30000);
   const initial=await ev('({history:$("history").textContent,message:$("message").textContent})');
   assert.ok(initial.history,"initial mock history failed: "+initial.message);
   assert.equal(initial.message,"Complete");
   assert.deepEqual(exceptions,[]);
   assert.equal(idle.destroyed,false,"preconnect closed before initial history");
 }catch(error){
   let status="unavailable";try{status=await ev('({ready:document.readyState,message:document.getElementById("message")?.textContent||"",exceptions:typeof mockRequestCount==="function"})')}catch{}
   throw Error("initial mock history failed: "+error.message+"; "+JSON.stringify(status));
 }
 idle.destroy();
 let h=await history();
 assert.equal(h.production_enabled,false);assert.equal(h.paused,true);assert.equal(h.records.length,0);
 assert.equal(await ev('document.querySelectorAll("input:checked").length'),0);
 const n=await ev("mockRequestCount()");
 await click("save");assert.equal(await ev("mockRequestCount()"),n);assert.equal(await ev('$("saveStatus").textContent'),"Saved locally");
 report.checks.offAndSaveNoRequest=true;
 await ev('$("timing").click();$("purpose").value="model_research";$("purpose").dispatchEvent(new Event("change"))');
 await click("preview");
 const p=await ev('JSON.parse($("previewBox").textContent)');
 assert.deepEqual(p.fields,["timing"]);assert.equal(p.destination,"local-mock-v1");assert.equal(p.consent_version,1);assert.ok(p.estimated_bytes>0);assert.equal(p.retention_seconds,604800);
 assert.equal(await ev('$("confirm").disabled'),true);
 await click("cancel");assert.equal((await history()).records.length,0);assert.equal(await ev('$("previewBox").textContent'),"");
 report.checks.previewAndCancelNoQueue=true;
 await click("preview");await ev('$("rights").click()');await click("confirm");
 assert.equal(await state(),"queued");
 await click("tick");assert.equal(await state(),"queued");
 await click("restart");assert.equal(await state(),"queued");
 report.checks.explicitConfirmOfflineRestart=true;
 await click("resume");await ev('$("online").click();$("timeout").click()');await click("tick");
 assert.equal(await state(),"retry");
 const n2=await ev("mockRequestCount()");await ev('$("editor").value="local edit during failure"');await click("save");assert.equal(await ev("mockRequestCount()"),n2);assert.equal(await ev('localStorage.getItem("synthetic-editor-save")'),"local edit during failure");
 await click("restart");await click("tick");assert.equal(await state(),"acknowledged");
 h=await history();assert.equal(h.records.length,1);assert.ok(h.records[0].ack);
 report.checks.timeoutReceiptRetryAndSaveIndependent=true;
 await ev('$("online").click()');await click("withdraw");assert.equal(await state(),"pending_deletion");
 await click("pause");await click("tick");assert.equal(await state(),"pending_deletion");
 await click("restart");await ev('$("online").click()');await click("tick");
 assert.equal(await state(),"deleted_verified");assert.ok((await history()).records[0].removal);
 report.checks.offlineWithdrawalVerifiedOnlyAfterReconnect=true;
 assert.deepEqual(exceptions,[]);
 assert.equal(await ev('localStorage.getItem("synthetic-editor-save")'),"local edit during failure");
 report.checks.noJsErrorsAndSavedEditorIntact=true;
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{idle?.destroy();try{ws?.close()}catch{};chrome?.kill();fs.writeFileSync(path.join(dir,"stop"),"");await sleep(500);backend?.kill()}
})();
