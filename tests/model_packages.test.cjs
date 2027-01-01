"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
const V=require("../aegisub_ai/model_packages/verify.cjs"),F=require("../examples/model_packages/v1-synthetic.json");
const workspace=path.resolve(__dirname,".."),scratch=path.join(workspace,"outputs","model-package-tests");
fs.mkdirSync(scratch,{recursive:true});
function packageDir(t,fixture=F.base,channel="stable"){
  const root=fs.mkdtempSync(path.join(scratch,"synthetic-"));t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  fs.mkdirSync(path.join(root,"components"));
  for(const [name,content] of Object.entries(fixture.files))fs.writeFileSync(path.join(root,...name.split("/")),content,"utf8");
  const put=(name,x)=>fs.writeFileSync(path.join(root,name),V.encode(x));
  put("manifest.json",fixture.manifest);put("manifest.sig.json",fixture.manifest_signature);
  put("channel.json",fixture.channels[channel].record);put("channel.sig.json",fixture.channels[channel].signature);
  return {root,put};
}
const defaults=()=>({workspaceRoot:workspace,compatibility:structuredClone(F.compatibility),policy:structuredClone(F.policy),versionRegistry:{}});
const throws=(fn,code)=>assert.throws(fn,e=>e.name==="PackageVerificationError"&&e.code===code,code);
test("offline pinned Ed25519 verifies stable fixture, gives fail-closed nonproduction receipt and budgets",t=>{
  const {root}=packageDir(t),opts=defaults();
  const before=fs.readFileSync(path.join(root,"manifest.json")),r=V.verifyPackage(root,opts);
  assert.equal(r.verification,"verified");assert.equal(r.production_eligible,false);assert.equal(r.scope,"synthetic_fixture");
  assert.equal(r.channel,"stable");assert.equal(r.approved_synthetic,true);assert.equal(r.components,5);
  assert.equal(r.manifest_digest,crypto.createHash("sha256").update(before).digest("hex"));
  assert.equal(r.package_id,"sha256:"+r.manifest_digest);assert.equal(r.storage.installed_bytes,262);
  assert.equal(r.storage.required_free_bytes,786);assert.deepEqual(opts.versionRegistry,{});
  assert.deepEqual(fs.readFileSync(path.join(root,"manifest.json")),before);
  assert.throws(()=>r.production_eligible=true,TypeError);
});
test("candidate is private/nonstable; same immutable manifest can later have an approved stable pointer",t=>{
  const candidate=packageDir(t,F.base,"candidate"),stable=packageDir(t);
  throws(()=>V.verifyPackage(candidate.root,defaults()),"unapproved_channel");
  const c=V.verifyPackage(candidate.root,{...defaults(),expectedChannel:"candidate"});
  assert.equal(c.approved_synthetic,false);assert.equal(c.production_eligible,false);
  const s=V.verifyPackage(stable.root,{...defaults(),versionRegistry:{[c.version_binding.key]:c.version_binding.digest}});
  assert.equal(s.package_id,c.package_id);assert.equal(s.channel,"stable");
});
test("reject signed unapproved stable, wrong role, channel digest mismatch and unrecognized channel",t=>{
  throws(()=>V.verifyPackage(packageDir(t,F.base,"unapproved").root,defaults()),"unapproved_channel");
  throws(()=>V.verifyPackage(packageDir(t,F.base,"wrong_signer").root,defaults()),"signature_schema");
  throws(()=>V.verifyPackage(packageDir(t,F.base,"wrong_binding").root,defaults()),"channel_binding");
  throws(()=>V.verifyPackage(packageDir(t).root,{...defaults(),expectedChannel:"public"}),"unapproved_channel");
});
test("incompatible family, parent, tokenizer, extractor, and minimum Studio version are refused",t=>{
  const {root}=packageDir(t);
  for(const [k,v,code] of [
    ["model_family","wrong-family","incompatible_family"],["parent_digest","f".repeat(64),"incompatible_parent"],
    ["tokenizer",{...F.compatibility.tokenizer,sha256:"a".repeat(64)},"incompatible_tokenizer"],
    ["feature_extractor",{...F.compatibility.feature_extractor,frame_hop_cs:3},"incompatible_extractor"],
    ["studio_version","1.1.99","incompatible_studio"]]){
    const o=defaults();o.compatibility[k]=v;throws(()=>V.verifyPackage(root,o),code);
  }
});
test("valid signature cannot bypass immutable version registry, revocation or sequence policy",t=>{
  const first=V.verifyPackage(packageDir(t).root,defaults()),next=packageDir(t,F.alternate);
  const independent=V.verifyPackage(next.root,defaults());assert.notEqual(first.manifest_digest,independent.manifest_digest);
  const opts={...defaults(),versionRegistry:{[first.version_binding.key]:first.version_binding.digest}};
  throws(()=>V.verifyPackage(next.root,opts),"version_reuse");
  assert.equal(V.verifyPackage(packageDir(t).root,opts).package_id,first.package_id);
  const p=defaults();p.policy.revoked_package_digests.push(first.manifest_digest);
  throws(()=>V.verifyPackage(packageDir(t).root,p),"revoked_package");
  const q=defaults();q.policy.minimum_sequence.stable=8;throws(()=>V.verifyPackage(packageDir(t).root,q),"stale_channel");
});
test("invalid signature or changed signed metadata fails; no trust-root override through package",t=>{
  const broken=packageDir(t),sig=structuredClone(F.base.manifest_signature);sig.signature=(sig.signature[0]==="A"?"B":"A")+sig.signature.slice(1);
  broken.put("manifest.sig.json",sig);throws(()=>V.verifyPackage(broken.root,defaults()),"invalid_signature");
  const metadata=packageDir(t),m=structuredClone(F.base.manifest);m.minimum_studio_version="1.2.1";metadata.put("manifest.json",m);
  throws(()=>V.verifyPackage(metadata.root,defaults()),"invalid_signature");
  const wrong=packageDir(t),c=structuredClone(F.base.channels.stable.signature);c.signature=(c.signature[0]==="A"?"B":"A")+c.signature.slice(1);
  wrong.put("channel.sig.json",c);throws(()=>V.verifyPackage(wrong.root,defaults()),"invalid_signature");
  const key=packageDir(t),unsupported=structuredClone(F.base.manifest_signature);unsupported.key_id="self-signed";key.put("manifest.sig.json",unsupported);
  throws(()=>V.verifyPackage(key.root,defaults()),"signature_schema");
});
test("modified, truncated, missing and unexpected component bytes fail closed",t=>{
  const file=F.base.manifest.components[0].path;
  const x=packageDir(t),original=fs.readFileSync(path.join(x.root,file));original[0]^=1;fs.writeFileSync(path.join(x.root,file),original);
  throws(()=>V.verifyPackage(x.root,defaults()),"component_digest");
  const short=packageDir(t);fs.writeFileSync(path.join(short.root,file),"x");throws(()=>V.verifyPackage(short.root,defaults()),"component_size");
  const missing=packageDir(t);fs.unlinkSync(path.join(missing.root,file));throws(()=>V.verifyPackage(missing.root,defaults()),"component_inventory");
  const extra=packageDir(t);fs.writeFileSync(path.join(extra.root,"components","extra.fixture"),"extra");
  throws(()=>V.verifyPackage(extra.root,defaults()),"package_inventory");
  const rootExtra=packageDir(t);fs.writeFileSync(path.join(rootExtra.root,"extra.fixture"),"extra");throws(()=>V.verifyPackage(rootExtra.root,defaults()),"package_inventory");
});
test("strict schema rejects path traversal, absolute/device/ADS/case variants and duplicate role",t=>{
  for(const bad of ["../adapter.fixture","components/../adapter.fixture","/components/adapter.fixture","C:/adapter.fixture",
    "components\\adapter.fixture","components/adapter.fixture:stream","components/con.fixture","components/Adapter.fixture","components/sub/adapter.fixture"]){
    const p=packageDir(t),m=structuredClone(F.base.manifest);m.components[0].path=bad;p.put("manifest.json",m);
    throws(()=>V.verifyPackage(p.root,defaults()),"component_schema");
  }
  const d=packageDir(t),m=structuredClone(F.base.manifest);m.components[1].role=m.components[0].role;d.put("manifest.json",m);
  throws(()=>V.verifyPackage(d.root,defaults()),"component_duplicate");
});
test("guard directory containment, hard links and directory junctions/symlinks",t=>{
  throws(()=>V.verifyPackage(workspace,defaults()),"unsafe_path");
  const p=packageDir(t),name=F.base.manifest.components[0].path,other=path.join(scratch,path.basename(p.root)+"-external.fixture");
  t.after(()=>fs.rmSync(other,{force:true}));fs.writeFileSync(other,F.base.files[name]);fs.unlinkSync(path.join(p.root,name));fs.linkSync(other,path.join(p.root,name));
  throws(()=>V.verifyPackage(p.root,defaults()),"unsafe_path");
  const linked=packageDir(t),dest=path.join(scratch,path.basename(linked.root)+"-junction");
  t.after(()=>fs.rmSync(dest,{recursive:true,force:true}));fs.symlinkSync(linked.root,dest,process.platform==="win32"?"junction":"dir");
  throws(()=>V.verifyPackage(dest,defaults()),"unsafe_path");
});
test("reject extra fields, non-synthetic license/eval, bad receipts/storage, incomplete component inventory",t=>{
  const baseModel=structuredClone(F.base.manifest);baseModel.kind="model";baseModel.parent_digest=null;baseModel.components[0].role="model";
  assert.equal(V.validateManifest(baseModel).kind,"model");
  const invalid=[
    [m=>{m.scope="production"},"manifest_schema"],[m=>{m.unknown=1},"manifest_schema"],
    [m=>{m.license.status="approved"},"license_schema"],[m=>{m.evaluation.status="passed"},"evaluation_schema"],
    [m=>{m.tokenizer.sha256="a".repeat(64)},"receipt_binding"],
    [m=>{m.storage.installed_bytes--},"storage_schema"],[m=>{m.storage.rollback_bytes=0},"storage_schema"],
    [m=>{m.components.pop()},"component_inventory"],[m=>{m.parent_digest=null},"manifest_parent"]];
  for(const [change,code] of invalid){const p=packageDir(t),m=structuredClone(F.base.manifest);change(m);p.put("manifest.json",m);throws(()=>V.verifyPackage(p.root,defaults()),code)}
});
test("canonical JSON rejects duplicate keys, noncanonical encodings, oversized metadata, invalid UTF-8",t=>{
  for(const [bytes,code] of [[Buffer.from('{"x":1,"x":1}'),"metadata_not_canonical"],[Buffer.from('{"x": 1}'),"metadata_not_canonical"],
    [Buffer.from('{"x":1.0}'),"metadata_not_canonical"],[Buffer.from([0xff,0xff]),"metadata_json"],
    [Buffer.alloc(V.LIMITS.metadata+1,0x61),"metadata_size"]])throws(()=>V.parseCanonical(bytes),code);
  const x=packageDir(t);fs.writeFileSync(path.join(x.root,"manifest.json"),JSON.stringify(F.base.manifest,null,2));
  throws(()=>V.verifyPackage(x.root,defaults()),"metadata_not_canonical");
});

test("bounded IPC produces receipt only on success, no path leakage or production eligibility on failure",t=>{
  const {spawnSync}=require("node:child_process"),{root}=packageDir(t);
  const req={package_root:root,workspace_root:workspace,compatibility:F.compatibility,expected_channel:"stable",policy:F.policy,version_registry:{}};
  const cli=path.join(workspace,"aegisub_ai","model_packages","verify_cli.cjs");
  const run=x=>spawnSync(process.execPath,[cli],{input:V.encode(x),encoding:"utf8",cwd:workspace});
  const ok=run(req);assert.equal(ok.status,0);assert.equal(JSON.parse(ok.stdout).production_eligible,false);
  const rejected=run({...req,compatibility:{...req.compatibility,parent_digest:"f".repeat(64)}});
  assert.equal(rejected.status,1);assert.deepEqual(JSON.parse(rejected.stdout),{schema_version:1,scope:"synthetic_fixture",verification:"rejected",production_eligible:false,code:"incompatible_parent"});
  assert.ok(!rejected.stdout.includes(root));assert.equal(rejected.stderr,"");
  assert.equal(run({...req,publisher_key:"no"}).status,1);
});