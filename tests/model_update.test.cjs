"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
const U=require("../aegisub_ai/model_packages/update_controller.cjs"),G=require("../aegisub_ai/model_packages/regression_gate.js"),
  M=require("../aegisub_ai/model_packages/update_mock_receipts.js");
const workspace=path.resolve(__dirname,".."),output=path.join(workspace,"outputs");
fs.mkdirSync(output,{recursive:true});
function harness(t,{freeBytes=null}={}){
  const root=path.join(output,"synthetic-model-update-test-"+crypto.randomUUID().replaceAll("-",""));
  U.createInstallation(workspace,root);t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const open=(opts={})=>new U.Installation({workspaceRoot:workspace,root,freeBytes,...opts});
  const installation=open(),registry=new U.MockRegistry(),receipt=M.fixture(U.expectedFor(installation,registry));
  const protectedFiles={"timeline.json":"synthetic edited timeline","original.json":"synthetic immutable AI result","feedback-receipts.json":"synthetic confirmed-local receipts",
    "personal-profile.json":"synthetic local preference","training-reference.json":"synthetic retained reference"};
  for(const [name,contents] of Object.entries(protectedFiles))fs.writeFileSync(path.join(root,"protected",name),contents);
  const intact=()=>{for(const [name,contents] of Object.entries(protectedFiles))assert.equal(fs.readFileSync(path.join(root,"protected",name),"utf8"),contents)};
  const check=(r=registry,rec=receipt)=>installation.check(r,rec,{explicit:true});
  function stage(fault=null){const c=check();assert.equal(c.can_stage,true,c.reason);const s=installation.stage(registry,receipt,c,{explicit:true,fault});return {c,s}}
  return {root,open,installation,registry,receipt,check,stage,intact};
}
const throws=(fn,code)=>assert.throws(fn,e=>e.code===code,code);
test("exact CL12 gates: improved, identical, regressed, stale, incomplete, denied guard/withdrawal",t=>{
  const h=harness(t),expected=U.expectedFor(h.installation,h.registry);
  for(const [kind,reason] of [
    ["identical","nonregression_meaningful_or_workload_failed"],["regressed","nonregression_meaningful_or_workload_failed"],
    ["stale_parent","stale_parent"],["incomplete","evaluation_incomplete"],["guard_failed","task_guard_missing_or_failed"],
    ["reference_mismatch","evaluation_binding_mismatch"],["replay_mismatch","older_skill_missing"],["withdrawn","proposal_incomplete_or_unapproved"],["old_skill_regression","older_skill_regression"],
    ["zero_denominator","undefined_denominator"],["fixed_lines_changed","fixed_line_count_changed"],
    ["exact_float_disagreement","exact_legacy_disagreement"]]){
    const r=G.evaluate(M.fixture(expected,kind),expected);assert.equal(r.status,"blocked",kind);assert.equal(r.reason,reason,kind);
    assert.equal(r.production_eligible,false);assert.equal(r.eligible_for_synthetic_confirmation,false);
    const checked=h.check(h.registry,M.fixture(expected,kind));assert.equal(checked.can_stage,false,kind);
  }
  const pass=G.evaluate(h.receipt,expected);assert.equal(pass.status,"synthetic_review_only");assert.equal(pass.production_eligible,false);
  assert.ok(pass.stable.pass&&pass.control.pass&&pass.older_skill.pass);assert.equal(h.registry.transfers,0);
});
test("own predicted-line and unchecked denominators; absolute workload cannot hide behind better rate",t=>{
  const h=harness(t),expected=U.expectedFor(h.installation,h.registry);
  const drift=G.evaluate(M.fixture(expected,"absolute_review_drift"),expected);
  assert.equal(drift.stable.metrics.check_pct.before.denominator,100);assert.equal(drift.stable.metrics.check_pct.after.denominator,120);
  assert.equal(drift.stable.gates.check_nonregression,true);assert.equal(drift.stable.workload.absolute_check,false);
  assert.equal(drift.stable.workload.review_units,false);assert.equal(drift.eligible_for_synthetic_confirmation,false);
  const unchecked=G.evaluate(M.fixture(expected,"unchecked_rate_drift"),expected);
  assert.equal(unchecked.stable.metrics.unchecked_miss_pct.before.denominator,400);
  assert.equal(unchecked.stable.metrics.unchecked_miss_pct.after.denominator,300);
  assert.equal(unchecked.stable.metrics.unchecked_miss_pct.numerator_change,-1);
  assert.equal(unchecked.stable.gates.unchecked_rate_nonregression,false);
  assert.equal(unchecked.eligible_for_synthetic_confirmation,false);
  const missing=G.evaluate(null,expected);assert.equal(missing.reason,"missing_receipt");assert.equal(h.check(h.registry,null).reason,"missing_receipt");
});
test("opening/status and ordinary jobs do not check or download; offline explicit check leaves active intact",t=>{
  const h=harness(t);assert.equal(h.installation.status().current.version,U.LEGACY_VERSION);
  h.open();assert.equal(h.registry.checks,0);assert.equal(h.registry.transfers,0);
  assert.ok(!fs.readFileSync(path.join(workspace,"frontend","index.html"),"utf8").includes("update_demo.js"));
  const no=h.installation.check(h.registry,h.receipt);assert.equal(no.reason,"explicit_check_required");assert.equal(h.registry.checks,0);
  const pin=h.installation.pin("synthetic-job-one");assert.equal(pin.digest,U.LEGACY);h.installation.unpin(pin.job);
  const checked=h.check();h.registry.offline=true;throws(()=>h.installation.stage(h.registry,h.receipt,checked,{explicit:true}),"offline");
  assert.equal(h.check().status,"offline");assert.equal(h.registry.transfers,0);
  assert.equal(h.installation.status().current.digest,U.LEGACY);h.intact();
});
test("preflight disk budget, manifest compatibility and channel policy block without transfer",t=>{
  const h=harness(t,{freeBytes:100});
  assert.equal(h.check().reason,"insufficient_space");assert.equal(h.registry.transfers,0);
  const h2=harness(t),candidate=new U.MockRegistry({channel:"candidate"});
  assert.equal(h2.check(candidate,M.fixture(U.expectedFor(h2.installation,candidate))).reason,"unapproved_or_unbound_channel");
  h2.registry.fixture.manifest.minimum_studio_version="9.0.0";
  // Rebinding a modified manifest to its channel without a signature cannot
  // make it trusted; precheck catches minimum-version incompatibility.
  const V=require("../aegisub_ai/model_packages/verify.cjs");
  h2.registry.fixture.channels.stable.record.package_digest=crypto.createHash("sha256").update(V.encode(h2.registry.fixture.manifest)).digest("hex");
  const incompatible=h2.check(h2.registry,M.fixture(U.expectedFor(h2.installation,h2.registry)));
  assert.equal(incompatible.reason,"incompatible_studio");assert.equal(h2.registry.transfers,0);
  h.intact();h2.intact();
});
test("bad transfer and cancellation discard only owned stage; interrupted transfer recovered offline",t=>{
  for(const fault of ["bad_transfer","cancel_transfer","health_stage"]){
    const h=harness(t),{s}=h.stage(fault);assert.equal(s.status,"blocked");
    assert.equal(h.installation.status().current.digest,U.LEGACY);assert.equal(h.installation.status().usage.staging_bytes,0);
    assert.equal(h.installation.read().transfer,null);h.intact();
  }
  const h=harness(t),{s}=h.stage("crash_stage");assert.equal(s.status,"interrupted");
  assert.ok(h.installation.status().usage.staging_bytes>0);assert.equal(h.installation.status().interrupted_transfer,true);
  h.registry.offline=true;const reopened=h.open();assert.equal(reopened.status().current.digest,U.LEGACY);
  const recovered=reopened.recover({confirmed:true});assert.equal(recovered.status,"recovered");
  assert.equal(reopened.status().usage.staging_bytes,0);assert.equal(h.registry.transfers,1);h.intact();
});
test("invalid signature and altered bytes never stage or activate",t=>{
  const h=harness(t),wrong=new U.MockRegistry({channel:"wrong_signer"}),rec=M.fixture(U.expectedFor(h.installation,wrong)),c=h.check(wrong,rec);
  assert.equal(c.can_stage,true);const refusal=h.installation.stage(wrong,rec,c,{explicit:true});
  assert.equal(refusal.status,"blocked");assert.equal(refusal.reason,"signature_schema");
  const h2=harness(t);const file=Object.keys(h2.registry.fixture.files)[0],value=h2.registry.fixture.files[file];
  h2.registry.fixture.files[file]=(value[0]==="A"?"B":"A")+value.slice(1);
  const s=h2.stage().s;assert.equal(s.status,"blocked");assert.equal(s.reason,"component_digest");
  assert.equal(h2.installation.status().current.digest,U.LEGACY);assert.equal(h2.installation.read().staged,null);
  h.intact();h2.intact();
});
test("verified stage does not switch pointer; pin blocks concurrent activation; explicit activation and offline rollback",t=>{
  const h=harness(t),before=h.installation.status().usage;
  const pin=h.installation.pin("synthetic-job-active"),{c,s}=h.stage();
  assert.equal(s.status,"staged");assert.equal(s.receipt.production_eligible,false);assert.equal(h.installation.status().current.digest,U.LEGACY);
  assert.equal(h.installation.status().usage.retained_version_bytes,2574);assert.equal(before.active_bytes,23);
  throws(()=>h.installation.activate(h.receipt,{planDigest:c.plan_digest}),"explicit_activation_required");
  throws(()=>h.open().activate(h.receipt,{confirmed:true,planDigest:c.plan_digest}),"active_jobs_pinned");
  assert.equal(h.open().read().job_pins[pin.job],U.LEGACY);h.installation.unpin(pin.job);
  const a=h.installation.activate(h.receipt,{confirmed:true,planDigest:c.plan_digest});
  assert.equal(a.status,"activated");assert.equal(h.installation.status().current.version,"5.0.1");
  const next=h.open(),job=next.pin("synthetic-job-next");assert.equal(job.version,"5.0.1");
  throws(()=>next.rollback({confirmed:true}),"active_jobs_or_recovery");next.unpin(job.job);
  h.registry.offline=true;assert.equal(next.rollback({confirmed:true}).active,U.LEGACY);
  assert.equal(next.status().usage.retained_version_bytes,2574);assert.equal(h.registry.transfers,1);h.intact();
});
test("health failure after staging or after pointer and interrupted startup recover known good offline",t=>{
  const h=harness(t),{c}=h.stage();
  const a=h.installation.activate(h.receipt,{confirmed:true,planDigest:c.plan_digest,fault:"health_before"});
  assert.equal(a.status,"blocked");assert.equal(h.installation.status().current.digest,U.LEGACY);
  const b=h.installation.activate(h.receipt,{confirmed:true,planDigest:c.plan_digest,fault:"health_after"});
  assert.equal(b.status,"rolled_back");assert.equal(b.reason,"startup_health_failed");
  assert.equal(h.installation.status().current.digest,U.LEGACY);assert.equal(h.installation.status().pending_health,false);h.intact();
  const h2=harness(t),p=h2.stage().c;
  const crash=h2.installation.activate(h2.receipt,{confirmed:true,planDigest:p.plan_digest,fault:"crash_after_pointer"});
  assert.equal(crash.status,"interrupted");assert.equal(h2.open().status().pending_health,true);
  throws(()=>h2.open().pin("synthetic-job-blocked"),"health_pending");
  h2.registry.offline=true;const recovered=h2.open().recover({confirmed:true});
  assert.equal(recovered.status,"rolled_back");assert.equal(recovered.active,U.LEGACY);
  assert.equal(h2.open().status().current.digest,U.LEGACY);assert.equal(h2.registry.transfers,1);h2.intact();
});
test("stale confirmation, stage tamper, changed receipt and disk loss cannot switch active pointer",t=>{
  const h=harness(t),{c,s}=h.stage();
  throws(()=>h.installation.activate(h.receipt,{confirmed:true,planDigest:"0".repeat(64)}),"stale_confirmation");
  const withdrawn=structuredClone(h.receipt);withdrawn.proposal.consent_current=false;
  throws(()=>h.installation.activate(withdrawn,{confirmed:true,planDigest:c.plan_digest}),"stale_confirmation");
  throws(()=>h.open({freeBytes:10}).activate(h.receipt,{confirmed:true,planDigest:c.plan_digest}),"insufficient_space_before_activation");
  const manifest=path.join(h.root,"versions",s.receipt.manifest_digest,"components","adapter.fixture"),bytes=fs.readFileSync(manifest);
  bytes[0]^=1;fs.writeFileSync(manifest,bytes);
  throws(()=>h.installation.activate(h.receipt,{confirmed:true,planDigest:c.plan_digest}),"component_digest");
  assert.equal(h.installation.status().current.digest,U.LEGACY);h.intact();
});
test("durable immutable version ledger/high water survives cancel and rollback; no automatic cleanup",t=>{
  const h=harness(t),{c,s}=h.stage();h.installation.cancel({confirmed:true});
  assert.equal(h.installation.status().staged,null);assert.ok(fs.existsSync(path.join(h.root,"versions",s.receipt.manifest_digest)));
  assert.equal(h.installation.read().version_registry[s.receipt.version_binding.key],s.receipt.manifest_digest);
  const other=new U.MockRegistry({variant:"alternate"}),r=M.fixture(U.expectedFor(h.installation,other));
  assert.equal(h.check(other,r).reason,"stale_or_conflicting_channel");
  const restored=h.stage().c;h.installation.activate(h.receipt,{confirmed:true,planDigest:restored.plan_digest});
  h.installation.rollback({confirmed:true});
  assert.equal(h.open().read().channel_high_water.sequence,7);assert.equal(h.open().status().usage.automatic_reclaim_bytes,0);
  assert.equal(h.open().status().usage.protected_usage,"not_scanned");h.intact();
});
test("revoked known-good target blocks rollback rather than resetting trust; recover does not guess",t=>{
  const h=harness(t),{c}=h.stage();h.installation.activate(h.receipt,{confirmed:true,planDigest:c.plan_digest});
  const active=h.installation.status().current.digest;h.installation.setRevoked(U.LEGACY,{confirmed:true});
  throws(()=>h.installation.rollback({confirmed:true}),"revoked_or_unknown_version");
  assert.equal(h.installation.status().current.digest,active);h.intact();
});
test("lock refuses second writer, explicit recovery cannot break a live lock, non-disposable paths rejected",t=>{
  const h=harness(t),V=require("../aegisub_ai/model_packages/verify.cjs"),lock=path.join(h.root,"update.lock");
  fs.writeFileSync(lock,V.encode({scope:"synthetic_fixture",installation_id:h.installation.read().installation_id,pid:process.pid}));
  throws(()=>h.open().pin("synthetic-job-live"),"installation_busy");
  throws(()=>h.open().recover({confirmed:true,clearDeadLock:true}),"lock_owner_alive_or_unknown");
  fs.unlinkSync(lock);assert.equal(h.open().status().current.digest,U.LEGACY);
  throws(()=>U.createInstallation(workspace,path.join(output,"not-disposable")),"disposable_root_required");h.intact();
});
test("WL20 missing staged package blocks activation and preserves previous identity and history",t=>{
  const h=harness(t),{c,s}=h.stage();
  const component=path.join(h.root,"versions",s.receipt.manifest_digest,"components","adapter.fixture");
  fs.unlinkSync(component);
  assert.throws(()=>h.installation.activate(h.receipt,{confirmed:true,planDigest:c.plan_digest}));
  assert.equal(h.open().status().current.digest,U.LEGACY);h.intact();
});
