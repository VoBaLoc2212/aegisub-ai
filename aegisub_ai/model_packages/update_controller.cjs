"use strict";
/* F10b disposable synthetic installer. Deliberately not wired into serving. */
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
const V=require("./verify.cjs"),G=require("./regression_gate.js");
const F=require("../../examples/model_packages/v1-synthetic.json");
const SCOPE="synthetic_fixture",LEGACY_BYTES=Buffer.from("invented parent receipt","utf8");
const digest=x=>crypto.createHash("sha256").update(x).digest("hex"),hash=x=>digest(V.encode(x));
const LEGACY=digest(LEGACY_BYTES),LEGACY_VERSION="5.0.0",STATE_CAP=1024*1024,RESERVE=65536;
const sha=/^[0-9a-f]{64}$/,stagePattern=/^stg-[0-9a-f]{32}$/,jobPattern=/^synthetic-job-[a-z0-9-]{1,50}$/;
const ids=()=>crypto.randomUUID().replaceAll("-","");
const fail=code=>{throw Object.assign(Error(code),{name:"SyntheticUpdateError",code})};
const ensure=(x,code)=>{if(!x)fail(code)};
const exact=(x,k)=>x&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join(",")===k.slice().sort().join(",");
const isSHA=x=>typeof x==="string"&&sha.test(x),same=(a,b)=>G.canonical(a)===G.canonical(b);
const equalPath=(a,b)=>process.platform==="win32"?a.toLowerCase()===b.toLowerCase():a===b;
const inside=(a,b)=>{const r=path.relative(a,b);return r&&!r.startsWith(".."+path.sep)&&r!==".."&&!path.isAbsolute(r)};
function safeDir(p){
  const s=fs.lstatSync(p);ensure(s.isDirectory()&&!s.isSymbolicLink()&&equalPath(fs.realpathSync.native(p),p),"unsafe_directory");
}
function safeFile(p,limit=STATE_CAP){
  const s=fs.lstatSync(p);ensure(s.isFile()&&!s.isSymbolicLink()&&s.nlink===1&&s.size<=limit&&equalPath(fs.realpathSync.native(p),p),"unsafe_file");
  return s.size;
}
function contained(workspace,root,{existing=true}={}){
  const base=path.resolve(workspace),dest=path.resolve(root),output=path.join(base,"outputs");
  safeDir(base);safeDir(output);ensure(inside(output,dest)&&/^synthetic-model-update-[a-z0-9-]{1,60}$/.test(path.basename(dest)),"disposable_root_required");
  let cur=output;
  for(const p of path.relative(output,dest).split(path.sep).slice(0,existing?undefined:-1)){cur=path.join(cur,p);safeDir(cur)}
  return dest;
}
function canonicalRead(p,cap=STATE_CAP){
  safeFile(p,cap);const bytes=fs.readFileSync(p);let x;
  try{x=JSON.parse(bytes.toString("utf8"))}catch{fail("invalid_state")}
  ensure(V.encode(x).equals(bytes),"invalid_state");return x;
}
function writeNew(p,b){
  const fd=fs.openSync(p,"wx");try{fs.writeFileSync(fd,b);fs.fsyncSync(fd)}finally{fs.closeSync(fd)}
}
function atomicState(root,state){
  const file=path.join(root,"state.json"),temp=path.join(root,".state-"+ids()+".tmp"),bytes=V.encode(state);
  ensure(bytes.length<=STATE_CAP,"state_budget");if(fs.existsSync(file))safeFile(file);
  try{writeNew(temp,bytes);fs.renameSync(temp,file);if(process.platform!=="win32"){
    let fd;try{fd=fs.openSync(root,"r");fs.fsyncSync(fd)}catch{/* directory durability is platform dependent */}finally{if(fd!==undefined)fs.closeSync(fd)}
  }}finally{if(fs.existsSync(temp)){safeFile(temp);fs.unlinkSync(temp)}}
}
function receiptHash(r){const b=V.encode(r??null);ensure(b.length<=V.LIMITS.metadata,"evaluation_receipt_budget");return digest(b)}
function legacyDescriptor(){return {digest:LEGACY,version:LEGACY_VERSION,kind:"legacy_fixture",sequence:0,receipt:null}}
function descriptorOf(r){return {digest:r.manifest_digest,version:r.package_version,kind:"signed_fixture",sequence:r.channel_sequence,receipt:r}}
function validateState(s){
  ensure(exact(s,["schema","scope","installation_id","active","last_good","previous","pending","transfer","staged","retained",
    "version_registry","channel_high_water","revoked","job_pins","history"])&&s.schema===1&&s.scope===SCOPE&&/^[a-f0-9]{32}$/.test(s.installation_id),"invalid_state");
  ensure(s.retained&&Object.getPrototypeOf(s.retained)===Object.prototype&&Object.keys(s.retained).length<=16&&Object.hasOwn(s.retained,LEGACY),"invalid_state");
  for(const [d,r] of Object.entries(s.retained)){
    ensure(isSHA(d)&&exact(r,["digest","version","kind","sequence","receipt"])&&r.digest===d&&typeof r.version==="string"&&
      (r.kind==="legacy_fixture"&&same(r,legacyDescriptor())||r.kind==="signed_fixture"&&r.receipt?.scope===SCOPE&&
      r.receipt?.production_eligible===false&&r.receipt?.manifest_digest===d&&r.receipt?.package_version===r.version&&
      r.receipt?.channel_sequence===r.sequence&&r.receipt?.channel==="stable"&&r.receipt?.approved_synthetic===true),"invalid_state");
  }
  const ref=d=>isSHA(d)&&Object.hasOwn(s.retained,d);
  ensure(ref(s.active)&&ref(s.last_good)&&(s.previous===null||ref(s.previous)),"invalid_state");
  ensure(s.pending===null||exact(s.pending,["candidate","previous"])&&ref(s.pending.candidate)&&ref(s.pending.previous)&&
    s.active===s.pending.candidate&&s.last_good===s.pending.previous,"invalid_state");
  ensure(s.transfer===null||exact(s.transfer,["id","plan_digest"])&&stagePattern.test(s.transfer.id)&&isSHA(s.transfer.plan_digest),"invalid_state");
  ensure(s.staged===null||exact(s.staged,["digest","parent_digest","plan_digest","evaluation_digest"])&&ref(s.staged.digest)&&
    ref(s.staged.parent_digest)&&isSHA(s.staged.plan_digest)&&isSHA(s.staged.evaluation_digest),"invalid_state");
  ensure(s.version_registry&&Object.getPrototypeOf(s.version_registry)===Object.prototype&&Object.keys(s.version_registry).length<=10000&&
    Object.entries(s.version_registry).every(([k,v])=>/^[a-z][a-z0-9-]{0,63}\/(?:model|adapter)\/(?:0|[1-9]\d{0,3})\.(?:0|[1-9]\d{0,3})\.(?:0|[1-9]\d{0,3})$/.test(k)&&isSHA(v)),"invalid_state");
  ensure(s.channel_high_water===null||exact(s.channel_high_water,["sequence","digest"])&&Number.isSafeInteger(s.channel_high_water.sequence)&&
    s.channel_high_water.sequence>0&&ref(s.channel_high_water.digest)&&s.retained[s.channel_high_water.digest].sequence===s.channel_high_water.sequence,"invalid_state");
  ensure(Array.isArray(s.revoked)&&s.revoked.length<=10000&&s.revoked.every(isSHA)&&new Set(s.revoked).size===s.revoked.length,"invalid_state");
  ensure(s.job_pins&&Object.getPrototypeOf(s.job_pins)===Object.prototype&&Object.keys(s.job_pins).length<=256&&
    Object.entries(s.job_pins).every(([k,v])=>jobPattern.test(k)&&ref(v)),"invalid_state");
  ensure(Array.isArray(s.history)&&s.history.length<=64&&s.history.every(x=>exact(x,["event","active","reason"])&&
    typeof x.event==="string"&&x.event.length<=64&&ref(x.active)&&typeof x.reason==="string"&&x.reason.length<=96),"invalid_state");
  return s;
}
function append(s,event,reason){s.history.push({event,active:s.active,reason});if(s.history.length>64)s.history.shift()}
function packageFiles(f,channel){
  V.validateManifest(f.manifest);
  const c=f.channels[channel];ensure(c&&c.record&&c.signature,"mock_channel_missing");
  const expected=f.manifest.components.map(x=>x.path).sort();
  ensure(f.files&&Object.keys(f.files).sort().join("\0")===expected.join("\0"),"mock_component_inventory");
  const rows=[["manifest.json",V.encode(f.manifest)],["manifest.sig.json",V.encode(f.manifest_signature)],
    ["channel.json",V.encode(c.record)],["channel.sig.json",V.encode(c.signature)]];
  for(const item of f.manifest.components){
    ensure(typeof f.files[item.path]==="string","mock_component_shape");
    const bytes=Buffer.from(f.files[item.path],"utf8");ensure(bytes.length<=1024*1024,"mock_component_budget");
    rows.push([item.path,bytes]);
  }
  ensure(rows.reduce((n,x)=>n+x[1].length,0)<=2*1024*1024,"mock_transfer_budget");return rows;
}
class MockRegistry {
  constructor({variant="base",channel="stable",offline=false}={}){
    ensure(["base","alternate"].includes(variant)&&["stable","candidate","unapproved","wrong_binding","wrong_signer"].includes(channel),"mock_registry_only");
    this.fixture=structuredClone(F[variant]);this.channel=channel;this.offline=!!offline;this.checks=0;this.transfers=0;this.transferredBytes=0;
  }
  inspect(){this.checks++;if(this.offline)fail("offline");return this.peek()}
  peek(){return {fixture:structuredClone(this.fixture),channel:this.channel}}
  transfer(stage,{fault=null,workspaceRoot,installationRoot,id}={}){
    const owner=contained(workspaceRoot,installationRoot);ensure(stagePattern.test(id)&&equalPath(path.resolve(stage),path.join(owner,"staging",id)),"owned_stage_required");
    safeDir(path.join(owner,"staging"));safeDir(stage);
    if(this.offline)fail("offline");
    this.transfers++;let n=0;
    const files=packageFiles(this.fixture,this.channel);fs.mkdirSync(path.join(stage,"components"));
    for(const [name,bytes] of files){
      if(fault==="cancel_transfer"&&n===2)fail("transfer_canceled");
      if(fault==="bad_transfer"&&n===2)fail("transfer_interrupted");
      if(fault==="crash_stage"&&n===2)fail("simulated_interruption");
      const dest=path.join(stage,...name.split("/"));
      ensure(inside(stage,dest),"unsafe_component_path");writeNew(dest,bytes);n++;this.transferredBytes+=bytes.length;
    }
  }
}
function stagedInventory(dir){
  safeDir(dir);const names=fs.readdirSync(dir);
  ensure(names.length<=5&&names.every(n=>["manifest.json","manifest.sig.json","channel.json","channel.sig.json","components"].includes(n)),"unknown_staging_content");
  const files=[];
  for(const name of names){
    const p=path.join(dir,name);
    if(name==="components"){
      safeDir(p);const ns=fs.readdirSync(p);
      ensure(ns.length<=16&&ns.every(x=>/^[a-z0-9][a-z0-9_-]{0,63}\.[a-z0-9]{1,12}$/.test(x)),"unknown_staging_content");
      for(const x of ns){const f=path.join(p,x);safeFile(f,2*1024*1024);files.push(f)}
    }else{safeFile(p);files.push(p)}
  }
  return {files,hasComponents:names.includes("components")};
}
function removeOwnStage(dir){
  if(!fs.existsSync(dir))return;
  ensure(stagePattern.test(path.basename(dir)),"unknown_staging_content");
  const {files,hasComponents}=stagedInventory(dir);
  for(const f of files)fs.unlinkSync(f);
  if(hasComponents)fs.rmdirSync(path.join(dir,"components"));fs.rmdirSync(dir);
}
function installedSize(dir,kind){
  safeDir(dir);
  if(kind==="legacy_fixture"){ensure(fs.readdirSync(dir).join("\0")==="legacy.fixture","legacy_inventory");return safeFile(path.join(dir,"legacy.fixture"))}
  return stagedInventory(dir).files.reduce((n,f)=>n+safeFile(f,2*1024*1024),0);
}
function createInstallation(workspace,root){
  const dir=contained(workspace,root,{existing:false});ensure(!fs.existsSync(dir),"installation_exists");
  fs.mkdirSync(dir);for(const n of ["versions","staging","protected"])fs.mkdirSync(path.join(dir,n));
  const id=ids();writeNew(path.join(dir,"installation.json"),V.encode({scope:SCOPE,installation_id:id}));
  const version=path.join(dir,"versions",LEGACY);fs.mkdirSync(version);writeNew(path.join(version,"legacy.fixture"),LEGACY_BYTES);
  const s={schema:1,scope:SCOPE,installation_id:id,active:LEGACY,last_good:LEGACY,previous:null,pending:null,transfer:null,
    staged:null,retained:{[LEGACY]:legacyDescriptor()},version_registry:{},channel_high_water:null,revoked:[],job_pins:{},
    history:[{event:"initialized",active:LEGACY,reason:"synthetic_legacy_known_good"}]};
  atomicState(dir,validateState(s));return dir;
}
class Installation {
  constructor({workspaceRoot,root,freeBytes=null}){
    this.workspace=path.resolve(workspaceRoot);this.root=contained(this.workspace,root);
    const marker=canonicalRead(path.join(this.root,"installation.json"));
    ensure(exact(marker,["scope","installation_id"])&&marker.scope===SCOPE&&/^[a-f0-9]{32}$/.test(marker.installation_id),"disposable_marker_required");
    this.id=marker.installation_id;
    for(const n of ["versions","staging","protected"])safeDir(path.join(this.root,n));
    ensure(freeBytes===null||Number.isSafeInteger(freeBytes)&&freeBytes>=0,"invalid_mock_disk_budget");
    this.freeOverride=freeBytes;this.read();
  }
  read(){contained(this.workspace,this.root);const s=validateState(canonicalRead(path.join(this.root,"state.json")));
    ensure(s.installation_id===this.id,"invalid_state");return s}
  save(s){atomicState(this.root,validateState(s))}
  version(d){ensure(isSHA(d),"invalid_digest");const p=path.join(this.root,"versions",d);safeDir(path.join(this.root,"versions"));return p}
  stageDir(id){ensure(stagePattern.test(id),"invalid_stage_id");safeDir(path.join(this.root,"staging"));return path.join(this.root,"staging",id)}
  lock(fn){
    contained(this.workspace,this.root);
    const file=path.join(this.root,"update.lock");let fd;
    try{fd=fs.openSync(file,"wx")}catch{fail("installation_busy")}
    try{fs.writeFileSync(fd,V.encode({scope:SCOPE,installation_id:this.id,pid:process.pid}));fs.fsyncSync(fd);return fn(this.read())}
    finally{fs.closeSync(fd);safeFile(file);fs.unlinkSync(file)}
  }
  free(){
    try{const s=fs.statfsSync(this.root,{bigint:true});let bytes=s.bavail*s.bsize;const max=BigInt(Number.MAX_SAFE_INTEGER);
      if(bytes>max)bytes=max;const measured=Number(bytes);return {measured,available:this.freeOverride===null?measured:Math.min(measured,this.freeOverride)}}
    catch{fail("disk_unknown")}
  }
  policy(s,localRollback=false){return {revoked_package_digests:[...s.revoked],minimum_sequence:{candidate:0,stable:localRollback?0:s.channel_high_water?.sequence||0}}}
  reverify(s,d,{rollback=false}={}){
    ensure(Object.hasOwn(s.retained,d)&&!s.revoked.includes(d),"revoked_or_unknown_version");
    const known=s.retained[d],dir=this.version(d);
    if(known.kind==="legacy_fixture"){
      ensure(installedSize(dir,"legacy_fixture")===LEGACY_BYTES.length&&digest(fs.readFileSync(path.join(dir,"legacy.fixture")))===LEGACY,"legacy_digest_mismatch");
      return known;
    }
    const r=V.verifyPackage(dir,{workspaceRoot:this.workspace,compatibility:F.compatibility,expectedChannel:"stable",policy:this.policy(s,rollback),versionRegistry:s.version_registry});
    ensure(same(r,known.receipt)&&r.production_eligible===false&&r.approved_synthetic===true,"retained_receipt_mismatch");return known;
  }
  usage(s=this.read()){
    safeDir(path.join(this.root,"versions"));safeDir(path.join(this.root,"staging"));
    const versions=fs.readdirSync(path.join(this.root,"versions"));ensure(versions.length<=32,"version_budget");
    let retained=0,unowned=0,staging=0;
    for(const d of versions){ensure(isSHA(d),"unknown_version_content");const known=s.retained[d];
      const bytes=installedSize(this.version(d),known?.kind||"signed_fixture");if(known)retained+=bytes;else unowned+=bytes}
    const stages=fs.readdirSync(path.join(this.root,"staging"));ensure(stages.length<=32&&stages.every(x=>stagePattern.test(x)),"unknown_staging_content");
    for(const id of stages){const x=stagedInventory(this.stageDir(id));for(const f of x.files)staging+=safeFile(f,2*1024*1024)}
    const activeBytes=installedSize(this.version(s.active),s.retained[s.active].kind);
    return {active_bytes:activeBytes,retained_version_bytes:retained,unowned_version_bytes:unowned,staging_bytes:staging,
      state_bytes:safeFile(path.join(this.root,"state.json")),protected_usage:"not_scanned",automatic_reclaim_bytes:0};
  }
  status(){
    const s=this.read();return {scope:SCOPE,production_eligible:false,current:s.retained[s.active],last_good:s.retained[s.last_good],
      previous:s.previous?s.retained[s.previous]:null,staged:s.staged?{...s.staged}:null,pending_health:!!s.pending,interrupted_transfer:!!s.transfer,
      active_jobs:Object.keys(s.job_pins).length,history:s.history,usage:this.usage(s)};
  }
  pin(job){
    ensure(jobPattern.test(job),"synthetic_job_required");
    return this.lock(s=>{ensure(!s.pending,"health_pending");ensure(!Object.hasOwn(s.job_pins,job),"job_already_pinned");
      this.reverify(s,s.active,{rollback:true});s.job_pins[job]=s.active;this.save(s);return {job,digest:s.active,version:s.retained[s.active].version}});
  }
  unpin(job){return this.lock(s=>{ensure(Object.hasOwn(s.job_pins,job),"job_not_pinned");delete s.job_pins[job];this.save(s)})}
  setRevoked(d,{confirmed=false}={}){
    ensure(confirmed===true&&isSHA(d),"explicit_revocation_required");
    return this.lock(s=>{if(!s.revoked.includes(d))s.revoked.push(d);append(s,"revocation","synthetic_policy_updated");this.save(s)});
  }
  plan(s,snapshot,receipt){
    const {fixture,channel}=snapshot,m=V.validateManifest(fixture.manifest),c=fixture.channels[channel]?.record;
    const candidate=hash(m);
    ensure(c&&c.scope===SCOPE&&c.package_digest===candidate&&c.channel==="stable"&&c.approved===true&&Number.isSafeInteger(c.sequence)&&c.sequence>0,"unapproved_or_unbound_channel");
    ensure(!s.revoked.includes(candidate),"revoked_package");
    ensure(!s.channel_high_water||c.sequence>s.channel_high_water.sequence||c.sequence===s.channel_high_water.sequence&&candidate===s.channel_high_water.digest,"stale_or_conflicting_channel");
    const versionKey=m.model_family+"/"+m.kind+"/"+m.package_version;
    ensure(!Object.hasOwn(s.version_registry,versionKey)||s.version_registry[versionKey]===candidate,"version_reuse");
    const expected={active_digest:s.active,candidate_digest:candidate,package_evaluation_receipt_sha256:m.evaluation.receipt_sha256};
    const gate=G.evaluate(receipt,expected),files=packageFiles(fixture,channel),transferBytes=files.reduce((n,x)=>n+x[1].length,0);
    ensure(m.model_family===F.compatibility.model_family&&m.parent_digest===F.compatibility.parent_digest&&
      same(m.tokenizer,F.compatibility.tokenizer)&&same(m.feature_extractor,F.compatibility.feature_extractor),"incompatible_package");
    const studio=F.compatibility.studio_version.split(".").map(Number),minimum=m.minimum_studio_version.split(".").map(Number);
    const different=studio.findIndex((v,i)=>v!==minimum[i]);
    ensure(different<0||studio[different]>minimum[different],"incompatible_studio");
    const metadata=transferBytes-m.storage.installed_bytes,oldSize=this.usage(s).active_bytes;
    const required=m.storage.installed_bytes+m.storage.staging_bytes+Math.max(m.storage.rollback_bytes,oldSize)+2*Math.max(metadata,0)+RESERVE;
    const material={scope:SCOPE,active_digest:s.active,candidate_digest:candidate,channel_sequence:c.sequence,
      evaluation_digest:receiptHash(receipt),required_free_bytes:required,transfer_bytes:transferBytes};
    const free=this.free();
    const can=gate.eligible_for_synthetic_confirmation&&receipt?.proposal?.storage_cap_bytes>=required&&free.available>=required&&s.active!==candidate;
    const reason=s.active===candidate?"already_active":!gate.eligible_for_synthetic_confirmation?gate.reason:
      receipt.proposal.storage_cap_bytes<required?"proposal_storage_cap":free.available<required?"insufficient_space":"unverified_mock_available";
    return {...material,plan_digest:hash(material),status:can?"available":"blocked",reason,can_stage:can,verified:false,production_eligible:false,
      current_version:s.retained[s.active].version,proposed_version:m.package_version,source:"mock_registry_only",
      compatibility:"declared_not_verified",package_bytes:m.storage.installed_bytes,evaluation_status:m.evaluation.status,
      available_bytes:free.available,measured_free_bytes:free.measured,gate};
  }
  check(registry,receipt,{explicit=false}={}){
    if(explicit!==true)return {status:"blocked",reason:"explicit_check_required",production_eligible:false};
    ensure(registry instanceof MockRegistry,"mock_registry_only");
    try{const s=this.read();ensure(!s.pending&&!s.transfer,"recovery_required");return this.plan(s,registry.inspect(),receipt)}
    catch(error){return {status:error.code==="offline"?"offline":"blocked",reason:error.code||"check_failed",production_eligible:false}}
  }
  stage(registry,receipt,checked,{explicit=false,fault=null}={}){
    ensure(explicit===true&&registry instanceof MockRegistry,"explicit_stage_required");
    return this.lock(s=>{
      ensure(!s.pending&&!s.transfer&&!s.staged,"recovery_or_cancel_required");
      this.reverify(s,s.active,{rollback:true});
      const p=this.plan(s,registry.peek(),receipt);
      ensure(checked?.can_stage===true&&p.plan_digest===checked.plan_digest&&p.can_stage,p.reason==="unverified_mock_available"?"stale_check":p.reason);
      ensure(!registry.offline,"offline");
      const id="stg-"+ids(),dir=this.stageDir(id);s.transfer={id,plan_digest:p.plan_digest};append(s,"stage_started","isolated_mock_transfer");this.save(s);
      fs.mkdirSync(dir);
      try{
        registry.transfer(dir,{fault,workspaceRoot:this.workspace,installationRoot:this.root,id});
        const r=V.verifyPackage(dir,{workspaceRoot:this.workspace,compatibility:F.compatibility,expectedChannel:"stable",
          policy:this.policy(s),versionRegistry:s.version_registry});
        ensure(r.production_eligible===false&&r.approved_synthetic===true&&r.manifest_digest===p.candidate_digest&&r.channel_sequence===p.channel_sequence&&
          r.evaluation_receipt_sha256===receipt.evaluation.package_evaluation_receipt_sha256,"verification_binding_failed");
        ensure(this.free().available>=Math.max(r.storage.rollback_bytes,this.usage(s).active_bytes),"insufficient_space_after_stage");
        if(fault==="health_stage")fail("staged_health_failed");
        const dest=this.version(r.manifest_digest);
        if(fs.existsSync(dest)){
          const prior=V.verifyPackage(dest,{workspaceRoot:this.workspace,compatibility:F.compatibility,expectedChannel:"stable",
            policy:this.policy(s),versionRegistry:s.version_registry});
          ensure(same(prior,r),"immutable_version_conflict");removeOwnStage(dir);
        }else fs.renameSync(dir,dest);
        // Verify once more after isolated move; never overwrite an existing version.
        const final=V.verifyPackage(dest,{workspaceRoot:this.workspace,compatibility:F.compatibility,expectedChannel:"stable",
          policy:this.policy(s),versionRegistry:s.version_registry});
        ensure(same(final,r),"post_move_verification");
        s.retained[r.manifest_digest]=descriptorOf(r);s.version_registry[r.version_binding.key]=r.version_binding.digest;
        s.channel_high_water={sequence:r.channel_sequence,digest:r.manifest_digest};s.staged={digest:r.manifest_digest,
          parent_digest:s.active,plan_digest:p.plan_digest,evaluation_digest:p.evaluation_digest};s.transfer=null;
        append(s,"staged","signature_and_synthetic_gates_verified");this.save(s);
        return {status:"staged",reason:"explicit_activation_confirmation_required",receipt:r,active:s.active,usage:this.usage(s)};
      }catch(error){
        if(error.code==="simulated_interruption")return {status:"interrupted",reason:error.code,active:s.active};
        removeOwnStage(dir);s.transfer=null;append(s,"stage_failed",String(error.code||"stage_failed").slice(0,96));this.save(s);
        return {status:"blocked",reason:error.code||"stage_failed",active:s.active};
      }
    });
  }
  activate(receipt,{confirmed=false,planDigest=null,fault=null}={}){
    ensure(confirmed===true,"explicit_activation_required");
    return this.lock(s=>{
      ensure(s.staged&&!s.pending&&!s.transfer,"verified_stage_required");ensure(!Object.keys(s.job_pins).length,"active_jobs_pinned");
      const stage=s.staged;ensure(stage.plan_digest===planDigest&&stage.parent_digest===s.active&&stage.evaluation_digest===receiptHash(receipt),"stale_confirmation");
      this.reverify(s,s.active,{rollback:true});
      const current=this.reverify(s,stage.digest),g=G.evaluate(receipt,{active_digest:s.active,candidate_digest:stage.digest,
        package_evaluation_receipt_sha256:current.receipt.evaluation_receipt_sha256});
      ensure(g.eligible_for_synthetic_confirmation,"regression_gate_failed");
      ensure(this.free().available>=Math.max(current.receipt.storage.rollback_bytes,this.usage(s).active_bytes),"insufficient_space_before_activation");
      if(fault==="health_before"){append(s,"activation_blocked","staged_health_failed");this.save(s);return {status:"blocked",reason:"staged_health_failed",active:s.active}}
      const previous=s.active;s.pending={candidate:stage.digest,previous};s.active=stage.digest;
      append(s,"pointer_switched","pending_synthetic_startup_health");this.save(s);
      if(fault==="crash_after_pointer")return {status:"interrupted",reason:"pending_health",active:s.active};
      if(fault==="health_after")return this.recoverPending(s,"startup_health_failed");
      s.last_good=s.active;s.previous=previous;s.pending=null;s.staged=null;
      append(s,"activated","synthetic_health_passed");this.save(s);return {status:"activated",active:s.active,production_eligible:false};
    });
  }
  recoverPending(s,reason){
    ensure(s.pending&&!Object.keys(s.job_pins).length,"recovery_state_invalid");
    let prev=s.pending.previous;
    try{this.reverify(s,prev,{rollback:true})}catch(error){
      try{ensure(prev!==LEGACY,"rollback_unavailable");this.reverify(s,LEGACY,{rollback:true});prev=LEGACY;reason="legacy_fallback_after_previous_unavailable"}
      catch{append(s,"rollback_blocked",String(error.code||"rollback_unavailable").slice(0,96));this.save(s);
        return {status:"recovery_blocked",reason:error.code||"rollback_unavailable",active:s.active}}
    }
    s.active=prev;s.last_good=prev;s.pending=null;s.staged=null;
    append(s,"rolled_back",reason);this.save(s);return {status:"rolled_back",reason,active:prev,production_eligible:false};
  }
  recover({confirmed=false,clearDeadLock=false}={}){
    ensure(confirmed===true,"explicit_recovery_required");
    const lock=path.join(this.root,"update.lock");
    if(fs.existsSync(lock)&&clearDeadLock){
      const x=canonicalRead(lock);ensure(exact(x,["scope","installation_id","pid"])&&x.scope===SCOPE&&x.installation_id===this.id&&Number.isSafeInteger(x.pid)&&x.pid>0,"lock_unverified");
      let dead=false;try{process.kill(x.pid,0)}catch(error){dead=error.code==="ESRCH"}
      ensure(dead,"lock_owner_alive_or_unknown");fs.unlinkSync(lock);
    }
    return this.lock(s=>{
      if(s.pending)return this.recoverPending(s,"offline_pending_health_recovery");
      if(s.transfer){removeOwnStage(this.stageDir(s.transfer.id));s.transfer=null;append(s,"recovered","abandoned_mock_transfer");this.save(s);
        return {status:"recovered",reason:"abandoned_mock_transfer",active:s.active}}
      return {status:"unchanged",active:s.active};
    });
  }
  cancel({confirmed=false}={}){
    ensure(confirmed===true,"explicit_cancel_required");return this.lock(s=>{
      ensure(!s.pending,"pending_health_recovery_required");
      if(s.transfer){removeOwnStage(this.stageDir(s.transfer.id));s.transfer=null}
      s.staged=null;append(s,"canceled","verified_versions_retained_no_cleanup");this.save(s);
      return {status:"canceled",active:s.active};
    });
  }
  rollback({confirmed=false}={}){
    ensure(confirmed===true,"explicit_rollback_required");return this.lock(s=>{
      ensure(!s.pending&&!s.transfer&&!Object.keys(s.job_pins).length,"active_jobs_or_recovery");
      ensure(s.previous&&s.previous!==s.active,"no_previous_known_good");
      const prev=s.previous,current=s.active;this.reverify(s,prev,{rollback:true});
      s.active=prev;s.last_good=prev;s.previous=current;s.staged=null;
      append(s,"rolled_back","explicit_offline_known_good");this.save(s);return {status:"rolled_back",active:prev,production_eligible:false};
    });
  }
}
function expectedFor(installation,registry){
  const m=registry.fixture.manifest;return {active_digest:installation.read().active,candidate_digest:hash(m),
    package_evaluation_receipt_sha256:m.evaluation.receipt_sha256};
}
module.exports=Object.freeze({createInstallation,Installation,MockRegistry,expectedFor,LEGACY,LEGACY_VERSION,RESERVE});