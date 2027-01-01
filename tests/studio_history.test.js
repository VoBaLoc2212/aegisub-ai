"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const src=fs.readFileSync(path.join(__dirname,"..","frontend","studio.js"),"utf8");
function fixture({confirm=true,job={id:"abc",kind:"subtitles",status:"succeeded",params:{original_filename:"demo.wav"}},preview={ids:["abc","def"],skipped:[{id:"active"}]},result={deleted:["abc"],skipped:[],cleanup_pending:[]}}={}){
  const calls=[],messages=[],buttons={deleteProject:{},clearHistory:{}},document={documentElement:{dataset:{theme:"light"}},getElementById:id=>buttons[id]||null,querySelector:()=>null};
  let newCount=0,refreshCount=0,confirmText="";
  const context=vm.createContext({document,window:{},mockConfirm:async(s)=>{confirmText=s;return confirm},mockJson:async(p,o)=>{calls.push({p,o});return p==="/studio/history"&&!o?preview:result},mockNotice:(s,k)=>messages.push({s,k}),mockNew:()=>{newCount++},mockRefresh:async()=>{refreshCount++},job});
  vm.runInContext(src.slice(0,src.lastIndexOf("\nwire();"))+"\nstate.key='x';state.job=job;state.files.set('abc',{});json=mockJson;confirmInApp=mockConfirm;notice=mockNotice;newProject=mockNew;refreshJobs=mockRefresh;",context);
  return {context,calls,messages,buttons,newCount:()=>newCount,refreshCount:()=>refreshCount,confirmText:()=>confirmText};
}
test("bulk confirmation cancellation sends only read-only snapshot",async()=>{
  const f=fixture({confirm:false});
  await f.context.deleteHistory(true);
  assert.equal(f.calls.length,1);assert.equal(f.calls[0].p,"/studio/history");assert.equal(f.calls[0].o,undefined);
  assert.match(f.confirmText(),/\(2\)/);assert.equal(f.newCount(),0)
});
test("bulk deletion sends exactly confirmed snapshot, clears deleted selected job",async()=>{
  const f=fixture({result:{deleted:["abc"],skipped:[{id:"def"}],cleanup_pending:["abc"]}});
  await f.context.deleteHistory(true);
  assert.equal(f.calls.length,2);assert.equal(f.calls[1].p,"/studio/history");assert.equal(f.calls[1].o.method,"DELETE");
  assert.deepEqual(JSON.parse(f.calls[1].o.body),{ids:["abc","def"]});
  assert.equal(f.newCount(),1);assert.equal(f.refreshCount(),1);assert.match(f.messages.at(-1).s,/Dọn tệp còn chờ: 1/);assert.match(f.messages.at(-1).s,/giữ lại 2/);
  assert.equal(vm.runInContext("state.files.has('abc')",f.context),false)
});
test("single terminal project deletion requires confirmation and correct endpoint",async()=>{
  const f=fixture();await f.context.deleteHistory(false);
  assert.equal(f.calls.length,1);assert.equal(f.calls[0].p,"/jobs/abc");assert.equal(f.calls[0].o.method,"DELETE");assert.match(f.confirmText(),/Project abc/);assert.doesNotMatch(f.confirmText(),/demo.wav/);assert.equal(f.newCount(),1)
});
test("active job cannot be removed; empty preview never sends delete",async()=>{
  const a=fixture({job:{id:"abc",kind:"subtitles",status:"running"}});await a.context.deleteHistory(false);assert.equal(a.calls.length,0);assert.equal(a.newCount(),0);
  const b=fixture({preview:{ids:[],skipped:[{id:"active"}]}});await b.context.deleteHistory(true);assert.equal(b.calls.length,1);assert.equal(b.newCount(),0)
});
