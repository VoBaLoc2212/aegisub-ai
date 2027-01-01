"use strict";
/**
 * F10a synthetic-only offline package verifier. No model loader, publication,
 * downloader, signing interface, credentials, or provider integration.
 */
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
const {TextDecoder}=require("node:util");
const TRUST=require("./synthetic_trust.cjs");for(const entry of Object.values(TRUST))Object.freeze(entry);
const LIMITS=Object.freeze({metadata:64*1024,components:16,componentBytes:8*1024**3,packageBytes:16*1024**3,
  registryVersions:10000,policyIds:10000,sequence:2147483647});
const sha=/^[0-9a-f]{64}$/,id=/^[a-z][a-z0-9-]{0,63}$/,version=/^(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})$/;
const roleNames={model:["model","tokenizer","feature_extractor","license_receipt","evaluation_receipt"],
  adapter:["adapter","tokenizer","feature_extractor","license_receipt","evaluation_receipt"]};
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const hash=bytes=>crypto.createHash("sha256").update(bytes).digest("hex");
const fail=code=>{throw Object.assign(Error(code),{name:"PackageVerificationError",code})};
const exact=(o,keys)=>o&&Object.getPrototypeOf(o)===Object.prototype&&Object.keys(o).sort().join(",")===keys.slice().sort().join(",");
const integer=(v,lo,hi)=>Number.isSafeInteger(v)&&v>=lo&&v<=hi;
const isSHA=v=>typeof v==="string"&&sha.test(v);
const isID=v=>typeof v==="string"&&id.test(v);
const isVersion=v=>typeof v==="string"&&version.test(v);
const ensure=(v,why)=>{if(!v)fail(why)};
function canonical(value,depth=0){
  ensure(depth<=32,"metadata_depth");
  if(value===null||typeof value==="boolean"||typeof value==="string")return JSON.stringify(value);
  if(typeof value==="number"){ensure(Number.isSafeInteger(value),"metadata_number");return JSON.stringify(value)}
  if(Array.isArray(value))return "["+value.map(x=>canonical(x,depth+1)).join(",")+"]";
  ensure(value&&Object.getPrototypeOf(value)===Object.prototype,"metadata_object");
  return "{"+Object.keys(value).sort().map(k=>JSON.stringify(k)+":"+canonical(value[k],depth+1)).join(",")+"}";
}
const encode=value=>Buffer.from(canonical(value),"utf8");
function parseCanonical(bytes){
  ensure(Buffer.isBuffer(bytes)&&bytes.length>0&&bytes.length<=LIMITS.metadata,"metadata_size");
  let parsed;
  try{parsed=JSON.parse(new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(bytes))}
  catch{fail("metadata_json")}
  // Exact canonical bytes reject duplicate keys, BOM, whitespace, alternate
  // numeric forms and trailing bytes; the signature is over these exact bytes.
  ensure(encode(parsed).equals(bytes),"metadata_not_canonical");return parsed;
}
function fileName(name){
  // Only portable, lowercase flat names. No drive letters, alternate NTFS
  // data streams, traversal, backslashes, device names or case collisions.
  return typeof name==="string"&&/^components\/[a-z0-9][a-z0-9_-]{0,63}\.[a-z0-9]{1,12}$/.test(name)&&
    !/\/(?:con|prn|aux|nul|com[1-9]|lpt[1-9])\./.test(name);
}
function validateManifest(m){
  ensure(exact(m,["schema_version","scope","model_family","package_version","kind","parent_digest","tokenizer","feature_extractor",
    "minimum_studio_version","components","license","evaluation","storage"])&&m.schema_version===1&&m.scope==="synthetic_fixture","manifest_schema");
  ensure(isID(m.model_family)&&isVersion(m.package_version)&&own(roleNames,m.kind)&&isVersion(m.minimum_studio_version),"manifest_identity");
  ensure(m.kind==="adapter"?isSHA(m.parent_digest):m.parent_digest===null||isSHA(m.parent_digest),"manifest_parent");
  ensure(exact(m.tokenizer,["id","sha256"])&&isID(m.tokenizer.id)&&isSHA(m.tokenizer.sha256),"tokenizer_schema");
  ensure(exact(m.feature_extractor,["id","sha256","sample_rate","frame_hop_cs"])&&isID(m.feature_extractor.id)&&isSHA(m.feature_extractor.sha256)&&
    integer(m.feature_extractor.sample_rate,8000,192000)&&integer(m.feature_extractor.frame_hop_cs,1,100),"extractor_schema");
  ensure(exact(m.license,["status","receipt_sha256"])&&m.license.status==="synthetic_only"&&isSHA(m.license.receipt_sha256),"license_schema");
  ensure(exact(m.evaluation,["status","receipt_sha256","comparator_digest"])&&m.evaluation.status==="synthetic_only"&&
    isSHA(m.evaluation.receipt_sha256)&&isSHA(m.evaluation.comparator_digest),"evaluation_schema");
  ensure(Array.isArray(m.components)&&m.components.length===roleNames[m.kind].length&&m.components.length<=LIMITS.components,"component_inventory");
  const roles=new Set(),names=new Set();let total=0;
  for(const c of m.components){
    ensure(exact(c,["path","role","bytes","sha256"])&&fileName(c.path)&&roleNames[m.kind].includes(c.role)&&
      integer(c.bytes,1,LIMITS.componentBytes)&&isSHA(c.sha256),"component_schema");
    ensure(!names.has(c.path)&&!roles.has(c.role),"component_duplicate");
    roles.add(c.role);names.add(c.path);total+=c.bytes;
  }
  ensure(total<=LIMITS.packageBytes&&roles.size===roleNames[m.kind].length,"component_inventory");
  const get=role=>m.components.find(c=>c.role===role).sha256;
  ensure(get("tokenizer")===m.tokenizer.sha256&&get("feature_extractor")===m.feature_extractor.sha256&&
    get("license_receipt")===m.license.receipt_sha256&&get("evaluation_receipt")===m.evaluation.receipt_sha256,"receipt_binding");
  ensure(exact(m.storage,["installed_bytes","staging_bytes","rollback_bytes"])&&m.storage.installed_bytes===total&&
    integer(m.storage.staging_bytes,total,LIMITS.packageBytes)&&integer(m.storage.rollback_bytes,total,LIMITS.packageBytes),"storage_schema");
  return m;
}
function validateChannel(c,expected){
  ensure(exact(c,["schema_version","scope","channel","package_digest","sequence","approved","approval_receipt_sha256"])&&
    c.schema_version===1&&c.scope==="synthetic_fixture"&&["candidate","stable"].includes(c.channel)&&isSHA(c.package_digest)&&
    integer(c.sequence,1,LIMITS.sequence)&&typeof c.approved==="boolean","channel_schema");
  ensure(c.channel===expected,"unapproved_channel");
  ensure(c.channel==="stable"?c.approved===true&&isSHA(c.approval_receipt_sha256):c.approved===false&&c.approval_receipt_sha256===null,"unapproved_channel");
  return c;
}
function verifySignature(bytes,sigBytes,role){
  const sig=parseCanonical(sigBytes);
  ensure(exact(sig,["algorithm","key_id","signature"])&&sig.algorithm==="ed25519"&&sig.key_id===TRUST[role].key_id&&
    typeof sig.signature==="string"&&/^[A-Za-z0-9+/]{86}==$/.test(sig.signature),"signature_schema");
  const binary=Buffer.from(sig.signature,"base64");
  ensure(binary.length===64&&binary.toString("base64")===sig.signature,"signature_schema");
  let ok=false;
  try{ok=crypto.verify(null,bytes,TRUST[role].public_key_pem,binary)}catch{/* fail closed */}
  ensure(ok,"invalid_signature");
}
function versionCompare(a,b){
  const av=a.split(".").map(Number),bv=b.split(".").map(Number);
  for(let i=0;i<3;i++)if(av[i]!==bv[i])return Math.sign(av[i]-bv[i]);return 0;
}
function checkCompatibility(m,c){
  ensure(exact(c,["model_family","parent_digest","tokenizer","feature_extractor","studio_version"])&&isID(c.model_family)&&
    (c.parent_digest===null||isSHA(c.parent_digest))&&isVersion(c.studio_version),"compatibility_schema");
  ensure(c.model_family===m.model_family,"incompatible_family");
  ensure(c.parent_digest===m.parent_digest,"incompatible_parent");
  ensure(canonical(c.tokenizer)===canonical(m.tokenizer),"incompatible_tokenizer");
  ensure(canonical(c.feature_extractor)===canonical(m.feature_extractor),"incompatible_extractor");
  ensure(versionCompare(c.studio_version,m.minimum_studio_version)>=0,"incompatible_studio");
}
function policyCheck(policy,channel,digest){
  ensure(exact(policy,["revoked_package_digests","minimum_sequence"])&&Array.isArray(policy.revoked_package_digests)&&
    policy.revoked_package_digests.length<=LIMITS.policyIds&&policy.revoked_package_digests.every(isSHA)&&
    exact(policy.minimum_sequence,["candidate","stable"])&&Object.values(policy.minimum_sequence).every(n=>integer(n,0,LIMITS.sequence)),"policy_schema");
  ensure(!policy.revoked_package_digests.includes(digest),"revoked_package");
  ensure(channel.sequence>=policy.minimum_sequence[channel.channel],"stale_channel");
}
function registryCheck(registry,key,digest){
  ensure(registry&&Object.getPrototypeOf(registry)===Object.prototype&&Object.keys(registry).length<=LIMITS.registryVersions,"registry_schema");
  for(const [k,v] of Object.entries(registry)){
    const a=k.split("/");ensure(a.length===3&&isID(a[0])&&own(roleNames,a[1])&&isVersion(a[2])&&isSHA(v),"registry_schema");
  }
  ensure(!own(registry,key)||registry[key]===digest,"version_reuse");
  ensure(own(registry,key)||Object.keys(registry).length<LIMITS.registryVersions,"registry_full");
}
const equalPath=(a,b)=>process.platform==="win32"?a.toLowerCase()===b.toLowerCase():a===b;
function inside(base,child){
  const rel=path.relative(base,child);return !!rel&&!rel.startsWith(".."+path.sep)&&rel!==".."&&!path.isAbsolute(rel);
}
function lstat(target){try{return fs.lstatSync(target,{bigint:true})}catch{fail("missing_component")}}
function sameIdentity(a,b){return a.dev===b.dev&&a.ino===b.ino&&a.size===b.size&&a.mtimeNs===b.mtimeNs&&a.ctimeNs===b.ctimeNs}
function exactReal(target){try{return equalPath(fs.realpathSync.native(target),target)}catch{return false}}
function safeDirectory(target){
  const st=lstat(target);ensure(st.isDirectory()&&!st.isSymbolicLink()&&exactReal(target),"unsafe_path");return st;
}
function rootPath(root,workspace){
  ensure(typeof root==="string"&&typeof workspace==="string","unsafe_path");
  const base=path.resolve(workspace),resolved=path.resolve(root);
  safeDirectory(base);ensure(inside(base,resolved),"unsafe_path");
  let cur=base;for(const segment of path.relative(base,resolved).split(path.sep)){cur=path.join(cur,segment);safeDirectory(cur)}
  return resolved;
}
function safeFile(target,expectedBytes,max,readMetadata){
  const before=lstat(target);
  ensure(before.isFile()&&!before.isSymbolicLink()&&before.nlink===1n&&exactReal(target),"unsafe_path");
  ensure(before.size>0&&before.size<=BigInt(max)&&(expectedBytes===null||before.size===BigInt(expectedBytes)),"component_size");
  const flags=fs.constants.O_RDONLY|(fs.constants.O_NOFOLLOW||0);
  let fd;try{fd=fs.openSync(target,flags)}catch{fail("unsafe_path")}
  try{
    const opened=fs.fstatSync(fd,{bigint:true});
    ensure(sameIdentity(before,opened)&&opened.nlink===1n,"component_changed");
    const digest=crypto.createHash("sha256"),chunks=[],buf=Buffer.allocUnsafe(1024*1024);let read=0;
    for(;;){
      const n=fs.readSync(fd,buf,0,buf.length,null);if(!n)break;read+=n;
      ensure(read<=max&&read<=Number(before.size),"component_changed");
      const chunk=buf.subarray(0,n);digest.update(chunk);if(readMetadata)chunks.push(Buffer.from(chunk));
    }
    ensure(BigInt(read)===before.size&&sameIdentity(before,fs.fstatSync(fd,{bigint:true}))&&sameIdentity(before,lstat(target))&&exactReal(target),"component_changed");
    return readMetadata?Buffer.concat(chunks):digest.digest("hex");
  }finally{fs.closeSync(fd)}
}
function listNames(folder,cap){
  let handle;const names=[];
  try{handle=fs.opendirSync(folder);for(;;){const entry=handle.readSync();if(!entry)break;
    if(names.length>=cap)fail("package_inventory");names.push(entry.name)}return names.sort()}
  finally{handle?.closeSync()}
}
function inventory(root,m){
  const want=["channel.json","channel.sig.json","components","manifest.json","manifest.sig.json"].sort();
  ensure(listNames(root,want.length).join("\0")===want.join("\0"),"package_inventory");
  const dir=path.join(root,"components");safeDirectory(dir);
  const expected=m.components.map(c=>c.path.split("/")[1]).sort();
  ensure(listNames(dir,expected.length).join("\0")===expected.join("\0"),"component_inventory");
}
function verifyInternal(root,{workspaceRoot,compatibility,expectedChannel="stable",policy,versionRegistry}){
  ensure(["stable","candidate"].includes(expectedChannel),"unapproved_channel");
  const dir=rootPath(root,workspaceRoot);
  const metadata=n=>safeFile(path.join(dir,n),null,LIMITS.metadata,true);
  const manifestBytes=metadata("manifest.json"),m=validateManifest(parseCanonical(manifestBytes));
  const manifestSig=metadata("manifest.sig.json");verifySignature(manifestBytes,manifestSig,"package");
  const digest=hash(manifestBytes),channelBytes=metadata("channel.json"),channel=validateChannel(parseCanonical(channelBytes),expectedChannel);
  const channelSig=metadata("channel.sig.json");verifySignature(channelBytes,channelSig,channel.channel);
  ensure(channel.package_digest===digest,"channel_binding");
  checkCompatibility(m,compatibility);policyCheck(policy,channel,digest);
  const key=m.model_family+"/"+m.kind+"/"+m.package_version;
  registryCheck(versionRegistry,key,digest);
  inventory(dir,m);
  for(const c of m.components)ensure(safeFile(path.join(dir,...c.path.split("/")),c.bytes,LIMITS.componentBytes,false)===c.sha256,"component_digest");
  // Repeat root/inventory checks against structural substitutions. Installation
  // must copy verified bytes to an isolated staging directory then reverify.
  rootPath(dir,workspaceRoot);inventory(dir,m);
  for(const [name,bytes] of [["manifest.json",manifestBytes],["channel.json",channelBytes],["manifest.sig.json",manifestSig],["channel.sig.json",channelSig]])
    ensure(metadata(name).equals(bytes),"component_changed");
  return Object.freeze({schema_version:1,scope:"synthetic_fixture",verification:"verified",production_eligible:false,
    package_id:"sha256:"+digest,manifest_digest:digest,model_family:m.model_family,package_version:m.package_version,kind:m.kind,parent_digest:m.parent_digest,
    channel:channel.channel,channel_sequence:channel.sequence,approved_synthetic:channel.approved,license_status:m.license.status,evaluation_status:m.evaluation.status,
    evaluation_receipt_sha256:m.evaluation.receipt_sha256,version_binding:Object.freeze({key,digest}),
    storage:Object.freeze({...m.storage,required_free_bytes:m.storage.installed_bytes+m.storage.staging_bytes+m.storage.rollback_bytes}),
    components:m.components.length});
}
function verifyPackage(root,options){
  try{return verifyInternal(root,options)}
  catch(error){if(error?.name==="PackageVerificationError")throw error;fail("verification_io")}
}
module.exports=Object.freeze({LIMITS,encode,parseCanonical,validateManifest,verifyPackage});