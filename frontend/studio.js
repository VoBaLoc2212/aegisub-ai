"use strict";
const $=id=>document.getElementById(id);
// UI translations never rewrite user lyric strings or file names.
const tx=(key,params={},fallback="")=>globalThis.StudioI18n?globalThis.StudioI18n.t(key,params,fallback):fallback.replace(/\{([A-Za-z_][A-Za-z0-9_]*)\}/g,(m,k)=>Object.hasOwn(params,k)?String(params[k]):m);
const localizedNames=(prefix,base)=>new Proxy(base,{get(target,key){return typeof key==="string"&&Object.hasOwn(target,key)?tx(prefix+"."+key,{},target[key]):target[key]}});
function rawUi(node,value){if(globalThis.StudioI18n)globalThis.StudioI18n.rawText(node,value);else node.textContent=String(value??"")}
function msgUi(node,key,params={},fallback=""){if(globalThis.StudioI18n)globalThis.StudioI18n.setText(node,key,params);else node.textContent=tx(key,params,fallback)}

const terminal=new Set(["succeeded","failed","cancelled"]);
const allowed=new Set("wav mp3 m4a aac ogg opus flac wma aiff aif mka mp4 mkv webm mov avi flv ts mpeg m4v".split(" "));
const videos=new Set("mp4 mkv webm mov avi flv ts mpeg m4v".split(" "));
const statusNames=localizedNames("status",{queued:"Đang chờ",running:"Đang xử lý",succeeded:"Hoàn tất",failed:"Thất bại",cancelled:"Đã hủy"});
const stageNames=localizedNames("stage",{queued:"Đang chờ worker local",running:"Đang bắt đầu",starting:"Khởi tạo",recognition_or_alignment:"Nhận diện / căn timing",retrying_checks:"Generate lại câu CHECK",waiting_compute:"Đang chờ tài nguyên AI",exporting:"Xuất file ASS",complete:"Hoàn tất",succeeded:"Đã lưu kết quả",cancelled:"Đã hủy",failed:"Xem chi tiết log"});
const reasonNames=localizedNames("reason",{LOW_ONSET_STRENGTH:"Onset chưa đủ rõ",UNIT_DURATION:"Thời lượng âm bất thường",LOW_ASR_CONFIDENCE:"Nhận diện lời chưa chắc chắn",UNCERTAIN_READING:"Cách đọc Japanese chưa chắc chắn",TIMING_DRIFT:"Lệch khỏi vùng ASR",RECOVERED_LYRICS:"Lời phục hồi, cần nghe lại",UNSPECIFIED_REVIEW:"Cần kiểm tra",RETRY_CHANGED_LYRICS:"Lời nhận diện lại đã thay đổi",RETRY_UNCALIBRATED:"Chưa hiệu chỉnh confidence cho đoạn generate lại"});
const state={key:$("aegisubKey")?.value||document.querySelector('meta[name="aegisub-studio-key"]')?.content||"",file:null,mediaUrl:null,player:null,previewFile:null,files:new Map(),job:null,result:null,selectedLine:-1,playhead:0,uploading:false,seq:0,timer:null,jobs:[],offset:0,ready:false,captionLine:null,captionMode:null,captionUnits:[],captionFrame:null,retry:null,retrySelection:new Set(),retryPending:false,audition:null,historyDeleting:false,noticeMessage:null};
if(state.key.startsWith("__"))state.key="";
const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e};
const extension=name=>(name.split(".").pop()||"").toLowerCase();
function formatTime(cs){cs=Math.max(0,Math.round(Number(cs)||0));const h=Math.floor(cs/360000),m=Math.floor(cs/6000)%60,s=Math.floor(cs/100)%60,c=cs%100;return h+":"+String(m).padStart(2,"0")+":"+String(s).padStart(2,"0")+"."+String(c).padStart(2,"0")}
function bytes(n){return n>=1024**3?(n/1024**3).toFixed(2)+" GiB":n>=1024**2?(n/1024**2).toFixed(1)+" MiB":Math.ceil(n/1024)+" KiB"}
function notice(text,kind="",preserve=false){if(!preserve)state.noticeMessage=null;const box=$("notice");box.hidden=!text;box.textContent=text||"";box.className="notice"+(kind?" "+kind:"")}
function notify(key,params={},kind="",fallback=""){state.noticeMessage={key,params,kind,fallback};notice(tx(key,params,fallback),kind,true)}
function errorMessage(value,fallback){if(typeof value?.detail==="string")return value.detail;if(Array.isArray(value?.detail))return value.detail.map(x=>x.msg||tx("error.invalid_data",{},"Dữ liệu không hợp lệ")).join("; ");return fallback}
function credentials(){return {"X-Aegisub-Key":state.key}}
function requestAuth(){ $("authButton").hidden=false;if(!$("authDialog").open)$("authDialog").showModal() }
async function api(path,options={}){
  if(!state.key){requestAuth();throw Error(tx("error.backend_key",{},"Cần API key backend"))}
  const response=await fetch("/api/v1"+path,{...options,headers:{...credentials(),...(options.headers||{})},cache:"no-store"});
  if(!response.ok){let detail;try{detail=await response.json()}catch{}if(response.status===401){state.key="";requestAuth()}throw Error(errorMessage(detail,tx("error.http",{code:response.status},"HTTP {code}")))}
  return response;
}
async function json(path,options){return (await api(path,options)).json()}
function setConnection(kind,text){$("connection").className="connection "+kind;$("connection").lastElementChild.textContent=text}
async function health(){
  try{const r=await fetch("/health",{cache:"no-store"});const data=await r.json();state.ready=!!data.worker?.ready;setConnection(r.ok&&state.ready?"online":"offline",state.ready?tx("connection.online",{},"Backend online"):tx("connection.worker_not_ready",{},"Worker chưa sẵn sàng"))}
  catch{state.ready=false;setConnection("offline",tx("connection.offline",{},"Backend offline"))}
  $("generate").disabled=state.uploading||!state.ready;syncHistoryButtons();
}
function setStep(n){for(let i=1;i<=3;i++)$("step"+i).className="step "+(i===n?"active":i<n?"done":"")}
function setMode(mode){$("mode").value=mode;const manual=mode==="align_romaji";$("lyricsSection").hidden=!manual;$("autoInfo").hidden=manual;$("autoSettings").hidden=manual;$("manualFusionSettings").hidden=!manual;document.querySelectorAll(".mode-choice").forEach(btn=>{const active=btn.dataset.mode===mode;btn.classList.toggle("active",active);btn.setAttribute("aria-pressed",String(active))});$("generate").textContent=manual?"✦  "+tx("generate.manual",{},"Bắt đầu căn timing"):"✦  "+tx("generate.auto",{},"Nhận diện & căn timing")}
function updateLyrics(){const text=$("lyrics").value;$("lyricsCount").textContent=tx("lyrics.count",{lines:text.split(/\r?\n/).filter(x=>x.trim()).length,characters:text.length},"{lines} câu · {characters} ký tự")}
function stopPoll(){clearTimeout(state.timer);state.timer=null;state.seq++}
function clearResult(){$("reattachPreview").hidden=true;state.result=null;state.retry=null;state.retryPending=false;state.retrySelection.clear();state.audition=null;$("retryControls").hidden=true;$("retryComparison").hidden=true;$("exportCard").hidden=false;state.selectedLine=-1;state.playhead=0;$("resultContent").hidden=true;$("resultEmpty").hidden=false;$("resultState").textContent=tx("result.empty",{},"Chưa có kết quả");$("previewEmptyResult").hidden=false;$("timelineInfo").textContent=tx("timeline.pending",{},"Sẽ hiển thị sau khi AI hoàn tất");$("karaokePreviewControls").hidden=true;stopCaptionFrame();resetCaption();$("lineRows").replaceChildren();drawTimeline()}
function clearJob(){stopPoll();state.job=null;clearResult();$("jobStatus").hidden=true;$("workspaceTitle").textContent=tx("workspace.title",{},"Tạo phụ đề từ âm thanh");setStep(1);renderJobs()}
function newProject(preserveLyrics=false){if(state.uploading)return;clearJob();state.file=null;detachMedia();$("media").value="";$("dropzone").hidden=false;$("fileCard").hidden=true;if(!preserveLyrics){$("lyrics").value="";$("lyricsFile").value="";setMode("align_romaji")}updateLyrics();notice("");$("searchLines").value="";$("onlyCheck").checked=false}
function detachMedia(){stopCaptionFrame();resetCaption();if(state.player){state.player.pause();state.player.removeAttribute("src");state.player.load()}if(state.mediaUrl)URL.revokeObjectURL(state.mediaUrl);state.player=null;state.mediaUrl=null;state.previewFile=null;$("video").hidden=true;$("audio").hidden=true;$("emptyMedia").hidden=false;$("emptyMedia").querySelector(".play-symbol").textContent="▶";$("emptyMedia").querySelector("b").textContent=tx("preview.empty",{},"Chưa có media");$("emptyMedia").querySelector("span").textContent=tx("preview.choose",{},"Chọn audio/video để nghe và xem trước.");$("caption").hidden=true;$("durationBadge").textContent="00:00";$("previewNote").textContent=tx("preview.formats",{},"Backend hỗ trợ các định dạng rộng hơn trình duyệt. Nếu bản xem trước không phát được, vẫn có thể tạo timing.");updateTransport()}
function attachMedia(file){detachMedia();if(!file)return;state.previewFile=file;state.mediaUrl=URL.createObjectURL(file);const video=videos.has(extension(file.name))||file.type.startsWith("video/");const player=video?$("video"):$("audio");state.player=player;player.hidden=false;player.src=state.mediaUrl;if(video)$("emptyMedia").hidden=true;else{$("emptyMedia").querySelector("b").textContent=tx("preview.audio_loaded",{},"Audio đã nhập");rawUi($("emptyMedia").querySelector("span"),file.name);$("emptyMedia").querySelector(".play-symbol").textContent="♫"}
  $("caption").classList.toggle("audio-caption",!video);
  player.load();updateTransport();
}
function showFile(file){state.file=file;$("dropzone").hidden=!!file;$("fileCard").hidden=!file;if(file){$("fileName").textContent=file.name;$("fileSize").textContent=bytes(file.size);$("fileType").textContent=videos.has(extension(file.name))?"▶":"♫"}attachMedia(file)}
function selectFile(file){if(!file||state.uploading)return;if(!allowed.has(extension(file.name))){notify("error.media_format",{},"error","Định dạng media không được backend hỗ trợ.");return}if(!file.size||file.size>2*1024**3){notify("error.media_size",{},"error","Tệp phải có dữ liệu và không vượt quá 2 GiB.");return}clearJob();showFile(file);notice("")}
async function readLyrics(file){if(!file)return;if(extension(file.name)!=="txt"||file.size>120004){notify("error.lyrics_file",{},"error","Hãy chọn TXT UTF-8 tối đa 30.000 ký tự.");return}try{const text=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer()).replace(/^\uFEFF/,"");if(text.length>30000)throw Error(tx("error.lyrics_length",{},"Lyrics vượt quá 30.000 ký tự."));$("lyrics").value=text;setMode("align_romaji");updateLyrics();notify("notice.lyrics_loaded",{filename:file.name},"success","Đã nhập lyrics từ {filename}")}catch(e){notify("error.lyrics_read",{detail:e.message},"error","Không đọc được TXT: {detail}")}}
function jobName(job){return job.params?.original_filename||job.params?.media_file||job.id.slice(0,10)}
function jobMode(job){if(job.kind==="retry_check")return tx("retry.title",{},"Regenerate CHECK");if(job.params?.operation==="apply_retry")return tx("job.mode_applied",{},"Bản sửa CHECK");return job.params?.mode==="align_romaji"?tx("job.mode_align",{},"Căn lyrics"):job.params?.mode==="multilingual"?"Multilingual":"Auto Romaji"}
function upsertJob(j){const i=state.jobs.findIndex(x=>x.id===j.id);if(i<0)state.jobs.unshift(j);else state.jobs[i]=j;renderJobs()}
function renderJobs(){syncHistoryButtons();const list=$("jobsList");list.replaceChildren();if(!state.jobs.length){list.append(el("p",tx("project.history.empty",{},"Chưa có dự án."),"muted small"));return}for(const j of state.jobs){const button=el("button",undefined,"job-item"+(state.job?.id===j.id?" active":""));button.type="button";button.setAttribute("aria-label",jobName(j)+" · "+(statusNames[j.status]||j.status));button.append(el("i",undefined,"job-dot "+j.status));const desc=el("div");const title=el("b",jobName(j));title.dir="auto";desc.append(title,el("small",jobMode(j)+" · "+(statusNames[j.status]||j.status)));button.append(desc);button.addEventListener("click",()=>{if(!state.uploading)openJob(j.id)});list.append(button)}}
function syncHistoryButtons(){
  const busy=state.uploading||state.historyDeleting||!state.key;
  $("deleteProject").disabled=busy||!state.job||!terminal.has(state.job.status)||!["subtitles","karaoke","retry_check"].includes(state.job.kind);
  $("clearHistory").disabled=busy;
}
async function deleteHistory(all=false){
  if(state.uploading||state.historyDeleting||!state.key)return;
  const selected=state.job;
  if(!all&&(!selected||!terminal.has(selected.status)||!["subtitles","karaoke","retry_check"].includes(selected.kind))){
    notify("history.active",{},"error","Không thể xóa tác vụ đang chạy hoặc đang chờ.");return
  }
  state.historyDeleting=true;syncHistoryButtons();
  try{
    let result,previewSkipped=[];
    if(all){
      const preview=await json("/studio/history");
      if(!Array.isArray(preview.ids)||!Array.isArray(preview.skipped))throw Error(tx("error.invalid_data",{},"Dữ liệu không hợp lệ"));
      if(!preview.ids.length){
        notify("history.clear_result",{deleted:0,skipped:preview.skipped.length},"","Đã xóa {deleted} dự án; giữ lại {skipped}.");return
      }
      // Each confirmed ID is fixed before the modal. A newly terminal or
      // newly created job is not silently included in the DELETE request.
      const ids=preview.ids.slice();previewSkipped=preview.skipped.slice();
      if(!window.confirm(tx("history.clear_confirm",{},"Xóa toàn bộ lịch sử dự án đã hoàn tất? Tác vụ đang chạy và dữ liệu gốc được giữ nguyên.")+" ("+ids.length+")"))return;
      result=await json("/studio/history",{method:"DELETE",headers:{"Content-Type":"application/json"},body:JSON.stringify({ids})})
    }else{
      if(!window.confirm(tx("history.delete_confirm",{},"Xóa dự án này và các tệp được tạo riêng cho dự án?")+"\n"+jobName(selected)))return;
      result=await json("/jobs/"+encodeURIComponent(selected.id),{method:"DELETE"})
    }
    if(!Array.isArray(result.deleted)||!Array.isArray(result.skipped)||!Array.isArray(result.cleanup_pending))throw Error(tx("error.invalid_data",{},"Dữ liệu không hợp lệ"));
    const removed=new Set(result.deleted);
    for(const id of removed)state.files.delete(id);
    if(state.job&&removed.has(state.job.id))newProject();
    await refreshJobs();
    const pending=result.cleanup_pending.length,skipped=new Set([...previewSkipped,...result.skipped].map(x=>x.id)).size;
    const key=all||!result.deleted.length||skipped?"history.clear_result":"history.deleted";
    const params={deleted:result.deleted.length,skipped},kind=result.deleted.length&&!pending&&!skipped?"success":"";
    const fallback=key==="history.clear_result"?"Đã xóa {deleted} dự án; giữ lại {skipped}.":"Đã xóa dự án.";
    state.noticeMessage={key,params,kind,fallback,pending};
    notice(tx(key,params,fallback)+(pending?" · "+tx("history.cleanup_pending",{count:pending},"Dọn tệp còn chờ: {count}"):""),kind,true);
  }catch(e){notify("history.error",{detail:e.message},"error","Không xóa được lịch sử: {detail}")}
  finally{state.historyDeleting=false;syncHistoryButtons()}
}
async function refreshJobs(append=false){if(!state.key)return;try{let offset=append?state.offset:0;const data=await json("/jobs?limit=50&offset="+offset);const subset=data.items.filter(x=>["subtitles","karaoke","retry_check"].includes(x.kind));if(append){const m=new Map(state.jobs.map(j=>[j.id,j]));for(const j of subset)m.set(j.id,j);state.jobs=[...m.values()]}else state.jobs=subset;state.offset=offset+data.items.length;$("loadMoreJobs").hidden=data.items.length<50;renderJobs()}catch(e){notify("error.history_load",{detail:e.message},"error","Không tải được lịch sử: {detail}")}}
async function loadModels(){if(!state.key)return;try{const data=await json("/models");for(const [id,kind,def] of [["timingModel","timing_v2","timing-default"],["lyricsModel","lyrics_ctc","lyrics-default"]]){const select=$(id);const selected=select.value;select.replaceChildren();const list=data.items.filter(x=>x.kind===kind);if(!list.some(x=>x.id===def))select.append(new Option(tx("advanced.default_missing",{},"Mặc định (chưa có local)"),def));for(const item of list){select.append(new Option(item.id===def?(kind==="timing_v2"?tx("advanced.timing_default",{},"Timing V2 · mặc định"):tx("advanced.lyrics_default",{},"CTC · mặc định")):(item.id.length>20?item.id.slice(0,12)+"…":item.id)+" · "+item.origin,item.id))}if([...select.options].some(o=>o.value===selected))select.value=selected;else select.value=def}}catch(e){notify("error.models_load",{detail:e.message},"error","Không tải được model: {detail}")}}
function upload(form){return new Promise((resolve,reject)=>{const xhr=new XMLHttpRequest();xhr.open("POST","/api/v1/subtitles/jobs");xhr.setRequestHeader("X-Aegisub-Key",state.key);xhr.upload.onprogress=e=>{if(e.lengthComputable){const p=Math.round(100*e.loaded/e.total);$("jobProgress").value=p;$("progressText").textContent=p+"%";$("stageText").textContent=tx("upload.copy",{},"Đang copy media vào backend local")}};xhr.onload=()=>{let data;try{data=JSON.parse(xhr.responseText)}catch{}if(xhr.status>=200&&xhr.status<300)resolve(data);else{if(xhr.status===401){state.key="";requestAuth()}reject(Error(errorMessage(data,tx("error.http",{code:xhr.status},"HTTP {code}"))))}};xhr.onerror=()=>reject(Error(tx("error.backend_connection",{},"Không kết nối được backend")));xhr.send(form)})}
async function submit(e){e.preventDefault();if(state.uploading)return;if(!state.key){requestAuth();return}if(!state.ready){notify("error.worker_not_ready",{},"error","Backend worker chưa sẵn sàng.");return}if(!state.file){notify("error.select_media",{},"error","Hãy chọn media trước.");$("dropzone").focus();return}const mode=$("mode").value;const lyrics=$("lyrics").value.trim();if(mode==="align_romaji"&&!lyrics){notify("error.enter_lyrics",{},"error","Hãy nhập lyrics hoặc chọn Tự nhận diện.");$("lyrics").focus();return}if(lyrics.length>30000){notify("error.lyrics_length",{},"error","Lyrics vượt quá 30.000 ký tự.");return}const track=Number($("track").value);if(!Number.isInteger(track)||track<0||track>100){notify("error.track",{},"error","Audio track không hợp lệ.");return}clearJob();const form=new FormData();form.append("media",state.file,state.file.name);form.append("mode",mode);form.append("track",String(track));form.append("timing_model",$("timingModel").value);form.append("karaoke","false");form.append("device",$("device").value);if(mode==="align_romaji"){form.append("manual_fusion",String($("manualFusion").checked));form.append("lyrics",lyrics);form.append("lyrics_format",$("lyricsFormat").value)}else{for(const id of ["size"])form.append(id,$(id).value);form.append("lyrics_model",$("lyricsModel").value);form.append("refine",String($("refine").checked));form.append("phrase_end",String($("phraseEnd").checked));form.append("calibrate",String($("calibrate").checked));if($("recover").value!=="auto")form.append("recover",$("recover").value)}
  state.uploading=true;$("generate").disabled=true;$("newProject").disabled=true;$("replaceFile").disabled=true;$("jobStatus").hidden=false;$("statusLabel").textContent=tx("upload.importing",{},"Đang nhập media");$("stageText").textContent=tx("upload.start",{},"Bắt đầu upload…");$("jobIdText").textContent="";$("jobProgress").value=0;$("progressText").textContent="0%";$("cancelJob").hidden=true;setStep(2);notice("");const submittedFile=state.file;
  try{const job=await upload(form);if(!job?.id)throw Error(tx("error.invalid_job",{},"Backend trả về job không hợp lệ"));state.files.set(job.id,submittedFile);await openJob(job.id,job);await refreshJobs()}catch(err){$("statusLabel").textContent=tx("upload.failure",{},"Upload thất bại");$("stageText").textContent=err.message;notify("error.job_create",{detail:err.message},"error","Không thể tạo job: {detail}");setStep(1)}finally{state.uploading=false;$("newProject").disabled=false;$("replaceFile").disabled=false;$("generate").disabled=!state.ready}
}
async function openJob(id,initial=null){stopPoll();const seq=state.seq;clearResult();$("jobStatus").hidden=false;$("logText").textContent=tx("job.no_log",{},"Chưa có log.");try{const job=initial||await json("/jobs/"+id);if(seq!==state.seq)return;state.job=job;const file=state.files.get(id)||state.files.get(job.params?.media_source_id)||state.files.get(job.params?.source_job_id);if(file)state.files.set(id,file);showFile(file||null);if(!file)$("previewNote").textContent=tx("preview.saved",{},"Dự án đã lưu vẫn xuất được ASS. Có thể chọn lại media đúng phiên bản để xem trước.");upsertJob(job);renderJob(job);if(terminal.has(job.status)){if(job.status==="succeeded")await loadResult(id,seq);else await loadLog(id,seq)}else state.timer=setTimeout(()=>poll(id,seq),850)}catch(e){if(seq===state.seq){notify("error.job_open",{detail:e.message},"error","Không mở được job: {detail}");$("jobStatus").hidden=true}}}
function renderJob(job){rawUi($("workspaceTitle"),jobName(job));$("jobStatus").hidden=false;$("statusLabel").textContent=statusNames[job.status]||job.status;const stage=job.progress?.stage||job.status;const percent=Math.max(0,Math.min(100,Number(job.progress?.percent)||0));$("stageText").textContent=(stageNames[stage]||stage)+(job.progress?.detail?" · "+job.progress.detail:"");$("jobProgress").value=percent;$("progressText").textContent=percent+"%";$("jobIdText").textContent=tx("job.id",{id:job.id.slice(0,12)},"Job {id}");$("cancelJob").hidden=terminal.has(job.status);$("cancelJob").disabled=!!job.cancel_requested;setStep(job.status==="succeeded"?3:2);if(job.status==="failed")notice(job.error||tx("error.job_failed",{},"Backend không xử lý được job. Xem log."),"error");else if(job.status==="cancelled")notify("notice.job_cancelled",{},"","Đã hủy job. Không có file được xuất.");}
async function poll(id,seq){if(seq!==state.seq)return;try{const job=await json("/jobs/"+id);if(seq!==state.seq)return;state.job=job;renderJob(job);upsertJob(job);if(terminal.has(job.status)){if(job.status==="succeeded")await loadResult(id,seq);else await loadLog(id,seq);return}if($("jobLog").open)await loadLog(id,seq)}catch(e){if(seq!==state.seq)return;notify("error.connection_retry",{detail:e.message},"error","Mất kết nối tạm thời: {detail}. Đang thử lại…")}if(seq===state.seq)state.timer=setTimeout(()=>poll(id,seq),1200)}
async function loadLog(id=state.job?.id,seq=state.seq){if(!id||!state.key)return;try{const res=await api("/jobs/"+id+"/log?tail_bytes=12000");const text=await res.text();if(seq===state.seq){if(text)rawUi($("logText"),text);else msgUi($("logText"),"job.no_log",{},"Chưa có log.")}}catch(e){if(seq===state.seq)rawUi($("logText"),e.message)}}
async function cancel(){if(!state.job||terminal.has(state.job.status))return;const id=state.job.id;try{$("cancelJob").disabled=true;const job=await json("/jobs/"+id+"/cancel",{method:"POST"});if(state.job?.id!==id)return;state.job=job;renderJob(job);upsertJob(job);notify("notice.cancel_requested",{},"","Đã gửi yêu cầu hủy job.")}catch(e){notify("error.cancel",{detail:e.message},"error","Không hủy được: {detail}");$("cancelJob").disabled=false}}
async function loadResult(id,seq){
  try{
    let value,comparison=null;
    if(state.job?.kind==="retry_check"){
      comparison=await json("/jobs/"+id+"/artifacts/retry.json");
      value=await json("/jobs/"+comparison.source_job_id+"/artifacts/result.json");
    }else value=await json("/jobs/"+id+"/artifacts/result.json");
    if(seq!==state.seq)return;
    if(!Array.isArray(value.lines)||!value.lines.length)throw Error(tx("error.timeline_invalid",{},"Không có timeline hợp lệ"));
    state.result=value;state.retry=comparison;state.retrySelection.clear();showResult();
    if(comparison)notify("notice.retry_done",{},"success","Đã generate lại. Hãy so sánh và chọn phương án trước khi áp dụng.");else if(state.job?.params?.operation==="apply_retry")notify("notice.retry_saved",{},"success","Đã lưu bản sửa CHECK riêng. Bản gốc vẫn nguyên vẹn.");else notify("notice.align_done",{},"success","Đã căn timing và lưu kết quả.");
  }catch(e){if(seq===state.seq)notify("error.timeline_load",{detail:e.message},"error","Không tải được timeline: {detail}")}
}
function showResult(){const r=state.result;if(!r)return;$("reattachPreview").hidden=!!state.previewFile;$("karaokePreviewControls").hidden=false;$("resultEmpty").hidden=true;$("resultContent").hidden=false;$("resultState").textContent=tx("result.ready",{},"Đã sẵn sàng xuất");$("previewEmptyResult").hidden=true;const lines=r.lines;$("lineCount").textContent=lines.length;$("unitCount").textContent=lines.reduce((n,l)=>n+(l.words?.length||0),0);$("checkCount").textContent=lines.filter(l=>l.review).length;$("recoveredCount").textContent=lines.filter(l=>l.recovered).length;$("timelineInfo").textContent=tx("timeline.count",{count:lines.length},"{count} câu đã căn");$("durationBadge").textContent=formatTime(r.duration);const chips=$("modelSummary");chips.replaceChildren();for(const [key,name] of [["manual_fusion","Timing+ Onset/Duration"],["refinement","CTC"],["duration_model","Duration"],["onset_model","Onset"],["vad","VAD"],["recovery","Recovery"],["phrase_end","Phrase-end"],["confidence_model",tx("advanced.confidence",{},"Confidence")]]){if(r[key]?.status==="applied")chips.append(el("span",name+" ✓","model-chip"))}if(r.manual_fusion?.status&&r.manual_fusion.status!=="applied"&&r.manual_fusion.status!=="off"){const chip=el("span",(r.manual_fusion.status==='mixed'?tx("result.fusion_partial",{},"Timing+ một phần"):tx("result.fusion_fallback",{},"Timing+ fallback")),"model-chip");chip.title=r.manual_fusion.reason||r.manual_fusion.note||r.manual_fusion.status;chips.append(chip)}const names=new Set(state.job?.result?.artifacts?.map(a=>a.name)||[]);for(const [id,name] of [["exportLyrics","lyrics.txt"],["exportWords","words.json"],["exportResult","result.json"]])$(id).disabled=!names.has(name);renderRows();updatePlayback();if(lines.length)selectLine(0,false);setupRetry()}
function updateRetryButtons(){
  const result=state.result,available=!!result&&!state.retry&&!state.retryPending&&["align_romaji","auto_romaji"].includes(state.job?.params?.mode);
  $("retrySelected").disabled=!available||!result?.lines[state.selectedLine]?.review;
  $("retryAll").disabled=!available||!result?.lines.some(l=>l.review);
  $("retryApply").disabled=state.retryPending||!state.retrySelection.size;
  $("retryApply").textContent=tx("retry.apply",{count:state.retrySelection.size},"Áp dụng đã chọn ({count})");
}
function setupRetry(){
  const comparison=state.retry;
  const supported=["align_romaji","auto_romaji"].includes(state.job?.params?.mode);
  $("retryControls").hidden=!!comparison||!supported||!state.result.lines.some(l=>l.review);
  $("retryComparison").hidden=!comparison;$("exportCard").hidden=!!comparison;
  const recognize=state.job?.params?.mode==="auto_romaji"&&!state.job?.params?.vocals;
  $("retryStrategy").querySelector('option[value="recognize"]').disabled=!recognize;
  $("retryStrategy").value=recognize?"recognize":"realign";
  if(comparison){
    $("resultState").textContent=tx("retry.comparing",{},"Đang so sánh · chưa áp dụng");
    renderComparison();
  }
  updateRetryButtons();
}
async function startRetry(indices){
  if(!state.job||!state.result||state.retry||state.retryPending)return;
  const id=state.job.id,seq=state.seq,file=state.previewFile,strategy=$("retryStrategy").value;
  state.retryPending=true;updateRetryButtons();
  try{
    const spec=JSON.stringify({indices,strategy});
    let job;
    if(state.job.params.temporary_video){
      if(!file){
        notify("error.retry_media",{},"error","Hãy chọn lại video gốc để chạy lại câu CHECK.");
        $("reattachPreview").click();
        return;
      }
      const form=new FormData();
      form.append("spec",spec);
      form.append("media",file,file.name);
      job=await json("/jobs/"+id+"/retry-check-video",{method:"POST",body:form});
    }else{
      job=await json("/jobs/"+id+"/retry-check",{method:"POST",headers:{"Content-Type":"application/json"},body:spec});
    }
    if(file)state.files.set(job.id,file);
    upsertJob(job);
    if(seq===state.seq)await openJob(job.id,job);
    await refreshJobs();
  }catch(e){if(seq===state.seq)notify("error.retry",{detail:e.message},"error","Không generate lại được: {detail}")}
  finally{if(seq===state.seq){state.retryPending=false;updateRetryButtons()}}
}
function reviewLabel(line){
  return line.review?"CHECK · "+(line.review_reasons||[]).map(x=>reasonNames[x]||x).join(" · "):tx("retry.no_errors",{},"OK · Không có lỗi timing được phát hiện");
}
function audition(index,line,label){
  if(!state.player){notify("error.audition_media",{},"error","Hãy chọn lại đúng media để nghe phương án.");$("reattachPreview").click();return}
  selectLine(index,false);state.audition={index,line,label};resetCaption();seekTo(line.start);state.player.play().catch(()=>{});
}
function comparisonOption(index,line,kind){
  const box=el("div",undefined,"retry-option "+(kind==="new"?"candidate":"original"));
  box.append(el("h4",kind==="new"?tx("retry.new_option",{},"PHƯƠNG ÁN MỚI"):tx("retry.old_option",{},"KẾT QUẢ CŨ")),
    el("p",line.text,"retry-lyrics"),el("p",formatTime(line.start)+" → "+formatTime(line.end),"muted"),
    el("p",reviewLabel(line),line.review?"amber":"muted"));
  box.append(el("p",Number.isFinite(line.confidence)?tx("retry.confidence",{percent:Math.round(line.confidence*100)},"Confidence: {percent}%"):tx("retry.confidence_missing",{},"Confidence: chưa hiệu chỉnh"),"muted small"));
  const units=el("div",undefined,"units");for(const w of line.words||[]){
    const u=el("span",undefined,"unit");u.append(el("b",w.text),el("small",Math.round((w.end-w.start)*10)+" ms"));units.append(u)
  }box.append(units);
  const play=el("button",tx("retry.listen",{kind:kind==='new'?tx("retry.kind_new",{},"Mới"):tx("retry.kind_old",{},"Cũ")},"▶ Nghe {kind}"),"quiet");play.type="button";play.addEventListener("click",()=>audition(index,line,kind));box.append(play);
  return box;
}
function renderComparison(){
  const root=$("retryCards");root.replaceChildren();
  const items=state.retry?.candidates||[],available=items.filter(c=>c.candidate!==null);
  $("retryCount").textContent=tx("retry.options_count",{available:available.length,total:items.length},"{available}/{total} phương án");
  $("retrySelectAll").disabled=!available.length;
  for(const c of items){
    const card=el("article",undefined,"retry-card"),head=el("div",undefined,"retry-card-header"),label=el("label");
    const check=el("input");check.type="checkbox";check.dataset.retryIndex=String(c.index);check.disabled=!c.candidate;check.checked=state.retrySelection.has(c.index);
    check.addEventListener("change",()=>{if(check.checked)state.retrySelection.add(c.index);else state.retrySelection.delete(c.index);updateRetryButtons()});
    label.append(check,el("span",tx("table.line",{index:c.index+1},"Câu {index}")));head.append(label,el("span",c.window?formatTime(c.window[0])+" – "+formatTime(c.window[1]):tx("retry.no_window",{},"Không có vùng hợp lệ"),"muted small"));card.append(head);
    const pair=el("div",undefined,"retry-pair");pair.append(comparisonOption(c.index,c.original,"old"));
    if(c.candidate)pair.append(comparisonOption(c.index,c.candidate,"new"));
    else pair.append(el("div",tx("retry.unavailable",{reason:c.reason||tx("retry.no_result",{},"không có kết quả")},"Không tạo được phương án mới ({reason}). Giữ kết quả gốc."),"retry-option retry-unavailable"));
    card.append(pair);root.append(card);
  }
}
async function applyRetry(){
  if(!state.retry||!state.job||!state.retrySelection.size||state.retryPending)return;
  const id=state.job.id,seq=state.seq,file=state.previewFile;state.retryPending=true;updateRetryButtons();
  try{
    const job=await json("/jobs/"+id+"/apply-retry",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({indices:[...state.retrySelection]})});
    if(file)state.files.set(job.id,file);upsertJob(job);if(seq===state.seq)await openJob(job.id,job);await refreshJobs();
  }catch(e){if(seq===state.seq)notify("error.apply_retry",{detail:e.message},"error","Không áp dụng được: {detail}")}
  finally{if(seq===state.seq){state.retryPending=false;updateRetryButtons()}}
}
function rowCell(tr,v,cls){const td=el("td",v,cls);tr.append(td);return td}
function renderRows(){const body=$("lineRows");body.replaceChildren();if(!state.result)return;const search=$("searchLines").value.trim().toLowerCase();let shown=0;state.result.lines.forEach((line,i)=>{if($("onlyCheck").checked&&!line.review)return;if(search&&!line.text.toLowerCase().includes(search))return;shown++;const tr=el("tr");tr.dataset.index=String(i);tr.tabIndex=0;if(i===state.selectedLine)tr.classList.add("selected");rowCell(tr,i+1);rowCell(tr,formatTime(line.start));rowCell(tr,formatTime(line.end));rowCell(tr,line.text).dir="auto";const review=rowCell(tr,"");if(line.review)review.append(el("span","CHECK","badge warn"));else review.append(el("span","OK","badge"));if(line.recovered)review.append(el("span","+" ,"badge recover"));const c=rowCell(tr,Number.isFinite(line.confidence)?Math.round(line.confidence*100)+"%":"—","confidence-number");c.title=tx("table.confidence_tooltip",{},"Ước lượng xác suất ít nhất 90% đơn vị khớp lời và onset ±100 ms. Không phải độ đúng tuyệt đối.");tr.addEventListener("click",()=>selectLine(i,true));tr.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();selectLine(i,true)}});body.append(tr)});$("filteredCount").textContent=tx("search.count",{shown,total:state.result.lines.length},"{shown}/{total} câu");$("noMatches").hidden=shown!==0}
function selectLine(i,seek){const line=state.result?.lines[i];if(!line)return;state.audition=null;state.selectedLine=i;updateRetryButtons();document.querySelectorAll("#lineRows tr").forEach(tr=>tr.classList.toggle("selected",Number(tr.dataset.index)===i));const out=$("lineDetail");out.replaceChildren();out.append(el("b",tx("table.line_detail",{index:i+1,start:formatTime(line.start),end:formatTime(line.end)},"Câu {index} · {start} – {end}")));if(line.review){out.append(el("p","CHECK: "+(line.review_reasons||[]).map(x=>reasonNames[x]||x).join(" · ")))}if(Number.isFinite(line.confidence))out.append(el("p",tx("table.calibrated_confidence",{percent:Math.round(line.confidence*100)},"Confidence hiệu chỉnh: {percent}%")));const units=el("div",undefined,"units");for(const w of line.words||[]){const item=el("span",undefined,"unit");item.append(el("b",w.text),el("small",Math.round((w.end-w.start)*10)+" ms"));units.append(item)}out.append(units);if(seek){seekTo(line.start);if(state.player){state.player.play().catch(()=>{})}}else updateCaption()}
function duration(){return state.result?.duration||Math.round((Number.isFinite(state.player?.duration)?state.player.duration:0)*100)}
function seekTo(cs){state.playhead=Math.max(0,cs);if(state.player&&Number.isFinite(state.player.duration)){state.player.currentTime=Math.min(state.player.duration,state.playhead/100)}updatePlayback()}
// Match ass.karaoke(): unvoiced gaps advance the clock without highlighting text.
function previewSafe(text){return String(text??"").replace(/[\r\n\t]/g," ").replace(/[{}\\]/g,c=>({"{":"（","}":"）","\\":"＼"})[c])}
function karaokeTimeline(line){
  if(!line.words?.length||line.words.some(w=>w.plain))return null;
  let cursor=line.start;
  return line.words.map((w,i)=>{
    const start=Math.max(cursor,w.start),end=Math.max(start,Math.min(line.end,w.end));
    cursor=end;
    return {text:previewSafe(i===0?String(w.text).trimStart():w.text),start,end};
  });
}
function karaokeFraction(unit,cs,mode){
  if(cs<unit.start)return 0;
  if(mode==="k"||unit.end<=unit.start||cs>=unit.end)return 1;
  return Math.max(0,Math.min(1,(cs-unit.start)/(unit.end-unit.start)));
}
function resetCaption(){
  state.captionLine=null;state.captionMode=null;state.captionUnits=[];
  $("caption").hidden=true;$("caption").replaceChildren();
}
function stopCaptionFrame(){
  if(state.captionFrame!==null)cancelAnimationFrame(state.captionFrame);
  state.captionFrame=null;
}
function requestCaptionFrame(){
  if(state.captionFrame!==null||!state.player||state.player.paused||state.player.ended||state.player.error||!state.result||$("karaokePreviewMode").value==="off")return;
  state.captionFrame=requestAnimationFrame(()=>{
    state.captionFrame=null;updateCaption();requestCaptionFrame();
  });
}
function updateCaption(){
  const box=$("caption"),mode=$("karaokePreviewMode").value,status=$("karaokePreviewStatus");
  if(!state.result){if(state.captionLine)resetCaption();return}
  const track=Number(state.job?.params?.track||0),warning=$("karaokeTrackWarning");
  warning.hidden=!(track>0);
  if(track>0){
    const text=tx("preview.track_warning",{track},"AI dùng audio track {track} (chỉ số từ 0). Trình duyệt có thể phát track mặc định khác; hãy kiểm tra đúng audio trước khi đánh giá timing.");
    if(warning.textContent!==text)warning.textContent=text;
  }
  const player=state.player,cs=player?.currentTime*100;
  const inRange=l=>l.start<=cs&&cs<l.end;
  const trial=state.audition;
  const line=player&&!player.error&&Number.isFinite(cs)&&mode!=="off"?(trial&&inRange(trial.line)?trial.line:state.result.lines.find((l,i)=>i!==trial?.index&&inRange(l))):null;
  if(!line){
    if(state.captionLine!==null)resetCaption();
    const msg=!player?tx("preview.no_player",{},"Chọn lại media để phát preview."):player.error?tx("preview.player_error",{},"Trình duyệt không phát được media này."):mode==="off"?tx("preview.text_off",{},"Preview chữ đang tắt."):tx("preview.play_hint",{},"Bấm một câu hoặc phát media để xem chữ theo timing.");
    if(status.textContent!==msg)status.textContent=msg;
    return;
  }
  if(state.captionLine!==line||state.captionMode!==mode){
    resetCaption();state.captionLine=line;state.captionMode=mode;
    const units=mode==="plain"?null:karaokeTimeline(line);
    box.classList.toggle("plain-caption",!units);
    if(!units){box.textContent=previewSafe(line.text)}
    else for(const unit of units){
      const span=el("span",unit.text,"karaoke-unit"),ink=el("span",unit.text,"karaoke-ink");
      ink.setAttribute("aria-hidden","true");span.append(ink);box.append(span);
      state.captionUnits.push({unit,span,last:-1});
    }
    const msg=trial?.line===line?tx("preview.audition",{kind:trial.label==='new'?tx("retry.kind_new",{},"Mới"):tx("retry.kind_old",{},"Cũ")},"Đang nghe phương án {kind} (chưa áp dụng)."):mode!=="plain"&&!units?tx("preview.line_only",{},"Câu này chỉ có timing cấp câu, giống ASS xuất ra."):mode==="plain"?tx("preview.plain_status",{},"Hiển thị timing cấp câu."):tx("preview.karaoke_status",{},"Color 1 chạy theo timing từng âm; kiểu xuất ASS vẫn chọn riêng.");
    status.textContent=msg;
  }
  box.hidden=false;
  for(const item of state.captionUnits){
    const progress=karaokeFraction(item.unit,cs,mode);
    if(progress!==item.last){item.span.style.setProperty("--sung",(progress*100).toFixed(3)+"%");item.last=progress}
  }
}
// Preview presentation is independent of timing, export payload and job data.
const previewColorKey="aegisub-studio-preview-colors";
const defaultPreviewColors=Object.freeze({primary:"#FFE849",secondary:"#FFFFFF"});
function normalizePreviewColor(value,fallback){return typeof value==="string"&&/^#[0-9a-f]{6}$/i.test(value)?value.toUpperCase():fallback}
function normalizePreviewColors(value){return {primary:normalizePreviewColor(value?.primary,defaultPreviewColors.primary),secondary:normalizePreviewColor(value?.secondary,defaultPreviewColors.secondary)}}
function previewAssColor(value){const rgb=normalizePreviewColor(value,defaultPreviewColors.primary);return "&H00"+rgb.slice(5,7)+rgb.slice(3,5)+rgb.slice(1,3)}
function readPreviewColors(){try{return normalizePreviewColors(JSON.parse(window.localStorage.getItem(previewColorKey)))}catch{return normalizePreviewColors(null)}}
function applyPreviewColors(value,persist=true){
  const colors=normalizePreviewColors(value),stage=$("playerStage");if(!stage)return colors;
  for(const [kind,input,code] of [["primary","previewPrimary","primaryAss"],["secondary","previewSecondary","secondaryAss"]]){
    stage.style.setProperty("--preview-"+kind,colors[kind]);$(input).value=colors[kind];$(code).textContent=previewAssColor(colors[kind]);
  }
  if(persist)try{window.localStorage.setItem(previewColorKey,JSON.stringify(colors))}catch{}
  return colors;
}
function initPreviewColors(){
  if(!$("previewPrimary"))return;
  applyPreviewColors(readPreviewColors(),false);
  const change=()=>applyPreviewColors({primary:$("previewPrimary").value,secondary:$("previewSecondary").value});
  for(const id of ["previewPrimary","previewSecondary"])$(id).addEventListener("input",change);
  $("resetPreviewColors").addEventListener("click",()=>applyPreviewColors(defaultPreviewColors));
}
function transportTime(seconds){
  const n=Number.isFinite(seconds)?Math.max(0,Math.floor(seconds)):0,h=Math.floor(n/3600),m=Math.floor(n/60)%60,s=n%60;
  return (h?h+":":"")+String(m).padStart(2,"0")+":"+String(s).padStart(2,"0");
}
function transportState(player){
  const usable=!!(player&&!player.error&&player.readyState>=1),duration=usable&&Number.isFinite(player.duration)&&player.duration>0?player.duration:0;
  const current=usable&&Number.isFinite(player.currentTime)?Math.max(0,Math.min(duration||Infinity,player.currentTime)):0;
  const volume=player&&Number.isFinite(player.volume)?Math.max(0,Math.min(1,player.volume)):1;
  return {usable,duration,current,volume,muted:!!player&&(player.muted||volume===0),playing:usable&&!player.paused&&!player.ended};
}
function transportLabel(id,key,fallback){const button=$(id),label=tx(key,{},fallback);button.setAttribute("data-i18n-title",key);button.setAttribute("data-i18n-aria-label",key);button.title=label;button.setAttribute("aria-label",label)}
function updateTransport(){
  if(!$("mediaTransport"))return;
  const player=state.player,t=transportState(player),seek=$("transportSeek"),full=$("transportFullscreen"),fullscreen=document.fullscreenElement===$("previewPlayer");
  for(const id of ["transportPlay","transportMute","transportVolume"])$(id).disabled=!t.usable;
  seek.disabled=$("transportBack").disabled=$("transportForward").disabled=!t.duration;
  full.disabled=!(t.usable&&player===$("video")&&$("previewPlayer").requestFullscreen&&document.fullscreenEnabled);
  seek.max=t.duration;seek.value=t.current;seek.style.setProperty("--position",(t.duration?t.current/t.duration*100:0)+"%");
  seek.setAttribute("aria-valuetext",transportTime(t.current)+" / "+transportTime(t.duration));
  $("transportVolume").value=t.muted?0:t.volume;
  $("transportCurrent").textContent=transportTime(t.current);$("transportDuration").textContent=transportTime(t.duration);
  $("transportPlayIcon").textContent=t.playing?"Ⅱ":"▶";$("transportMuteIcon").textContent=t.muted?"◖×":"◖))";
  $("transportFullscreenIcon").textContent=fullscreen?"⊡":"⛶";
  transportLabel("transportPlay",t.playing?"transport.pause":"transport.play",t.playing?"Tạm dừng":"Phát");
  transportLabel("transportMute",t.muted?"transport.unmute":"transport.mute",t.muted?"Bật tiếng":"Tắt tiếng");
  transportLabel("transportFullscreen",fullscreen?"transport.exit_fullscreen":"transport.fullscreen",fullscreen?"Thoát toàn màn hình":"Toàn màn hình");
  $("transportMute").setAttribute("aria-pressed",String(t.muted));
}
function wireTransport(){
  if(!$("mediaTransport"))return;
  $("transportPlay").addEventListener("click",()=>{const p=state.player,t=transportState(p);if(!t.usable)return;if(t.playing)p.pause();else p.play().catch(()=>updateTransport())});
  $("transportSeek").addEventListener("input",e=>{if(transportState(state.player).duration)seekTo(Number(e.target.value)*100)});
  for(const [id,delta] of [["transportBack",-5],["transportForward",5]])$(id).addEventListener("click",()=>{const t=transportState(state.player);if(t.duration)seekTo(Math.max(0,Math.min(t.duration,t.current+delta))*100)});
  $("transportMute").addEventListener("click",()=>{const p=state.player,t=transportState(p);if(!t.usable)return;if(t.muted){if(t.volume===0)p.volume=1;p.muted=false}else p.muted=true;updateTransport()});
  $("transportVolume").addEventListener("input",e=>{const p=state.player;if(!transportState(p).usable)return;p.volume=Math.max(0,Math.min(1,Number(e.target.value)));p.muted=false;updateTransport()});
  $("transportFullscreen").addEventListener("click",async()=>{if($("transportFullscreen").disabled)return;try{if(document.fullscreenElement===$("previewPlayer"))await document.exitFullscreen();else await $("previewPlayer").requestFullscreen()}catch{}updateTransport()});
  document.addEventListener("fullscreenchange",updateTransport);updateTransport();
}
function updatePlayback(){
  if(state.player)state.playhead=Math.round(state.player.currentTime*100);
  $("playheadTime").textContent=formatTime(state.playhead);updateCaption();drawTimeline();updateTransport();requestCaptionFrame();
}
// Theme preferences are presentation only; never persisted with job or timing data.
const themeStorageKey="aegisub-studio-theme";
function normalizeTheme(value){return value==="dark"?"dark":"light"}
function currentTheme(){return normalizeTheme(document.documentElement?.dataset.theme)}
function timelinePalette(theme){
  return normalizeTheme(theme)==="dark"
    ?{background:"#101725",empty:"#7687a3",grid:"#263247",label:"#8fa0b8",recovered:"#a88ef9",review:"#e0a965",normal:"#7299f5",cursor:"#eaf1ff"}
    :{background:"#202020",empty:"#c1c1c1",grid:"#4e4e4e",label:"#ddd",recovered:"#8bbd8e",review:"#e6ae3d",normal:"#76b4e8",cursor:"#fff"}
}
function readTheme(){
  try{return normalizeTheme(window.localStorage.getItem(themeStorageKey))}
  catch{return "light"}
}
function applyTheme(value,persist=true){
  const theme=normalizeTheme(value);
  document.documentElement.dataset.theme=theme;
  $("themeSelect").value=theme;
  if(persist){try{window.localStorage.setItem(themeStorageKey,theme)}catch{/* The theme still works for this page. */}}
  drawTimeline()
}
function initTheme(){
  const selector=$("themeSelect");
  applyTheme(readTheme(),false);
  selector.addEventListener("change",()=>applyTheme(selector.value))
}
function drawTimeline(){const palette=timelinePalette(currentTheme());const canvas=$("timeline");const w=Math.max(1,Math.round(canvas.clientWidth));const h=Math.max(1,Math.round(canvas.clientHeight));const dpr=Math.min(2,window.devicePixelRatio||1);if(canvas.width!==w*dpr||canvas.height!==h*dpr){canvas.width=w*dpr;canvas.height=h*dpr}const ctx=canvas.getContext("2d");ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);ctx.fillStyle=palette.background;ctx.fillRect(0,0,w,h);const total=duration();if(!total){ctx.fillStyle=palette.empty;ctx.font="12px Segoe UI";ctx.textAlign="center";ctx.fillText(tx("timeline.empty",{},"Chưa có timeline"),w/2,h/2+4);return}const x=cs=>Math.max(0,Math.min(w,cs/total*w));ctx.textAlign="left";ctx.font="10px Consolas";for(let i=0;i<=5;i++){const px=i*w/5;ctx.strokeStyle=palette.grid;ctx.beginPath();ctx.moveTo(px,0);ctx.lineTo(px,h);ctx.stroke();if(i<5){ctx.fillStyle=palette.label;ctx.fillText(formatTime(i*total/5).split(".")[0],px+3,14)}}for(const l of state.result?.lines||[]){ctx.fillStyle=l.recovered?palette.recovered:l.review?palette.review:palette.normal;ctx.fillRect(x(l.start),30,Math.max(1.5,x(l.end)-x(l.start)),h-47)}const cursor=x(state.playhead);ctx.strokeStyle=palette.cursor;ctx.beginPath();ctx.moveTo(cursor,18);ctx.lineTo(cursor,h-4);ctx.stroke()}
function safeBase(){return (jobName(state.job||{}).replace(/\.[^.]+$/,"").replace(/[<>:"/\\|?*\x00-\x1f]/g,"_").slice(0,100)||"aegisub")}
async function download(path,name,button){if(!state.job||!state.result)return;const id=state.job.id;button.disabled=true;try{const r=await api("/jobs/"+id+path);const blob=await r.blob();const url=URL.createObjectURL(blob);const a=el("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);notify("notice.exported",{filename:name},"success","Đã xuất {filename}")}catch(e){notify("error.export",{detail:e.message},"error","Xuất file thất bại: {detail}")}finally{button.disabled=false}}
function reattach(file){if(!file||!state.job||!state.result)return;const params=state.job.params||{};if(!allowed.has(extension(file.name))){notify("error.preview_media",{},"error","Media xem trước không hợp lệ.");return}if(params.original_filename&&file.name!==params.original_filename){notify("error.preview_name",{filename:params.original_filename},"error","Tên media không khớp bản đã nhập: {filename}");return}if(params.media_size_bytes&&file.size!==params.media_size_bytes){notify("error.preview_size",{},"error","Kích thước media không khớp bản đã nhập.");return}state.files.set(state.job.id,file);attachMedia(file);$("reattachPreview").hidden=true;$("previewNote").textContent=tx("preview.reattached",{},"Media xem trước đã được chọn lại; không upload hoặc chạy AI lại. Hãy chắc chắn đúng bản gốc.");notify("notice.preview_attached",{},"success","Đã kết nối media với timeline.")}
function reuseLyrics(){if(!state.result)return;const text=state.result.lines.map(l=>l.words?.length?l.words.map(w=>w.text).join("|"):l.text).join("\n");const file=state.files.get(state.job?.id);newProject();$("lyrics").value=text.slice(0,30000);$("lyricsFormat").value="romaji";updateLyrics();if(file)showFile(file);else notify("notice.reuse_lyrics",{},"","Đã chuyển lyrics. Hãy chọn lại media đúng phiên bản.");$("lyrics").focus()}

function refreshLocale(){
  const engine=globalThis.StudioI18n;if(!engine)return;
  if($("languageSelect"))$("languageSelect").value=engine.getLocale();
  renderJobs();updateLyrics();setMode($("mode").value);
  if(state.job){renderJob(state.job)}else if(state.uploading){msgUi($("statusLabel"),"upload.importing");msgUi($("stageText"),"upload.copy")}else{msgUi($("workspaceTitle"),"workspace.title",{},"Tạo phụ đề từ âm thanh")}
  if(!state.player){msgUi($("emptyMedia").querySelector("b"),"preview.empty",{},"Chưa có media");msgUi($("emptyMedia").querySelector("span"),"preview.choose",{},"Chọn audio/video để nghe và xem trước.")}
  else if(state.player===$("audio")){msgUi($("emptyMedia").querySelector("b"),"preview.audio_loaded",{},"Audio đã nhập");rawUi($("emptyMedia").querySelector("span"),state.previewFile?.name||"")}
  if(state.player?.error)msgUi($("previewNote"),"preview.unsupported");else if(state.result&&!state.previewFile)msgUi($("previewNote"),"preview.saved");else msgUi($("previewNote"),"preview.formats");
  if(state.result){
    msgUi($("resultState"),state.retry?"retry.comparing":"result.ready");
    msgUi($("timelineInfo"),"timeline.count",{count:state.result.lines.length});
    renderRows();const oldAudition=state.audition;
    if(state.selectedLine>=0)selectLine(state.selectedLine,false);
    state.audition=oldAudition;if(state.retry)renderComparison();updateRetryButtons();resetCaption();updatePlayback()
  }else drawTimeline();
  updateTransport();
  if(state.noticeMessage){const n=state.noticeMessage;notice(tx(n.key,n.params,n.fallback)+(n.pending?" · "+tx("history.cleanup_pending",{count:n.pending},"Dọn tệp còn chờ: {count}"):""),n.kind,true)}
  health();if(state.key)loadModels()
}
function initLocale(){
  const engine=globalThis.StudioI18n,selector=$("languageSelect");if(!engine||!selector)return;
  selector.replaceChildren();for(const loc of engine.locales){const option=new Option(loc.name,loc.id);option.dir=loc.dir;selector.append(option)}
  selector.value=engine.getLocale();
  engine.onChange(refreshLocale);
  selector.addEventListener("change",async()=>{const ok=await engine.setLocale(selector.value);if(!ok)selector.value=engine.getLocale()});
  engine.init().then(refreshLocale)
}
function wire(){
  wireTransport();initPreviewColors();
  $("retrySelected").addEventListener("click",()=>startRetry([state.selectedLine]));
  $("retryAll").addEventListener("click",()=>startRetry(null));
  $("retryBack").addEventListener("click",()=>{if(state.retry){const id=state.retry.source_job_id;if(state.previewFile)state.files.set(id,state.previewFile);openJob(id)}});
  $("retrySelectAll").addEventListener("click",()=>{if(!state.retry)return;const available=state.retry.candidates.filter(c=>c.candidate);const all=available.every(c=>state.retrySelection.has(c.index));state.retrySelection.clear();if(!all)for(const c of available)state.retrySelection.add(c.index);document.querySelectorAll("[data-retry-index]").forEach(cb=>{cb.checked=state.retrySelection.has(Number(cb.dataset.retryIndex))});updateRetryButtons()});
  $("retryApply").addEventListener("click",applyRetry);
  if(document.querySelector('meta[name="aegisub-studio-container"]')?.content==="1"){$("device").querySelector('option[value="cuda"]').disabled=true;$("device").value="cpu"}$("reattachPreview").addEventListener("click",()=>$("previewSource").click());$("previewSource").addEventListener("change",e=>{reattach(e.target.files[0]);e.target.value=""});document.querySelectorAll(".mode-choice").forEach(b=>b.addEventListener("click",()=>setMode(b.dataset.mode)));$("dropzone").addEventListener("click",()=>$("media").click());$("replaceFile").addEventListener("click",()=>$("media").click());$("media").addEventListener("change",e=>selectFile(e.target.files[0]));for(const type of ["dragenter","dragover"]){$("dropzone").addEventListener(type,e=>{e.preventDefault();$("dropzone").classList.add("dragover")})}for(const type of ["dragleave","drop"]){$("dropzone").addEventListener(type,e=>{e.preventDefault();$("dropzone").classList.remove("dragover");if(type==="drop")selectFile(e.dataTransfer.files[0])})}$("loadLyrics").addEventListener("click",()=>$("lyricsFile").click());$("lyricsFile").addEventListener("change",e=>readLyrics(e.target.files[0]));$("lyrics").addEventListener("input",updateLyrics);$("projectForm").addEventListener("submit",submit);$("newProject").addEventListener("click",()=>newProject());$("refreshJobs").addEventListener("click",()=>refreshJobs());$("deleteProject").addEventListener("click",()=>deleteHistory(false));$("clearHistory").addEventListener("click",()=>deleteHistory(true));$("loadMoreJobs").addEventListener("click",()=>refreshJobs(true));$("cancelJob").addEventListener("click",cancel);$("refreshLog").addEventListener("click",()=>loadLog());$("jobLog").addEventListener("toggle",()=>{if($("jobLog").open)loadLog()});$("searchLines").addEventListener("input",renderRows);$("onlyCheck").addEventListener("change",renderRows);$("timeline").addEventListener("click",e=>{const bounds=e.currentTarget.getBoundingClientRect();const fraction=(e.clientX-bounds.left)/bounds.width;seekTo(fraction*duration())});for(const player of [$("video"),$("audio")]){player.addEventListener("loadedmetadata",()=>{if(player!==state.player)return;$("durationBadge").textContent=formatTime(player.duration*100);updatePlayback()});for(const event of ["timeupdate","seeking","seeked","play","playing","ratechange","pause","ended","durationchange","volumechange","emptied","loadeddata"]){player.addEventListener(event,()=>{if(player!==state.player)return;if(event==="pause"||event==="ended")stopCaptionFrame();updatePlayback()})}player.addEventListener("error",()=>{if(player!==state.player)return;stopCaptionFrame();updateCaption();updateTransport();$("previewNote").textContent=tx("preview.unsupported",{},"Trình duyệt không phát được định dạng này. Backend vẫn có thể xử lý media.")})}$("karaokePreviewMode").addEventListener("change",()=>{stopCaptionFrame();updatePlayback()});new ResizeObserver(drawTimeline).observe($("timeline"));$("exportAss").addEventListener("click",()=>{const mode=document.querySelector('input[name="exportMode"]:checked').value;download("/render?karaoke="+(mode!=="plain")+"&tag="+(mode==="plain"?"kf":mode),safeBase()+(mode==="plain"?"":("_karaoke-"+mode))+".ass",$("exportAss"))});for(const [id,artifact,suffix] of [["exportLyrics","lyrics.txt",".txt"],["exportWords","words.json",".words.json"],["exportResult","result.json",".result.json"]])$(id).addEventListener("click",()=>download("/artifacts/"+artifact,safeBase()+suffix,$(id)));$("reuseLyrics").addEventListener("click",reuseLyrics);$("authButton").addEventListener("click",requestAuth);$("authDialog").addEventListener("close",()=>{if($("authDialog").returnValue==="connect"){state.key=$("apiKeyInput").value.trim();$("apiKeyInput").value="";refreshJobs();loadModels()}});window.addEventListener("beforeunload",()=>{if(state.mediaUrl)URL.revokeObjectURL(state.mediaUrl)});}
wire();initLocale();initTheme();setMode("align_romaji");updateLyrics();drawTimeline();health();setInterval(health,5000);if(state.key){refreshJobs();loadModels()}else requestAuth();
