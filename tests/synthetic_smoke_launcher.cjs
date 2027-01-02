"use strict";

// Local-only synthetic browser test process boundary. No shell, arbitrary
// fixture, external URL or environment-selected executable.
const fs=require("node:fs"),path=require("node:path"),{spawn}=require("node:child_process");
const CHROME="C:/Program Files/Google/Chrome/Application/chrome.exe";
const FIXTURES=Object.freeze({
  "feedback_review_browser_fixture.py":".feedback-browser-",
  "ass_replacement_browser_fixture.py":".feedback-browser-",
  "personal_profile_browser_fixture.py":".feedback-browser-",
  "private_history_browser_fixture.py":".history-privacy-browser-",
  "ka06_browser_fixture.py":".ka06-browser-",
  "mock_sync_browser_fixture.py":".f4b-browser-"
});
const pythonPath=root=>path.join(root,".venv","Scripts","python.exe");
const pathWithin=(root,file)=>{
  const relative=path.relative(root,file);
  return relative!==""&&!relative.startsWith(".."+path.sep)&&relative!==".."&&!path.isAbsolute(relative);
};
function plainPath(file,kind){
  const expected=path.resolve(file),actual=fs.realpathSync(expected);
  if(path.relative(expected,actual)!==""||
     (kind==="file"?!fs.statSync(actual).isFile():!fs.statSync(actual).isDirectory()))
    throw Error("Unexpected fixture or workspace path");
  return actual;
}
function workspaceFor(root){
  // A normal checkout owns its environment. Isolated worktrees are
  // descendants of that workspace's outputs folder at variable depth.
  if(fs.existsSync(pythonPath(root))&&fs.existsSync(path.join(root,"workspace.bat")))
    return root;
  let parent=path.dirname(root);
  while(parent!==path.dirname(parent)){
    if(path.basename(parent)==="outputs"){
      const candidate=path.dirname(parent);
      if(fs.existsSync(pythonPath(candidate))&&fs.existsSync(path.join(candidate,"workspace.bat")))
        return plainPath(candidate,"directory");
      break;
    }
    parent=path.dirname(parent);
  }
  throw Error("Workspace Python unavailable; stage local dependencies first");
}
function plans(root,fixture,dir){
  if(!Object.hasOwn(FIXTURES,fixture))throw Error("Unknown synthetic fixture");
  root=plainPath(root,"directory");
  const workspace=workspaceFor(root);
  if(root!==workspace&&!pathWithin(path.join(workspace,"outputs"),root))
    throw Error("Checkout is outside the workspace outputs");
  const python=plainPath(pythonPath(workspace),"file");
  const script=plainPath(path.join(root,"tests",fixture),"file");
  dir=plainPath(dir,"directory");
  if(path.relative(path.dirname(dir),path.join(root,"outputs"))!==""||
     !path.basename(dir).startsWith(FIXTURES[fixture]))
    throw Error("Synthetic fixture output is outside its isolated directory");
  return {
    backend:{
      executable:python,
      args:["-E","-s","-B","-X","utf8","-m","aegisub_ai.workspace_guard","--cuda","--","-B",script,dir],
      options:{cwd:workspace,windowsHide:true,stdio:"inherit",shell:false}
    },
    chrome(debug,url){
      if(!Number.isInteger(debug)||debug<1||debug>65535)throw Error("Invalid loopback debug port");
      if(typeof url!=="string")throw Error("Invalid synthetic browser target");
      if(url!=="about:blank"){
        const parsed=new URL(url);
        if(parsed.protocol!=="http:"||parsed.hostname!=="127.0.0.1"||!parsed.port||
           parsed.username||parsed.password||parsed.pathname!=="/studio"||parsed.search||parsed.hash)
          throw Error("Synthetic browser target must be loopback Studio");
        url=parsed.href;
      }
      if(fixture==="mock_sync_browser_fixture.py"?url!=="about:blank":url==="about:blank")
        throw Error("Unexpected synthetic browser target");
      const flags=["--headless=new","--disable-gpu"];
      if(fixture!=="mock_sync_browser_fixture.py")flags.push("--autoplay-policy=no-user-gesture-required");
      flags.push("--disable-background-networking","--disable-sync","--disable-component-update",
        "--no-first-run","--no-default-browser-check",
        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost",
        "--remote-debugging-address=127.0.0.1","--remote-debugging-port="+debug,
        "--user-data-dir="+path.join(dir,"chrome"));
      if(fixture!=="mock_sync_browser_fixture.py")flags.push("--window-size=1440,1000");
      flags.push(url);
      return {executable:CHROME,args:flags,options:{cwd:dir,stdio:"ignore",windowsHide:true,shell:false}};
    }
  };
}
function createSmokeLauncher(root,fixture){
  if(!Object.hasOwn(FIXTURES,fixture))throw Error("Unknown synthetic fixture");
  root=plainPath(root,"directory");
  const output=path.join(root,"outputs");
  fs.mkdirSync(output,{recursive:true});
  plainPath(output,"directory");
  const dir=fs.mkdtempSync(path.join(output,FIXTURES[fixture]));
  const launch=plans(root,fixture,dir);
  return {
    root,dir,
    startBackend(){
      const {executable,args,options}=launch.backend;
      return spawn(executable,args,options);
    },
    startChrome(debug,url){
      const {executable,args,options}=launch.chrome(debug,url);
      if(!fs.statSync(executable).isFile())throw Error("Installed Chrome required");
      // Browser temporary files remain on the workspace; executable and
      // argv are independent of inherited CHROME_EXE/PATH/command strings.
      const tmp=path.join(dir,"browser-tmp");
      fs.mkdirSync(tmp);
      return spawn(executable,args,{...options,env:{...process.env,TEMP:tmp,TMP:tmp,TMPDIR:tmp}});
    }
  };
}
module.exports=Object.freeze({createSmokeLauncher,plans});
