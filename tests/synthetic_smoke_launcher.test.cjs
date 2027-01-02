"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {plans,createSmokeLauncher}=require("./synthetic_smoke_launcher.cjs");
const ROOT=path.resolve(__dirname,"..");
const FILES=["studio_ass_replacement_smoke.cjs","studio_ass_tracks_smoke.cjs","studio_feedback_drafts_smoke.cjs","studio_feedback_review_smoke.cjs","studio_history_privacy_smoke.cjs","studio_ka06_pauses_smoke.cjs","studio_ka07_preview_smoke.cjs","studio_karaoke_line_sync_smoke.cjs","studio_learning_status_smoke.cjs","studio_mock_sync_smoke.cjs","studio_personal_profile_smoke.cjs","studio_playback_highlight_smoke.cjs","studio_review_activity_smoke.cjs"];
function fixture(t,nested=false,file="feedback_review_browser_fixture.py",prefix=".feedback-browser-"){
  const output=path.join(ROOT,"outputs");fs.mkdirSync(output,{recursive:true});
  const workspace=fs.mkdtempSync(path.join(output,".sec06-unit-"));
  t.after(()=>fs.rmSync(workspace,{recursive:true,force:true}));
  const checkout=nested?path.join(workspace,"outputs","nested & test","worktree"):workspace;
  fs.mkdirSync(path.join(workspace,".venv","Scripts"),{recursive:true});
  fs.writeFileSync(path.join(workspace,".venv","Scripts","python.exe"),"synthetic placeholder; never executed");
  fs.writeFileSync(path.join(workspace,"workspace.bat"),"synthetic placeholder; never executed");
  fs.mkdirSync(path.join(checkout,"tests"),{recursive:true});
  fs.writeFileSync(path.join(checkout,"tests",file),"synthetic placeholder; never executed");
  fs.mkdirSync(path.join(checkout,"outputs"),{recursive:true});
  const dir=fs.mkdtempSync(path.join(checkout,"outputs",prefix));
  return {workspace,checkout,dir,file};
}
test("direct guarded Python argv preserves path as one argument in normal/deep worktrees",t=>{
  for(const nested of [false,true]){
    const {workspace,checkout,dir,file}=fixture(t,nested);
    const plan=plans(checkout,file,dir).backend;
    assert.equal(plan.executable,path.join(workspace,".venv","Scripts","python.exe"));
    assert.deepEqual(plan.args,["-E","-s","-B","-X","utf8","-m","aegisub_ai.workspace_guard","--cuda","--","-B",path.join(checkout,"tests",file),dir]);
    assert.deepEqual(plan.options,{cwd:workspace,windowsHide:true,stdio:"inherit",shell:false});
  }
});
test("fixed Chrome executable ignores environment override and retains local flags",t=>{
  const {checkout,dir,file}=fixture(t);
  const key="CHROME_EXE",old=process.env[key];
  t.after(()=>{if(old===undefined)delete process.env[key];else process.env[key]=old});
  process.env[key]="untrusted-command-not-executed";
  const p=plans(checkout,file,dir).chrome(12345,"http://127.0.0.1:23456/studio");
  assert.equal(p.executable,"C:/Program Files/Google/Chrome/Application/chrome.exe");
  assert.equal(p.options.shell,false);
  assert.ok(p.args.includes("--remote-debugging-address=127.0.0.1"));
  assert.ok(p.args.includes("--remote-debugging-port=12345"));
  assert.ok(p.args.includes("--user-data-dir="+path.join(dir,"chrome")));
  assert.ok(p.args.includes("--window-size=1440,1000"));
  assert.ok(p.args.includes("--autoplay-policy=no-user-gesture-required"));
  assert.equal(p.args.at(-1),"http://127.0.0.1:23456/studio");
});
test("reject arbitrary fixture, escaped output, noninteger ports and external browser destinations",t=>{
  const {checkout,dir,file,workspace}=fixture(t,true);
  assert.throws(()=>plans(checkout,"../arbitrary.py",dir),/Unknown synthetic fixture/);
  assert.throws(()=>plans(checkout,file,workspace),/isolated directory/);
  const p=plans(checkout,file,dir);
  for(const port of [0,-1,1.3,65536,"1234",null])assert.throws(()=>p.chrome(port,"http://127.0.0.1:2345/studio"),/debug port/);
  for(const url of ["about:blank","https://127.0.0.1:2345/studio","http://external.invalid:2345/studio","http://127.0.0.1:2345/other","http://127.0.0.1:2345/studio?x=1","http://a@127.0.0.1:2345/studio","--unsafe",null]){
    assert.throws(()=>p.chrome(1234,url));
  }
});
test("mock-sync fixture preserves about:blank and its smaller flag set",t=>{
  const {checkout,dir,file}=fixture(t,false,"mock_sync_browser_fixture.py",".f4b-browser-");
  const p=plans(checkout,file,dir).chrome(1234,"about:blank");
  assert.equal(p.args.at(-1),"about:blank");
  assert.ok(!p.args.includes("--autoplay-policy=no-user-gesture-required"));
  assert.ok(!p.args.includes("--window-size=1440,1000"));
  assert.throws(()=>plans(checkout,file,dir).chrome(1234,"http://127.0.0.1:2345/studio"));
});
test("launcher creates distinct synthetic subdirectories and never launches in planning",t=>{
  const {checkout,file}=fixture(t);
  const a=createSmokeLauncher(checkout,file),b=createSmokeLauncher(checkout,file);
  assert.notEqual(a.dir,b.dir);
  assert.ok(path.basename(a.dir).startsWith(".feedback-browser-"));
  assert.equal(path.dirname(a.dir),path.join(checkout,"outputs"));
});
test("all 13 inventory scripts call shared launcher instead of shell or environment executable",()=>{
  assert.equal(FILES.length,13);
  for(const file of FILES){
    const source=fs.readFileSync(path.join(__dirname,file),"utf8");
    assert.ok(source.includes('require("./synthetic_smoke_launcher.cjs")'),file);
    assert.ok(source.includes("launch.startBackend()")&&source.includes("launch.startChrome("),file);
    assert.doesNotMatch(source,/cmd[.]exe|process[.]env[.]CHROME_EXE|spawn\s*\(/,file);
  }
});
