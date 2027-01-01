/* Explicit, in-memory source/saved comparison for Singing V5. No feedback storage or transport. */
(function(root){
  "use strict";
  const contract=typeof module==="object"&&module.exports?require("./feedback_contract.js"):root.StudioFeedbackContract;
  const jobPattern=/^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$/;
  const shaPattern=/^[0-9a-f]{64}$/;
  const maxTime=3599999;
  class FeedbackSnapshotError extends Error {
    constructor(code){super(code);this.name="FeedbackSnapshotError";this.code=code}
  }
  const fail=code=>{throw new FeedbackSnapshotError(code)};
  const object=x=>!!x&&typeof x==="object"&&!Array.isArray(x);
  const goodId=x=>typeof x==="string"&&jobPattern.test(x);
  const validTime=x=>Number.isSafeInteger(x)&&x>=0&&x<=maxTime;
  const freeze=x=>{if(object(x)||Array.isArray(x)){Object.values(x).forEach(freeze);Object.freeze(x)}return x};
  function projectRows(result){
    if(!object(result)||!Array.isArray(result.lines)||!result.lines.length)fail("invalid_timeline");
    const lines=[],statuses=[];
    for(const row of result.lines){
      if(!object(row)||!validTime(row.start)||!validTime(row.end)||row.end<=row.start||
         typeof row.text!=="string"||!row.text.trim())fail("invalid_timeline");
      const words=row.words??[];
      if(!Array.isArray(words)||words.some(w=>!object(w)))fail("invalid_timeline");
      const units=[];
      if(!words.some(w=>w.plain)){
        let cursor=row.start;
        for(const w of words){
          if(!validTime(w.start)||!validTime(w.end)||w.start<cursor||w.end<=w.start||
             w.end>row.end||typeof w.text!=="string")fail("invalid_timeline");
          units.push({start_cs:w.start,end_cs:w.end,text:w.text,rest:!w.text.trim()});
          cursor=w.end;
        }
        if(units.length&&units.map(w=>w.text).join("").trim()!==row.text.trim())fail("invalid_timeline");
      }
      lines.push({start_cs:row.start,end_cs:row.end,text:row.text,units});
      const reasonCodes=Array.isArray(row.review_reasons)?row.review_reasons.filter(
        s=>typeof s==="string"&&/^[A-Z0-9_]{1,64}$/.test(s)).slice(0,32):[];
      statuses.push({status:row.review?"CHECK":row.edited?"EDITED":"OK",reason_codes:reasonCodes});
    }
    return {payload:{format:"studio-subtitle-v1",lines},statuses};
  }
  function jobBinding(job,original){
    if(!object(job)||!goodId(job.id)||job.status!=="succeeded"||
       !["subtitles","karaoke"].includes(job.kind)||!object(job.params))fail("invalid_source_job");
    if(!object(original)||original.manual_edited)fail("invalid_source");
    const p=job.params,rr=original.retry_revision;
    let parent=null,retryId=null;
    if(p.operation==="apply_retry"){
      parent=p.source_job_id;retryId=p.retry_job_id;
      if(!goodId(parent)||!goodId(retryId)||parent===job.id||retryId===job.id||parent===retryId||
         !object(rr)||rr.source_job_id!==parent||rr.retry_job_id!==retryId)fail("stale_retry");
    }else if(p.source_job_id!=null||p.retry_job_id!=null||rr!=null)fail("stale_retry");
    const track=Number.isSafeInteger(p.track)&&p.track>=0&&p.track<=255?p.track:null;
    return {job_id:job.id,retry_parent_job_id:parent,retry_job_id:retryId,audio_track:track};
  }
  function checkpointProjection(original){
    const c=original.checkpoints;
    if(!object(c)||!Object.keys(c).length)return null;
    const receipts=[];
    for(const name of Object.keys(c).sort()){
      const row=c[name];
      if(!/^[A-Za-z0-9_.-]{1,64}$/.test(name)||!object(row)||
         typeof row.id!=="string"||!row.id.trim()||Array.from(row.id).length>512||
         typeof row.sha256!=="string"||!shaPattern.test(row.sha256))return null;
      receipts.push({name,id:row.id,sha256:row.sha256});
    }
    return receipts;
  }
  function equal(a,b){return contract.canonicalJson(a)===contract.canonicalJson(b)}
  function statusOnly(rows){return rows.map(row=>row.status)}
  async function createSnapshot({job,original,saved}){
    if(!contract)fail("feedback_unavailable");
    if(!saved||saved.status!=="ready")fail(saved?.status==="missing"?"saved_revision_missing":"saved_revision_invalid");
    if(saved.job_id!==job?.id)fail("saved_job_mismatch");
    if(!["editor","imported","legacy"].includes(saved.origin))fail("saved_revision_invalid");
    const binding=jobBinding(job,original);
    const before=projectRows(original),after=projectRows({lines:saved.rows});
    let sourceDigest,editedDigest,modelReceipt=null,revision;
    try{
      sourceDigest=await contract.canonicalDigest(before.payload);
      editedDigest=await contract.canonicalDigest(after.payload);
      const model=checkpointProjection(original);
      if(model)modelReceipt=await contract.canonicalDigest(model);
      // The canonical source/edited revision digests exclude UI flags. The
      // separate review token includes those observations and exact job lineage.
      revision=await contract.canonicalDigest({binding,source_revision:sourceDigest,
        edited_revision:editedDigest,model_receipt:modelReceipt,source_status:before.statuses,
        edited_status:after.statuses,origin:saved.origin});
    }catch{fail("feedback_unavailable")}
    const reasons=["recording_family_unverified","decoder_unverified"];
    if(modelReceipt===null)reasons.push("model_receipt_missing");
    if(binding.audio_track===null)reasons.push("audio_track_unverified");
    if(saved.origin==="imported")reasons.push("imported_timeline");
    if(saved.origin==="legacy")reasons.push("legacy_saved_timeline");
    // No independent family/decoder verifier exists in this MVP. Never accept
    // purported caller-supplied receipts as verified or label them paired.
    const provenance={pairing:"unpaired",job_id:binding.job_id,
      retry_parent_job_id:binding.retry_parent_job_id,recording_family:null,
      audio_track:binding.audio_track,time_base:"cs",model_receipt:modelReceipt,
      decoder_receipt:null,source_revision:sourceDigest,edited_revision:editedDigest};
    return freeze({version:1,review_revision:revision,provenance,source:before.payload,
      edited:after.payload,source_status:before.statuses,edited_status:after.statuses,
      has_correction:sourceDigest!==editedDigest,
      has_status_changes:!equal(statusOnly(before.statuses),statusOnly(after.statuses)),
      unpaired_reasons:reasons});
  }
  function createReviewAdapter({readContext,readSaved,loadJob,loadOriginal}){
    let epoch=0,active=null;
    const listeners=new Set();
    function invalidate(reason="review_stale"){
      epoch++;const had=active!==null;active=null;
      if(had)for(const fn of listeners)try{fn(reason)}catch{/* UI observers must not interrupt editing. */}
    }
    function context(){
      const c=readContext();
      if(!c||c.busy)fail("editor_busy");
      if(!c.job||!goodId(c.job.id)||!c.original)fail("source_missing");
      return c;
    }
    const sameSaved=(a,b)=>a?.status==="ready"&&b?.status==="ready"&&
      a.key===b.key&&a.raw===b.raw;
    function ensureCurrent(initial,ticket,saved){
      if(ticket!==epoch)fail("review_stale");
      const current=context();
      if(current.job.id!==initial.job.id||current.sequence!==initial.sequence||
         current.original!==initial.original||current.edited!==initial.edited)fail("review_stale");
      if(!sameSaved(saved,readSaved(initial.job.id)))fail("saved_revision_changed");
    }
    async function collect(ticket){
      if(!contract)fail("feedback_unavailable");
      const initial=context(),id=initial.job.id;
      const saved=readSaved(id);
      if(saved?.status!=="ready")fail(saved?.status==="missing"?"saved_revision_missing":"saved_revision_invalid");
      // Compare the persisted revision to the timeline loaded in this tab,
      // independently of the currently visible AI/edited toggle. Other tab
      // writers require an explicit reopen rather than showing a stale view.
      const loaded=projectRows(initial.edited||initial.original);
      const persisted=projectRows({lines:saved.rows});
      if(!equal(loaded.payload,persisted.payload)||
         !equal(statusOnly(loaded.statuses),statusOnly(persisted.statuses)))fail("saved_revision_changed");
      let freshJob,freshOriginal;
      try{freshJob=await loadJob(id);freshOriginal=await loadOriginal(id)}
      catch{fail("source_unavailable")}
      ensureCurrent(initial,ticket,saved);
      const baseline=projectRows(initial.original),fresh=projectRows(freshOriginal);
      if(!equal(jobBinding(initial.job,initial.original),jobBinding(freshJob,freshOriginal))||
         !equal(baseline,fresh)||!equal(checkpointProjection(initial.original),checkpointProjection(freshOriginal)))
        fail("source_changed");
      const snapshot=await createSnapshot({job:freshJob,original:freshOriginal,saved});
      ensureCurrent(initial,ticket,saved);
      return snapshot;
    }
    async function begin(){
      invalidate();const ticket=epoch;
      const snapshot=await collect(ticket);
      active=snapshot;return snapshot;
    }
    async function check(snapshot){
      if(!active||snapshot!==active)fail("review_stale");
      const ticket=epoch;
      try{
        const fresh=await collect(ticket);
        if(fresh.review_revision!==snapshot.review_revision)fail("review_stale");
        return active;
      }catch(err){if(ticket===epoch)invalidate(err.code||"review_stale");throw err}
    }
    function onInvalidate(fn){
      if(typeof fn!=="function")throw TypeError("Invalid review observer");
      listeners.add(fn);return ()=>listeners.delete(fn);
    }
    return Object.freeze({begin,check,invalidate,onInvalidate});
  }
  const api=Object.freeze({FeedbackSnapshotError,projectRows,checkpointProjection,createSnapshot,createReviewAdapter});
  if(typeof module==="object"&&module.exports)module.exports=api;
  else root.StudioFeedbackSnapshot=api;
})(globalThis);
