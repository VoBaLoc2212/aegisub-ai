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
const state={key:$("aegisubKey")?.value||document.querySelector('meta[name="aegisub-studio-key"]')?.content||"",file:null,mediaUrl:null,player:null,previewFile:null,files:new Map(),job:null,result:null,originalResult:null,editedResult:null,selectedLine:-1,playhead:0,uploading:false,seq:0,timer:null,jobs:[],offset:0,ready:false,captionLine:null,captionMode:null,captionUnits:[],captionFrame:null,retry:null,retrySelection:new Set(),retryPending:false,audition:null,historyDeleting:false,noticeMessage:null};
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
function updateLyrics(){const text=$("lyrics").value;$("lyricsCount").textContent=tx("lyrics.count",{lines:text.split(/\r?\n/).filter(x=>x.trim()).length,characters:text.length},"{lines} câu · {characters} ký tự")}
function stopPoll(){clearTimeout(state.timer);state.timer=null;state.seq++;reviewActivityPending=null}
function clearResult(){feedbackInvalidate("source_changed");$("reattachPreview").hidden=true;state.result=null;state.originalResult=null;state.editedResult=null;state.retry=null;state.retryPending=false;state.retrySelection.clear();state.audition=null;$("retryControls").hidden=true;$("retryComparison").hidden=true;$("exportCard").hidden=false;state.selectedLine=-1;state.playhead=0;$("resultContent").hidden=true;$("resultEmpty").hidden=false;$("resultState").textContent=tx("result.empty",{},"Chưa có kết quả");$("previewEmptyResult").hidden=false;$("timelineInfo").textContent=tx("timeline.pending",{},"Sẽ hiển thị sau khi AI hoàn tất");$("karaokePreviewControls").hidden=true;stopCaptionFrame();resetCaption();resetPlaybackRows();$("lineRows").replaceChildren();updatePlaybackPosition(true)}
function clearJob(){stopPoll();state.job=null;clearResult();$("jobStatus").hidden=true;$("workspaceTitle").textContent=tx("workspace.title",{},"Tạo phụ đề từ âm thanh");setStep(1);renderJobs()}
function newProject(preserveLyrics=false){if(state.uploading)return;clearJob();state.file=null;detachMedia();$("media").value="";$("dropzone").hidden=false;$("fileCard").hidden=true;if(!preserveLyrics){$("lyrics").value="";$("lyricsFile").value="";}updateLyrics();notice("");$("searchLines").value="";$("onlyCheck").checked=false}
function detachMedia(){stopCaptionFrame();resetCaption();if(state.player){state.player.pause();state.player.removeAttribute("src");state.player.load()}if(state.mediaUrl)URL.revokeObjectURL(state.mediaUrl);state.player=null;state.mediaUrl=null;state.previewFile=null;$("video").hidden=true;$("audio").hidden=true;$("emptyMedia").hidden=false;$("emptyMedia").querySelector(".play-symbol").textContent="▶";$("emptyMedia").querySelector("b").textContent=tx("preview.empty",{},"Chưa có media");$("emptyMedia").querySelector("span").textContent=tx("preview.choose",{},"Chọn audio/video để nghe và xem trước.");$("caption").hidden=true;state.playhead=0;$("durationBadge").textContent="00:00";$("previewNote").textContent=tx("preview.formats",{},"Backend hỗ trợ các định dạng rộng hơn trình duyệt. Nếu bản xem trước không phát được, vẫn có thể tạo timing.");updatePlaybackPosition(true);updateTransport()}
// The local preview URL deliberately discards the File MIME; bytes are decoded only as media.
function attachMedia(file){detachMedia();if(!(file instanceof File)||!file.size)return;state.previewFile=file;state.mediaUrl=URL.createObjectURL(new Blob([file],{type:"application/octet-stream"}));const video=videos.has(extension(file.name))||file.type.startsWith("video/");const player=video?$("video"):$("audio");state.player=player;player.hidden=false;player.src=state.mediaUrl;if(video)$("emptyMedia").hidden=true;else{$("emptyMedia").querySelector("b").textContent=tx("preview.audio_loaded",{},"Audio đã nhập");rawUi($("emptyMedia").querySelector("span"),file.name);$("emptyMedia").querySelector(".play-symbol").textContent="♫"}
  $("caption").classList.toggle("audio-caption",!video);
  player.load();updatePlaybackPosition(true);updateTransport();
}
function showFile(file){state.file=file;$("dropzone").hidden=!!file;$("fileCard").hidden=!file;if(file){$("fileName").textContent=file.name;$("fileSize").textContent=bytes(file.size);$("fileType").textContent=videos.has(extension(file.name))?"▶":"♫"}attachMedia(file)}
function selectFile(file){if(!file||state.uploading)return;if(!allowed.has(extension(file.name))){notify("error.media_format",{},"error","Định dạng media không được backend hỗ trợ.");return}if(!file.size||file.size>2*1024**3){notify("error.media_size",{},"error","Tệp phải có dữ liệu và không vượt quá 2 GiB.");return}clearJob();showFile(file);notice("")}
async function readLyrics(file){if(!file)return;if(extension(file.name)!=="txt"||file.size>120004){notify("error.lyrics_file",{},"error","Hãy chọn TXT UTF-8 tối đa 30.000 ký tự.");return}try{const text=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer()).replace(/^\uFEFF/,"");if(text.length>30000)throw Error(tx("error.lyrics_length",{},"Lyrics vượt quá 30.000 ký tự."));$("lyrics").value=text;updateLyrics();notify("notice.lyrics_loaded",{filename:file.name},"success","Đã nhập lyrics từ {filename}")}catch(e){notify("error.lyrics_read",{detail:e.message},"error","Không đọc được TXT: {detail}")}}
function jobName(job){return globalThis.StudioHistoryPrivacy?.displayTitle(job)||"Project "+(typeof job?.id==="string"&&/^[a-f0-9]{1,32}$/.test(job.id)?job.id.slice(0,10):"local")}
function jobMode(job){if(job.kind==="retry_check")return tx("retry.title",{},"Regenerate CHECK");if(job.params?.operation==="apply_retry")return tx("job.mode_applied",{},"Bản sửa CHECK");return job.params?.mode==="align_romaji"?tx("job.mode_align",{},"Căn lyrics"):job.params?.mode==="multilingual"?"Multilingual":"Auto Romaji"}
function upsertJob(j){const i=state.jobs.findIndex(x=>x.id===j.id);if(i<0)state.jobs.unshift(j);else state.jobs[i]=j;renderJobs()}
function renderJobs(){syncHistoryButtons();const list=$("jobsList");list.replaceChildren();if(!state.jobs.length){list.append(el("p",tx("project.history.empty",{},"Chưa có dự án."),"muted small"));return}for(const j of state.jobs){const button=el("button",undefined,"job-item"+(state.job?.id===j.id?" active":""));button.type="button";button.setAttribute("aria-label",jobName(j)+" · "+(statusNames[j.status]||j.status));button.append(el("i",undefined,"job-dot "+j.status));const desc=el("div");const title=el("b",jobName(j));title.dir="auto";desc.append(title,el("small",jobMode(j)+" · "+(statusNames[j.status]||j.status)));button.append(desc);button.addEventListener("click",()=>{if(!state.uploading)openJob(j.id)});list.append(button)}}
function syncHistoryButtons(){
  const busy=state.uploading||state.historyDeleting||!state.key;
  $("deleteProject").disabled=busy||!state.job||!terminal.has(state.job.status)||!["subtitles","karaoke","retry_check"].includes(state.job.kind);
  $("clearHistory").disabled=busy;
}
// Use an in-app modal rather than a browser-origin ("localhost says") prompt.
function confirmInApp(message,{title,accept,cancel,destructive=false}={}){
  return new Promise(resolve=>{
    const vi=document.documentElement.lang?.startsWith("vi");
    const dialog=el("dialog",undefined,"studio-confirm");
    dialog.setAttribute("aria-labelledby","studioConfirmTitle");
    dialog.setAttribute("aria-describedby","studioConfirmMessage");
    const heading=el("h2",title||(vi?"Xác nhận":"Confirm"));heading.id="studioConfirmTitle";
    const body=el("p",message);body.id="studioConfirmMessage";body.dir="auto";
    const actions=el("div",undefined,"studio-confirm-actions");
    const no=el("button",cancel||(vi?"Hủy":"Cancel")),yes=el("button",accept||(vi?"Tiếp tục":"Continue"));
    no.type=yes.type="button";no.className="quiet";yes.className=destructive?"danger":"primary";
    actions.append(no,yes);dialog.append(heading,body,actions);
    const focus=document.activeElement;let done=false;
    const finish=value=>{
      if(done)return;done=true;
      if(dialog.open)dialog.close();
      dialog.remove();if(focus?.isConnected)focus.focus({preventScroll:true});resolve(value);
    };
    no.onclick=()=>finish(false);yes.onclick=()=>finish(true);
    dialog.oncancel=e=>{e.preventDefault();finish(false)};
    dialog.onclose=()=>finish(false);
    document.body.append(dialog);
    try{dialog.showModal();no.focus()}catch{finish(false)}
  })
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
      if(!await confirmInApp(tx("history.clear_confirm",{},"Xóa toàn bộ lịch sử dự án đã hoàn tất? Tác vụ đang chạy và dữ liệu gốc được giữ nguyên.")+" ("+ids.length+")",{title:tx("history.clear",{},"Xóa lịch sử"),accept:tx("history.clear",{},"Xóa lịch sử"),cancel:tx("history.cancel",{},"Hủy"),destructive:true}))return;
      result=await json("/studio/history",{method:"DELETE",headers:{"Content-Type":"application/json"},body:JSON.stringify({ids})})
    }else{
      if(!await confirmInApp(tx("history.delete_confirm",{},"Xóa dự án này và các tệp được tạo riêng cho dự án?")+"\n"+jobName(selected),{title:tx("history.delete",{},"Xóa dự án"),accept:tx("history.delete",{},"Xóa dự án"),cancel:tx("history.cancel",{},"Hủy"),destructive:true}))return;
      result=await json("/jobs/"+encodeURIComponent(selected.id),{method:"DELETE"})
    }
    if(!Array.isArray(result.deleted)||!Array.isArray(result.skipped)||!Array.isArray(result.cleanup_pending))throw Error(tx("error.invalid_data",{},"Dữ liệu không hợp lệ"));
    const removed=new Set(result.deleted);
    for(const id of removed){state.files.delete(id);try{window.localStorage.removeItem(editTimelineKey(id))}catch{}}
    void feedbackDrafts?.removeProjects([...removed]);
    void reviewActivity?.removeProjects([...removed]);
    void localInbox?.removeProjects([...removed]);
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
async function loadModels(){
  if(!state.key)return;
  try{
    const data=await json("/models");
    const select=$("timingModel"),selected=select.value,def="timing-default";
    const list=data.items.filter(x=>x.kind==="timing_v2");
    select.replaceChildren();
    if(!list.some(x=>x.id===def))select.append(new Option(tx("advanced.default_missing",{},"Mặc định (chưa có local)"),def));
    for(const item of list){
      const label=item.id===def?tx("advanced.timing_default",{},"Timing V2 · mặc định"):(item.id.length>20?item.id.slice(0,12)+"…":item.id)+" · "+item.origin;
      select.append(new Option(label,item.id));
    }
    select.value=[...select.options].some(o=>o.value===selected)?selected:def;
  }catch(e){notify("error.models_load",{detail:e.message},"error","Không tải được model: {detail}")}
}
function upload(form){return new Promise((resolve,reject)=>{const xhr=new XMLHttpRequest();xhr.open("POST","/api/v1/subtitles/jobs");xhr.setRequestHeader("X-Aegisub-Key",state.key);xhr.upload.onprogress=e=>{if(e.lengthComputable){const p=Math.round(100*e.loaded/e.total);$("jobProgress").value=p;$("progressText").textContent=p+"%";$("stageText").textContent=tx("upload.copy",{},"Đang copy media vào backend local")}};xhr.onload=()=>{let data;try{data=JSON.parse(xhr.responseText)}catch{}if(xhr.status>=200&&xhr.status<300)resolve(data);else{if(xhr.status===401){state.key="";requestAuth()}reject(Error(errorMessage(data,tx("error.http",{code:xhr.status},"HTTP {code}"))))}};xhr.onerror=()=>reject(Error(tx("error.backend_connection",{},"Không kết nối được backend")));xhr.send(form)})}
async function submit(e){e.preventDefault();if(state.uploading)return;if(!state.key){requestAuth();return}if(!state.ready){notify("error.worker_not_ready",{},"error","Backend worker chưa sẵn sàng.");return}if(!state.file){notify("error.select_media",{},"error","Hãy chọn media trước.");$("dropzone").focus();return}const lyrics=$("lyrics").value.trim();if(!lyrics){notify("error.enter_lyrics",{},"error","Hãy dán lời bài hát hoặc nhập tệp TXT.");$("lyrics").focus();return}if(lyrics.length>30000){notify("error.lyrics_length",{},"error","Lyrics vượt quá 30.000 ký tự.");return}const track=Number($("track").value);if(!Number.isInteger(track)||track<0||track>100){notify("error.track",{},"error","Audio track không hợp lệ.");return}clearJob();const form=new FormData();form.append("media",state.file,state.file.name);form.append("mode","align_romaji");form.append("track",String(track));form.append("timing_model",$("timingModel").value);form.append("karaoke","false");form.append("device",$("device").value);form.append("manual_fusion",String($("manualFusion").checked));form.append("lyrics",lyrics);form.append("lyrics_format",$("lyricsFormat").value);form.append("studio_statistics","true");
  state.uploading=true;$("generate").disabled=true;$("newProject").disabled=true;$("replaceFile").disabled=true;$("jobStatus").hidden=false;$("statusLabel").textContent=tx("upload.importing",{},"Đang nhập media");$("stageText").textContent=tx("upload.start",{},"Bắt đầu upload…");$("jobIdText").textContent="";$("jobProgress").value=0;$("progressText").textContent="0%";$("cancelJob").hidden=true;setStep(2);notice("");const submittedFile=state.file;
  const contribution=typeof localInbox==="undefined"?null:localInbox?.begin();
  try{const job=await upload(form);if(!job?.id)throw Error(tx("error.invalid_job",{},"Backend trả về job không hợp lệ"));state.files.set(job.id,submittedFile);await openJob(job.id,job,contribution?{kind:"generate",session:contribution.session,operation:contribution.operation,job:job.id}:null);await refreshJobs()}catch(err){$("statusLabel").textContent=tx("upload.failure",{},"Upload thất bại");$("stageText").textContent=err.message;notify("error.job_create",{detail:err.message},"error","Không thể tạo job: {detail}");setStep(1)}finally{state.uploading=false;$("newProject").disabled=false;$("replaceFile").disabled=false;$("generate").disabled=!state.ready}
}
async function openJob(id,initial=null,activity=null){stopPoll();const seq=state.seq;reviewActivityPending=activity?{id,token:activity}:null;clearResult();$("jobStatus").hidden=false;$("logText").textContent=tx("job.no_log",{},"Chưa có log.");try{const job=initial||await json("/jobs/"+id);if(seq!==state.seq)return;state.job=job;const file=state.files.get(id)||state.files.get(job.params?.media_source_id)||state.files.get(job.params?.source_job_id);if(file)state.files.set(id,file);showFile(file||null);if(!file)$("previewNote").textContent=tx("preview.saved",{},"Dự án đã lưu vẫn xuất được ASS. Có thể chọn lại media đúng phiên bản để xem trước.");upsertJob(job);renderJob(job);if(terminal.has(job.status)){if(job.status==="succeeded")await loadResult(id,seq);else await loadLog(id,seq)}else state.timer=setTimeout(()=>poll(id,seq),850)}catch(e){if(seq===state.seq){notify("error.job_open",{detail:e.message},"error","Không mở được job: {detail}");$("jobStatus").hidden=true}}}
function renderJob(job){rawUi($("workspaceTitle"),jobName(job));$("jobStatus").hidden=false;$("statusLabel").textContent=statusNames[job.status]||job.status;const stage=job.progress?.stage||job.status;const percent=Math.max(0,Math.min(100,Number(job.progress?.percent)||0));$("stageText").textContent=(stageNames[stage]||stage)+(job.progress?.detail?" · "+job.progress.detail:"");$("jobProgress").value=percent;$("progressText").textContent=percent+"%";$("jobIdText").textContent=tx("job.id",{id:job.id.slice(0,12)},"Job {id}");$("cancelJob").hidden=terminal.has(job.status);$("cancelJob").disabled=!!job.cancel_requested;setStep(job.status==="succeeded"?3:2);if(job.status==="failed")notice(job.error||tx("error.job_failed",{},"Backend không xử lý được job. Xem log."),"error");else if(job.status==="cancelled")notify("notice.job_cancelled",{},"","Đã hủy job. Không có file được xuất.");}
async function poll(id,seq){if(seq!==state.seq)return;try{const job=await json("/jobs/"+id);if(seq!==state.seq)return;state.job=job;renderJob(job);upsertJob(job);if(terminal.has(job.status)){if(job.status==="succeeded")await loadResult(id,seq);else await loadLog(id,seq);return}if($("jobLog").open)await loadLog(id,seq)}catch(e){if(seq!==state.seq)return;notify("error.connection_retry",{detail:e.message},"error","Mất kết nối tạm thời: {detail}. Đang thử lại…")}if(seq===state.seq)state.timer=setTimeout(()=>poll(id,seq),1200)}
async function loadLog(id=state.job?.id,seq=state.seq){if(!id||!state.key)return;try{const res=await api("/jobs/"+id+"/log?tail_bytes=12000");const text=await res.text();if(seq===state.seq){if(text)rawUi($("logText"),text);else msgUi($("logText"),"job.no_log",{},"Chưa có log.")}}catch(e){if(seq===state.seq)rawUi($("logText"),e.message)}}
async function cancel(){if(!state.job||terminal.has(state.job.status))return;reviewActivityPending=null;const id=state.job.id;try{$("cancelJob").disabled=true;const job=await json("/jobs/"+id+"/cancel",{method:"POST"});if(state.job?.id!==id)return;state.job=job;renderJob(job);upsertJob(job);notify("notice.cancel_requested",{},"","Đã gửi yêu cầu hủy job.")}catch(e){notify("error.cancel",{detail:e.message},"error","Không hủy được: {detail}");$("cancelJob").disabled=false}}
async function loadResult(id,seq){
  try{
    let value,comparison=null;
    if(state.job?.kind==="retry_check"){
      comparison=await json("/jobs/"+id+"/artifacts/retry.json");
      value=await json("/jobs/"+comparison.source_job_id+"/artifacts/result.json");
    }else value=await json("/jobs/"+id+"/artifacts/result.json");
    if(seq!==state.seq)return;
    if(!Array.isArray(value.lines)||!value.lines.length)throw Error(tx("error.timeline_invalid",{},"Không có timeline hợp lệ"));
    feedbackInvalidate("source_changed");state.originalResult=value;state.editedResult=comparison?null:editLoadSavedResult(id,value);
    state.result=state.editedResult||value;state.retry=comparison;state.retrySelection.clear();showResult();
    if(reviewActivityPending?.id===id){const token=reviewActivityPending.token;reviewActivityPending=null;
      if(token.kind==="generate"&&state.job?.params?.mode==="align_romaji"&&state.job.status==="succeeded"){
        void localInbox?.record(token,state.job,"generate",value);
      }
      const goodRetry=token.kind==="retry"&&state.job?.kind==="retry_check"&&comparison?.source_job_id===token.job&&comparison.candidates?.some(c=>c.candidate!=null);
      const goodApply=token.kind==="regeneration"&&state.job?.params?.operation==="apply_retry"&&state.job.params.source_job_id===token.job;
      if(state.job?.status==="succeeded"&&(goodRetry||goodApply))finishReviewActivity(token);
    }
    if(comparison)notify("notice.retry_done",{},"success","Đã generate lại. Hãy so sánh và chọn phương án trước khi áp dụng.");else if(state.job?.params?.operation==="apply_retry")notify("notice.retry_saved",{},"success","Đã lưu bản sửa CHECK riêng. Bản gốc vẫn nguyên vẹn.");else notify("notice.align_done",{},"success","Đã căn timing và lưu kết quả.");
  }catch(e){if(seq===state.seq)notify("error.timeline_load",{detail:e.message},"error","Không tải được timeline: {detail}")}
}
function showResult(){const r=state.result;if(!r)return;$("reattachPreview").hidden=!!(state.previewFile&&state.player&&!state.player.error);$("karaokePreviewControls").hidden=false;$("resultEmpty").hidden=true;$("resultContent").hidden=false;$("resultState").textContent=r.manual_edited?manualLabel("Timeline đã chỉnh sửa","Edited timeline"):tx("result.ready",{},"Đã sẵn sàng xuất");$("previewEmptyResult").hidden=true;const lines=r.lines;$("lineCount").textContent=lines.length;$("unitCount").textContent=lines.reduce((n,l)=>n+(l.words?.length||0),0);$("checkCount").textContent=lines.filter(l=>l.review).length;$("recoveredCount").textContent=lines.filter(l=>l.recovered).length;$("timelineInfo").textContent=tx("timeline.count",{count:lines.length},"{count} câu đã căn");$("durationBadge").textContent=formatTime(r.duration);const chips=$("modelSummary");chips.replaceChildren();for(const [key,name] of [["manual_fusion","Timing+ Onset/Duration"],["refinement","CTC"],["duration_model","Duration"],["onset_model","Onset"],["vad","VAD"],["recovery","Recovery"],["phrase_end","Phrase-end"],["confidence_model",tx("advanced.confidence",{},"Confidence")]]){if(r[key]?.status==="applied")chips.append(el("span",name+" ✓","model-chip"))}if(r.manual_fusion?.status&&r.manual_fusion.status!=="applied"&&r.manual_fusion.status!=="off"){const chip=el("span",(r.manual_fusion.status==='mixed'?tx("result.fusion_partial",{},"Timing+ một phần"):tx("result.fusion_fallback",{},"Timing+ fallback")),"model-chip");chip.title=r.manual_fusion.reason||r.manual_fusion.note||r.manual_fusion.status;chips.append(chip)}const names=new Set(state.job?.result?.artifacts?.map(a=>a.name)||[]);for(const [id,name] of [["exportLyrics","lyrics.txt"],["exportWords","words.json"],["exportResult","result.json"]])$(id).disabled=!r.manual_edited&&!names.has(name);manualButtons();renderRows();updatePlayback();if(lines.length)selectLine(0,false);setupRetry()}
function updateRetryButtons(){
  const result=state.result,available=!!result&&!result.manual_edited&&!state.retry&&!state.retryPending&&["align_romaji","auto_romaji"].includes(state.job?.params?.mode);
  $("retrySelected").disabled=!available||!result?.lines[state.selectedLine]?.review;
  $("retryAll").disabled=!available||!result?.lines.some(l=>l.review);
  $("retryApply").disabled=state.retryPending||!state.retrySelection.size;
  $("retryApply").textContent=tx("retry.apply",{count:state.retrySelection.size},"Áp dụng đã chọn ({count})");
}
function setupRetry(){
  const comparison=state.retry;
  const supported=["align_romaji","auto_romaji"].includes(state.job?.params?.mode);
  $("retryControls").hidden=!!comparison||!!state.result.manual_edited||!supported||!state.result.lines.some(l=>l.review);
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
  if(!state.job||!state.result||state.result.manual_edited||state.retry||state.retryPending)return;
  const id=state.job.id,seq=state.seq,file=state.previewFile,strategy=$("retryStrategy").value,activity=beginReviewActivity(state.job,state.originalResult,"retry");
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
    if(seq===state.seq)await openJob(job.id,job,activity);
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
  const id=state.job.id,seq=state.seq,file=state.previewFile,activity=beginReviewActivity(state.jobs.find(j=>j.id===state.retry.source_job_id),state.originalResult,"regeneration");state.retryPending=true;updateRetryButtons();
  try{
    const job=await json("/jobs/"+id+"/apply-retry",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({indices:[...state.retrySelection]})});
    if(file)state.files.set(job.id,file);upsertJob(job);if(seq===state.seq)await openJob(job.id,job,activity);await refreshJobs();
  }catch(e){if(seq===state.seq)notify("error.apply_retry",{detail:e.message},"error","Không áp dụng được: {detail}")}
  finally{if(seq===state.seq){state.retryPending=false;updateRetryButtons()}}
}
// The result rows are immutable between explicit renders. Build a balanced
// interval index once, and touch only visible active rows on playback ticks.
let playbackSource=null,playbackIndex=null,playbackVisibleRows=new Map(),playbackActiveRows=new Map(),playbackPrimary=-1,playbackDrawBucket=null;
function buildPlaybackIndex(lines){
  const spans=lines.map((line,index)=>({start:line.start,end:line.end,index}))
    .filter(x=>Number.isFinite(x.start)&&Number.isFinite(x.end)&&x.start>=0&&x.end>x.start)
    .sort((a,b)=>a.start-b.start||a.end-b.end||a.index-b.index);
  function build(lo,hi){
    if(lo>=hi)return null;
    const mid=(lo+hi)>>1,span=spans[mid],left=build(lo,mid),right=build(mid+1,hi);
    return {span,left,right,maxEnd:Math.max(span.end,left?.maxEnd??-Infinity,right?.maxEnd??-Infinity)};
  }
  return build(0,spans.length);
}
function playbackHits(index,cs){
  if(!Number.isFinite(cs)||cs<0)return [];
  const hits=[];
  function visit(node){
    if(!node||node.maxEnd<=cs)return;
    visit(node.left);
    const s=node.span;
    if(s.start>cs)return;
    if(cs<s.end)hits.push(s);
    visit(node.right);
  }
  visit(index);
  return hits.sort((a,b)=>a.index-b.index);
}
function currentMediaPosition(player){
  if(!player||player.error||player.readyState<1||!Number.isFinite(player.currentTime)||player.currentTime<0)return null;
  // Media clocks have fractional centiseconds. Quantize to microseconds to
  // remove floating multiplication noise at exact ASS centisecond boundaries.
  return Math.round(player.currentTime*1e6)/1e4;
}
function resetPlaybackRows(){
  playbackSource=null;playbackIndex=null;playbackVisibleRows=new Map();playbackActiveRows=new Map();playbackPrimary=-1;playbackDrawBucket=null;
}
function updatePlaybackRows(cs){
  const lines=state.result?.lines;
  if(lines!==playbackSource){playbackSource=lines;playbackIndex=lines?buildPlaybackIndex(lines):null}
  const active=new Map();
  if(cs!==null&&!state.player?.ended)for(const span of playbackHits(playbackIndex,cs)){
    if(playbackVisibleRows.has(span.index))active.set(span.index,((cs-span.start)/(span.end-span.start)*100).toFixed(2)+"%");
  }
  for(const i of playbackActiveRows.keys())if(!active.has(i)){
    const entry=playbackVisibleRows.get(i);
    if(entry){entry.row.classList.remove("playback-active");entry.row.style.removeProperty("--playback-progress");entry.pointer.setAttribute("aria-hidden","true")}
  }
  for(const [i,value] of active){
    const entry=playbackVisibleRows.get(i);
    if(!playbackActiveRows.has(i)){entry.row.classList.add("playback-active");entry.pointer.setAttribute("aria-hidden","false")}
    if(playbackActiveRows.get(i)!==value)entry.row.style.setProperty("--playback-progress",value);
  }
  // All overlapping visible rows get a status icon. Only the first in table
  // order is aria-current, so assistive technology has one primary item.
  const primary=active.keys().next().value??-1;
  if(primary!==playbackPrimary){
    playbackVisibleRows.get(playbackPrimary)?.row.removeAttribute("aria-current");
    playbackVisibleRows.get(primary)?.row.setAttribute("aria-current","time");
    playbackPrimary=primary;
  }
  playbackActiveRows=active;
}
function updatePlaybackPosition(force=false){
  const cs=currentMediaPosition(state.player);
  if(cs!==null)state.playhead=cs;
  const label=formatTime(Math.floor(state.playhead)),clock=$("playheadTime");
  if(clock.textContent!==label)clock.textContent=label;
  updatePlaybackRows(cs);
  // Repaint the canvas immediately on media events and at most every 5 cs
  // during animation; row progress and caption use the same actual clock.
  const bucket=Math.floor(state.playhead/5);
  if(force||bucket!==playbackDrawBucket){playbackDrawBucket=bucket;drawTimeline()}
}
function rowCell(tr,v,cls){const td=el("td",v,cls);tr.append(td);return td}
function renderRows(){const body=$("lineRows");resetPlaybackRows();body.replaceChildren();if(!state.result)return;const search=$("searchLines").value.trim().toLowerCase();let shown=0;state.result.lines.forEach((line,i)=>{if($("onlyCheck").checked&&!line.review)return;if(search&&!line.text.toLowerCase().includes(search))return;shown++;const tr=el("tr");tr.dataset.index=String(i);tr.tabIndex=0;if(i===state.selectedLine)tr.classList.add("selected");const number=rowCell(tr,i+1);const pointer=el("span","▸","playback-row-indicator");pointer.title=manualLabel("Vị trí phát hiện tại","Current playback position");pointer.setAttribute("role","img");pointer.setAttribute("aria-label",pointer.title);pointer.setAttribute("aria-hidden","true");number.prepend(pointer);playbackVisibleRows.set(i,{row:tr,pointer});if(editKaraokeSummary(line).karaoke)number.append(editKaraokeMark(line));rowCell(tr,formatTime(line.start));rowCell(tr,formatTime(line.end));editMarkedLyrics(rowCell(tr,""),line).dir="auto";const review=rowCell(tr,"");if(line.review)review.append(el("span","CHECK","badge warn"));else if(line.edited)review.append(el("span","EDITED","badge edited"));else review.append(el("span","OK","badge"));if(line.recovered)review.append(el("span","+" ,"badge recover"));const c=rowCell(tr,Number.isFinite(line.confidence)?Math.round(line.confidence*100)+"%":"—","confidence-number");c.title=tx("table.confidence_tooltip",{},"Ước lượng xác suất ít nhất 90% đơn vị khớp lời và onset ±100 ms. Không phải độ đúng tuyệt đối.");tr.addEventListener("click",()=>selectLine(i,true));tr.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();selectLine(i,true)}});body.append(tr)});$("filteredCount").textContent=tx("search.count",{shown,total:state.result.lines.length},"{shown}/{total} câu");$("noMatches").hidden=shown!==0;updatePlaybackRows(currentMediaPosition(state.player))}
function selectLine(i,seek){const line=state.result?.lines[i];if(!line)return;state.audition=null;state.selectedLine=i;updateRetryButtons();document.querySelectorAll("#lineRows tr").forEach(tr=>tr.classList.toggle("selected",Number(tr.dataset.index)===i));const out=$("lineDetail");out.replaceChildren();out.append(el("b",tx("table.line_detail",{index:i+1,start:formatTime(line.start),end:formatTime(line.end)},"Câu {index} · {start} – {end}")));if(line.review){out.append(el("p","CHECK: "+(line.review_reasons||[]).map(x=>reasonNames[x]||x).join(" · ")))}if(line.edited&&!line.review)out.append(el("p",manualLabel("EDITED · Đã chỉnh sửa thủ công","EDITED · Manually corrected")));if(Number.isFinite(line.confidence))out.append(el("p",tx("table.calibrated_confidence",{percent:Math.round(line.confidence*100)},"Confidence hiệu chỉnh: {percent}%")));const units=el("div",undefined,"units");for(const w of line.words||[]){const item=el("span",undefined,"unit");item.append(el("b",w.text),el("small",Math.round((w.end-w.start)*10)+" ms"));units.append(item)}out.append(units);if(seek){seekTo(line.start);if(state.player){state.player.play().catch(()=>{})}}else updateCaption()}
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
  if(state.captionFrame!==null||currentMediaPosition(state.player)===null||state.player.paused||state.player.ended||!state.result)return;
  state.captionFrame=requestAnimationFrame(()=>{
    state.captionFrame=null;updatePlaybackPosition();updateCaption();requestCaptionFrame();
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
  $("reattachPreview").hidden=!state.result||!!(state.previewFile&&player&&!player.error);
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
  updatePlaybackPosition(true);updateCaption();updateTransport();requestCaptionFrame();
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
function safeBase(ass=false){return globalThis.StudioHistoryPrivacy?.exportBase(state.job,ass)||"project-"+(typeof state.job?.id==="string"&&/^[a-f0-9]{1,32}$/.test(state.job.id)?state.job.id.slice(0,10):"local")}
async function download(path,name,button){if(!state.job||!state.result)return;const id=state.job.id,activity=beginReviewActivity(state.job,state.originalResult,"export",path.startsWith("/render"),state.result);button.disabled=true;try{const local=state.result.manual_edited?editExportPayload(state.result,path):null;const blob=local?new Blob([local.content],{type:local.type}):await (await api("/jobs/"+id+path)).blob();const url=URL.createObjectURL(blob);const a=el("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);if(state.job?.id===id)finishReviewActivity(activity);notify("notice.exported",{filename:name},"success","Đã xuất {filename}")}catch(e){notify("error.export",{detail:e.message},"error","Xuất file thất bại: {detail}")}finally{button.disabled=false}}
function reattach(file){if(!file||!state.job||!state.result)return;const params=state.job.params||{};if(!allowed.has(extension(file.name))){notify("error.preview_media",{},"error","Media xem trước không hợp lệ.");return}if(params.original_filename&&file.name!==params.original_filename){notify("error.preview_name",{filename:params.original_filename},"error","Tên media không khớp bản đã nhập: {filename}");return}if(params.media_size_bytes&&file.size!==params.media_size_bytes){notify("error.preview_size",{},"error","Kích thước media không khớp bản đã nhập.");return}state.files.set(state.job.id,file);attachMedia(file);$("reattachPreview").hidden=true;$("previewNote").textContent=tx("preview.reattached",{},"Media xem trước đã được chọn lại; không upload hoặc chạy AI lại. Hãy chắc chắn đúng bản gốc.");notify("notice.preview_attached",{},"success","Đã kết nối media với timeline.")}
function reuseLyrics(){if(!state.result)return;const text=state.result.lines.map(l=>l.words?.length?l.words.map(w=>w.text).join("|"):l.text).join("\n");const file=state.files.get(state.job?.id);newProject();$("lyrics").value=text.slice(0,30000);$("lyricsFormat").value="romaji";updateLyrics();if(file)showFile(file);else notify("notice.reuse_lyrics",{},"","Đã chuyển lyrics. Hãy chọn lại media đúng phiên bản.");$("lyrics").focus()}

function refreshLocale(){
  learningStatusUI?.refresh();
  feedbackDraftUI?.refresh();
  reviewActivityUI?.refresh();
  if($("manualEdit"))manualButtons();
  const engine=globalThis.StudioI18n;if(!engine)return;
  if($("languageSelect"))$("languageSelect").value=engine.getLocale();
  renderJobs();updateLyrics();
  if(state.job){renderJob(state.job)}else if(state.uploading){msgUi($("statusLabel"),"upload.importing");msgUi($("stageText"),"upload.copy")}else{msgUi($("workspaceTitle"),"workspace.title",{},"Tạo phụ đề từ âm thanh")}
  if(!state.player){msgUi($("emptyMedia").querySelector("b"),"preview.empty",{},"Chưa có media");msgUi($("emptyMedia").querySelector("span"),"preview.choose",{},"Chọn audio/video để nghe và xem trước.")}
  else if(state.player===$("audio")){msgUi($("emptyMedia").querySelector("b"),"preview.audio_loaded",{},"Audio đã nhập");rawUi($("emptyMedia").querySelector("span"),state.previewFile?.name||"")}
  if(state.player?.error)msgUi($("previewNote"),"preview.unsupported");else if(state.result&&!state.previewFile)msgUi($("previewNote"),"preview.saved");else msgUi($("previewNote"),"preview.formats");
  if(state.result){
    if(state.result.manual_edited)rawUi($("resultState"),manualLabel("Timeline đã chỉnh sửa","Edited timeline"));else msgUi($("resultState"),state.retry?"retry.comparing":"result.ready");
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
  globalThis.StudioHistoryPrivacy?.install({getJob:()=>state.job,json:(...args)=>json(...args),confirm:(...args)=>confirmInApp(...args),onLocale:fn=>globalThis.StudioI18n?.onChange?.(fn),onDisplay:(id,data)=>{const job=state.job?.id===id?state.job:state.jobs.find(j=>j.id===id);if(!job)return;const updated={...job,studio_display:data};if(state.job?.id===id){state.job=updated;rawUi($("workspaceTitle"),jobName(updated))}upsertJob(updated)}});
  $("retrySelected").addEventListener("click",()=>startRetry([state.selectedLine]));
  $("retryAll").addEventListener("click",()=>startRetry(null));
  $("retryBack").addEventListener("click",()=>{if(state.retry){const id=state.retry.source_job_id;if(state.previewFile)state.files.set(id,state.previewFile);openJob(id)}});
  $("retrySelectAll").addEventListener("click",()=>{if(!state.retry)return;const available=state.retry.candidates.filter(c=>c.candidate);const all=available.every(c=>state.retrySelection.has(c.index));state.retrySelection.clear();if(!all)for(const c of available)state.retrySelection.add(c.index);document.querySelectorAll("[data-retry-index]").forEach(cb=>{cb.checked=state.retrySelection.has(Number(cb.dataset.retryIndex))});updateRetryButtons()});
  $("retryApply").addEventListener("click",applyRetry);
  if(document.querySelector('meta[name="aegisub-studio-container"]')?.content==="1"){$("device").querySelector('option[value="cuda"]').disabled=true;$("device").value="cpu"}$("reattachPreview").addEventListener("click",()=>$("previewSource").click());$("previewSource").addEventListener("change",e=>{reattach(e.target.files[0]);e.target.value=""});$("dropzone").addEventListener("click",()=>$("media").click());$("replaceFile").addEventListener("click",()=>$("media").click());$("media").addEventListener("change",e=>selectFile(e.target.files[0]));for(const type of ["dragenter","dragover"]){$("dropzone").addEventListener(type,e=>{e.preventDefault();$("dropzone").classList.add("dragover")})}for(const type of ["dragleave","drop"]){$("dropzone").addEventListener(type,e=>{e.preventDefault();$("dropzone").classList.remove("dragover");if(type==="drop")selectFile(e.dataTransfer.files[0])})}$("loadLyrics").addEventListener("click",()=>$("lyricsFile").click());$("lyricsFile").addEventListener("change",e=>readLyrics(e.target.files[0]));$("lyrics").addEventListener("input",updateLyrics);$("projectForm").addEventListener("submit",submit);$("newProject").addEventListener("click",()=>newProject());$("refreshJobs").addEventListener("click",()=>refreshJobs());$("deleteProject").addEventListener("click",()=>deleteHistory(false));$("clearHistory").addEventListener("click",()=>deleteHistory(true));$("loadMoreJobs").addEventListener("click",()=>refreshJobs(true));$("cancelJob").addEventListener("click",cancel);$("refreshLog").addEventListener("click",()=>loadLog());$("jobLog").addEventListener("toggle",()=>{if($("jobLog").open)loadLog()});$("searchLines").addEventListener("input",renderRows);$("onlyCheck").addEventListener("change",renderRows);$("timeline").addEventListener("click",e=>{const bounds=e.currentTarget.getBoundingClientRect();const fraction=(e.clientX-bounds.left)/bounds.width;seekTo(fraction*duration())});for(const player of [$("video"),$("audio")]){player.addEventListener("loadedmetadata",()=>{if(player!==state.player)return;$("durationBadge").textContent=formatTime(player.duration*100);updatePlayback()});for(const event of ["timeupdate","seeking","seeked","play","playing","ratechange","pause","ended","durationchange","volumechange","emptied","loadeddata"]){player.addEventListener(event,()=>{if(player!==state.player)return;if(event==="pause"||event==="ended")stopCaptionFrame();updatePlayback()})}player.addEventListener("error",()=>{if(player!==state.player)return;stopCaptionFrame();updatePlaybackPosition(true);updateCaption();updateTransport();$("previewNote").textContent=tx("preview.unsupported",{},"Trình duyệt không phát được định dạng này. Backend vẫn có thể xử lý media.")})}$("karaokePreviewMode").addEventListener("change",()=>{stopCaptionFrame();updatePlayback()});new ResizeObserver(drawTimeline).observe($("timeline"));$("exportAss").addEventListener("click",()=>{const mode=document.querySelector('input[name="exportMode"]:checked').value;download("/render?karaoke="+(mode!=="plain")+"&tag="+(mode==="plain"?"kf":mode),safeBase(true)+(mode==="plain"?"":("_karaoke-"+mode))+".ass",$("exportAss"))});for(const [id,artifact,suffix] of [["exportLyrics","lyrics.txt",".txt"],["exportWords","words.json",".words.json"],["exportResult","result.json",".result.json"]])$(id).addEventListener("click",()=>download("/artifacts/"+artifact,safeBase()+suffix,$(id)));$("reuseLyrics").addEventListener("click",reuseLyrics);$("authButton").addEventListener("click",requestAuth);$("authDialog").addEventListener("close",()=>{if($("authDialog").returnValue==="connect"){state.key=$("apiKeyInput").value.trim();$("apiKeyInput").value="";refreshJobs();loadModels()}});window.addEventListener("beforeunload",()=>{if(state.mediaUrl)URL.revokeObjectURL(state.mediaUrl)});}
const EDIT_HEADER="[Script Info]\nTitle: Aegisub AI\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Lyrics,Arial,68,&H0049E8FF,&H00FFFFFF,&H00201712,&H88000000,-1,0,0,0,100,100,0,0,1,3,1,2,65,65,75,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n";

// Manual editor. The immutable source job and its retry/export actions stay separate.
function editStamp(cs) {
  const pad=n=>String(n).padStart(2,"0");
  return Math.floor(cs/360000)+":"+pad(Math.floor(cs/6000)%60)+":"+pad(Math.floor(cs/100)%60)+"."+pad(cs%100);
}
function editTime(value) {
  const m=/^(?:(\d+):)?(\d{1,2}):([0-5]\d)[.,](\d\d)$/.exec(value.trim());
  if(!m || Number(m[2])>=60)return NaN;
  return ((Number(m[1]||0)*60+Number(m[2]))*60+Number(m[3]))*100+Number(m[4]);
}
function editValid(line) {
  if(!line||!Number.isSafeInteger(line.start)||!Number.isSafeInteger(line.end)||line.start<0||line.end<=line.start||line.end>3599999||!line.text.trim())return false;
  let cursor=line.start;
  return line.words.every(w=>{
    const valid=Number.isSafeInteger(w.start)&&Number.isSafeInteger(w.end)&&cursor<=w.start&&w.start<w.end&&w.end<=line.end&&w.text.length>0;
    cursor=w.end;
    return valid;
  }) && (!line.words.length||line.words.map(w=>w.text).join("").trim()===line.text.trim());
}
function editStatus(line){
  return line?.review?"CHECK":line?.edited?"EDITED":"OK";
}
// Compare only actual subtitle payload, not derived rest metadata.
function editPayload(line){
  return [line.start,line.end,line.text,line.words.map(w=>[w.text,w.start,w.end])];
}
// A validated manual correction resolves CHECK, not a provisional or no-op edit.
function editCommittedLine(previous,next){
  const line={...next};
  if(previous?.review&&(!line.review||JSON.stringify(editPayload(previous))!==JSON.stringify(editPayload(line)))){
    line.review=false;line.edited=true;
  }else if(line.review)delete line.edited;
  else if(previous?.edited||line.edited)line.edited=true;
  else delete line.edited;
  return line;
}
function editResultRows(result){
  return (result?.lines||[]).map(l=>({start:l.start,end:l.end,text:l.text,review:!!l.review,
    ...(l.edited&&!l.review?{edited:true}:{}),words:(l.words||[]).some(w=>w.plain)?[]:
    (l.words||[]).map(w=>({text:w.text,start:w.start,end:w.end,...(editIsRest(w)?{rest:true}:{})}))}));
}
function editRowKey(line){return JSON.stringify([editPayload(line),editStatus(line)])}
function editSameRows(a,b){return a.length===b.length&&a.every((l,i)=>editRowKey(l)===editRowKey(b[i]))}
function editBuildResult(base,rows,jobId){
  const exact=new Map();
  editResultRows(base).forEach((l,i)=>{
    const key=editRowKey(l),bucket=exact.get(key)||[];bucket.push(base.lines[i]);exact.set(key,bucket);
  });
  const lines=rows.map(l=>{
    const bucket=exact.get(editRowKey(l));
    return bucket?.length?bucket.shift():{...l,words:l.words.map(w=>({...w})),manual_edit:true};
  });
  const result={...base,lines,duration:rows.reduce((end,l)=>Math.max(end,l.end),Number(base.duration)||0),
    manual_edited:true,source_job_id:jobId};
  delete result.export;delete result.ass;
  return result;
}
function editTimelineKey(id){return "studio.manual.timeline.v1:"+id}
function editStorageRevision(id,store=window.localStorage){
  return {current:store.getItem(editTimelineKey(id)),legacy:store.getItem("studio.manual.v1:"+id)};
}
function editCheckRevision(id,expected,store=window.localStorage){
  const actual=editStorageRevision(id,store);
  if(!expected||actual.current!==expected.current||actual.legacy!==expected.legacy)
    throw Object.assign(Error("saved_revision_changed"),{code:"saved_revision_changed"});
  return actual;
}
function editWriteRevision(id,lines,origin,expected,store=window.localStorage){
  const actual=editCheckRevision(id,expected,store);
  const raw=JSON.stringify({version:1,lines,source_job_id:id,origin});
  // One atomic browser Storage write. Do not mutate visible results until
  // it succeeds; no duplicated previous revision is persisted.
  store.setItem(editTimelineKey(id),raw);
  return {current:raw,legacy:actual.legacy};
}
// The ordinary loader and explicit review share the same saved revision read.
// Strict review does not accept malformed/unknown provenance; the ordinary
// editor retains its existing tolerant legacy restore behavior.
function editReadSavedTimeline(id,strict=false){
  try{
    const currentKey=editTimelineKey(id),legacyKey="studio.manual.v1:"+id;
    const current=window.localStorage.getItem(currentKey);
    const key=current===null?legacyKey:currentKey;
    const raw=current??window.localStorage.getItem(legacyKey);
    if(raw===null)return {status:"missing"};
    const stored=JSON.parse(raw);
    if(!Array.isArray(stored?.lines)||!stored.lines.length||!stored.lines.every(editValid))return {status:"invalid"};
    const origin=["editor","imported","legacy"].includes(stored.origin)?stored.origin:"legacy";
    if(strict&&(key===currentKey&&stored.version!==1||key===legacyKey&&stored.version!=null&&stored.version!==1||
       stored.source_job_id!=null&&stored.source_job_id!==id||
       stored.origin!=null&&(!["editor","imported","legacy"].includes(stored.origin)||stored.source_job_id!==id)))
      return {status:"invalid"};
    return {status:"ready",job_id:id,key,raw,rows:editResultRows(stored),origin};
  }catch{return {status:"invalid"}}
}
function editLoadSavedResult(id,base){
  try{
    const saved=editReadSavedTimeline(id);
    if(saved.status==="ready"&&(saved.origin==="imported"||!editSameRows(editResultRows(base),saved.rows)))return editBuildResult(base,saved.rows,id);
  }catch{/* Ignore incompatible source; ordinary editor remains intact. */}
  return null;
}
let feedbackAdapter=null,feedbackUI=null,feedbackDrafts=null,feedbackDraftUI=null;
function feedbackInvalidate(reason){
  try{feedbackAdapter?.invalidate(reason)}catch{/* Feedback must never interrupt normal Studio actions. */}
}
function feedbackReviewAdapter(){
  if(!globalThis.StudioFeedbackSnapshot||!globalThis.StudioFeedbackContract)
    throw Object.assign(Error("feedback_unavailable"),{code:"feedback_unavailable"});
  if(!feedbackAdapter)feedbackAdapter=StudioFeedbackSnapshot.createReviewAdapter({
    readContext:()=>({job:state.job,original:state.originalResult,edited:state.editedResult,
      sequence:state.seq,busy:!!(state.uploading||state.retry||state.retryPending||
        state.historyDeleting||$("manualDialog")?.open)}),
    readSaved:id=>editReadSavedTimeline(id,true),
    loadJob:id=>json("/jobs/"+id),
    loadOriginal:id=>json("/jobs/"+id+"/artifacts/result.json")
  });
  return feedbackAdapter;
}
function installFeedbackSnapshot(){
  // Inert facade for the explicit F2 review UI. No reads, hashing or API
  // requests until begin/check is deliberately called by that UI.
  globalThis.StudioFeedbackReview=Object.freeze({
    begin:()=>feedbackReviewAdapter().begin(),
    check:snapshot=>feedbackReviewAdapter().check(snapshot),
    invalidate:feedbackInvalidate,
    onInvalidate:handler=>feedbackReviewAdapter().onInvalidate(handler)
  });
  window.addEventListener("storage",e=>{
    const id=state.job?.id;
    if(id&&(e.key===null||e.key===editTimelineKey(id)||e.key==="studio.manual.v1:"+id))
      feedbackInvalidate("saved_revision_changed");
  });
}
let reviewActivity=null,reviewActivityUI=null,reviewActivityPending=null;
function installReviewActivity(){
  if(!globalThis.StudioReviewActivity)return;
  try{
    reviewActivity=StudioReviewActivity.browserController(document.querySelector('meta[name="aegisub-feedback-workspace"]')?.content);
    const button=el("button",undefined,"quiet");button.type="button";button.id="reviewActivitySettings";
    $("historyPrivacy").insertAdjacentElement("afterend",button);
    reviewActivityUI=StudioReviewActivity.install({controller:reviewActivity,button,labels:manualLabel,
      jobs:()=>state.jobs,confirm:confirmInApp,
      openReview:async id=>{await openJob(id);if(state.job?.id===id&&!$("feedbackReview")?.hidden)$("feedbackReview")?.click()}});
  }catch{/* Optional activity must never affect normal Studio actions. */}
}
const localActivityTokens=new WeakMap();
function beginReviewActivity(job,original,kind,captureInbox=true,capturedResult=original){
  try{
    const local=reviewActivity?.begin(job,original,kind);
    const session=captureInbox&&kind!=="edited_save"&&job?.params?.mode==="align_romaji"?localInbox?.begin():null;
    if(!session)return local||null;
    const token={kind,job:job.id,...session,lines:capturedResult?.lines?.map(x=>({review:x.review}))};
    if(local)localActivityTokens.set(token,local);
    return token;
  }catch{return null}
}
function finishReviewActivity(token){
  if(!token)return;
  try{
    if(token.session)void localInbox?.record(token,{id:token.job},token.kind,token);
    const local=token.session?localActivityTokens.get(token):token;
    if(local)void reviewActivity?.complete(local).catch(()=>{});
  }catch{}
}
function installFeedbackDrafts(){
  if(!globalThis.StudioFeedbackDrafts||!globalThis.StudioFeedbackSnapshot||!globalThis.StudioFeedbackDiff)return;
  try{
    feedbackDrafts=StudioFeedbackDrafts.browserController(document.querySelector('meta[name="aegisub-feedback-workspace"]')?.content);
    const button=el("button",undefined,"quiet");button.type="button";button.id="feedbackDraftSettings";
    $("connection").insertAdjacentElement("beforebegin",button);
    feedbackDraftUI=StudioFeedbackDrafts.install({controller:feedbackDrafts,button,labels:manualLabel,
      openReview:async id=>{await openJob(id);if(state.job?.id===id&&!$("feedbackReview")?.hidden)$("feedbackReview")?.click()}});
  }catch{/* Draft support can never disable the editor. */}
}
function captureFeedbackDraft({job,original,previousRows,written,sequence}){
  if(!feedbackDrafts)return;
  const saved=editReadSavedTimeline(job.id,true);
  if(saved.status!=="ready"||saved.raw!==written)return;
  const isCurrent=()=>state.seq===sequence&&state.job?.id===job.id&&state.originalResult===original&&
    state.job?.params?.track===job.params?.track&&state.job?.params?.source_job_id===job.params?.source_job_id&&
    state.job?.params?.retry_job_id===job.params?.retry_job_id&&
    !state.retry&&!state.retryPending&&!state.historyDeleting&&editReadSavedTimeline(job.id,true).raw===written;
  void feedbackDrafts.capture({job,original,saved,previousRows,isCurrent}).then(result=>{
    if(result.status==="unavailable")notice(manualLabel("Không lưu được bản nháp feedback; timeline và xuất ASS không bị ảnh hưởng.","Feedback draft storage unavailable; saved timeline and ASS export are unaffected."),"error",true);
  }).catch(()=>{/* Draft errors must never reclassify a successful Save. */});
}
function installFeedbackUI(){
  if(!globalThis.StudioFeedbackUI||!globalThis.StudioFeedbackReview||!globalThis.StudioFeedbackDiff)return;
  const button=el("button",undefined,"manual-open");button.type="button";button.id="feedbackReview";
  $("manualOriginal").insertAdjacentElement("afterend",button);
  feedbackUI=StudioFeedbackUI.install({review:StudioFeedbackReview,diff:StudioFeedbackDiff,button,
    labels:manualLabel,draftMatch:snapshot=>feedbackDrafts?.match(snapshot),
    context:()=>({id:state.job?.id,file:state.previewFile,pause:()=>state.player?.pause(),
      timelineBytes:id=>{try{if(!id)return null;return [editTimelineKey(id),"studio.manual.v1:"+id].reduce((n,k)=>n+new TextEncoder().encode(window.localStorage.getItem(k)||"").length,0)}catch{return null}},
      available:!!(state.job?.status==="succeeded"&&state.originalResult&&!state.retry&&!state.retryPending)}),
    request:async(path,options={})=>{
      if(!state.key)throw Object.assign(Error("feedback_auth"),{status:401});
      const response=await fetch("/api/v1"+path,{...options,headers:{...credentials(),...(options.headers||{})},cache:"no-store"});
      if(!response.ok)throw Object.assign(Error("feedback_request_failed"),{status:response.status});
      return response.json();
    }});
  feedbackUI.refresh();
}
let learningStatusUI=null,localInbox=null;
function installLocalInbox(){
  try{
    const workspace=document.querySelector('meta[name="aegisub-feedback-workspace"]')?.content;
    if(!/^[a-f0-9]{64}$/.test(workspace)||!navigator.locks)return;
    const key="studio.karaoke.local-inbox.v1:"+workspace;
    const authority=StudioLearningStatus.browserInboxAuthority({key,storage:localStorage,onChange:()=>{void localInbox?.maintain()}});
    localInbox=StudioLearningStatus.createLocalInbox({storage:localStorage,key,authority,
      lock:fn=>navigator.locks.request(key,fn)});
    void localInbox.maintain();
  }catch{localInbox=null}
}
function installLearningStatus(){
  if(!globalThis.StudioLearningStatus)return;
  const button=el("button",undefined,"quiet");button.type="button";button.id="learningStatus";
  $("connection").insertAdjacentElement("beforebegin",button);
  button.setAttribute("aria-haspopup","dialog");
  installLocalInbox();
  learningStatusUI=StudioLearningStatus.install({button,labels:manualLabel,sharing:localInbox});
  document.body.classList.add("learning-hub-ready");
}
let personalProfileUI=null;
function personalProfileContext(){
  const job=state.job,original=state.originalResult,result=state.editedResult||original;
  const saved=job?.id?editReadSavedTimeline(job.id,true):null;
  const playerEnd=Number.isFinite(state.player?.duration)?Math.floor(state.player.duration*100):0;
  return {job,original,result,saved,sequence:state.seq,rows:editResultRows(result),file:state.previewFile,
    mediaEnd:playerEnd||Math.floor(Number(original?.duration)||0),
    busy:!!(state.retry||state.retryPending||state.uploading||state.historyDeleting||$("manualDialog")?.open),
    pause:()=>state.player?.pause()};
}
function installPersonalProfile(){
  if(!globalThis.StudioPersonalProfile||!globalThis.StudioPersonalProfileUI)return;
  const button=el("button",undefined,"manual-open");button.type="button";button.id="personalProfile";
  ($("feedbackReview")||$("manualOriginal")).insertAdjacentElement("afterend",button);
  personalProfileUI=StudioPersonalProfileUI.install({button,context:personalProfileContext,labels:manualLabel,
    available:()=>!!(state.job?.status==="succeeded"&&state.originalResult&&!state.retry&&!state.retryPending),
    stamp:editStamp,renderASS:editASS});
}
function editExportPayload(result,path){
  const rows=editResultRows(result);
  if(path.startsWith("/render?")){
    const mode=path.includes("karaoke=false")?"plain":/(?:[?&])tag=k(?:&|$)/.test(path)?"k":"kf";
    return {content:editASS(rows,mode),type:"text/plain;charset=utf-8"};
  }
  if(path==="/artifacts/lyrics.txt")return {content:rows.map(l=>l.text).join("\n"),type:"text/plain;charset=utf-8"};
  if(path==="/artifacts/words.json"){
    const words=rows.flatMap(l=>l.words.length?l.words:[{text:l.text,start:l.start,end:l.end,plain:true}]);
    return {content:JSON.stringify({format:"aegisub-words-1",duration:result.duration,source:"manual_editor",words},null,2),type:"application/json"};
  }
  if(path==="/artifacts/result.json")return {content:JSON.stringify(result,null,2),type:"application/json"};
  throw Error("Unsupported edited timeline export");
}
function editRetime(line,start,end){
  // A line-edge edit changes the outer extent, not the absolute interior
  // syllable boundaries. Keep authored gaps instead of stretching the voice.
  if(!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start<0||
     end<=start||end>3599999)return null;
  const words=line.words.map((w,i)=>({...w,
    start:i===0&&w.start===line.start?start:Math.max(start,w.start),
    end:i===line.words.length-1&&w.end===line.end?end:Math.min(end,w.end)}));
  const next={...line,start,end,words};
  // Unlike Aegisub, Studio's manual/snapshot contract requires positive
  // unit durations. Reject a line edit that would swallow any unit.
  return words.length&&!editValid(next)?null:next;
}
function editUnits(text,start,end){
  const parts=text.match(/\S+\s*/gu)||[];
  return parts.map((text,i)=>({text,start:start+Math.round((end-start)*i/parts.length),end:start+Math.round((end-start)*(i+1)/parts.length)}));
}
// Only offer actual grapheme boundaries; engines without Segmenter safely
// expose the entire text as one grapheme rather than cutting a surrogate/mark.
function editIsRest(word){return !!word&&typeof word.text==="string"&&word.text.length>0&&!word.text.trim()}
function editKaraokeSummary(line){
  const words=line?.words||[],karaoke=words.length>0&&!words.some(w=>w.plain),rests=karaoke?words.filter(editIsRest).length:0;
  return {karaoke,spoken:karaoke?words.length-rests:0,rests};
}
// Display-only notes mark each actual timed unit, including authored rests.
// Empty timing gaps remain in the tag editor, not in the lyric text.
function editMarkedLyrics(cell,line){
  if(!editKaraokeSummary(line).karaoke||line.words.map(w=>w.text).join("").trim()!==line.text.trim()){
    cell.textContent=line.text;return cell;
  }
  cell.textContent="";
  for(const w of line.words){
    const mark=el("span","♪","karaoke-unit-marker");
    mark.setAttribute("aria-hidden","true");
    cell.append(mark,document.createTextNode(w.text));
  }
  cell.setAttribute("aria-label",line.text);
  return cell;
}
function editTaggedText(line,mode="k"){
  // A plain fallback avoids changing unsupported literal override characters.
  if(!editKaraokeSummary(line).karaoke||!editValid(line)||
     line.words.some(w=>/[{}\\\r\n\t]/.test(w.text)))return line.text;
  let pos=line.start,text="";
  for(const w of line.words){
    if(w.start>pos)text+="{\\k"+(w.start-pos)+"}";
    text+="{\\"+(mode==="kf"?"kf":"k")+(w.end-w.start)+"}"+w.text;
    pos=w.end;
  }
  if(pos<line.end)text+="{\\k"+(line.end-pos)+"}";
  return text;
}
function editParseTaggedText(line,raw){
  if(!/^(?:\{\\(?:kf|k)\d+\}[^{}\\\r\n\t]*)+$/.test(raw))return null;
  let pos=line.start,text="";const words=[];
  for(const m of raw.matchAll(/\{\\(?:kf|k)(\d+)\}([^{}\\\r\n\t]*)/g)){
    const duration=Number(m[1]),end=pos+duration;
    if(!Number.isSafeInteger(duration)||duration<1||end>line.end)return null;
    if(m[2]){const w={text:m[2],start:pos,end};if(editIsRest(w))w.rest=true;words.push(w)}
    text+=m[2];pos=end;
  }
  const next={...line,text,words};
  return pos===line.end&&words.length&&editValid(next)?next:null;
}
function editTaggedCaret(raw,offset){
  // Convert a raw editor caret to an ordinary lyric offset. A caret
  // inside an override itself has no unambiguous text split position.
  let n=0,pos=0;
  for(const m of raw.matchAll(/\{\\(?:kf|k)\d+\}/g)){
    if(offset<=m.index)return n+offset-pos;
    n+=m.index-pos;
    if(offset<m.index+m[0].length)return null;
    pos=m.index+m[0].length;
  }
  return n+offset-pos;
}
function editKaraokeMark(line,withCount=false){
  const k=editKaraokeSummary(line),mark=el("span",k.karaoke?"♪"+(withCount?" "+k.spoken:""):"—","karaoke-row-mark"+(k.karaoke?" is-karaoke":""));
  mark.title=k.karaoke?manualLabel("Có karaoke (\\k / \\kf): ","Karaoke (\\k / \\kf): ")+k.spoken+
    manualLabel(" âm, "," units, ")+k.rests+manualLabel(" nhịp nghỉ"," rests"):manualLabel("Phụ đề thường","Plain subtitle");
  mark.setAttribute("role","img");mark.setAttribute("aria-label",mark.title);
  return mark;
}
function editGraphemes(text){
  if(!text)return [];
  if(typeof Intl?.Segmenter!=="function")return [{text,start:0,end:text.length}];
  return Array.from(new Intl.Segmenter(undefined,{granularity:"grapheme"}).segment(text),
    x=>({text:x.segment,start:x.index,end:x.index+x.segment.length}));
}
function editSplitDraft(line){
  let text=line.text, cuts=[];
  if(text.includes("|")){
    const parts=text.split("|");text=parts.join("");let n=0;
    cuts=parts.slice(0,-1).map(p=>n+=p.length);
  }else if(line.words.length&&line.words.map(w=>w.text).join("")===text){
    let n=0;cuts=line.words.slice(0,-1).map(w=>n+=w.text.length);
  }else{
    cuts=Array.from(text.matchAll(/\S+\s*/gu),m=>m.index+m[0].length).filter(x=>x<text.length);
  }
  const allowed=new Set(editGraphemes(text).map(g=>g.end).filter(x=>x<text.length));
  return {text,cuts:new Set(cuts.filter(c=>allowed.has(c)))};
}
function editSplitWords(line,text,cuts){
  if(!text.trim())return null;
  const g=editGraphemes(text), offsets=[0,...g.map(x=>x.end)], allowed=new Set(offsets);
  const edges=[0,...new Set(cuts),text.length].sort((a,b)=>a-b);
  if(edges.some((v,i)=>!allowed.has(v)||(i&&v<=edges[i-1])))return null;
  // Preserve exact source text, including spaces/punctuation. Existing unit
  // endpoints and gaps remain; interior splits interpolate by grapheme count.
  const old=[];let cursor=0;
  if(line.words.length&&line.words.map(w=>w.text).join("")===text){
    for(const w of line.words){old.push({a:cursor,b:cursor+w.text.length,...w});cursor+=w.text.length}
    if(old.some(w=>!allowed.has(w.a)||!allowed.has(w.b)))old.length=0;
  }
  const n=o=>offsets.indexOf(o);
  const edge=(o,isStart)=>{
    if(!old.length)return line.start+Math.round((line.end-line.start)*n(o)/g.length);
    const w=old.find(w=>isStart?w.a<=o&&o<w.b:w.a<o&&o<=w.b);
    if(!w)return isStart?line.start:line.end;
    return w.start+Math.round((w.end-w.start)*(n(o)-n(w.a))/(n(w.b)-n(w.a)));
  };
  const words=edges.slice(0,-1).map((a,i)=>{
    const w={text:text.slice(a,edges[i+1]),start:edge(a,true),end:edge(edges[i+1],false)};
    if(editIsRest(w))w.rest=true;
    return w;
  });
  const result={...line,text,words};
  return words.every(w=>w.text.length>0)&&editValid(result)?result:null;
}
function editOuterUnitEdge(line,index,side){
  const w=line.words[index];
  return !!w&&((side==="start"&&index===0&&w.start===line.start)||
    (side==="end"&&index===line.words.length-1&&w.end===line.end));
}
function editMoveUnitEdge(line,index,side,position){
  if(!Number.isSafeInteger(position)||!line.words[index]||!["start","end"].includes(side))return null;
  // A coincident outer edge belongs to the line, not a second independent
  // karaoke marker. Change the line time outside the split transaction.
  if(editOuterUnitEdge(line,index,side))return position===line.words[index][side]?structuredClone(line):null;
  const words=line.words.map(w=>({...w})),w=words[index],prev=words[index-1],next=words[index+1];
  if(side==="start"){
    const shared=prev&&prev.end===w.start;
    w.start=Math.max(shared?prev.start+1:prev?prev.end:line.start,Math.min(w.end-1,position));
    if(shared)prev.end=w.start;
  }else{
    const shared=next&&next.start===w.end;
    w.end=Math.min(shared?next.end-1:next?next.start:line.end,Math.max(w.start+1,position));
    if(shared)next.start=w.end;
  }
  const result={...line,words};
  return editValid(result)?result:null;
}
// Split marks are visual overlays at real glyph boundaries, not spacer
// buttons: click the nearest legal interior grapheme boundary.
function editNearestCut(points,position,existing=new Set(),tolerance=3){
  if(!Number.isFinite(position))return null;
  const candidates=points.filter(p=>Number.isFinite(p.x)&&Number.isSafeInteger(p.offset));
  const nearby=candidates.filter(p=>existing.has(p.offset)&&Math.abs(p.x-position)<=tolerance);
  const choices=nearby.length?nearby:candidates;
  choices.sort((a,b)=>Math.abs(a.x-position)-Math.abs(b.x-position)||a.offset-b.offset);
  return choices[0]?.offset??null;
}
function editUnitAt(line,position){
  return line.words.findIndex(w=>w.start<=position&&position<w.end);
}
function editHandleAt(line,position,tolerance,unitZone=false,selected=-1,allowLine=true){
  const lineHandles=allowLine?[{kind:"line",side:"start",at:line.start},{kind:"line",side:"end",at:line.end}]:[];
  const unitHandles=line.words.flatMap((w,index)=>["start","end"].filter(side=>!editOuterUnitEdge(line,index,side)).map(side=>({kind:"unit",index,side,at:w[side]})));
  const rows=(unitZone?[...unitHandles,...lineHandles]:[...lineHandles,...unitHandles]).filter(h=>Math.abs(h.at-position)<=tolerance);
  rows.sort((a,b)=>Math.abs(a.at-position)-Math.abs(b.at-position)||
    (a.kind===b.kind?0:a.kind===(unitZone?"unit":"line")?-1:1)||
    Number(b.index===selected)-Number(a.index===selected));
  return rows[0]||null;
}
function editKeyboardAction(e,editor,pending,karaokeFocus=false){
  if(e.isComposing)return;
  const mod=e.ctrlKey||e.metaKey,key=e.key.toLowerCase();
  const input=e.target.matches("input,textarea,select,[contenteditable]:not([contenteditable=false])")||e.target.isContentEditable;
  if(mod&&key==="p")return "Play";
  if(e.key==="Insert")return "Add";
  if(mod&&e.key==="Enter")return "Listen";
  if(mod&&key==="s")return "Save";
  if(mod&&key==="z"&&(!input||!pending))return e.shiftKey?"Redo":"Undo";
  if(mod&&key==="y"&&(!input||!pending))return "Redo";
  if(e.altKey&&e.key==="ArrowUp")return "Prev";
  if(e.altKey&&e.key==="ArrowDown")return "Next";
  if(e.key==="Enter"&&e.target===editor&&!e.shiftKey)return "Apply";
  if(!input&&!mod&&!e.altKey)return ({"[":"MarkA","]":"MarkB"," ":karaokeFocus?"ListenUnit":"Listen"})[e.key];
}
function editUnitAtCut(line,offset){
  let cursor=0;for(let i=0;i<line.words.length;i++){cursor+=line.words[i].text.length;if(offset<=cursor)return i}
  return Math.max(-1,line.words.length-1);
}
function editValidWaveform(data){
  return !!data&&Number.isSafeInteger(data.duration_cs)&&data.duration_cs>0&&data.duration_cs<=180000&&
    data.step_cs===1&&data.sample_rate===16000&&Array.isArray(data.peaks)&&data.peaks.length===data.duration_cs&&
    data.peaks.every(v=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=1);
}
function editKaraokeSession(line){
  const plan=editSplitDraft(line),working=editSplitWords(line,plan.text,plan.cuts);
  return working?{text:plan.text,cuts:plan.cuts,working}:null;
}
function editToggleKaraokeCut(session,offset){
  const cuts=new Set(session.cuts);
  if(cuts.has(offset))cuts.delete(offset);else cuts.add(offset);
  // Repartition the current provisional intervals, not the original line.
  const working=editSplitWords(session.working,session.text,cuts);
  return working?{cuts,working}:null;
}
function editPlaybackRange(start,end,duration){
  return Number.isSafeInteger(start)&&Number.isSafeInteger(end)&&start>=0&&end>start&&end<=duration;
}
function editPlaybackBoundary(range,current,loop){
  if(!range||current*100<range.end-.001)return null;
  return {seek:(loop?range.start:range.end)/100,pause:!loop};
}
function editASS(lines,mode){
  if(!lines.length||!lines.every(editValid))throw Error("Invalid timeline");
  const rows=lines.map(line=>{
    let text=previewSafe(line.text);
    if(mode!=="plain"&&line.words.length){
      let pos=line.start;
      text="";
      for(const w of line.words){
        if(w.start>pos)text+="{\\k"+(w.start-pos)+"}";
        text+="{\\"+(mode==="k"?"k":"kf")+(w.end-w.start)+"}"+previewSafe(w.text);
        pos=w.end;
      }
      if(pos<line.end)text+="{\\k"+(line.end-pos)+"}";
    }
    return "Dialogue: 0,"+editStamp(line.start)+","+editStamp(line.end)+",Lyrics,"+(editStatus(line)==="OK"?"":editStatus(line))+",0,0,0,,"+text;
  });
  return "\uFEFF"+EDIT_HEADER+rows.join("\n")+"\n";
}
function editReadASS(source){
  const rows=source.replace(/^\uFEFF/,"").split(/\r?\n/).filter(l=>/^Dialogue:/i.test(l)).map(l=>{
    const f=l.slice(9).split(","),start=editTime(f[1]),end=editTime(f[2]),raw=f.slice(9).join(",");
    const words=[];
    let pos=start,text=raw;
    if(/[{}\\]/.test(raw)){
      if(!/^(?:\{\\(?:kf|k|K)\d+\}[^{}\\]*)+$/.test(raw))throw Error("Unsupported ASS tags");
      text="";
      for(const m of raw.matchAll(/\{\\(?:kf|k|K)(\d+)\}([^{}\\]*)/g)){
        const next=pos+Number(m[1]);
        if(m[2]){const w={start:pos,end:next,text:m[2]};if(editIsRest(w))w.rest=true;words.push(w)}
        pos=next;text+=m[2];
      }
    }
    const name=f[4].trim(),row={start,end,text,words,review:name==="CHECK"};
    if(name==="EDITED")row.edited=true;
    if(!editValid(row)||pos>end)throw Error("Invalid timing");
    return row;
  });
  if(!rows.length)throw Error("Empty file");
  return rows;
}
const editMinSpan=10,editMaxSpan=6000;
function editZoomSpan(level){
  const n=Math.max(0,Math.min(100,Number(level)||0));
  return Math.max(editMinSpan,Math.round(editMaxSpan*Math.pow(editMinSpan/editMaxSpan,n/100)));
}
function editZoomLevel(width){
  const w=Math.max(editMinSpan,Math.min(editMaxSpan,width));
  return Math.round(100*Math.log(w/editMaxSpan)/Math.log(editMinSpan/editMaxSpan));
}
function editWaveViewport(width,anchor,total=0){
  const w=Math.max(1,Math.min(Math.round(width),total>0?total:Infinity));
  const left=Math.max(0,Math.min(Math.round(anchor-w/2),total>0?total-w:Infinity));
  return {left,right:left+w};
}
function editWheelPanTarget(left,width,maximum,delta,mode=0){
  if(!Number.isFinite(delta)||!delta||width<=0||maximum<=0)return left;
  const fraction=Math.min(1,Math.abs(delta)/(mode===1?12:mode===2?1:400));
  const step=Math.max(1,Math.round(width*fraction));
  return Math.max(0,Math.min(maximum,left+Math.sign(delta)*step));
}
function editWaveGain(level){return Math.pow(2,(Math.max(0,Math.min(100,Number(level)||0))-50)/25)}
function manualLabel(vi,en){return document.documentElement.lang?.startsWith("vi")?vi:en}
function manualButtons(){
  feedbackUI?.refresh();personalProfileUI?.refresh();const b=$("manualEdit"),toggle=$("manualOriginal");if(!b||!toggle)return;
  b.textContent="✎  "+manualLabel("Chỉnh sửa thủ công","Manual editor");if($("standaloneAss"))$("standaloneAss").textContent=manualLabel("Mở ASS để chỉnh sửa (không Generate)","Open ASS editor (no generation)");
  const edited=!!state.result?.manual_edited,hasSaved=!!state.editedResult;
  b.hidden=!!state.retry||hasSaved&&!edited;
  toggle.hidden=!!state.retry||!hasSaved;
  toggle.textContent=edited?manualLabel("Xem bản AI gốc","View AI original"):manualLabel("Xem timeline đã sửa","View edited timeline");
  toggle.title=edited?manualLabel("Bản AI gốc cho phép Generate lại CHECK; bản chỉnh sửa vẫn được giữ.","Original AI view supports CHECK retry; saved edits remain intact."):"";
}
function installManual(){
  const b=el("button",undefined,"manual-open");b.id="manualEdit";b.type="button";
  $("retryControls").insertAdjacentElement("beforebegin",b);
  b.onclick=()=>openManual(true);
  const standalone=el("button",undefined,"quiet");standalone.id="standaloneAss";standalone.type="button";
  $("resultEmpty").append(standalone);standalone.onclick=()=>openManual(false);
  const toggle=el("button",undefined,"manual-open");toggle.id="manualOriginal";toggle.type="button";
  b.insertAdjacentElement("afterend",toggle);
  toggle.onclick=()=>{
    if(!state.editedResult||!state.originalResult||state.retry)return;
    state.result=state.result.manual_edited?state.originalResult:state.editedResult;
    state.audition=null;resetCaption();showResult();
  };
  manualButtons();
}
async function openManual(fromJob){
  const t=manualLabel,source=fromJob?state.result:{lines:[],duration:0},file=fromJob?state.previewFile:null;
  const sourceTrack=fromJob&&Number.isInteger(state.job?.params?.track)?state.job.params.track:null;
  if($("manualDialog")?.open||fromJob&&(!source||!state.job||state.retry)||!fromJob&&state.uploading)return;

  if(fromJob)feedbackInvalidate("editor_busy");
  const dialog=el("dialog",undefined,"manual");
  dialog.id="manualDialog";
  dialog.setAttribute("aria-labelledby","meTitle");
  const btn=(id,label,key="")=>'<button type="button" id="me'+id+'">'+label+(key?' <kbd>'+key+'</kbd>':'')+'</button>';
  const start=t("Bắt đầu","Start"),end=t("Kết thúc","End"),words=t("Lời","Text");
  dialog.innerHTML=`
   <header><strong id="meTitle">✎ ${t("Chỉnh sửa thủ công","Manual editor")}</strong>
    <span id="meStatus" role="status"></span>
    ${btn("Import",t("Mở ASS","Open ASS"))}<input type="file" id="meFile" accept=".ass" hidden>
    ${btn("Save",t("Lưu thay đổi","Save changes"),"Ctrl S")}
    <select id="meMode" aria-label="ASS"><option value="kf">Karaoke · kf</option><option value="k">Karaoke · k</option><option value="plain">${t("Phụ đề thường","Plain subtitles")}</option></select>
    ${btn("Export",t("Xuất ASS","Export ASS"))}${btn("Close",t("Đóng","Close"))}
   </header>
   <div class="me-work">
    <section class="me-monitor">
      <div class="me-screen"><video id="meMedia" playsinline preload="metadata"></video>
        <div id="meNoVideo"></div><div id="meCaption" dir="auto"></div>
      </div>
      <div class="me-bar">${btn("Play",t("▶ Phát từ vị trí","▶ Play video from position"),"Ctrl P")}<output id="meClock">0:00:00.00</output>
        <input type="range" min="0" step="1" value="0" id="meSeek" aria-label="${t("Tua","Seek")}">
        <select id="meRate" aria-label="${t("Tốc độ","Speed")}"><option>0.5</option><option>0.75</option><option selected>1</option><option>1.25</option></select>
      </div>
      <div class="me-bar">${btn("Attach",t("Chọn media","Choose media"))}<input id="meLocal" type="file" accept="audio/*,video/*,.mkv" hidden><small id="meName"></small></div>
    </section>
    <section class="me-controls">
      <div class="me-bar">${btn("Listen",t("▶ Phát câu hiện tại","▶ Play current line"),"Space")}
        <label><input type="checkbox" id="meLoop"> ${t("Lặp","Loop")}</label>
        <small id="meWaveInfo" role="status"></small>
        <button type="button" id="meWaveLocal" hidden>${t("Tạo sóng âm (local)","Generate local waveform")}</button>
        <button type="button" id="meWaveCancel" hidden>${t("Hủy","Cancel")}</button>
        ${btn("Out","−")}${btn("In","+")}<output id="meZoomInfo" aria-live="off"></output>
      </div>
      <small id="meTrackPairingWarning" class="muted small" hidden></small>
      <div class="me-wave-panel" dir="ltr">
        <div class="me-wave-main">
          <canvas id="meWave" height="110" aria-label="${t("Lăn chuột để cuộn ngang · Chọn âm rồi Space để nghe · Kéo mốc để căn timing","Wheel to pan · Select a unit then Space to hear · Drag boundaries to time")}"></canvas>
          <input id="mePan" type="range" min="0" max="0" step="1" value="0" aria-label="${t("Cuộn vùng âm thanh","Scroll audio view")}" title="${t("Cuộn vùng âm thanh","Scroll audio view")}">
        </div>
        <div class="me-wave-sliders">
          <label title="${t("Zoom ngang · kéo lên để phóng to","Horizontal zoom · up to zoom in")}"><input id="meZoom" type="range" min="0" max="100" step="1" value="32" aria-label="${t("Zoom ngang","Horizontal zoom")}" aria-orientation="vertical"><span>H</span></label>
          <label title="${t("Độ cao sóng âm","Waveform amplitude")}"><input id="meGain" type="range" min="0" max="100" step="1" value="50" aria-label="${t("Độ cao sóng âm","Waveform amplitude")}" aria-orientation="vertical"><span>V</span></label>
          <label title="${t("Âm lượng phát","Playback volume")}"><input id="meVolume" type="range" min="0" max="100" step="1" value="100" aria-label="${t("Âm lượng phát","Playback volume")}" aria-orientation="vertical"><span>Vol</span></label>
        </div>
      </div>
      <section class="me-karaoke" aria-labelledby="meKaraTitle">
        <div class="me-bar me-kara-head"><strong id="meKaraTitle">${t("Karaoke · Tách âm","Karaoke · Split units")}</strong>
          ${btn("Words",t("Tách / Gộp","Split / Merge"))}${btn("Plain",t("Bỏ timing từ","Remove word timing"))}
          <small id="meKaraHelp"></small></div>
        <div class="me-strip-row">
          <div id="meSplitActions" class="me-split-actions" hidden>
            <button type="button" id="meCancelWords" aria-label="${t("Hủy tách âm","Cancel splits")}" title="${t("Hủy tách âm","Cancel splits")}">✕</button>
            <button type="button" id="meConfirmWords" aria-label="${t("Áp dụng cách chia","Apply splits")}" title="${t("Áp dụng cách chia","Apply splits")}">✓</button>
          </div>
          <div id="meUnits" dir="ltr"></div>
          <label id="meUnitDuration" hidden><span>${t("Âm (cs)","Unit (cs)")}</span><input id="meUnitCs" type="number" min="1" step="1"></label>
        </div>
      </section>
      <div class="me-bar me-times">
        <label>${start} <input id="meA" dir="ltr" size="11"></label>${btn("MarkA","[ "+t("Lấy mốc","Set start"))}
        <label>${end} <input id="meB" dir="ltr" size="11"></label>${btn("MarkB",t("Lấy mốc","Set end")+" ]")}
        <output id="meDuration"></output>
      </div>
      <div class="me-text-wrap"><div id="meTagMirror" dir="auto" aria-hidden="true"></div><textarea id="meText" rows="2" dir="auto" aria-label="${words}" placeholder="${t("Nhập lời câu hát…","Type the lyric line…")}"></textarea></div>
      <div class="me-bar">
        ${btn("Prev","↑")}${btn("Next","↓")}${btn("Apply",t("Áp dụng & tiếp","Apply & next"),"Enter")}
        <label><input id="meCheck" type="checkbox"> CHECK</label>
      </div>
    </section>
   </div>
   <div class="me-bar me-tools">
     ${btn("Undo","↶","Ctrl Z")}${btn("Redo","↷","Ctrl Y")}
     ${btn("Add",t("＋ Thêm tại con trỏ","＋ Add at playhead"),"Ins")}
     ${btn("Split",t("Tách câu","Split line"))}${btn("Merge",t("Gộp câu sau","Merge next"))}
     ${btn("Delete",t("Xóa câu","Delete line"))}
     <input type="search" id="meSearch" placeholder="${t("Tìm lời…","Find text…")}" aria-label="${t("Tìm lời","Find text")}">
     <label><input type="checkbox" id="meOnly"> CHECK</label><strong id="meTotal"></strong>
   </div>
   <div class="me-grid"><table><thead><tr><th>#</th><th>${start}</th><th>${end}</th><th>Δ</th><th>${words}</th><th title="Karaoke">Kara</th><th>${t("Trạng thái","Status")}</th></tr></thead><tbody id="meRows"></tbody></table></div>
   <footer id="meHint" class="me-notice" data-kind="info"><span class="me-notice-icon" aria-hidden="true">ⓘ</span><span id="meHintText" role="status" aria-live="polite"></span>${btn("DismissHint",t("Ẩn","Dismiss"))}</footer>`;
  document.body.append(dialog);
  const q=id=>$("me"+id), media=q("Media"),canvas=q("Wave"),editor=q("Text");
  const mirror=q("TagMirror"); let composing=false;
  function paintTags(){
    const value=editor.value, active=!composing&&/\{\\kf?\d+\}/.test(value);
    editor.classList.toggle("tag-highlight",active);
    mirror.hidden=!active;
    if(!active)return;
    mirror.style.width=editor.clientWidth+"px";mirror.style.height=editor.clientHeight+"px";
    const parts=value.split(/(\{\\kf?\d+\})/g);
    mirror.replaceChildren(...parts.map((part,i)=>{
      if(i%2===0)return document.createTextNode(part);
      return el("span",part,"me-ass-tag");
    }),document.createTextNode("\u200b"));
    mirror.scrollTop=editor.scrollTop;mirror.scrollLeft=editor.scrollLeft;
  }
  editor.addEventListener("scroll",()=>{mirror.scrollTop=editor.scrollTop;mirror.scrollLeft=editor.scrollLeft});
  editor.addEventListener("compositionstart",()=>{composing=true;paintTags()});
  editor.addEventListener("compositionend",()=>{composing=false;editor.oninput()});
  if(sourceTrack!==null&&sourceTrack>0){
    q("TrackPairingWarning").hidden=false;
    q("TrackPairingWarning").textContent=t("Chưa xác minh track nghe: Generate dùng ordinal ","Unverified audition track: Generate selected ordinal ")+sourceTrack+
      t("; sóng local đọc ordinal 0, trình duyệt dùng track mặc định. Không dùng chúng để chứng minh ghép cặp.","; local waveform decodes ordinal 0 and browser playback uses its default. Do not treat either as pairing evidence.");
  }
  const hint=(msg,kind="info")=>{
    q("Hint").dataset.kind=kind;q("HintText").textContent=msg;
    q("HintText").setAttribute("role",kind==="error"?"alert":"status");
    q("HintText").setAttribute("aria-live",kind==="error"?"assertive":"polite");
  };
  const help=t("Space phát đúng câu · Ctrl P phát từ vị trí · Kéo mốc câu hoặc karaoke · [ và ] lấy thời gian đang phát · Nhấn Lưu thay đổi để cập nhật timeline.","Space plays the current line · Ctrl P plays from position · Drag line or karaoke boundaries · [ and ] mark playback time · Save changes to update the result timeline.");
  const rows=editResultRows(source),jobId=fromJob?state.job.id:null;
  const prior=fromJob?editReadSavedTimeline(jobId):null;
  let persistedOrigin=prior?.status==="ready"?prior.origin:"editor",savedOrigin=persistedOrigin,savedRevision=null;
  let importSerial=0,importMark=0,persistedImportMark=0;
  if(fromJob)try{
    const token=editStorageRevision(jobId),raw=token.current??token.legacy;
    // The loaded editor must agree with the current persisted revision before
    // a later write can be authorized, including a stale already-open tab.
    if(prior.status==="missing"&&raw===null&&!source.manual_edited||
       prior.status==="ready"&&prior.raw===raw&&editSameRows(prior.rows,rows))savedRevision=token;
  }catch{/* Allow editing/export, not a blind overwrite. */}
  q("Save").hidden=!fromJob;
  let lines=rows,idx=Math.max(0,fromJob?state.selectedLine:0), draft,dirty=false,pending=false;
  let undo=[],redo=[],url="",peaks=null,span=800,left=0,right=800,drag=null,limit=null,frame=0,stopTimer=0,token=0;
  let selectedUnit=-1,splitSession=null,pendingOperation=false,waveClick=null;
  let tagInvalid=false,lastEditorModel="",pendingBeforeInvalid=false;
  function editorModel(){return editTaggedText(draft,q("Mode").value)}
  function syncEditor(force=false){if(!draft)return;const model=editorModel();if(force||!tagInvalid&&model!==lastEditorModel){if(editor.value!==model)editor.value=model;lastEditorModel=model;tagInvalid=false;editor.removeAttribute("aria-invalid")}editor.classList.toggle("karaoke-tagged",editKaraokeSummary(draft).karaoke);paintTags()}
  function invalidTags(){hint(t("Kiểm tra tag karaoke và tổng centisecond phải bằng thời lượng câu.","Check karaoke tags; total centiseconds must equal the line duration."),"error")}
  let waveformFile=null,waveRequest=null,waveDuration=0,explicitZoom=false,waveGain=1;
  const blank=at=>({start:at,end:at+250,text:"",words:[],review:false});
  const clock=()=>Math.round(media.currentTime*100)||0;
  const length=()=>Number.isFinite(media.duration)?Math.round(media.duration*100):0;
  const timelineLength=()=>length()||waveDuration;
  function changed(){pending=true;q('Undo').disabled=false;q("Status").textContent=t("Đang chỉnh sửa","Editing")}
  function snapshot(){return {lines,idx,origin:savedOrigin,importMark}}
  function draftSnapshot(){return {...snapshot(),draft:structuredClone(draft),pending,pendingOperation,
    originalWords:originalWords?structuredClone(originalWords):null,selectedUnit}}
  function record(next,index,before=snapshot()){
    undo.push(before);if(undo.length>100)undo.shift();
    redo=[];lines=next;idx=index;dirty=true;pending=false;pendingOperation=false;
  }
  function finishDraft(before){
    if(JSON.stringify(before.draft)===JSON.stringify(draft)){
      pending=before.pending;pendingOperation=before.pendingOperation;grid();fields();units();paint();return;
    }
    // Keep the exact draft before a single drag/split as its undo state.
    if(editValid(draft)&&!durationInvalid(draft)&&
      !(lines[idx]?.words.length&&!draft.words.length&&originalWords?.length)){
      draft=editCommittedLine(lines[idx],draft);
      const next=lines.slice();next[idx]=structuredClone(draft);
      q("Check").checked=!!draft.review;
      record(next,idx,before);originalWords=null;
      q("Status").textContent=t("Chưa lưu","Unsaved")+" · "+(idx+1);
    }else{
      undo.push(before);if(undo.length>100)undo.shift();redo=[];pendingOperation=true;changed();
    }
    grid();fields();units();paint();
  }
  async function commit(){
    if(tagInvalid){invalidTags();return false}
    if(!requireNoSplit())return false;
    if(!pending)return true;
    if(!draft.text.trim()&&!lines.length){pending=false;return true}
    if(lines[idx]?.words.length&&!draft.words.length&&originalWords?.length&&
        !await confirmInApp(t("Sửa lời làm thay đổi số đơn vị karaoke. Giữ lời mới dạng thường? Chọn Hủy để tách từ lại.","Unit count changed. Keep this line as plain text? Cancel to split words again."),{destructive:true}))return false;
    if(!editValid(draft)||durationInvalid(draft)){
      hint(t("Kiểm tra lời và thời gian. Mỗi từ phải nằm trong câu, không chồng nhau. Dùng H:MM:SS.cc.","Check text and H:MM:SS.cc times. Units must be ordered within the line."),"error");return false;
    }
    draft=editCommittedLine(lines[idx],draft);
    const next=lines.slice();next[idx]=draft;
    q("Check").checked=!!draft.review;
    record(next,idx);
    draft=structuredClone(draft);
    return true;
  }
  function durationInvalid(l){return timelineLength()>0&&l.end>timelineLength()}
  function grid(){
    q("Rows").replaceChildren();
    const search=q("Search").value.trim().toLowerCase();
    let shown=0;
    lines.forEach((l,i)=>{
      if(!l.text.toLowerCase().includes(search)||q("Only").checked&&!l.review)return;
      const tr=el("tr");tr.tabIndex=0;tr.dataset.row=i;
      if(idx===i)tr.classList.add("active");
      if(!editValid(l)||durationInvalid(l)||i&&l.start<lines[i-1].end)tr.classList.add("warn");
      for(const value of [i+1,editStamp(l.start),editStamp(l.end),((l.end-l.start)/100).toFixed(2)]){
        const td=el("td",value);td.dir="auto";tr.append(td);
      }
      const lyricCell=editMarkedLyrics(el("td"),l);lyricCell.dir="auto";tr.append(lyricCell);
      const cell=el("td",undefined,"me-kara-cell"),mark=editKaraokeMark(l,true);
      mark.classList.add("me-kara-mark");cell.append(mark);
      if(i===idx&&splitSession){
        const working=editKaraokeSummary(splitSession.working),pendingMark=el("span"," ◇","me-kara-pending");
        pendingMark.title=t("Nháp chưa lưu: ","Uncommitted draft: ")+working.spoken+t(" âm, "," units, ")+working.rests+t(" nhịp nghỉ"," rests");
        pendingMark.setAttribute("role","img");pendingMark.setAttribute("aria-label",pendingMark.title);cell.append(pendingMark);
      }
      const status=editStatus(l),statusCell=el("td"),badge=el("span",status,"me-review-status me-review-"+status.toLowerCase());
      statusCell.append(badge);tr.append(cell,statusCell);
      tr.onclick=()=>{tr.focus({preventScroll:true});go(i)};tr.ondblclick=()=>{editor.focus();editor.select()};
      tr.onkeydown=async e=>{if(e.key==="Enter"){e.preventDefault();if(await go(i))editor.focus()}};
      q("Rows").append(tr);shown++;
    });
    q("Prev").disabled=idx===0;
    q("Next").disabled=q("Merge").disabled=idx+1>=lines.length;
    q("Total").textContent=shown+" / "+lines.length;
    q("Undo").disabled=!undo.length&&!pending;q("Redo").disabled=!redo.length;
  }
  async function go(i,seek=true){
    if(!await commit())return false;
    idx=Math.min(Math.max(0,i),Math.max(0,lines.length-1));load(seek);q("Rows").querySelector(".active")?.focus({preventScroll:true});return true;
  }
  function load(seek=true){
    clearPlayback();media.pause();pending=false;pendingOperation=false;originalWords=null;splitSession=null;selectedUnit=-1;sessionControls(false);
    draft=structuredClone(lines[idx]||blank(0));
    if(!lines.length&&length())draft.end=Math.min(length(),draft.end);
    if(!lines.length){q("Status").textContent=t("Nhập lời đầu tiên","Enter the first lyric");}
    syncEditor(true);q("Check").checked=draft.review;
    if(lines.length)q("Status").textContent=(dirty?t("Chưa lưu","Unsaved"):t("Bản cục bộ","Local copy"))+" · "+(idx+1);
    hint(help);grid();fields();units();center();
    q("Rows").querySelector(".active")?.scrollIntoView({block:"nearest"});
    if(seek&&length())media.currentTime=draft.start/100;
    if(!lines.length)hint(t("Nhập lời rồi nhấn Enter. Dùng Insert để thêm câu. Mở ASS nếu bạn đã có phụ đề.","Type a line and press Enter. Insert adds a line. Use Open ASS for an existing file."));
    paint();
  }
  function fields(){
    q("A").value=editStamp(draft.start);q("B").value=editStamp(draft.end);
    q("Duration").textContent=((draft.end-draft.start)/100).toFixed(2)+" s";
  }
  function karaokeDraft(){return splitSession?.working||draft}
  function requireNoSplit(){
    if(tagInvalid){invalidTags();return false}
    if(!splitSession)return true;
    hint(t("Đang tách và căn karaoke. Nhấn ✓ để lưu cả hai, hoặc ✕ để hủy.","Karaoke split and timing draft is open. ✓ saves both, ✕ cancels both."),"error");
    return false;
  }
  function sessionControls(active){
    for(const id of ["A","B","MarkA","MarkB","Text","Check","Plain","Import","Attach","Add","Split","Delete"])q(id).disabled=active;
    if(active)q("Status").textContent=t("Đang tách và căn karaoke (chưa lưu)","Karaoke split + timing draft (not committed)");
    else q("Status").textContent=(pending?t("Đang chỉnh sửa","Editing"):dirty?t("Chưa lưu","Unsaved"):t("Bản cục bộ","Local copy"))+" · "+(idx+1);
  }
  function syncUnitDuration(){
    const w=karaokeDraft().words[selectedUnit],v=q("UnitCs");
    q("UnitDuration").hidden=!w;
    if(w){v.value=w.end-w.start;v.setAttribute("aria-label",(editIsRest(w)?t("Nhịp nghỉ","Rest"):w.text)+" (cs)")}
  }
  function selectKaraokeUnit(index){
    if(index===selectedUnit)return;
    clearPlayback();media.pause();selectedUnit=index;syncUnitDuration();paint();
  }
  function auditionUnit(index,focus=false){
    const w=karaokeDraft().words[index];if(!w)return;
    clearPlayback();media.pause();selectedUnit=index;units();
    if(focus)q("Units").querySelector(splitSession?".me-split-strip":".me-unit.active")?.focus({preventScroll:true});
    paint();listen(w.start,w.end,"unit");
  }
  function toggleFocusedUnit(){
    const w=karaokeDraft().words[selectedUnit];if(!w){toggleCurrentLine();return}
    const same=limit?.kind==="unit"&&limit.start===w.start&&limit.end===w.end;
    if(same&&!media.paused){media.pause();return}
    if(same&&media.paused&&media.currentTime*100>=w.start&&media.currentTime*100<w.end){play();return}
    listen(w.start,w.end,"unit");
  }
  function units(){
    const box=q("Units");box.replaceChildren();q("SplitActions").hidden=!splitSession;
    syncUnitDuration();
    q("Words").setAttribute("aria-pressed",String(!!splitSession));
    if(splitSession){
      const session=splitSession;
      q("KaraHelp").textContent=t("Rê chuột và bấm để chia / gộp · Kéo mốc âm · Space nghe âm · ✓ lưu cả timing","Click to split / merge · Drag unit edges · Space auditions · ✓ saves timing too");
      const strip=el("div",undefined,"me-split-strip");strip.tabIndex=0;
      strip.setAttribute("role","group");strip.setAttribute("aria-describedby","meKaraHelp");
      const glyphs=editGraphemes(session.text), nodes=[];
      let hover=null;
      glyphs.forEach((g,i)=>{
        const ch=el("span",g.text,"me-grapheme");
        // Interior grapheme edges have no physical gap or separate clickable
        // button; cyan cuts and transient hover caret are painted over text.
        if(i+1<glyphs.length)ch.dataset.cut=String(g.end);
        nodes.push(ch);strip.append(ch);
      });
      const offsets=glyphs.slice(0,-1).map(g=>g.end);
      function marks(){
        if(splitSession!==session)return;
        nodes.forEach((node,i)=>{
          const offset=glyphs[i].end;
          node.classList.toggle("cut-after",i<glyphs.length-1&&session.cuts.has(offset));
          node.classList.toggle("cut-before",i>0&&session.cuts.has(glyphs[i-1].end));
          node.classList.toggle("hover-after",offset===hover);
          const selected=session.working.words[selectedUnit];
          const from=selected?session.working.words.slice(0,selectedUnit).reduce((n,w)=>n+w.text.length,0):-1;
          node.classList.toggle("selected-grapheme",!!selected&&glyphs[i].start>=from&&glyphs[i].end<=from+selected.text.length);
          let at=0,rest=false;for(const w of session.working.words){
            if(glyphs[i].start>=at&&glyphs[i].end<=at+w.text.length){rest=editIsRest(w);break}at+=w.text.length
          }
          node.classList.toggle("rest-grapheme",rest);
        });
        const active=hover===null?"":(t("Ranh giới ","Boundary ")+(offsets.indexOf(hover)+1)+"/"+offsets.length+" · "+
          (session.cuts.has(hover)?t("đã tách","split"):t("đang gộp","joined")));
        strip.setAttribute("aria-label",t("Tách âm: mũi tên chọn, Enter tách / gộp, Space nghe âm.","Split units: arrows select, Enter toggles, Space auditions unit.")+" "+active);
      }
      function nearest(e){
        const points=nodes.slice(0,-1).map((node,i)=>({offset:glyphs[i].end,
          x:(node.getBoundingClientRect().right+nodes[i+1].getBoundingClientRect().left)/2}));
        return editNearestCut(points,e.clientX,session.cuts);
      }
      function toggle(offset){
        if(splitSession!==session||offset===null||!offsets.includes(offset))return;
        const next=editToggleKaraokeCut(session,offset);
        if(!next){hint(t("Mốc tách tạo thời lượng không hợp lệ. Timing trước đó được giữ.","This cut would create a collapsed unit. Previous timing retained."),"error");return}
        clearPlayback();media.pause();session.cuts=next.cuts;session.working=next.working;
        selectedUnit=editUnitAtCut(session.working,offset);
        hover=offset;marks();syncUnitDuration();grid();paint();
      }
      strip.onpointermove=e=>{hover=nearest(e);marks()};
      strip.onpointerleave=()=>{hover=null;marks()};
      strip.onclick=e=>{strip.focus({preventScroll:true});toggle(nearest(e))};
      // Focus alone does not paint a mouse hover cut; arrow keys select it.
      strip.onblur=()=>{hover=null;marks()};
      strip.onkeydown=e=>{
        if(!offsets.length&&!["Escape"," "].includes(e.key))return;
        if(["ArrowLeft","ArrowRight","Home","End","Enter"," ","Escape"].includes(e.key)){
          e.preventDefault();e.stopPropagation();
          if(e.key==="Escape"){q("CancelWords").click();q("Words").focus();return}
          if(e.key===" "){if(!e.repeat)toggleFocusedUnit();return}
          if(e.key==="Enter"){toggle(hover??offsets[0]);return}
          let i=offsets.indexOf(hover);
          i=e.key==="Home"?0:e.key==="End"?offsets.length-1:
            Math.max(0,Math.min(offsets.length-1,i+(e.key==="ArrowRight"?1:-1)));
          hover=offsets[i];selectKaraokeUnit(editUnitAtCut(session.working,hover));marks();nodes[i]?.scrollIntoView({block:"nearest",inline:"nearest"});
        }
      };
      box.append(strip);marks();return;
    }
    q("KaraHelp").textContent=t("Bấm âm trên dải để nghe · Click waveform chọn âm · Space nghe âm","Click a strip unit to hear it · Click waveform to select · Space auditions");
    if(!draft.words.length){box.append(el("span",t("Chọn Tách / Gộp để chia karaoke theo ý muốn.","Choose Split / Merge to customize karaoke units."),"me-unit-empty"));return}
    const strip=el("div",undefined,"me-unit-strip");strip.setAttribute("role","group");strip.setAttribute("aria-label",t("Các âm karaoke","Karaoke units"));
    draft.words.forEach((w,i)=>{
      const rest=editIsRest(w),b=el("button",rest?"Ⅱ":w.text,"me-unit");b.type="button";b.dataset.unit=String(i);
      b.classList.toggle("me-rest-unit",rest);if(rest)b.setAttribute("aria-label",t("Nghe nhịp nghỉ","Play rest"));
      b.classList.toggle("active",selectedUnit===i);
      b.title=(rest?t("Nghe nhịp nghỉ","Play rest"):t("Nghe âm","Play unit"))+" · "+editStamp(w.start)+" – "+editStamp(w.end);
      b.setAttribute("aria-pressed",String(selectedUnit===i));b.onclick=()=>auditionUnit(i,true);
      strip.append(b);
    });
    box.append(strip);
    syncUnitDuration();
  }
  q("UnitCs").onchange=()=>{
    const i=selectedUnit,working=karaokeDraft(),w=working.words[i],v=q("UnitCs");if(!w)return;
    const value=Number(v.value),before=draftSnapshot();
    if(!Number.isSafeInteger(value)||value<1){v.value=w.end-w.start;hint(t("Thời lượng phải là số centisecond dương.","Duration must be a positive centisecond value."),"error");return}
    if(editOuterUnitEdge(working,i,"end")&&value!==w.end-w.start){
      v.value=w.end-w.start;hint(t("Âm cuối gắn với mốc End của câu. Chỉnh End ngoài chế độ tách âm.","The final unit shares the line End. Adjust End outside split mode."),"error");return;
    }
    const next=editMoveUnitEdge(working,i,"end",w.start+value);
    if(!next||next.words[i].end!==w.start+value){
      v.value=w.end-w.start;hint(t("Thời lượng vượt giới hạn âm kế tiếp hoặc cuối câu.","Duration exceeds the next unit or line end."),"error");return;
    }
    clearPlayback();media.pause();
    if(splitSession){splitSession.working=next;syncUnitDuration();paint()}
    else {draft=next;originalWords=null;finishDraft(before)}
  };
  function retime(a,b,base=draft){
    if(!requireNoSplit()){fields();return false}
    const next=editRetime(base,a,b);
    if(!next||durationInvalid(next)){
      fields();hint(t("Mốc không hợp lệ hoặc sẽ làm mất thời lượng âm karaoke. Dùng H:MM:SS.cc.","Invalid range or would collapse a karaoke unit. Use H:MM:SS.cc."),"error");return false;
    }
    clearPlayback();media.pause();draft=next;originalWords=null;changed();fields();paint();return true;
  }
  for(const id of ["A","B"])q(id).onchange=()=>{
    if(retime(editTime(q("A").value),editTime(q("B").value))){units();center()}
  };
  for(const id of ["A","B"]){
    const field=q(id);
    field.title=t("↑ ↓ chỉnh 10 ms · Shift ↑ ↓ chỉnh 100 ms","↑ ↓ adjust 10 ms · Shift ↑ ↓ adjust 100 ms");
    field.onkeydown=e=>{
      if(e.altKey||!["ArrowUp","ArrowDown"].includes(e.key))return;
      e.preventDefault();
      const value=editTime(field.value)+(e.key==="ArrowUp"?1:-1)*(e.shiftKey?10:1);
      if(retime(id==="A"?value:draft.start,id==="B"?value:draft.end)){units();center()}
    };
  }
  q("MarkA").onclick=()=>{
    const pos=clock();
    if(retime(pos,pos<draft.end?draft.end:Math.min(length()||pos+250,pos+250))){units();center()}
  };
  q("MarkB").onclick=()=>{if(retime(draft.start,clock())){units();center()}};
  let originalWords;
  editor.oninput=()=>{
    paintTags();if(composing)return;
    if(splitSession){syncEditor(true);return}
    if(/\\(?:kf|k)|\{\\/.test(editor.value)){
      const next=editParseTaggedText(draft,editor.value);
      if(!next){if(!tagInvalid)pendingBeforeInvalid=pending;tagInvalid=true;editor.setAttribute("aria-invalid","true");changed();invalidTags();return}
      tagInvalid=false;editor.removeAttribute("aria-invalid");
      if(editor.value===editorModel()){lastEditorModel=editorModel();return}
      draft=next;originalWords=null;selectedUnit=-1;pendingOperation=false;lastEditorModel=editorModel();changed();units();paint();return;
    }
    tagInvalid=false;editor.removeAttribute("aria-invalid");
    splitSession=null;selectedUnit=-1;pendingOperation=false;
    if(!originalWords)originalWords=draft.words.map(w=>({...w}));
    draft.text=editor.value.replace(/[\r\n]+/g," ");
    const orig=originalWords.map(w=>w.text).join("");
    if(draft.text===orig)draft.words=structuredClone(originalWords);
    else {
      const parts=editUnits(draft.text,draft.start,draft.end);
      draft.words=parts.length===originalWords.length?parts.map((w,i)=>({...originalWords[i],text:w.text})):[];
      if(originalWords.length&&!draft.words.length)hint(t("Số từ đã đổi. Chọn Tách từ để căn lại hoặc giữ phụ đề thường.","Word count changed. Split again for karaoke or keep plain text."));
    }
    lastEditorModel=editorModel();changed();units();paint();
  };
  editor.onblur=()=>{if(!tagInvalid)syncEditor(true)};
  q("Check").onchange=()=>{if(!requireNoSplit()){q("Check").checked=draft.review;return}draft.review=q("Check").checked;changed()};
  q("Plain").onclick=async()=>{
    if(!requireNoSplit()||!draft.words.length)return;
    if(!await confirmInApp(t("Bỏ timing karaoke của câu này, giữ nguyên lời và mốc câu?","Remove karaoke timing from this line while retaining its text and line bounds?"),{destructive:true}))return;
    const before=draftSnapshot();clearPlayback();media.pause();splitSession=null;draft.words=[];originalWords=null;selectedUnit=-1;finishDraft(before);
  };
  q("Words").onclick=()=>{
    if(tagInvalid){invalidTags();return}
    if(splitSession){q("Units").querySelector(".me-split-strip")?.focus({preventScroll:true});return}
    if(!draft.text.trim()){hint(t("Nhập lời trước khi tách âm.","Enter lyrics before splitting units."),"error");return}
    const session=editKaraokeSession(draft);
    if(!session){hint(t("Không thể tạo các âm hợp lệ trong mốc câu hiện tại.","Cannot create valid karaoke units within this line."),"error");return}
    clearPlayback();media.pause();splitSession={...session,before:draftSnapshot()};
    selectedUnit=Math.max(0,Math.min(selectedUnit,session.working.words.length-1));
    sessionControls(true);grid();units();paint();q("Units").querySelector(".me-split-strip")?.focus({preventScroll:true});
  };
  q("CancelWords").onclick=()=>{
    if(!splitSession)return;
    clearPlayback();media.pause();selectedUnit=splitSession.before.selectedUnit;splitSession=null;
    sessionControls(false);grid();units();paint();hint(t("Đã hủy tách âm và timing chưa lưu.","Canceled both split and timing changes."));
  };
  q("ConfirmWords").onclick=()=>{
    if(!splitSession)return;
    const session=splitSession,next=session.working;
    if(!editValid(next)||durationInvalid(next)){hint(t("Karaoke chưa hợp lệ. Chỉnh timing hoặc hủy.","Invalid karaoke draft. Adjust timing or cancel."),"error");return}
    clearPlayback();media.pause();draft=structuredClone(next);syncEditor(true);splitSession=null;originalWords=null;
    sessionControls(false);finishDraft(session.before);
    hint(t("Đã lưu cả cách chia âm và timing karaoke.","Applied both karaoke splits and timing."),"success");
  };
  function replace(at,count,items,select=at){
    const next=lines.slice();next.splice(at,count,...items);
    record(next,Math.max(0,Math.min(next.length-1,select)));
    load();
  }
  async function adjacent(step){
    const visible=[...q("Rows").rows].map(row=>Number(row.dataset.row));
    const next=step>0?visible.find(i=>i>idx):visible.reverse().find(i=>i<idx);
    return next!==undefined?await go(next):false;
  }
  q("Prev").onclick=()=>adjacent(-1);q("Next").onclick=()=>adjacent(1);
  q("Apply").onclick=async()=>{
    if(!await commit())return;
    if(await adjacent(1)){editor.focus();editor.select()}
    else {load(false);q("Add").focus();hint(t("Đã áp dụng. Bấm Insert để thêm câu hoặc Ctrl S để lưu timeline.","Applied. Insert adds a line. Ctrl S saves the timeline."))}
  };
  q("Add").onclick=async()=>{
    if(!await commit())return;
    let pos=length()?clock():(lines[idx]?.end||0);
    const hit=lines.find(l=>pos>=l.start&&pos<l.end);
    if(hit)pos=hit.end;
    let i=lines.findIndex(l=>l.start>=pos);
    if(i<0)i=lines.length;
    const item=blank(pos);item.end=Math.min(item.end,length()||3599999,lines[i]?.start??3599999);
    if(item.end<=pos){hint(t("Hãy tua đến một khoảng trống.","Seek to an empty interval."),"error");return}
    q("Search").value="";q("Only").checked=false;
    replace(i,0,[item]);editor.focus();
  };
  q("Delete").onclick=async()=>{
    if(!requireNoSplit())return;
    if(!lines.length){load();return}
    if(!await confirmInApp(t("Xóa câu đã chọn khỏi bản chỉnh sửa? Có thể hoàn tác.","Remove the selected line from the edit? You can undo this."),{destructive:true}))return;
    replace(idx,1,[]);
  };
  q("Merge").onclick=async()=>{
    if(!await commit()||!lines[idx+1])return;
    if(!!lines[idx].words.length!==!!lines[idx+1].words.length&&!await confirmInApp(t("Gộp câu karaoke và câu thường sẽ bỏ timing từ. Tiếp tục?","Merging karaoke and plain text removes unit timing. Continue?"),{destructive:true}))return;
    const a=lines[idx],b=lines[idx+1];
    if(a.end>b.start){hint(t("Hai câu đang chồng nhau.","These lines overlap."),"error");return}
    const sep=/\s$/u.test(a.text)||/^\s/u.test(b.text)?"":" ";
    const words=a.words.length&&b.words.length?[...a.words,...b.words.map((w,i)=>i?w:{...w,text:sep+w.text})]:[];
    const previous={...a,review:a.review||b.review,edited:a.edited||b.edited};
    const merged={...previous,end:b.end,text:a.text+sep+b.text,words};
    if(!editValid(merged)||durationInvalid(merged)){hint(t("Câu gộp không hợp lệ.","Merged line is invalid."),"error");return}
    replace(idx,2,[editCommittedLine(previous,merged)]);
  };
  q("Split").onclick=async()=>{
    const cut=editKaraokeSummary(draft).karaoke?editTaggedCaret(editor.value,editor.selectionStart):editor.selectionStart;
    if(cut===null){hint(t("Đặt con trỏ trong lời, không phải tag.","Place the caret in lyrics, not inside a tag."),"error");return}
    if(!await commit()||!lines.length)return;
    const l=lines[idx],a=l.text.slice(0,cut),b=l.text.slice(cut);
    if(!editGraphemes(l.text).some(g=>g.end===cut)||!a.trim()||!b.trim()||l.end-l.start<2){hint(t("Đặt con trỏ giữa hai từ rồi bấm Tách câu.","Put the caret between words before splitting."),"error");return}
    let n=0,k=0;
    while(n<a.trimEnd().length&&k<l.words.length)n+=l.words[k++].text.length;
    const keep=k>0&&k<l.words.length&&l.words.slice(0,k).map(w=>w.text).join("").trim()===a.trim();
    const pos=clock()>l.start&&clock()<l.end?clock():keep?l.words[k].start:l.start+Math.max(1,Math.min(l.end-l.start-1,Math.round((l.end-l.start)*cut/l.text.length)));
    let first={...l,text:a.trim(),end:pos,words:[]},last={...l,text:b.trim(),start:pos,words:[]};
    if(keep){
      const boundary=l.words[k].start;
      first=editRetime({...first,end:boundary,words:l.words.slice(0,k)},l.start,pos);
      last=editRetime({...last,start:boundary,words:l.words.slice(k)},pos,l.end);
    }else if(l.words.length&&!await confirmInApp(t("Tách trong một từ sẽ bỏ timing karaoke của câu. Tiếp tục?","Splitting inside a unit removes this line's karaoke. Continue?"),{destructive:true}))return;
    if(!editValid(first)||!editValid(last)){hint(t("Chọn mốc tách xa hai đầu câu hơn.","Choose a split further from the edges."),"error");return}
    replace(idx,1,[editCommittedLine(l,first),editCommittedLine(l,last)],idx+1);
  };
  function restoreDraft(s){
    ({lines,idx}=s);savedOrigin=s.origin||"editor";importMark=s.importMark||0;dirty=true;load(false);
    if(s.draft){
      draft=structuredClone(s.draft);pending=!!s.pending;pendingOperation=!!s.pendingOperation;originalWords=s.originalWords;selectedUnit=s.selectedUnit;
      syncEditor(true);q("Check").checked=draft.review;grid();fields();units();center();paint();
      if(pending)q("Status").textContent=t("Đang chỉnh sửa","Editing");
    }
  }
  function history(back){
    if(tagInvalid&&back){pending=pendingBeforeInvalid;syncEditor(true);grid();return}
    if(!requireNoSplit())return;
    if(pending&&!pendingOperation&&back){redo.push(draftSnapshot());load(false);return}
    const stack=back?undo:redo;
    if(!stack.length)return;
    (back?redo:undo).push(draftSnapshot());restoreDraft(stack.pop());
  }
  q("Undo").onclick=()=>history(true);q("Redo").onclick=()=>history(false);
  q("Search").oninput=grid;q("Only").onchange=grid;q("DismissHint").onclick=()=>hint(help);
  function syncWaveView(){
    const width=right-left,total=timelineLength()||lines.reduce((end,l)=>Math.max(end,l.end),Math.max(right,draft.end));
    const maximum=Math.max(0,total-width),pan=q("Pan"),zoom=q("Zoom");
    pan.max=maximum;pan.value=Math.min(left,maximum);pan.disabled=!maximum;
    pan.setAttribute("aria-valuetext",editStamp(left)+" – "+editStamp(right));
    zoom.value=editZoomLevel(width);
    const desc=((width)/100).toFixed(2)+" s";
    zoom.setAttribute("aria-valuetext",desc);q("ZoomInfo").textContent=desc;
    q("In").disabled=width<=editMinSpan;
    q("Out").disabled=width>=Math.min(editMaxSpan,timelineLength()||editMaxSpan);
  }
  function setViewport(width,anchor){
    ({left,right}=editWaveViewport(width,anchor,timelineLength()));syncWaveView();paint();
  }
  function center(){
    const width=explicitZoom?span:Math.max(span,draft.end-draft.start+40);
    const w=karaokeDraft().words[selectedUnit];
    setViewport(width,w?(w.start+w.end)/2:(draft.start+draft.end)/2);
  }
  function setZoom(width){
    if(drag)return;
    const w=karaokeDraft().words[selectedUnit],mid=w?(w.start+w.end)/2:null;
    const anchor=mid!==null&&mid>=left&&mid<=right?mid:(left+right)/2;
    explicitZoom=true;span=Math.max(editMinSpan,Math.min(editMaxSpan,Math.round(width)));
    setViewport(span,anchor);
  }
  function paint(){
    if(!dialog.open)return;
    syncEditor();
    const now=clock(),working=karaokeDraft();
    q("Clock").textContent=editStamp(now);q("Seek").value=now;
    const line=now>=working.start&&now<working.end?working:lines.find((l,i)=>i!==idx&&now>=l.start&&now<l.end);
    const caption=q("Caption");caption.replaceChildren();
    if(line&&q("Mode").value!=="plain"&&line.words.length){
      for(const w of line.words){
        const unit=el("span",w.text);
        if(now>=w.end||q("Mode").value==="k"&&now>=w.start)unit.className="lit";
        else if(now>w.start){
          unit.className="me-sweep";
          unit.style.setProperty("--me-fill",100*(now-w.start)/(w.end-w.start)+"%");
        }
        caption.append(unit);
      }
    }else caption.textContent=line?.text||"";
    const W=canvas.clientWidth,H=canvas.clientHeight;if(!W||!H)return;
    const scale=window.devicePixelRatio||1;
    if(canvas.width!==Math.round(W*scale)||canvas.height!==Math.round(H*scale)){canvas.width=Math.round(W*scale);canvas.height=Math.round(H*scale)}
    const ctx=canvas.getContext("2d"),x=v=>(v-left)*W/(right-left);
    ctx.setTransform(scale,0,0,scale,0,0);ctx.fillStyle="#17112d";ctx.fillRect(0,0,W,H);
    ctx.fillStyle="#302247";ctx.fillRect(x(working.start),0,x(working.end)-x(working.start),H);
    const tick=[1,2,5,10,25,50,100,200,500,1000,3000,6000].find(k=>x(left+k)>67)||12000;
    ctx.font="10px Consolas, monospace";ctx.textAlign="left";ctx.textBaseline="alphabetic";
    for(let c=Math.ceil(left/tick)*tick;c<right;c+=tick){
      ctx.fillStyle="#a9a3d022";ctx.fillRect(x(c),0,1,H);
      ctx.fillStyle="#d0cde4";ctx.fillText(editStamp(c).slice(2),x(c)+3,H-3);
    }
    const centerY=H*.57,maxWave=Math.max(1,Math.min(centerY-27,H-15-centerY));
    ctx.fillStyle="#b8a9ec";ctx.fillRect(0,centerY,W,1);
    if(peaks)for(let i=0;i<W;i++){
      const from=Math.floor(left+(right-left)*i/W),to=Math.ceil(left+(right-left)*(i+1)/W);
      if(from>=peaks.length||to<=0)continue;
      let y=0;for(let j=Math.max(0,from);j<to&&j<peaks.length;j++)y=Math.max(y,peaks[j]);
      y=Math.min(1,y*waveGain);ctx.fillRect(i,centerY-y*maxWave,1,Math.max(1,y*maxWave*2));
    }
    working.words.forEach((w,index)=>{
      const active=index===selectedUnit,a=x(w.start),b=x(w.end),lo=Math.max(0,a),hi=Math.min(W,b);
      if(hi<=lo)return;
      ctx.fillStyle=active?"#8b73cb44":"#6b54a51c";ctx.fillRect(lo,0,hi-lo,H-14);
      ctx.fillStyle=active?"#a9e4ff":"#7aaacb";
      for(const v of [a,b]){ctx.fillRect(v,0,active?2:1,H-14);ctx.fillRect(v-3,H-25,7,11)}
      if(hi-lo>2){
        ctx.save();ctx.beginPath();ctx.rect(lo+1,2,hi-lo-2,Math.min(27,H-16));ctx.clip();
        ctx.font="bold 19px Segoe UI, Arial, sans-serif";ctx.textBaseline="top";
        const rest=editIsRest(w),label=rest?"Ⅱ":w.text;
        if(rest)ctx.font="bold 13px Segoe UI, Arial, sans-serif";
        const wide=ctx.measureText(label).width<=b-a-4;
        ctx.textAlign=wide?"center":"left";
        ctx.fillStyle=rest?"#c2b7da":"#fff";ctx.fillText(label,wide?(a+b)/2:a+2,4);ctx.restore();
      }
    });
    for(const [v,color] of [[working.start,"#44e8b7"],[working.end,"#ffae67"]]){
      ctx.fillStyle=color;ctx.fillRect(x(v)-1,0,2,H);ctx.fillRect(x(v)-5,0,10,17);
    }
    ctx.fillStyle="#fff";ctx.fillRect(x(now),0,1.5,H);
  }
  function pos(e){return Math.round(left+(e.clientX-canvas.getBoundingClientRect().left)*(right-left)/Math.max(1,canvas.clientWidth))}
  function handle(e){
    const rect=canvas.getBoundingClientRect(),unitZone=e.clientY-rect.top>=rect.height*.65;
    return editHandleAt(karaokeDraft(),pos(e),9*(right-left)/Math.max(1,canvas.clientWidth),unitZone,selectedUnit,!splitSession);
  }
  canvas.tabIndex=0;
  canvas.onpointerdown=e=>{
    if(tagInvalid){invalidTags();return}
    if(e.button!==0||drag||waveClick)return;
    e.preventDefault();canvas.focus({preventScroll:true});
    const h=handle(e);
    if(!h){
      const rect=canvas.getBoundingClientRect(),time=pos(e);
      waveClick={pointerId:e.pointerId,x:e.clientX,y:e.clientY,time,
        unit:e.clientY-rect.top<rect.height-14?editUnitAt(karaokeDraft(),time):-1,cancelled:false};
      canvas.setPointerCapture(e.pointerId);return;
    }
    const session=splitSession;
    const before=session?{draft:structuredClone(session.working),selectedUnit}:draftSnapshot();
    clearPlayback();media.pause();
    if(h.kind==="unit")selectedUnit=h.index;
    drag={handle:h,before,session,pointerId:e.pointerId};canvas.setPointerCapture(e.pointerId);canvas.style.cursor="ew-resize";paint();
  };
  canvas.onpointermove=e=>{
    if(!drag){
      if(waveClick?.pointerId===e.pointerId&&Math.hypot(e.clientX-waveClick.x,e.clientY-waveClick.y)>6)waveClick.cancelled=true;
      canvas.style.cursor=handle(e)?"ew-resize":"default";return;
    }
    if(e.pointerId!==drag.pointerId)return;
    const p=Math.min(right,Math.max(left,pos(e))),base=drag.before.draft,h=drag.handle;
    let next;
    if(h.kind==="unit")next=editMoveUnitEdge(base,h.index,h.side,p);
    else{
      const lower=Math.min(base.start,lines[idx-1]?.end??0),upper=Math.max(base.end,lines[idx+1]?.start??(length()||3599999));
      const a=h.side==="start"?Math.max(0,lower,Math.min(base.end-1,p)):base.start;
      const b=h.side==="end"?Math.min(3599999,length()||3599999,upper,Math.max(base.start+1,p)):base.end;
      next=editRetime(base,a,b);
      if(!next||durationInvalid(next))next=null;
    }
    if(!next)return;
    if(drag.session){
      if(splitSession!==drag.session)return;
      splitSession.working=next;syncUnitDuration();paint();
    }else{draft=next;changed();fields();paint()}
  };
  function finishDrag(cancel=false){
    if(!drag)return;
    const {before,pointerId,session}=drag;drag=null;canvas.style.cursor="default";
    if(session){
      if(splitSession===session){
        if(cancel){session.working=before.draft;selectedUnit=before.selectedUnit}
        units();paint();
      }
    }else if(cancel){
      draft=structuredClone(before.draft);pending=before.pending;pendingOperation=before.pendingOperation;
      originalWords=before.originalWords;selectedUnit=before.selectedUnit;
      grid();fields();units();paint();
    }else{finishDraft(before);units();paint()}
    if(canvas.hasPointerCapture?.(pointerId))canvas.releasePointerCapture(pointerId);
  }
  function finishWaveClick(e,cancel=false){
    if(!waveClick||waveClick.pointerId!==e.pointerId)return;
    const c=waveClick;waveClick=null;
    if(!cancel&&!c.cancelled){
      if(c.unit>=0){
        clearPlayback();media.pause();selectedUnit=c.unit;units();paint();
      }
      else {if(!splitSession)selectedUnit=-1;manualSeek(c.time);units()}
    }
    if(canvas.hasPointerCapture?.(c.pointerId))canvas.releasePointerCapture(c.pointerId);
  }
  canvas.onpointerup=e=>{if(drag?.pointerId===e.pointerId)finishDrag();else finishWaveClick(e)};
  canvas.onpointercancel=e=>{if(drag?.pointerId===e.pointerId)finishDrag(true);else finishWaveClick(e,true)};
  canvas.onlostpointercapture=e=>{if(drag?.pointerId===e.pointerId)finishDrag();else finishWaveClick(e,true)};
  canvas.onpointerleave=()=>{if(!drag)canvas.style.cursor="default"};
  q("In").onclick=()=>setZoom((right-left)/2);
  q("Out").onclick=()=>setZoom((right-left)*2);
  q("Zoom").oninput=()=>setZoom(editZoomSpan(q("Zoom").value));
  q("Gain").oninput=()=>{waveGain=editWaveGain(q("Gain").value);q("Gain").setAttribute("aria-valuetext",waveGain.toFixed(2)+"×");paint()};
  q("Volume").oninput=()=>{media.volume=Number(q("Volume").value)/100;q("Volume").setAttribute("aria-valuetext",q("Volume").value+"%")};
  q("Gain").setAttribute("aria-valuetext","1.00×");q("Volume").setAttribute("aria-valuetext","100%");
  function panWaveTo(target){
    if(drag||waveClick){syncWaveView();return}
    const width=right-left,maximum=Number(q("Pan").max);
    left=Math.max(0,Math.min(maximum,Math.round(target)));right=left+width;syncWaveView();paint();
  }
  q("Pan").oninput=()=>panWaveTo(Number(q("Pan").value));
  canvas.addEventListener("wheel",e=>{
    if(e.ctrlKey||e.metaKey)return;
    const delta=e.deltaY||e.deltaX;if(!Number.isFinite(delta)||!delta)return;
    e.preventDefault();
    if(drag||waveClick)return;
    const next=editWheelPanTarget(left,right-left,Number(q("Pan").max),delta,e.deltaMode);
    if(next!==left)panWaveTo(next);
  },{passive:false});
  function playbackButton(id,playing,label,key){
    const button=q(id);button.replaceChildren(document.createTextNode((playing?"Ⅱ ":"▶ ")+label+" "),el("kbd",key));
    button.setAttribute("aria-pressed",String(playing));
    button.setAttribute("aria-label",(playing?t("Tạm dừng · ","Pause · "):t("Phát · ","Play · "))+label);
  }
  function syncPlayback(){
    playbackButton("Play",!media.paused&&!limit,t("Từ vị trí","Video from position"),"Ctrl P");
    playbackButton("Listen",!media.paused&&limit?.kind==="line",t("Câu hiện tại","Current line"),"Space");
    q("Play").setAttribute("aria-keyshortcuts","Control+P Meta+P");q("Listen").setAttribute("aria-keyshortcuts","Space Control+Enter");
  }
  function clearPlayback(){limit=null;clearTimeout(stopTimer);stopTimer=0;syncPlayback()}
  function scheduleStop(){
    clearTimeout(stopTimer);stopTimer=0;
    if(!dialog.open||!limit||media.paused)return;
    const remaining=(limit.end/100-media.currentTime)/Math.max(.01,media.playbackRate||1);
    stopTimer=setTimeout(()=>{if(dialog.open){enforceLimit();paint();scheduleStop()}},Math.max(5,Math.min(1000,remaining*1000)));
  }
  function enforceLimit(){
    if(!limit||media.paused)return;
    const action=editPlaybackBoundary(limit,media.currentTime,q("Loop").checked);
    if(!action)return;
    if(action.pause){clearPlayback();media.pause();media.currentTime=action.seek}
    else media.currentTime=action.seek;
    syncPlayback();
  }
  function tick(){
    if(!dialog.open)return;
    enforceLimit();paint();if(!media.paused)frame=requestAnimationFrame(tick);
  }
  function play(){
    if(!length()||media.error){clearPlayback();hint(t("Chọn media tương thích để nghe.","Choose playable media first."),"error");return}
    media.play().catch(()=>{clearPlayback();hint(t("Không thể phát media này.","Could not play this media."),"error")});
  }
  function listen(start,end,kind="line"){
    if(!editPlaybackRange(start,end,length())){
      hint(t("Chọn media và kiểm tra mốc câu nằm trong thời lượng media.","Choose media and ensure the range is within its duration."),"error");return
    }
    limit={start,end,kind};media.currentTime=start/100;syncPlayback();play();scheduleStop();
  }
  function manualSeek(cs){
    if(!length())return;
    if(limit){clearPlayback();media.pause()}
    media.currentTime=Math.max(0,Math.min(length(),cs))/100;paint();
  }
  function toggleCurrentLine(){
    const same=limit?.kind==="line"&&limit.start===draft.start&&limit.end===draft.end;
    if(same&&!media.paused){media.pause();return}
    if(same&&media.paused&&media.currentTime*100>=limit.start&&media.currentTime*100<limit.end){play();return}
    listen(draft.start,draft.end,"line");
  }
  media.onplay=()=>{syncPlayback();scheduleStop();cancelAnimationFrame(frame);frame=requestAnimationFrame(tick)};
  media.onpause=()=>{clearTimeout(stopTimer);stopTimer=0;cancelAnimationFrame(frame);syncPlayback();paint()};
  media.ontimeupdate=()=>{enforceLimit();paint()};
  media.onratechange=scheduleStop;
  media.onseeked=()=>{enforceLimit();scheduleStop();paint()};
  media.onended=()=>{
    if(limit&&q("Loop").checked){const r=limit;listen(r.start,r.end,r.kind)}
    else if(limit){const end=limit.end;clearPlayback();media.currentTime=end/100}
    syncPlayback();paint();
  };
  q("Play").onclick=()=>{
    if(!media.paused&&!limit){media.pause();return}
    clearPlayback();play();
  };
  q("Listen").onclick=toggleCurrentLine;
  q("Seek").oninput=()=>manualSeek(Number(q("Seek").value));
  q("Rate").onchange=()=>media.playbackRate=Number(q("Rate").value);
  q("Mode").onchange=paint;
  q("Attach").onclick=()=>{if(requireNoSplit())q("Local").click()};
  q("Local").onchange=e=>{if(requireNoSplit())attach(e.target.files[0]);else e.target.value=""};
  function waveFallback(message){
    const tooLarge=waveformFile?.size>2*1024**3;
    q("WaveInfo").textContent=tooLarge?t("Media vượt giới hạn tạo sóng local 2 GiB","Media exceeds the 2 GiB local waveform limit"):message;
    q("WaveLocal").hidden=!waveformFile||tooLarge;
  }
  function cancelWaveRequest(){
    const xhr=waveRequest;waveRequest=null;
    if(xhr)xhr.abort();q("WaveCancel").hidden=true;
  }
  q("WaveCancel").onclick=()=>{
    cancelWaveRequest();waveFallback(t("Đã hủy yêu cầu sóng âm","Waveform request canceled"));
  };
  q("WaveLocal").onclick=()=>{
    const f=waveformFile,version=token;
    if(!f||waveRequest||f.size>2*1024**3)return;
    if(!state.key){hint(t("Kết nối backend local để tạo sóng âm.","Connect the local backend to generate a waveform."),"error");return}
    const ext=extension(f.name);if(!ext){waveFallback(t("Không nhận diện được định dạng media","Unknown media extension"));return}
    const xhr=new XMLHttpRequest();waveRequest=xhr;
    xhr.open("POST","/api/v1/manual/waveform?extension="+encodeURIComponent(ext));
    xhr.setRequestHeader("Content-Type","application/octet-stream");xhr.setRequestHeader("X-Aegisub-Key",state.key);
    xhr.responseType="json";xhr.timeout=300000;
    q("WaveLocal").hidden=true;q("WaveCancel").hidden=false;q("WaveInfo").textContent=t("Đang gửi media tới backend local…","Sending media to local backend…");
    const live=()=>dialog.open&&version===token&&waveRequest===xhr&&waveformFile===f;
    function fail(message){if(!live())return;waveRequest=null;q("WaveCancel").hidden=true;waveFallback(message);hint(message,"error")}
    xhr.upload.onprogress=e=>{if(live()&&e.lengthComputable)q("WaveInfo").textContent=t("Đang gửi local ","Local upload ")+Math.round(100*e.loaded/e.total)+"%"};
    xhr.upload.onload=()=>{if(live())q("WaveInfo").textContent=t("Đang giải mã audio tại máy…","Decoding audio locally…")};
    xhr.onerror=()=>fail(t("Không kết nối được backend sóng âm","Local waveform backend unavailable"));
    xhr.ontimeout=()=>fail(t("Tạo sóng âm quá thời gian","Waveform request timed out"));
    xhr.onabort=()=>fail(t("Đã hủy yêu cầu sóng âm","Waveform request canceled"));
    xhr.onload=()=>{
      if(!live())return;
      const d=xhr.response;
      if(xhr.status!==200){fail(t("Tạo sóng âm thất bại","Could not generate waveform")+" (HTTP "+xhr.status+")"+(typeof d?.detail==="string"?" · "+d.detail:""));return}
      if(!editValidWaveform(d)){fail(t("Backend trả về sóng âm không hợp lệ","Invalid waveform response"));return}
      waveRequest=null;q("WaveCancel").hidden=true;peaks=Float32Array.from(d.peaks);waveDuration=d.duration_cs;
      q("WaveInfo").textContent=length()?t("Sóng âm (local)","Waveform (local)"):t("Sóng âm local · trình duyệt không phát được media","Local waveform · browser cannot play media");
      center();grid();paint();
    };
    try{xhr.send(f)}catch{fail(t("Không thể gửi media tới backend local","Could not send media to local backend"))}
  };
  function attach(f){
    if(!(f instanceof File)||!f.size)return;
    const version=++token;cancelWaveRequest();waveformFile=f;waveDuration=0;clearPlayback();media.pause();peaks=null;
    q("WaveLocal").hidden=true;q("WaveCancel").hidden=true;
    if(url)URL.revokeObjectURL(url);
    media.src=url=URL.createObjectURL(new Blob([f],{type:"application/octet-stream"}));q("Name").textContent=f.name;
    q("WaveInfo").textContent=t("Đang mở…","Loading…");
    media.onerror=()=>{if(version!==token)return;clearPlayback();waveFallback(t("Không phát được media · có thể tạo sóng local","Unsupported media · local waveform available"));hint(t("Trình duyệt không phát được media này.","This browser cannot play the selected media."),"error")};
    media.onloadedmetadata=async()=>{
      if(version!==token)return;
      q("Seek").max=length();q("NoVideo").textContent=media.videoWidth?"":"♫";
      media.currentTime=draft.start/100;
      if(!lines.length&&!pending&&!splitSession&&length()<draft.end){draft.end=length();fields()}
      center();grid();
      q("WaveInfo").textContent=t("Trục thời gian","Time ruler");
      if(!length()||f.size>64*1024*1024||length()>60000||!window.AudioContext){
        waveFallback(t("Chưa có sóng âm · tạo local để giải mã","No waveform · generate locally to decode"));return
      }
      let ctx;
      try{
        ctx=new AudioContext({sampleRate:16000});
        const data=await ctx.decodeAudioData(await f.arrayBuffer());
        if(version!==token)return;
        const buf=new Float32Array(Math.max(1,Math.ceil(data.duration*100)));
        for(let ch=0;ch<data.numberOfChannels;ch++){
          const a=data.getChannelData(ch);
          for(let i=0;i<a.length;i++){const j=Math.min(buf.length-1,Math.floor(i*100/data.sampleRate));buf[j]=Math.max(buf[j],Math.min(1,Math.abs(a[i])))}
        }
        peaks=buf;waveDuration=buf.length;q("WaveInfo").textContent=t("Dạng sóng","Waveform");paint();
      }catch{if(version===token)waveFallback(t("Trình duyệt không giải mã được · tạo sóng local","Browser decode failed · generate local waveform"))}finally{if(ctx)ctx.close()}
    };
  }
  const warn=t("Bỏ các thay đổi chưa lưu?","Discard unsaved changes?");
  async function safe(){return !(dirty||pending||splitSession)||await confirmInApp(splitSession?
    t("Bỏ cả cách chia âm, timing karaoke và các thay đổi chưa lưu khác?","Discard uncommitted karaoke splits, timing and any other unsaved edits?"):warn,{destructive:true})}
  async function validAll(){
    if(!await commit())return false;
    const bad=lines.findIndex(l=>!editValid(l)||durationInvalid(l));
    if(bad>=0){await go(bad);hint(t("Kiểm tra lời, thời gian và độ dài media.","Check text, timing and media length."),"error");return false}
    if(!lines.length){hint(t("Hãy nhập ít nhất một câu.","Enter at least one line."),"error");return false}
    grid();return true;
  }
  let importBusy=false;
  q("Import").onclick=()=>{if(!importBusy&&requireNoSplit())q("File").click()};
  q("File").onchange=async e=>{
    const f=e.target.files[0];e.target.value="";
    if(!f||importBusy||!requireNoSplit())return;
    importBusy=true;q("Import").disabled=true;
    const stillCurrent=()=>dialog.open&&(!fromJob||state.job?.id===jobId&&!state.retry);
    try{
      if(f.size>StudioAssTracks.LIMITS.bytes)throw Object.assign(Error("file_budget"),{code:"file_budget"});
      const raw=new TextDecoder("utf-8",{fatal:true}).decode(await f.arrayBuffer());
      if(!stillCurrent())return;
      if(StudioPersonalProfile.isMarkedASS(raw)){hint(t("Bản sao hiển thị cá nhân không phải bản sửa âm học.","Personal display copies are not acoustic corrections."),"error");return}
      const report=StudioAssTracks.parse(raw);
      if(!stillCurrent())return;
      clearPlayback();media.pause();
      const chosen=await StudioAssTrackPreview.preview(report,t,editStamp,{rows:lines,mediaDuration:timelineLength(),unsaved:dirty||pending,sourceJob:fromJob,audioTrack:sourceTrack,hasMedia:!!waveformFile});
      if(!chosen||!stillCurrent()||!requireNoSplit())return;
      const picked=StudioAssTracks.selection(report,chosen),imported=picked.rows;
      if(!imported.length||!imported.every(editValid))throw Object.assign(Error("invalid_editor_rows"),{code:"invalid_editor_rows"});
      const confirmText=t("Thay toàn bộ timeline có thể chỉnh sửa: ","Replace the entire editable timeline: ")+lines.length+" → "+imported.length+
        t(" dòng. Không nối thêm dòng cũ. Bản AI gốc, media và bản đã lưu chưa thay đổi. Có thể hoàn tác."," rows. No old rows will be appended. AI original, media and last saved revision remain unchanged. You can undo.")+
        (dirty||pending?" "+t("Có thay đổi chưa lưu; hoàn tác có thể khôi phục chúng.","There are unsaved changes; undo can restore them."):"");
      if(lines.length||dirty||pending){
        if(!await confirmInApp(confirmText,{destructive:true,accept:t("Thay timeline","Replace timeline")})||!stillCurrent()||!requireNoSplit())return;
      }
      // Capture the whole manual state, including a pending draft and its
      // provenance, as exactly one transaction before changing anything.
      const before=draftSnapshot();record(imported,0,before);savedOrigin="imported";importMark=++importSerial;load();
      hint(fromJob?t("Đã thay toàn bộ track. Kiểm tra rồi Lưu thay đổi.","Entire track replaced. Review it, then Save changes."):
        t("Đã nhập track độc lập. Chỉnh sửa và xuất ASS.","Standalone track imported. Edit and export ASS."),"success");
    }catch(error){if(stillCurrent())hint(t("Không thể đọc ASS UTF-8 hợp lệ trong giới hạn 5 MiB. Timeline vẫn giữ nguyên.","Cannot read a valid UTF-8 ASS within the 5 MiB limit. Timeline unchanged.")+
      (typeof error?.code==="string"?" ("+error.code+")":""),"error")}
    finally{importBusy=false;if(dialog.open)q("Import").disabled=false}
  };
  q("Export").onclick=async()=>{
    const activity=fromJob&&state.job?.id===jobId?beginReviewActivity(state.job,state.originalResult,"export",true,{lines}):null;
    if(!await validAll())return;
    if(fromJob&&(state.job?.id!==jobId||!dialog.open))return;
    if(lines.some((l,i)=>i&&l.start<lines[i-1].end)&&!await confirmInApp(t("Có câu chồng nhau hoặc sai thứ tự. Vẫn xuất?","Some lines overlap or are out of order. Export anyway?")))return;
    const blob=new Blob([editASS(lines,q("Mode").value)],{type:"text/plain;charset=utf-8"});
    const link=el("a");link.href=URL.createObjectURL(blob);
    link.download=(fromJob?safeBase(true):((file?.name||"subtitle").replace(/\.[^.]*$/,"")))+"-edited.ass";
    dialog.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),2000);finishReviewActivity(activity);
    hint(fromJob?t("Đã xuất bản chỉnh sửa. Lưu thay đổi để cập nhật timeline.","Exported a copy. Save changes to update the timeline."):t("Đã xuất ASS độc lập; không tạo dự án hoặc dữ liệu học.","Standalone ASS exported; no job or learning data created."),"success");if(!fromJob)dirty=false;
  };
  q("Save").onclick=async()=>{
    if(!fromJob){q("Export").click();return}
    const inboxToken=localInbox?.begin();
    if(!await validAll())return;
    let capture=null,activity=null;
    if(state.job?.id!==jobId||state.retry){hint(t("Dự án đã thay đổi.","The project changed."),"error");return}
    try{
      const base=state.originalResult||source,current=editResultRows(state.result),sameAsAI=editSameRows(editResultRows(base),lines);
      // An explicit full-file import remains imported even if byte-equivalent
      // to the original payload. It is not evidence of a correction or pairing.
      const origin=savedOrigin==="imported"?"imported":sameAsAI?"editor":savedOrigin;
      editCheckRevision(jobId,savedRevision);
      if(!editSameRows(current,lines)||origin!==persistedOrigin){
        const updated=sameAsAI&&origin!=="imported"?null:editBuildResult(base,lines,jobId);
        const previousSaved=editReadSavedTimeline(jobId,true);
        const previousRows=previousSaved.status==="ready"?previousSaved.rows:editResultRows(state.editedResult||base);
        if(updated&&JSON.stringify(previousRows.map(editPayload))!==JSON.stringify(lines.map(editPayload)))activity=beginReviewActivity(state.job,base,"edited_save");
        savedRevision=editWriteRevision(jobId,lines,origin,savedRevision);
        const written=savedRevision.current;
        const eventKind=origin==="imported"&&importMark>persistedImportMark?"import":"save";
        savedOrigin=persistedOrigin=origin;persistedImportMark=Math.max(importMark,persistedImportMark);feedbackInvalidate("saved_revision_changed");
        state.originalResult=base;state.editedResult=updated;state.result=updated||base;
        state.audition=null;resetCaption();showResult();
        selectLine(Math.min(idx,lines.length-1),false);seekTo(lines[Math.min(idx,lines.length-1)].start);
        capture={job:state.job,original:base,previousRows,written,sequence:state.seq};
        try{
          if(inboxToken&&state.job.params?.mode==="align_romaji"){
            const evidence=StudioLearningStatus.timingEvidence(previousRows,lines);
            void localInbox.record(inboxToken,state.job,eventKind,{lines},evidence);
          }
        }catch{/* Local inbox cannot change the result of Save. */}
      }
      dirty=false;q("Status").textContent=t("Đã lưu timeline","Timeline saved");
      hint(t("Đã cập nhật timeline và preview karaoke.","Timeline and karaoke preview updated."),"success");
    }catch(error){hint(error?.code==="saved_revision_changed"?
      t("Bản lưu đã thay đổi ở tab khác. Bản lưu không bị ghi đè; hãy xuất ASS hoặc mở lại dự án.","The saved revision changed in another tab. It was not overwritten; export ASS or reopen the project."):
      t("Không lưu được timeline trên trình duyệt. Hãy xuất ASS trước khi đóng.","Cannot save timeline in browser storage. Export ASS before closing."),"error");return}
    // Draft capture is deliberately outside the successful Save transaction.
    // It must not affect ordinary timeline/preview/export success.
    if(capture)try{captureFeedbackDraft(capture)}catch{}
    finishReviewActivity(activity);
  };
  function unload(e){if(dirty||pending||splitSession){e.preventDefault();e.returnValue=""}}
  async function close(){
    if(!await safe())return;
    ++token;cancelWaveRequest();waveformFile=null;window.removeEventListener("beforeunload",unload);observer.disconnect();
    clearPlayback();cancelAnimationFrame(frame);media.onplay=media.onpause=media.onloadedmetadata=media.onseeked=media.onerror=media.ontimeupdate=media.onratechange=media.onended=null;
    media.pause();media.removeAttribute("src");media.load();if(url)URL.revokeObjectURL(url);
    dialog.close();dialog.remove();
  }
  dialog.oncancel=e=>{e.preventDefault();close()};q("Close").onclick=close;
  dialog.onkeydown=e=>{
    const karaokeFocus=selectedUnit>=0&&(e.target===canvas||!!e.target.closest?.("#meUnits"));
    const action=editKeyboardAction(e,editor,pending,karaokeFocus);
    if(action){e.preventDefault();if(!e.repeat||!["Play","Listen","ListenUnit"].includes(action)){
      if(action==="ListenUnit")toggleFocusedUnit();else q(!fromJob&&action==="Save"?"Export":action).click()
    }}
  };
  window.addEventListener("beforeunload",unload);
  state.player?.pause();
  dialog.showModal();syncPlayback();
  const observer=new ResizeObserver(()=>{if(dialog.open&&draft){paint();paintTags()}});observer.observe(canvas);observer.observe(editor);
  load(false);
  q("NoVideo").textContent=t("Chọn media để xem trước","Choose media to preview");
  if(file)attach(file);
  if(!lines.length)editor.focus();
}

wire();installManual();installFeedbackSnapshot();installFeedbackDrafts();installReviewActivity();installFeedbackUI();installPersonalProfile();installLearningStatus();initLocale();initTheme();updateLyrics();drawTimeline();health();setInterval(health,5000);if(state.key){refreshJobs();loadModels()}else requestAuth();
