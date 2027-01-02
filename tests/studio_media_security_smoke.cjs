"use strict";
const fs=require("node:fs"),path=require("node:path"),net=require("node:net"),{spawn}=require("node:child_process"),assert=require("node:assert/strict");
const root=path.resolve(__dirname,".."),dir=path.join(root,"outputs",".feedback-browser-"+Date.now());fs.mkdirSync(dir,{recursive:true});
let workspace=root;while(!fs.existsSync(path.join(workspace,".venv","Scripts","python.exe"))){const parent=path.dirname(workspace);if(parent===workspace)throw Error("workspace unavailable");workspace=parent}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function wait(fn,ms=20000){const end=Date.now()+ms;let last;while(Date.now()<end){try{const x=await fn();if(x)return x}catch(e){last=e}await sleep(60)}throw Error("wait timeout: "+(last?.message||""))}
const port=()=>new Promise((r,j)=>{const s=net.createServer();s.on("error",j);s.listen(0,"127.0.0.1",()=>{const p=s.address().port;s.close(()=>r(p))})});
(async()=>{let backend,chrome,ws,legacyServer;const report={synthetic:true,checks:{}};
try{
 const python=path.join(workspace,".venv","Scripts","python.exe");
 backend=spawn(python,["-X","utf8","-m","aegisub_ai.workspace_guard","--cuda","--","-B",path.join(root,"tests","feedback_review_browser_fixture.py"),dir],{cwd:workspace,windowsHide:true,stdio:"inherit",shell:false});
 const fixture=await wait(()=>JSON.parse(fs.readFileSync(path.join(dir,"fixture.json"),"utf8"))),url="http://127.0.0.1:"+fixture.port;
 await wait(async()=>{const r=await fetch(url+"/studio");return r.ok});
 const debug=await port();
 chrome=spawn("C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",["--headless=new","--disable-gpu","--autoplay-policy=no-user-gesture-required","--disable-background-networking","--disable-sync","--disable-component-update","--no-first-run","--no-default-browser-check","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost","--remote-debugging-port="+debug,"--user-data-dir="+path.join(dir,"chrome"),"--window-size=1440,1000",url+"/studio"],{stdio:"ignore",windowsHide:true,shell:false});
 const target=await wait(async()=>{const list=await(await fetch("http://127.0.0.1:"+debug+"/json/list")).json();return list.find(x=>x.type==="page"&&x.url.startsWith(url))});
 ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.addEventListener("open",r,{once:true});ws.addEventListener("error",j,{once:true})});
 let serial=0;const pending=new Map(),exceptions=[];
 ws.addEventListener("message",e=>{const m=JSON.parse(e.data);if(m.method==="Runtime.exceptionThrown")exceptions.push(m.params.exceptionDetails?.text);if(m.id&&pending.has(m.id)){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}});
 const cdp=(method,params={})=>new Promise((r,j)=>{const id=++serial;pending.set(id,{resolve:r,reject:j});ws.send(JSON.stringify({id,method,params}))});
 const ev=async expression=>{const r=await cdp("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value};
 await cdp("Runtime.enable"); await cdp("Page.enable"); await cdp("Page.setDownloadBehavior",{behavior:"allow",downloadPath:dir});
 await wait(()=>ev('document.readyState==="complete"&&$("feedbackReview")'));
 await ev('window.feedbackTraffic=[];window.origFetch=window.fetch;window.fetch=(url,options={})=>{if(String(url).includes("/feedback"))feedbackTraffic.push({url:String(url),method:options.method||"GET",body:options.body||null});return origFetch(url,options)}');
 await ev('openJob('+JSON.stringify(fixture.job)+')');
 await wait(()=>ev('state.originalResult?.lines.length===2'));

 // A malicious or misleading MIME must never survive the preview URL.
 const choose=(id,type,name,bytes)=>ev('(()=>{const d=new DataTransfer();d.items.add(new File(['+JSON.stringify(bytes)+'],'+JSON.stringify(name)+',{type:'+JSON.stringify(type)+'}));$('+JSON.stringify(id)+').files=d.files;$('+JSON.stringify(id)+').dispatchEvent(new Event("change",{bubbles:true}))})()');
 const hook=()=>ev('window.sec04Blobs=new Map();window.sec04Create=URL.createObjectURL;URL.createObjectURL=b=>{const u=sec04Create.call(URL,b);sec04Blobs.set(u,b);return u}'); await hook();
 const mime=expr=>ev('sec04Blobs.get('+expr+').type');
 const html='<html><script>window.sec04Executed=true</script></html>',svg='<svg xmlns="http://www.w3.org/2000/svg"><script>window.sec04Executed=true</script></svg>';
 await choose("media","text/html","pretend.wav",html);await wait(()=>ev('state.player?.error'));
 assert.equal(await mime('state.mediaUrl'),"application/octet-stream");
 assert.equal(await ev('(async()=>await sec04Blobs.get(state.mediaUrl).text())()'),html);
 assert.equal(await ev('state.previewFile.type'),"text/html");
 assert.equal(await ev('!!window.sec04Executed'),false);
 report.checks.studioHtmlMimeNeutralized=true;
 await ev('openJob('+JSON.stringify(fixture.job)+')');await wait(()=>ev('state.originalResult?.lines.length===2'));
 await ev('$("manualEdit").click()');await wait(()=>ev('$("manualDialog")?.open'));
 await choose("meLocal","image/svg+xml","pretend.mp4",svg);
 await wait(()=>ev('$("meMedia").error'));
 assert.equal(await mime('$("meMedia").src'),"application/octet-stream");
 assert.equal(await ev('(async()=>await sec04Blobs.get($("meMedia").src).text())()'),svg);
 assert.equal(await ev('!!window.sec04Executed'),false);
 assert.equal(await ev('$("meWaveLocal").hidden'),false);
 report.checks.manualSvgMimeNeutralizedAndFallback=true;
 const wav='(()=>{const rate=8000,n=rate*5,b=new ArrayBuffer(44+n*2),v=new DataView(b);const word=(o,s)=>[...s].forEach((c,i)=>v.setUint8(o+i,c.charCodeAt(0)));word(0,"RIFF");v.setUint32(4,36+n*2,true);word(8,"WAVE");word(12,"fmt ");v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,rate,true);v.setUint32(28,rate*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);word(36,"data");v.setUint32(40,n*2,true);return b})()';
 // Unknown browser MIME still decodes healthy WAV bytes.
 await ev('(()=>{const dt=new DataTransfer();dt.items.add(new File(['+wav+'],"synthetic.wav",{type:""}));$("meLocal").files=dt.files;$("meLocal").dispatchEvent(new Event("change",{bubbles:true}))})()');
 await wait(()=>ev('$("meMedia").duration===5'));
 assert.equal(await mime('$("meMedia").src'),"application/octet-stream");
 await ev('$("meClose").click()');await wait(()=>ev('!$("manualDialog")'));
 await ev('(()=>{const dt=new DataTransfer();dt.items.add(new File(['+wav+'],"synthetic.wav",{type:"audio/wav"}));$("media").files=dt.files;$("media").dispatchEvent(new Event("change",{bubbles:true}))})()');
 await wait(()=>ev('state.player?.duration===5'));
 assert.equal(await mime('state.mediaUrl'),"application/octet-stream");
 assert.equal(await ev('state.previewFile.type'),"audio/wav");
 report.checks.validAudioPlaybackPreserved=true;
 await ev('(async()=>{const c=document.createElement("canvas");c.width=96;c.height=64;const ctx=c.getContext("2d"),stream=c.captureStream(15),rec=new MediaRecorder(stream,{mimeType:"video/webm"}),chunks=[];rec.ondataavailable=e=>chunks.push(e.data);const done=new Promise(r=>rec.onstop=r);rec.start();for(let i=0;i<8;i++){ctx.fillStyle=i%2?"#222":"#444";ctx.fillRect(0,0,96,64);await new Promise(r=>setTimeout(r,70))}rec.stop();await done;stream.getTracks().forEach(t=>t.stop());attachMedia(new File(chunks,"synthetic.webm",{type:"video/webm"}))})()');
 await wait(()=>ev('state.player===$("video")&&$("video").readyState>=1'));
 assert.equal(await mime('state.mediaUrl'),"application/octet-stream");
 report.checks.validVideoPlaybackPreserved=true;
 // Legacy one-page entrypoint, served ONLY on loopback from this worktree.
 legacyServer=require("node:http").createServer((req,res)=>{res.writeHead(200,{"Content-Type":"text/html; charset=utf-8"});res.end(fs.readFileSync(path.join(root,"index.html")))});
 await new Promise(r=>legacyServer.listen(0,"127.0.0.1",r));
 await cdp("Page.navigate",{url:"http://127.0.0.1:"+legacyServer.address().port+"/"});
 await wait(()=>ev('document.readyState==="complete"&&typeof selectFile==="function"&&!!$("player")')); await hook();
 await choose("media","text/html","pretend.wav",html);
 await wait(()=>ev('$("player").error'));
 assert.equal(await mime('$("player").src'),"application/octet-stream");
 assert.equal(await ev('(async()=>await sec04Blobs.get($("player").src).text())()'),html);
 assert.equal(await ev('!!window.sec04Executed'),false);
 await ev('(()=>{const dt=new DataTransfer();dt.items.add(new File(['+wav+'],"synthetic.wav",{type:"audio/wav"}));$("media").files=dt.files;$("media").dispatchEvent(new Event("change",{bubbles:true}))})()');
 await wait(()=>ev('$("player").duration===5'));
 assert.equal(await mime('$("player").src'),"application/octet-stream");
 report.checks.legacyMimeNeutralizedAndAudioPreserved=true;
 assert.deepEqual(exceptions,[]);
 report.checks.noRuntimeExceptions=true;
 console.log(JSON.stringify(report,null,2));
}catch(e){console.error(e);console.log(JSON.stringify(report));process.exitCode=1}
finally{try{ws?.close()}catch{};legacyServer?.close();chrome?.kill();fs.writeFileSync(path.join(dir,"stop"),"");await sleep(1200);backend?.kill()}
})()