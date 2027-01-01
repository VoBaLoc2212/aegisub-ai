"use strict";
const $=id=>document.getElementById(id);
const terminal=new Set(["succeeded","failed","cancelled"]);
const allowed=new Set("wav mp3 m4a aac ogg opus flac wma aiff aif mka mp4 mkv webm mov avi flv ts mpeg m4v".split(" "));
const videos=new Set("mp4 mkv webm mov avi flv ts mpeg m4v".split(" "));
const statusNames={queued:"Đang chờ",running:"Đang xử lý",succeeded:"Hoàn tất",failed:"Thất bại",cancelled:"Đã hủy"};
const stageNames={queued:"Đang chờ worker local",running:"Đang bắt đầu",starting:"Khởi tạo",recognition_or_alignment:"Nhận diện / căn timing",retrying_checks:"Generate lại câu CHECK",waiting_compute:"Đang chờ tài nguyên AI",exporting:"Xuất file ASS",complete:"Hoàn tất",succeeded:"Đã lưu kết quả",cancelled:"Đã hủy",failed:"Xem chi tiết log"};
const reasonNames={LOW_ONSET_STRENGTH:"Onset chưa đủ rõ",UNIT_DURATION:"Thời lượng âm bất thường",LOW_ASR_CONFIDENCE:"Nhận diện lời chưa chắc chắn",UNCERTAIN_READING:"Cách đọc Japanese chưa chắc chắn",TIMING_DRIFT:"Lệch khỏi vùng ASR",RECOVERED_LYRICS:"Lời phục hồi, cần nghe lại",UNSPECIFIED_REVIEW:"Cần kiểm tra",RETRY_CHANGED_LYRICS:"Lời nhận diện lại đã thay đổi",RETRY_UNCALIBRATED:"Chưa hiệu chỉnh confidence cho đoạn generate lại"};
const state={key:$("aegisubKey")?.value||document.querySelector('meta[name="aegisub-studio-key"]')?.content||"",file:null,mediaUrl:null,player:null,previewFile:null,files:new Map(),job:null,result:null,selectedLine:-1,playhead:0,uploading:false,seq:0,timer:null,jobs:[],offset:0,ready:false,captionLine:null,captionMode:null,captionUnits:[],captionFrame:null,retry:null,retrySelection:new Set(),retryPending:false,audition:null};
if(state.key.startsWith("__"))state.key="";
const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e};
const extension=name=>(name.split(".").pop()||"").toLowerCase();
function formatTime(cs){cs=Math.max(0,Math.round(Number(cs)||0));const h=Math.floor(cs/360000),m=Math.floor(cs/6000)%60,s=Math.floor(cs/100)%60,c=cs%100;return h+":"+String(m).padStart(2,"0")+":"+String(s).padStart(2,"0")+"."+String(c).padStart(2,"0")}
function bytes(n){return n>=1024**3?(n/1024**3).toFixed(2)+" GiB":n>=1024**2?(n/1024**2).toFixed(1)+" MiB":Math.ceil(n/1024)+" KiB"}
function notice(text,kind=""){const box=$("notice");box.hidden=!text;box.textContent=text||"";box.className="notice"+(kind?" "+kind:"")}
function errorMessage(value,fallback){if(typeof value?.detail==="string")return value.detail;if(Array.isArray(value?.detail))return value.detail.map(x=>x.msg||"Dữ liệu không hợp lệ").join("; ");return fallback}
function credentials(){return {"X-Aegisub-Key":state.key}}
function requestAuth(){ $("authButton").hidden=false;if(!$("authDialog").open)$("authDialog").showModal() }
async function api(path,options={}){
  if(!state.key){requestAuth();throw Error("Cần API key backend")}
  const response=await fetch("/api/v1"+path,{...options,headers:{...credentials(),...(options.headers||{})},cache:"no-store"});
  if(!response.ok){let detail;try{detail=await response.json()}catch{}if(response.status===401){state.key="";requestAuth()}throw Error(errorMessage(detail,"HTTP "+response.status))}
  return response;
}
async function json(path,options){return (await api(path,options)).json()}
function setConnection(kind,text){$("connection").className="connection "+kind;$("connection").lastElementChild.textContent=text}
async function health(){
  try{const r=await fetch("/health",{cache:"no-store"});const data=await r.json();state.ready=!!data.worker?.ready;setConnection(r.ok&&state.ready?"online":"offline",state.ready?"Backend online":"Worker chưa sẵn sàng")}
  catch{state.ready=false;setConnection("offline","Backend offline")}
  $("generate").disabled=state.uploading||!state.ready;
}
function setStep(n){for(let i=1;i<=3;i++)$("step"+i).className="step "+(i===n?"active":i<n?"done":"")}
function setMode(mode){$("mode").value=mode;const manual=mode==="align_romaji";$("lyricsSection").hidden=!manual;$("autoInfo").hidden=manual;$("autoSettings").hidden=manual;$("manualFusionSettings").hidden=!manual;document.querySelectorAll(".mode-choice").forEach(btn=>{const active=btn.dataset.mode===mode;btn.classList.toggle("active",active);btn.setAttribute("aria-pressed",String(active))});$("generate").textContent=manual?"✦  Bắt đầu căn timing":"✦  Nhận diện & căn timing"}
function updateLyrics(){const text=$("lyrics").value;$("lyricsCount").textContent=text.split(/\r?\n/).filter(x=>x.trim()).length+" câu · "+text.length+" ký tự"}
function stopPoll(){clearTimeout(state.timer);state.timer=null;state.seq++}
function clearResult(){$("reattachPreview").hidden=true;state.result=null;state.retry=null;state.retryPending=false;state.retrySelection.clear();state.audition=null;$("retryControls").hidden=true;$("retryComparison").hidden=true;$("exportCard").hidden=false;state.selectedLine=-1;state.playhead=0;$("resultContent").hidden=true;$("resultEmpty").hidden=false;$("resultState").textContent="Chưa có kết quả";$("previewEmptyResult").hidden=false;$("timelineInfo").textContent="Sẽ hiển thị sau khi AI hoàn tất";$("karaokePreviewControls").hidden=true;stopCaptionFrame();resetCaption();$("lineRows").replaceChildren();$("lineDetail").replaceChildren(el("span","Chọn một câu để xem các đơn vị timing và lý do CHECK.","muted small"));drawTimeline();syncWorkbench()}
function clearJob(){stopPoll();state.job=null;clearResult();$("jobStatus").hidden=true;$("workspaceTitle").textContent="Tạo phụ đề từ âm thanh";setStep(1);renderJobs()}
function newProject(preserveLyrics=false){if(state.uploading)return;clearJob();state.file=null;detachMedia();$("media").value="";$("dropzone").hidden=false;$("fileCard").hidden=true;if(!preserveLyrics){$("lyrics").value="";$("lyricsFile").value="";setMode("align_romaji")}updateLyrics();notice("");$("searchLines").value="";$("onlyCheck").checked=false}
function detachMedia(){stopCaptionFrame();resetCaption();if(state.player){state.player.pause();state.player.removeAttribute("src");state.player.load()}if(state.mediaUrl)URL.revokeObjectURL(state.mediaUrl);state.player=null;state.mediaUrl=null;state.previewFile=null;$("video").hidden=true;$("audio").hidden=true;$("emptyMedia").hidden=false;$("emptyMedia").querySelector("b").textContent="Chưa có media";$("emptyMedia").querySelector("span").textContent="Chọn audio/video để nghe và xem trước.";$("caption").hidden=true;$("durationBadge").textContent="00:00";$("previewNote").textContent="Backend hỗ trợ nhiều định dạng. Nếu bản xem trước không phát được, vẫn có thể tạo timing.";resetWaveform();syncWorkbench()}
function attachMedia(file){detachMedia();if(!file)return;state.previewFile=file;state.mediaUrl=URL.createObjectURL(file);const video=videos.has(extension(file.name))||file.type.startsWith("video/");const player=video?$("video"):$("audio");state.player=player;player.hidden=false;player.src=state.mediaUrl;if(video)$("emptyMedia").hidden=true;else{$("emptyMedia").querySelector("b").textContent="Audio đã nhập";$("emptyMedia").querySelector("span").textContent=file.name;$("emptyMedia").querySelector(".play-symbol").textContent="♫"}
  $("caption").classList.toggle("audio-caption",!video);
  player.load();
}
function showFile(file){state.file=file;$("dropzone").hidden=!!file;$("fileCard").hidden=!file;if(file){$("fileName").textContent=file.name;$("fileSize").textContent=bytes(file.size);$("fileType").textContent=videos.has(extension(file.name))?"▶":"♫"}attachMedia(file)}
function selectFile(file){if(!file||state.uploading)return;if(!allowed.has(extension(file.name))){notice("Định dạng media không được backend hỗ trợ.","error");return}if(!file.size||file.size>2*1024**3){notice("Tệp phải có dữ liệu và không vượt quá 2 GiB.","error");return}clearJob();showFile(file);notice("")}
async function readLyrics(file){if(!file)return;if(extension(file.name)!=="txt"||file.size>120004){notice("Hãy chọn TXT UTF-8 tối đa 30.000 ký tự.","error");return}try{const text=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer()).replace(/^\uFEFF/,"");if(text.length>30000)throw Error("Lyrics vượt quá 30.000 ký tự.");$("lyrics").value=text;setMode("align_romaji");updateLyrics();notice("Đã nhập lyrics từ "+file.name,"success")}catch(e){notice("Không đọc được TXT: "+e.message,"error")}}
function jobName(job){return job.params?.original_filename||job.params?.media_file||job.id.slice(0,10)}
function jobMode(job){if(job.kind==="retry_check")return "Regenerate CHECK";if(job.params?.operation==="apply_retry")return "Bản sửa CHECK";return job.params?.mode==="align_romaji"?"Căn lyrics":job.params?.mode==="multilingual"?"Multilingual":"Auto Romaji"}
function upsertJob(j){const i=state.jobs.findIndex(x=>x.id===j.id);if(i<0)state.jobs.unshift(j);else state.jobs[i]=j;renderJobs()}
function renderJobs(){const list=$("jobsList");list.replaceChildren();if(!state.jobs.length){list.append(el("p","Chưa có dự án.","muted small"));return}for(const j of state.jobs){const button=el("button",undefined,"job-item"+(state.job?.id===j.id?" active":""));button.type="button";button.setAttribute("aria-label",jobName(j)+" · "+(statusNames[j.status]||j.status));button.append(el("i",undefined,"job-dot "+j.status));const desc=el("div");desc.append(el("b",jobName(j)),el("small",jobMode(j)+" · "+(statusNames[j.status]||j.status)));button.append(desc);button.addEventListener("click",()=>{if(!state.uploading)openJob(j.id)});list.append(button)}}
async function refreshJobs(append=false){if(!state.key)return;try{let offset=append?state.offset:0;const data=await json("/jobs?limit=50&offset="+offset);const subset=data.items.filter(x=>["subtitles","karaoke","retry_check"].includes(x.kind));if(append){const m=new Map(state.jobs.map(j=>[j.id,j]));for(const j of subset)m.set(j.id,j);state.jobs=[...m.values()]}else state.jobs=subset;state.offset=offset+data.items.length;$("loadMoreJobs").hidden=data.items.length<50;renderJobs()}catch(e){notice("Không tải được lịch sử: "+e.message,"error")}}
async function loadModels(){if(!state.key)return;try{const data=await json("/models");for(const [id,kind,def] of [["timingModel","timing_v2","timing-default"],["lyricsModel","lyrics_ctc","lyrics-default"]]){const select=$(id);const selected=select.value;select.replaceChildren();const list=data.items.filter(x=>x.kind===kind);if(!list.some(x=>x.id===def))select.append(new Option("Mặc định (chưa có local)",def));for(const item of list){select.append(new Option(item.id===def?(kind==="timing_v2"?"Timing V2 · mặc định":"CTC · mặc định"):(item.id.length>20?item.id.slice(0,12)+"…":item.id)+" · "+item.origin,item.id))}if([...select.options].some(o=>o.value===selected))select.value=selected;else select.value=def}}catch(e){notice("Không tải được model: "+e.message,"error")}}
function upload(form){return new Promise((resolve,reject)=>{const xhr=new XMLHttpRequest();xhr.open("POST","/api/v1/subtitles/jobs");xhr.setRequestHeader("X-Aegisub-Key",state.key);xhr.upload.onprogress=e=>{if(e.lengthComputable){const p=Math.round(100*e.loaded/e.total);$("jobProgress").value=p;$("progressText").textContent=p+"%";$("stageText").textContent="Đang copy media vào backend local"}};xhr.onload=()=>{let data;try{data=JSON.parse(xhr.responseText)}catch{}if(xhr.status>=200&&xhr.status<300)resolve(data);else{if(xhr.status===401){state.key="";requestAuth()}reject(Error(errorMessage(data,"HTTP "+xhr.status)))}};xhr.onerror=()=>reject(Error("Không kết nối được backend"));xhr.send(form)})}
async function submit(e){e.preventDefault();if(state.uploading)return;if(!state.key){requestAuth();return}if(!state.ready){notice("Backend worker chưa sẵn sàng.","error");return}if(!state.file){$("inputPanel").open=true;notice("Hãy chọn media trước.","error");$("dropzone").focus();return}const mode=$("mode").value;const lyrics=$("lyrics").value.trim();if(mode==="align_romaji"&&!lyrics){$("inputPanel").open=true;notice("Hãy nhập lyrics hoặc chọn Tự nhận diện.","error");$("lyrics").focus();return}if(lyrics.length>30000){notice("Lyrics vượt quá 30.000 ký tự.","error");return}const track=Number($("track").value);if(!Number.isInteger(track)||track<0||track>100){notice("Audio track không hợp lệ.","error");return}clearJob();const form=new FormData();form.append("media",state.file,state.file.name);form.append("mode",mode);form.append("track",String(track));form.append("timing_model",$("timingModel").value);form.append("karaoke","false");form.append("device",$("device").value);if(mode==="align_romaji"){form.append("manual_fusion",String($("manualFusion").checked));form.append("lyrics",lyrics);form.append("lyrics_format",$("lyricsFormat").value)}else{for(const id of ["size"])form.append(id,$(id).value);form.append("lyrics_model",$("lyricsModel").value);form.append("refine",String($("refine").checked));form.append("phrase_end",String($("phraseEnd").checked));form.append("calibrate",String($("calibrate").checked));if($("recover").value!=="auto")form.append("recover",$("recover").value)}
  state.uploading=true;$("generate").disabled=true;$("newProject").disabled=true;$("replaceFile").disabled=true;$("jobStatus").hidden=false;$("statusLabel").textContent="Đang nhập media";$("stageText").textContent="Bắt đầu upload…";$("jobIdText").textContent="";$("jobProgress").value=0;$("progressText").textContent="0%";$("cancelJob").hidden=true;setStep(2);notice("");const submittedFile=state.file;
  try{const job=await upload(form);if(!job?.id)throw Error("Backend trả về job không hợp lệ");state.files.set(job.id,submittedFile);await openJob(job.id,job);await refreshJobs()}catch(err){$("statusLabel").textContent="Upload thất bại";$("stageText").textContent=err.message;notice("Không thể tạo job: "+err.message,"error");setStep(1)}finally{state.uploading=false;$("newProject").disabled=false;$("replaceFile").disabled=false;$("generate").disabled=!state.ready}
}
async function openJob(id,initial=null){stopPoll();const seq=state.seq;clearResult();$("jobStatus").hidden=false;$("logText").textContent="Chưa có log.";try{const job=initial||await json("/jobs/"+id);if(seq!==state.seq)return;state.job=job;const file=state.files.get(id)||state.files.get(job.params?.media_source_id)||state.files.get(job.params?.source_job_id);if(file)state.files.set(id,file);showFile(file||null);if(!file)$("previewNote").textContent="Dự án đã lưu vẫn xuất được ASS. Có thể chọn lại media đúng phiên bản để xem trước.";upsertJob(job);renderJob(job);if(terminal.has(job.status)){if(job.status==="succeeded")await loadResult(id,seq);else await loadLog(id,seq)}else state.timer=setTimeout(()=>poll(id,seq),850)}catch(e){if(seq===state.seq){notice("Không mở được job: "+e.message,"error");$("jobStatus").hidden=true}}}
function renderJob(job){$("workspaceTitle").textContent=jobName(job);$("jobStatus").hidden=false;$("statusLabel").textContent=statusNames[job.status]||job.status;const stage=job.progress?.stage||job.status;const percent=Math.max(0,Math.min(100,Number(job.progress?.percent)||0));$("stageText").textContent=(stageNames[stage]||stage)+(job.progress?.detail?" · "+job.progress.detail:"");$("jobProgress").value=percent;$("progressText").textContent=percent+"%";$("jobIdText").textContent="Job "+job.id.slice(0,12);$("cancelJob").hidden=terminal.has(job.status);$("cancelJob").disabled=!!job.cancel_requested;setStep(job.status==="succeeded"?3:2);if(job.status==="failed")notice(job.error||"Backend không xử lý được job. Xem log.","error");else if(job.status==="cancelled")notice("Đã hủy job. Không có file được xuất.");}
async function poll(id,seq){if(seq!==state.seq)return;try{const job=await json("/jobs/"+id);if(seq!==state.seq)return;state.job=job;renderJob(job);upsertJob(job);if(terminal.has(job.status)){if(job.status==="succeeded")await loadResult(id,seq);else await loadLog(id,seq);return}if($("jobLog").open)await loadLog(id,seq)}catch(e){if(seq!==state.seq)return;notice("Mất kết nối tạm thời: "+e.message+". Đang thử lại…","error")}if(seq===state.seq)state.timer=setTimeout(()=>poll(id,seq),1200)}
async function loadLog(id=state.job?.id,seq=state.seq){if(!id||!state.key)return;try{const res=await api("/jobs/"+id+"/log?tail_bytes=12000");const text=await res.text();if(seq===state.seq)$("logText").textContent=text||"Chưa có log."}catch(e){if(seq===state.seq)$("logText").textContent=e.message}}
async function cancel(){if(!state.job||terminal.has(state.job.status))return;const id=state.job.id;try{$("cancelJob").disabled=true;const job=await json("/jobs/"+id+"/cancel",{method:"POST"});if(state.job?.id!==id)return;state.job=job;renderJob(job);upsertJob(job);notice("Đã gửi yêu cầu hủy job.")}catch(e){notice("Không hủy được: "+e.message,"error");$("cancelJob").disabled=false}}
async function loadResult(id,seq){
  try{
    let value,comparison=null;
    if(state.job?.kind==="retry_check"){
      comparison=await json("/jobs/"+id+"/artifacts/retry.json");
      value=await json("/jobs/"+comparison.source_job_id+"/artifacts/result.json");
    }else value=await json("/jobs/"+id+"/artifacts/result.json");
    if(seq!==state.seq)return;
    if(!Array.isArray(value.lines)||!value.lines.length)throw Error("Không có timeline hợp lệ");
    state.result=value;state.retry=comparison;state.retrySelection.clear();showResult();
    notice(comparison?"Đã generate lại. Hãy so sánh và chọn phương án trước khi áp dụng.":state.job?.params?.operation==="apply_retry"?"Đã lưu bản sửa CHECK riêng. Bản gốc vẫn nguyên vẹn.":"Đã căn timing và lưu kết quả.","success");
  }catch(e){if(seq===state.seq)notice("Không tải được timeline: "+e.message,"error")}
}
function showResult(){const r=state.result;if(!r)return;$("reattachPreview").hidden=!!state.previewFile;$("karaokePreviewControls").hidden=false;$("resultEmpty").hidden=true;$("resultContent").hidden=false;$("resultState").textContent="Đã sẵn sàng xuất";$("previewEmptyResult").hidden=true;const lines=r.lines;$("lineCount").textContent=lines.length;$("unitCount").textContent=lines.reduce((n,l)=>n+(l.words?.length||0),0);$("checkCount").textContent=lines.filter(l=>l.review).length;$("recoveredCount").textContent=lines.filter(l=>l.recovered).length;$("timelineInfo").textContent=lines.length+" câu đã căn";$("durationBadge").textContent=formatTime(r.duration);const chips=$("modelSummary");chips.replaceChildren();for(const [key,name] of [["manual_fusion","Timing+ Onset/Duration"],["refinement","CTC"],["duration_model","Duration"],["onset_model","Onset"],["vad","VAD"],["recovery","Recovery"],["phrase_end","Phrase-end"],["confidence_model","Confidence"]]){if(r[key]?.status==="applied")chips.append(el("span",name+" ✓","model-chip"))}if(r.manual_fusion?.status&&r.manual_fusion.status!=="applied"&&r.manual_fusion.status!=="off"){const chip=el("span","Timing+ "+(r.manual_fusion.status==="mixed"?"một phần":"fallback"),"model-chip");chip.title=r.manual_fusion.reason||r.manual_fusion.note||r.manual_fusion.status;chips.append(chip)}const names=new Set(state.job?.result?.artifacts?.map(a=>a.name)||[]);for(const [id,name] of [["exportLyrics","lyrics.txt"],["exportWords","words.json"],["exportResult","result.json"]])$(id).disabled=!names.has(name);renderRows();updatePlayback();if(lines.length)selectLine(0,false);setupRetry()}
function updateRetryButtons(){
  const result=state.result,available=!!result&&!state.retry&&!state.retryPending&&["align_romaji","auto_romaji"].includes(state.job?.params?.mode);
  $("retrySelected").disabled=!available||!result?.lines[state.selectedLine]?.review;
  $("retryAll").disabled=!available||!result?.lines.some(l=>l.review);
  $("retryApply").disabled=state.retryPending||!state.retrySelection.size;
  $("retryApply").textContent="Áp dụng đã chọn ("+state.retrySelection.size+")";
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
    $("resultState").textContent="Đang so sánh · chưa áp dụng";
    renderComparison();
  }
  updateRetryButtons();syncWorkbench();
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
        notice("Hãy chọn lại video gốc để chạy lại câu CHECK.","error");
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
  }catch(e){if(seq===state.seq)notice("Không generate lại được: "+e.message,"error")}
  finally{if(seq===state.seq){state.retryPending=false;updateRetryButtons()}}
}
function reviewLabel(line){
  return line.review?"CHECK · "+(line.review_reasons||[]).map(x=>reasonNames[x]||x).join(" · "):"OK · Không có lỗi timing được phát hiện";
}
function audition(index,line,label){
  if(!state.player){notice("Hãy chọn lại đúng media để nghe phương án.","error");$("reattachPreview").click();return}
  selectLine(index,false);state.audition={index,line,label};resetCaption();seekTo(line.start);state.player.play().catch(()=>{});
}
function comparisonOption(index,line,kind){
  const box=el("div",undefined,"retry-option "+(kind==="Mới"?"candidate":"original"));
  box.append(el("h4",kind==="Mới"?"PHƯƠNG ÁN MỚI":"KẾT QUẢ CŨ"),
    el("p",line.text,"retry-lyrics"),el("p",formatTime(line.start)+" → "+formatTime(line.end),"muted"),
    el("p",reviewLabel(line),line.review?"amber":"muted"));
  box.append(el("p",Number.isFinite(line.confidence)?"Confidence: "+Math.round(line.confidence*100)+"%":"Confidence: chưa hiệu chỉnh","muted small"));
  const units=el("div",undefined,"units");for(const w of line.words||[]){
    const u=el("span",undefined,"unit");u.append(el("b",w.text),el("small",Math.round((w.end-w.start)*10)+" ms"));units.append(u)
  }box.append(units);
  const play=el("button","▶ Nghe "+kind.toLowerCase(),"quiet");play.type="button";play.addEventListener("click",()=>audition(index,line,kind));box.append(play);
  return box;
}
function renderComparison(){
  const root=$("retryCards");root.replaceChildren();
  const items=state.retry?.candidates||[],available=items.filter(c=>c.candidate!==null);
  $("retryCount").textContent=available.length+"/"+items.length+" phương án";
  $("retrySelectAll").disabled=!available.length;
  for(const c of items){
    const card=el("article",undefined,"retry-card"),head=el("div",undefined,"retry-card-header"),label=el("label");
    const check=el("input");check.type="checkbox";check.dataset.retryIndex=String(c.index);check.disabled=!c.candidate;check.checked=state.retrySelection.has(c.index);
    check.addEventListener("change",()=>{if(check.checked)state.retrySelection.add(c.index);else state.retrySelection.delete(c.index);updateRetryButtons()});
    label.append(check,el("span","Câu "+(c.index+1)));head.append(label,el("span",c.window?formatTime(c.window[0])+" – "+formatTime(c.window[1]):"Không có vùng hợp lệ","muted small"));card.append(head);
    const pair=el("div",undefined,"retry-pair");pair.append(comparisonOption(c.index,c.original,"Cũ"));
    if(c.candidate)pair.append(comparisonOption(c.index,c.candidate,"Mới"));
    else pair.append(el("div","Không tạo được phương án mới ("+(c.reason||"không có kết quả") +"). Giữ kết quả gốc.","retry-option retry-unavailable"));
    card.append(pair);root.append(card);
  }
}
async function applyRetry(){
  if(!state.retry||!state.job||!state.retrySelection.size||state.retryPending)return;
  const id=state.job.id,seq=state.seq,file=state.previewFile;state.retryPending=true;updateRetryButtons();
  try{
    const job=await json("/jobs/"+id+"/apply-retry",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({indices:[...state.retrySelection]})});
    if(file)state.files.set(job.id,file);upsertJob(job);if(seq===state.seq)await openJob(job.id,job);await refreshJobs();
  }catch(e){if(seq===state.seq)notice("Không áp dụng được: "+e.message,"error")}
  finally{if(seq===state.seq){state.retryPending=false;updateRetryButtons()}}
}
function rowCell(tr,v,cls){const td=el("td",v,cls);tr.append(td);return td}
function renderRows(){const body=$("lineRows");body.replaceChildren();if(!state.result)return;const search=$("searchLines").value.trim().toLowerCase();let shown=0;state.result.lines.forEach((line,i)=>{if($("onlyCheck").checked&&!line.review)return;if(search&&!line.text.toLowerCase().includes(search))return;shown++;const tr=el("tr");tr.dataset.index=String(i);tr.tabIndex=0;if(i===state.selectedLine){tr.classList.add("selected");tr.setAttribute("aria-current","true")}rowCell(tr,i+1);rowCell(tr,formatTime(line.start));rowCell(tr,formatTime(line.end));rowCell(tr,line.text);const review=rowCell(tr,"");if(line.review)review.append(el("span","CHECK","badge warn"));else review.append(el("span","OK","badge"));if(line.recovered)review.append(el("span","+" ,"badge recover"));const c=rowCell(tr,Number.isFinite(line.confidence)?Math.round(line.confidence*100)+"%":"—","confidence-number");c.title="Ước lượng xác suất ít nhất 90% đơn vị khớp lời và onset ±100 ms. Không phải độ đúng tuyệt đối.";tr.addEventListener("click",()=>selectLine(i,true));tr.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();selectLine(i,true)}});body.append(tr)});$("filteredCount").textContent=shown+"/"+state.result.lines.length+" câu";$("noMatches").hidden=shown!==0;syncWorkbench()}
function selectLine(i,seek){const line=state.result?.lines[i];if(!line)return;state.audition=null;state.selectedLine=i;updateRetryButtons();document.querySelectorAll("#lineRows tr").forEach(tr=>{const selected=Number(tr.dataset.index)===i;tr.classList.toggle("selected",selected);if(selected)tr.setAttribute("aria-current","true");else tr.removeAttribute("aria-current")});const out=$("lineDetail");out.replaceChildren();out.append(el("b","Câu "+(i+1)+" · "+formatTime(line.start)+" – "+formatTime(line.end)));if(line.review){out.append(el("p","CHECK: "+(line.review_reasons||[]).map(x=>reasonNames[x]||x).join(" · ")))}if(Number.isFinite(line.confidence))out.append(el("p","Confidence hiệu chỉnh: "+Math.round(line.confidence*100)+"%"));const units=el("div",undefined,"units");for(const w of line.words||[]){const item=el("span",undefined,"unit");item.append(el("b",w.text),el("small",Math.round((w.end-w.start)*10)+" ms"));units.append(item)}out.append(units);if(seek){seekTo(line.start);if(state.player){state.player.play().catch(()=>{})}}else updateCaption();syncWorkbench();drawTimeline()}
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
    const text="AI dùng audio track "+track+" (chỉ số từ 0). Trình duyệt có thể phát track mặc định khác; hãy kiểm tra đúng audio trước khi đánh giá timing.";
    if(warning.textContent!==text)warning.textContent=text;
  }
  const player=state.player,cs=player?.currentTime*100;
  const inRange=l=>l.start<=cs&&cs<l.end;
  const trial=state.audition;
  const line=player&&!player.error&&Number.isFinite(cs)&&mode!=="off"?(trial&&inRange(trial.line)?trial.line:state.result.lines.find((l,i)=>i!==trial?.index&&inRange(l))):null;
  if(!line){
    if(state.captionLine!==null)resetCaption();
    const msg=!player?"Chọn lại media để phát preview.":player.error?"Trình duyệt không phát được media này.":mode==="off"?"Preview chữ đang tắt.":"Bấm một câu hoặc phát media để xem chữ theo timing.";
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
    const msg=trial?.line===line?"Đang nghe phương án "+trial.label+" (chưa áp dụng).":mode!=="plain"&&!units?"Câu này chỉ có timing cấp câu, giống ASS xuất ra.":mode==="plain"?"Hiển thị timing cấp câu.":"Chữ vàng chạy theo timing từng âm; kiểu xuất ASS vẫn chọn riêng.";
    status.textContent=msg;
  }
  box.hidden=false;
  for(const item of state.captionUnits){
    const progress=karaokeFraction(item.unit,cs,mode);
    if(progress!==item.last){item.span.style.setProperty("--sung",(progress*100).toFixed(3)+"%");item.last=progress}
  }
}
function updatePlayback(){
  if(state.player)state.playhead=Math.round(state.player.currentTime*100);
  $("playheadTime").textContent=formatTime(state.playhead);updateCaption();drawTimeline();requestCaptionFrame();syncWorkbench();
}
function drawTimeline(){
  const canvas=$("timeline"),w=Math.max(1,Math.round(canvas.clientWidth)),h=Math.max(1,Math.round(canvas.clientHeight)),dpr=Math.min(2,window.devicePixelRatio||1);
  if(canvas.width!==w*dpr||canvas.height!==h*dpr){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr)}
  const ctx=canvas.getContext("2d");ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);ctx.fillStyle="#111820";ctx.fillRect(0,0,w,h);
  const total=duration();if(!total){ctx.fillStyle="#a3b1c1";ctx.font="12px Segoe UI";ctx.textAlign="center";ctx.fillText("Chưa có media / timeline",w/2,h/2);return}
  const view=timelineView(total),x=cs=>(cs-view.start)/view.span*w,top=22,bottom=Math.max(top+5,h-32),mid=(top+bottom)/2;
  ctx.save();ctx.beginPath();ctx.rect(0,top,w,h-top);ctx.clip();
  const selected=state.result?.lines[state.selectedLine];
  if(selected){ctx.fillStyle="#2c536e77";ctx.fillRect(x(selected.start),top,x(selected.end)-x(selected.start),h-top)}
  ctx.strokeStyle="#344350";ctx.beginPath();ctx.moveTo(0,mid);ctx.lineTo(w,mid);ctx.stroke();
  if(waveform){
    const n=waveform.min.length,scale=(bottom-top)*.43,cs=waveform.duration*100;
    ctx.strokeStyle="#6fce9c";ctx.lineWidth=1;ctx.beginPath();
    for(let px=0;px<w;px++){
      const a=Math.max(0,Math.floor((view.start+px/w*view.span)/cs*n)),b=Math.min(n,Math.max(a+1,Math.ceil((view.start+(px+1)/w*view.span)/cs*n)));
      if(a>=n||b<=a)continue;
      let lo=0,hi=0;for(let i=a;i<b;i++){lo=Math.min(lo,waveform.min[i]);hi=Math.max(hi,waveform.max[i])}
      ctx.moveTo(px+.5,mid-hi*scale);ctx.lineTo(px+.5,mid-lo*scale)
    }ctx.stroke()
  }else{ctx.fillStyle="#8192a5";ctx.font="11px Segoe UI";ctx.textAlign="center";ctx.fillText("Waveform không khả dụng / đang tải",w/2,mid-7)}
  for(const l of state.result?.lines||[]){
    if(l.end<=view.start||l.start>=view.end)continue;
    const a=x(l.start),b=x(l.end);ctx.fillStyle=l===selected?"#7cc2f3":l.recovered?"#a88ef9":l.review?"#e0a965":"#7299f5";ctx.fillRect(a,bottom+3,Math.max(1.5,b-a),h-bottom-7);
    if(l===selected){ctx.strokeStyle="#b8dfff";ctx.beginPath();ctx.moveTo(a,top);ctx.lineTo(a,h-3);ctx.moveTo(b,top);ctx.lineTo(b,h-3);ctx.stroke()}
  }ctx.restore();
  // Choose readable 1/2/5-based ruler divisions in centiseconds.
  const wanted=view.span/Math.max(2,Math.floor(w/92)),power=10**Math.floor(Math.log10(Math.max(1,wanted))),tick=[1,2,5,10].map(i=>i*power).find(i=>i>=wanted)||power*10;
  ctx.textAlign="left";ctx.font="10px Consolas";
  for(let t=Math.ceil(view.start/tick)*tick;t<=view.end;t+=tick){
    const px=x(t);ctx.strokeStyle="#455564";ctx.beginPath();ctx.moveTo(px,16);ctx.lineTo(px,h);ctx.stroke();
    ctx.fillStyle="#d3dbe4";if(px<w-35)ctx.fillText(formatTime(t),px+3,12)
  }
  const cursor=x(state.playhead);ctx.strokeStyle="#f4e6a8";ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(cursor,15);ctx.lineTo(cursor,h-2);ctx.stroke();
}


function safeBase(){return (jobName(state.job||{}).replace(/\.[^.]+$/,"").replace(/[<>:"/\\|?*\x00-\x1f]/g,"_").slice(0,100)||"aegisub")}
async function download(path,name,button){if(!state.job||!state.result)return;const id=state.job.id;button.disabled=true;try{const r=await api("/jobs/"+id+path);const blob=await r.blob();const url=URL.createObjectURL(blob);const a=el("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);notice("Đã xuất "+name,"success")}catch(e){notice("Xuất file thất bại: "+e.message,"error")}finally{button.disabled=false}}
function reattach(file){if(!file||!state.job||!state.result)return;const params=state.job.params||{};if(!allowed.has(extension(file.name))){notice("Media xem trước không hợp lệ.","error");return}if(params.original_filename&&file.name!==params.original_filename){notice("Tên media không khớp bản đã nhập: "+params.original_filename,"error");return}if(params.media_size_bytes&&file.size!==params.media_size_bytes){notice("Kích thước media không khớp bản đã nhập.","error");return}state.files.set(state.job.id,file);attachMedia(file);$("reattachPreview").hidden=true;$("previewNote").textContent="Media xem trước đã được chọn lại; không upload hoặc chạy AI lại. Hãy chắc chắn đúng bản gốc.";notice("Đã kết nối media với timeline.","success")}
function reuseLyrics(){if(!state.result)return;const text=state.result.lines.map(l=>l.words?.length?l.words.map(w=>w.text).join("|"):l.text).join("\n");const file=state.files.get(state.job?.id);newProject();$("lyrics").value=text.slice(0,30000);$("lyricsFormat").value="romaji";updateLyrics();if(file)showFile(file);else notice("Đã chuyển lyrics. Hãy chọn lại media đúng phiên bản.");$("inputPanel").open=true;$("lyrics").focus()}
// Local waveform overview. Decode only the selected File; never fetch media,
// never upload it for waveform rendering. At most one decode runs at a time.
const WAVEFORM_MAX_BYTES=64*1024*1024,WAVEFORM_MAX_SECONDS=360,WAVEFORM_BINS=4096;
let waveToken=0,wavePending=null,waveRunning=false,waveCache=null,waveform=null;
function waveformMessage(text){$("waveformStatus").textContent=text}
function resetWaveform(){waveToken++;wavePending=null;waveform=null;waveformMessage("Chưa có media — chỉ hiển thị timing phụ đề khi có kết quả.");drawTimeline()}
function waveformEnvelope(buffer,maxBins=WAVEFORM_BINS){
  if(!buffer.length||buffer.numberOfChannels<1||buffer.numberOfChannels>8)throw Error("Unsupported decoded audio");
  const bins=Math.min(maxBins,buffer.length),min=new Float32Array(bins),max=new Float32Array(bins);
  const channels=Array.from({length:buffer.numberOfChannels},(_,i)=>buffer.getChannelData(i));
  for(let bin=0;bin<bins;bin++){
    const start=Math.floor(bin*buffer.length/bins),end=Math.floor((bin+1)*buffer.length/bins);let lo=0,hi=0;
    for(let i=start;i<end;i++){
      // Preserve channel peaks instead of cancelling stereo phase.
      for(const channel of channels){const v=channel[i];if(Number.isFinite(v)){lo=Math.min(lo,v);hi=Math.max(hi,v)}}
    }
    min[bin]=Math.max(-1,lo);max[bin]=Math.min(1,hi)
  }
  return {min,max,duration:buffer.duration};
}
function queueWaveform(file,player){
  if(!file||player!==state.player||file!==state.previewFile)return;
  if(waveCache?.file===file){waveform=waveCache.value;waveformMessage("Waveform audio đã giải mã local · audio mặc định trình duyệt");drawTimeline();return}
  const d=player.duration,Context=window.OfflineAudioContext||window.webkitOfflineAudioContext;
  if(!Context||!Number.isFinite(d)||d<=0||d>WAVEFORM_MAX_SECONDS||file.size>WAVEFORM_MAX_BYTES){
    waveformMessage("Chỉ hiển thị timeline phụ đề — waveform cần media hỗ trợ ≤64 MiB, ≤6 phút.");drawTimeline();return
  }
  const token=++waveToken;
  wavePending={file,player,token,Context};
  waveformMessage("Đang giải mã waveform trên máy…");
  runWaveformQueue()
}
async function runWaveformQueue(){
  if(waveRunning)return;waveRunning=true;
  try{while(wavePending){
    const job=wavePending;wavePending=null;
    try{
      const bytes=await job.file.arrayBuffer();
      if(job.token!==waveToken)continue;
      // Resample to 8 kHz for the visual envelope only; original playback,
      // timing inference and export continue using the original media.
      const context=new job.Context(1,1,8000),decoded=await context.decodeAudioData(bytes);
      if(job.token!==waveToken)continue;
      if(!Number.isFinite(decoded.duration)||decoded.duration>WAVEFORM_MAX_SECONDS||decoded.length>8000*WAVEFORM_MAX_SECONDS)throw Error("Audio exceeds waveform limit");
      const value=waveformEnvelope(decoded);
      if(job.file!==state.previewFile||job.player!==state.player)continue;
      waveform=value;waveCache={file:job.file,value};waveformMessage("Waveform audio đã giải mã local · audio mặc định trình duyệt");drawTimeline()
    }catch(e){
      if(job.token===waveToken){waveform=null;waveformMessage("Không giải mã được waveform trong trình duyệt — vẫn phát media (nếu hỗ trợ), xem timing và Generate.");drawTimeline()}
    }
  }}finally{waveRunning=false}
}
function timelineView(total){
  const zoom=Number($("timelineZoom").value)||1,span=total/Math.max(1,zoom);
  const start=Math.max(0,Math.min(total-span,state.playhead-span/2));
  return {start,end:start+span,span}
}
function syncWorkbench(){
  const line=state.result?.lines[state.selectedLine],player=state.player;
  $("lineStart").value=line?formatTime(line.start):"—";$("lineEnd").value=line?formatTime(line.end):"—";
  $("lineDuration").value=line?formatTime(line.end-line.start):"—";$("lineText").value=line?.text||"";
  $("seekSelected").disabled=!line||!player;
  $("toolbarPlay").disabled=!player||!!player.error;
  $("toolbarPlay").textContent=player&&!player.paused?"Ⅱ Dừng":"▶ Phát";
  const visible=[...$("lineRows").rows].map(tr=>Number(tr.dataset.index)),pos=visible.indexOf(state.selectedLine);
  $("toolbarPrev").disabled=pos<=0;$("toolbarNext").disabled=!visible.length||pos>=visible.length-1;
  $("toolbarGenerate").disabled=$("generate").disabled||state.uploading;
  const canExport=!!state.result&&!state.retry&&!$("exportAss").disabled;
  $("toolbarExport").disabled=$("menuExport").disabled=!canExport
}
function moveSelection(delta,focus=false){
  const rows=[...$("lineRows").rows],pos=rows.findIndex(tr=>Number(tr.dataset.index)===state.selectedLine),next=rows[pos+delta];
  if(!next)return;const i=Number(next.dataset.index);selectLine(i,false);seekTo(state.result.lines[i].start);
  if(focus)next.focus();next.scrollIntoView({block:"nearest"})
}
function wireWorkbench(){
  const toggle=(panel,force)=>{panel.open=force===undefined?!panel.open:force;syncPanels()};
  const input=$("inputPanel"),history=$("historyPanel");
  function syncPanels(){$("toolbarInput").setAttribute("aria-expanded",String(input.open));$("toolbarHistory").setAttribute("aria-expanded",String(history.open))}
  function closeMenus(){document.querySelectorAll(".menu[open]").forEach(m=>m.open=false)}
  document.addEventListener("click",e=>{if(!e.target.closest(".menu"))closeMenus()});
  document.addEventListener("keydown",e=>{if(e.key==="Escape")closeMenus()});
  for(const panel of [input,history])panel.addEventListener("toggle",syncPanels);
  $("toolbarInput").addEventListener("click",()=>toggle(input));
  $("menuInput").addEventListener("click",()=>{closeMenus();toggle(input,true)});
  $("toolbarHistory").addEventListener("click",()=>toggle(history));
  $("menuHistory").addEventListener("click",()=>{closeMenus();toggle(history,true)});
  for(const id of ["menuMedia","toolbarMedia"])$(id).addEventListener("click",()=>{closeMenus();toggle(input,true);$("media").click()});
  $("newProject").addEventListener("click",()=>{closeMenus();toggle(input,true)});
  $("toolbarGenerate").addEventListener("click",()=>{toggle(input,true);$("projectForm").requestSubmit($("generate"))});
  for(const id of ["menuExport","toolbarExport"])$(id).addEventListener("click",()=>{closeMenus();$("exportCard").scrollIntoView({block:"nearest"});$("exportAss").click()});
  $("toolbarPlay").addEventListener("click",()=>{if(state.player){if(state.player.paused)state.player.play().catch(()=>{});else state.player.pause()}});
  $("seekSelected").addEventListener("click",()=>selectLine(state.selectedLine,true));
  $("toolbarPrev").addEventListener("click",()=>moveSelection(-1));
  $("toolbarNext").addEventListener("click",()=>moveSelection(1));
  $("timelineZoom").addEventListener("change",drawTimeline);
  $("timeline").addEventListener("keydown",e=>{const total=duration();if(!total)return;const value={ArrowLeft:state.playhead-50,ArrowRight:state.playhead+50,Home:0,End:total}[e.key];if(value!==undefined){e.preventDefault();seekTo(Math.min(total,Math.max(0,value)))}});
  $("lineRows").addEventListener("keydown",e=>{if(e.key==="ArrowUp"||e.key==="ArrowDown"){e.preventDefault();const row=e.target.closest("tr");if(row&&Number(row.dataset.index)!==state.selectedLine)selectLine(Number(row.dataset.index),false);moveSelection(e.key==="ArrowUp"?-1:1,true)}});
  // Mirror the authoritative original controls, including polling and download.
  new MutationObserver(syncWorkbench).observe($("generate"),{attributes:true,attributeFilter:["disabled"]});
  new MutationObserver(syncWorkbench).observe($("exportAss"),{attributes:true,attributeFilter:["disabled"]});
  syncPanels();syncWorkbench()
}


function wire(){
  $("retrySelected").addEventListener("click",()=>startRetry([state.selectedLine]));
  $("retryAll").addEventListener("click",()=>startRetry(null));
  $("retryBack").addEventListener("click",()=>{if(state.retry){const id=state.retry.source_job_id;if(state.previewFile)state.files.set(id,state.previewFile);openJob(id)}});
  $("retrySelectAll").addEventListener("click",()=>{if(!state.retry)return;const available=state.retry.candidates.filter(c=>c.candidate);const all=available.every(c=>state.retrySelection.has(c.index));state.retrySelection.clear();if(!all)for(const c of available)state.retrySelection.add(c.index);document.querySelectorAll("[data-retry-index]").forEach(cb=>{cb.checked=state.retrySelection.has(Number(cb.dataset.retryIndex))});updateRetryButtons()});
  $("retryApply").addEventListener("click",applyRetry);
  if(document.querySelector('meta[name="aegisub-studio-container"]')?.content==="1"){$("device").querySelector('option[value="cuda"]').disabled=true;$("device").value="cpu"}$("reattachPreview").addEventListener("click",()=>$("previewSource").click());$("previewSource").addEventListener("change",e=>{reattach(e.target.files[0]);e.target.value=""});document.querySelectorAll(".mode-choice").forEach(b=>b.addEventListener("click",()=>setMode(b.dataset.mode)));$("dropzone").addEventListener("click",()=>$("media").click());$("replaceFile").addEventListener("click",()=>$("media").click());$("media").addEventListener("change",e=>selectFile(e.target.files[0]));for(const type of ["dragenter","dragover"]){$("dropzone").addEventListener(type,e=>{e.preventDefault();$("dropzone").classList.add("dragover")})}for(const type of ["dragleave","drop"]){$("dropzone").addEventListener(type,e=>{e.preventDefault();$("dropzone").classList.remove("dragover");if(type==="drop")selectFile(e.dataTransfer.files[0])})}$("loadLyrics").addEventListener("click",()=>$("lyricsFile").click());$("lyricsFile").addEventListener("change",e=>readLyrics(e.target.files[0]));$("lyrics").addEventListener("input",updateLyrics);$("projectForm").addEventListener("submit",submit);$("newProject").addEventListener("click",()=>newProject());$("refreshJobs").addEventListener("click",()=>refreshJobs());$("loadMoreJobs").addEventListener("click",()=>refreshJobs(true));$("cancelJob").addEventListener("click",cancel);$("refreshLog").addEventListener("click",()=>loadLog());$("jobLog").addEventListener("toggle",()=>{if($("jobLog").open)loadLog()});$("searchLines").addEventListener("input",renderRows);$("onlyCheck").addEventListener("change",renderRows);$("timeline").addEventListener("click",e=>{const bounds=e.currentTarget.getBoundingClientRect();const fraction=(e.clientX-bounds.left)/bounds.width;const view=timelineView(duration());seekTo(view.start+Math.max(0,Math.min(1,fraction))*view.span)});for(const player of [$("video"),$("audio")]){player.addEventListener("loadedmetadata",()=>{if(player!==state.player)return;$("durationBadge").textContent=formatTime(player.duration*100);queueWaveform(state.previewFile,player);updatePlayback()});for(const event of ["timeupdate","seeking","seeked","play","playing","ratechange","pause","ended"]){player.addEventListener(event,()=>{if(player!==state.player)return;if(event==="pause"||event==="ended")stopCaptionFrame();updatePlayback()})}player.addEventListener("error",()=>{if(player!==state.player)return;stopCaptionFrame();updateCaption();resetWaveform();waveformMessage("Trình duyệt không đọc được media — timeline phụ đề vẫn khả dụng.");syncWorkbench();$("previewNote").textContent="Trình duyệt không phát được định dạng này. Backend vẫn có thể xử lý media."})}$("karaokePreviewMode").addEventListener("change",()=>{stopCaptionFrame();updatePlayback()});new ResizeObserver(drawTimeline).observe($("timeline"));$("exportAss").addEventListener("click",()=>{const mode=document.querySelector('input[name="exportMode"]:checked').value;download("/render?karaoke="+(mode!=="plain")+"&tag="+(mode==="plain"?"kf":mode),safeBase()+(mode==="plain"?"":("_karaoke-"+mode))+".ass",$("exportAss"))});for(const [id,artifact,suffix] of [["exportLyrics","lyrics.txt",".txt"],["exportWords","words.json",".words.json"],["exportResult","result.json",".result.json"]])$(id).addEventListener("click",()=>download("/artifacts/"+artifact,safeBase()+suffix,$(id)));$("reuseLyrics").addEventListener("click",reuseLyrics);$("authButton").addEventListener("click",requestAuth);$("authDialog").addEventListener("close",()=>{if($("authDialog").returnValue==="connect"){state.key=$("apiKeyInput").value.trim();$("apiKeyInput").value="";refreshJobs();loadModels()}});window.addEventListener("beforeunload",()=>{waveToken++;wavePending=null;waveCache=null;waveform=null;if(state.mediaUrl)URL.revokeObjectURL(state.mediaUrl)});}
wire();wireWorkbench();setMode("align_romaji");updateLyrics();drawTimeline();health();setInterval(health,5000);if(state.key){refreshJobs();loadModels()}else requestAuth();
