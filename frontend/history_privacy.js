/* Private local history display, separate opt-in aggregate statistics. */
(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  else root.StudioHistoryPrivacy=api;
})(globalThis,function(){
  "use strict";
  const MODEL_VERSIONS=new Set(["timing-v2-default","timing-v2-default+manual-acoustic-fusion-1",
                              "timing-v2-default-fallback","timing-v2-custom"]);
  function neutralBase(job){
    const id=typeof job?.id==="string"&&/^[a-f0-9]{1,32}$/.test(job.id)?job.id.slice(0,10):"local";
    return "project-"+id;
  }
  function neutralTitle(job){return "Project "+neutralBase(job).slice(8)}
  function displayTitle(job){
    const title=job?.studio_display?.song_title;
    return typeof title==="string"&&title.trim()&&title.length<=240?title:neutralTitle(job);
  }
  function exportBase(job,ass=false){
    const value=job?.studio_display?.ass_basename;
    if(ass&&typeof value==="string"&&value.trim()===value&&value&&value.length<=240&&
       !/[<>:"/\\|?*\u0000-\u001f\u007f]/.test(value)&&!/[. ]$/.test(value)&&
       !/^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:[.]|$)/i.test(value))return value;
    return neutralBase(job);
  }
  function summary(value){
    // Fail closed on unexpected fields, PII or malformed counts.
    if(!value||typeof value!=="object"||Object.keys(value).sort().join(",")!=="enabled,limit,pending,records,retained"||typeof value.enabled!=="boolean"||
       !Number.isSafeInteger(value.limit)||value.limit<1||value.limit>200||
       !Number.isSafeInteger(value.pending)||value.pending<0||
       !Array.isArray(value.records)||value.records.length!==value.retained||
       value.records.length+value.pending>value.limit)throw Error("Invalid local statistics");
    const keys=new Set();let lines=0,checks=0;
    for(const r of value.records){
      if(!r||Object.keys(r).sort().join(",")!=="check_count,line_count,model_version,project_key"||
         typeof r.project_key!=="string"||!/^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$/.test(r.project_key)||
         keys.has(r.project_key)||!MODEL_VERSIONS.has(r.model_version)||
         !Number.isSafeInteger(r.line_count)||!Number.isSafeInteger(r.check_count)||
         r.line_count<1||r.line_count>30000||r.check_count<0||r.check_count>r.line_count)throw Error("Invalid local statistics");
      keys.add(r.project_key);lines+=r.line_count;checks+=r.check_count;
    }
    return {enabled:value.enabled,records:value.records.length,pending:value.pending,limit:value.limit,lines,checks};
  }

  function install(host){
    const anchor=document.getElementById("historyPrivacy");
    if(!anchor||anchor.dataset.privateHistoryReady)return;
    anchor.dataset.privateHistoryReady="1";
    const t=(vi,en)=>document.documentElement.lang?.startsWith("vi")?vi:en;
    function e(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
    const request=(path,body)=>host.json(path,body===undefined?undefined:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    function locale(){anchor.textContent=t("Riêng tư lịch sử","History privacy")}
    locale();host.onLocale?.(locale);
    let dialog=null;
    anchor.addEventListener("click",async()=>{
      if(dialog?.open)return;
      const current=host.getJob(), id=current?.id, base=id?"/jobs/"+encodeURIComponent(id)+"/history-display":null;
      const d=e("dialog",undefined,"history-privacy-dialog");dialog=d;
      d.setAttribute("aria-labelledby","historyPrivacyTitle");
      const heading=e("h2",t("Riêng tư lịch sử","History privacy"));heading.id="historyPrivacyTitle";
      const intro=e("p",t("Tên dự án mặc định là mã trung tính. Tên tùy chọn và thống kê ở máy này; không tải lên hay huấn luyện.",
                         "Projects use neutral names by default. Optional names and counts stay on this device; no uploads or training."));
      const status=e("p","","history-privacy-status");status.setAttribute("role","status");
      const names=e("section"), nameTitle=e("h3",t("Tên hiển thị cục bộ","Private display names"));
      const detail=e("p",t("Chọn một dự án để sửa tên hiển thị.","Select a project to edit its display names."));
      const original=e("p",undefined,"muted small");
      const songLabel=e("label",t("Tên bài hát (không bắt buộc)","Song title (optional)")), song=e("input");
      song.type="text";song.maxLength=120;song.autocomplete="off";song.spellcheck=false;songLabel.append(song);
      const assLabel=e("label",t("Tên ASS (không gồm đường dẫn)","ASS basename (no path)")), ass=e("input");
      ass.type="text";ass.maxLength=120;ass.autocomplete="off";ass.spellcheck=false;assLabel.append(ass);
      const save=e("button",t("Lưu tên cục bộ","Save local names"),"primary"), redact=e("button",t("Ẩn tên cũ / đặt lại biệt danh","Hide old name / reset aliases"),"quiet");
      save.type=redact.type="button";
      const namesActions=e("div",undefined,"history-privacy-actions");namesActions.append(save,redact);
      names.append(nameTitle,detail,original,songLabel,assLabel,namesActions);
      const stat=e("section"), statTitle=e("h3",t("Thống kê Generate cục bộ","Local Generate statistics"));
      const explain=e("p",t("Tắt mặc định. Chỉ đếm số câu và CHECK của dự án Generate mới thành công sau khi bật; không ghi lời, audio, tên hay nhãn học. Tắt sẽ dừng thu thập; giữ số đếm cũ đến khi xóa.",
                           "Off by default. Only successful new Generate projects after enabling contribute line and CHECK counts; no lyrics, audio, names or learning labels. Disabling stops capture and retains existing counts until erased."));
      const summaryText=e("p",t("Đang tải…","Loading…"));summaryText.setAttribute("role","status");
      const toggle=e("button",t("Bật thống kê cục bộ","Enable local statistics"),"quiet"), erase=e("button",t("Xóa số đếm cục bộ","Erase local counts"),"danger quiet");
      toggle.type=erase.type="button";
      const statActions=e("div",undefined,"history-privacy-actions");statActions.append(toggle,erase);
      stat.append(statTitle,explain,summaryText,statActions);
      const close=e("button",t("Đóng","Close"),"quiet");close.type="button";
      const footer=e("div",undefined,"history-privacy-actions");footer.append(close);
      d.append(heading,intro,names,stat,status,footer);document.body.append(d);
      let preview=null, stats=null, statsUnavailable=false, busy=false;
      const genericError=()=>status.textContent=t("Không thể cập nhật riêng tư cục bộ. Không ảnh hưởng dự án; mở lại để thử lại.","Local privacy update unavailable. Project is unaffected; reopen to retry.");
      function updateControls(){
        for(const control of [song,ass,save,redact])control.disabled=busy||!preview;
        toggle.disabled=busy||!stats;erase.disabled=busy||(!statsUnavailable&&(!stats||(!stats.records&&!stats.pending)));
        close.disabled=busy;
      }
      function showPreview(data){
        preview=data;
        detail.textContent=t("Tên trung tính: ","Neutral title: ")+data.neutral_title;
        song.value=data.current.song_title;ass.value=data.current.ass_basename;
        original.textContent=t("Tên media vận hành cũ (giữ riêng để kiểm tra và mở lại): ","Old operational media name (retained privately for matching and reopening): ")+(data.legacy_operational_name||t("không có","none"));
        updateControls();
      }
      function showStats(value){
        stats=summary(value);statsUnavailable=false;
        summaryText.textContent=(stats.enabled?t("Đang bật","Enabled"):t("Đang tắt","Disabled"))+" · "+
          stats.records+"/"+stats.limit+" "+t("dự án","projects")+" · "+stats.pending+" "+t("đang chờ","pending")+
          " · "+stats.lines+" "+t("câu","lines")+" · "+stats.checks+" CHECK"+
          (stats.records+stats.pending>=stats.limit?" · "+t("Đã đầy; vẫn Generate và xuất bình thường.","Full; Generate and export still work."):"");
        toggle.textContent=stats.enabled?t("Tắt thống kê","Disable statistics"):t("Bật thống kê cục bộ","Enable local statistics");
        updateControls();
      }
      async function work(fn){
        if(busy)return;busy=true;updateControls();status.textContent="";
        try{await fn()}catch{genericError()}
        finally{busy=false;updateControls()}
      }
      save.onclick=()=>work(async()=>{
        const data=await request(base,{song_title:song.value,ass_basename:ass.value,expected_revision:preview.current.revision});
        host.onDisplay(id,data);showPreview({...preview,current:data});
        status.textContent=t("Đã lưu tên cục bộ.","Local names saved.");
      });
      redact.onclick=async()=>{
        if(busy||!preview)return;
        const confirm=await host.confirm(t("Xem trước: đặt lại tên hiển thị thành ","Preview: reset display to ")+preview.neutral_title+
          "\n"+t("Tên bài và ASS tùy chọn sẽ bị xóa. Tên media vận hành, timeline và lịch sử vẫn được giữ.","Optional song and ASS names will be removed. Operational media name, timeline and history remain."),{destructive:true});
        if(!confirm)return;
        await work(async()=>{
          const data=await request(base+"/redact",{confirm:"REDACT_DISPLAY_ALIASES",expected_revision:preview.current.revision});
          host.onDisplay(id,data);showPreview({...preview,current:data});
          status.textContent=t("Đã ẩn tên và đặt lại biệt danh.","Display aliases reset.");
        });
      };
      toggle.onclick=async()=>{
        if(busy||!stats)return;
        const enabled=!stats.enabled;
        if(enabled&&!await host.confirm(t("Bật đếm số câu/CHECK cho các dự án Generate mới trên máy này? Không có nhãn học hay tải lên.","Enable line/CHECK counts for new Generate projects on this device? No labels or upload.")))return;
        await work(async()=>showStats(await request("/studio/local-statistics",{enabled})));
      };
      erase.onclick=async()=>{
        if(busy||(!stats&&!statsUnavailable)||!await host.confirm(t("Xóa tất cả số đếm và yêu cầu đếm đang chờ? Không xóa dự án hoặc biên nhận feedback.","Erase all counts and pending reservations? Projects and feedback receipts are preserved."),{destructive:true}))return;
        await work(async()=>showStats(await request("/studio/local-statistics/clear",{confirm:"ERASE_LOCAL_STATISTICS"})));
      };
      close.onclick=()=>{if(!busy)d.close()};
      d.oncancel=event=>{if(busy)event.preventDefault()};
      d.onclose=()=>{d.remove();dialog=null;anchor.focus()};
      updateControls();d.showModal();close.focus();
      // These reads occur only when the user explicitly opens this panel.
      await work(async()=>{
        if(base){
          try{showPreview(await request(base))}catch{genericError()}
        }
        try{showStats(await request("/studio/local-statistics"))}catch{statsUnavailable=true;summaryText.textContent=t("Không đọc được thống kê; vẫn có thể xóa số đếm.","Statistics unavailable; you may still erase counts.");genericError()}
      });
    });
  }
  return Object.freeze({neutralTitle,displayTitle,exportBase,summary,install});
});
