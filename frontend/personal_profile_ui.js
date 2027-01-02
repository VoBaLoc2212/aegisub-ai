/* Explicit on-device profile UI. No fetch or contribution calls. */
(function(root){
"use strict";
function install({button,context,available,labels,stamp,renderASS}){
  const P=root.StudioPersonalProfile,t=(vi,en)=>labels(vi,en);
  const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
  const action=(vi,en,fn)=>{const e=node("button",t(vi,en));e.type="button";e.onclick=fn;return e};
  const same=(a,b)=>!!a&&!!b&&a.job?.id===b.job?.id&&a.sequence===b.sequence&&a.original===b.original&&
    a.result===b.result&&a.saved?.raw===b.saved?.raw&&a.file===b.file&&a.mediaEnd===b.mediaEnd&&!b.busy;
  const read=()=>localStorage.getItem(P.KEY);
  // Serialize same-origin writers. Disable writes when Web Locks are unavailable,
  // rather than race another tab. Ordinary Save/export remain unrelated.
  async function change(command,expected,guard=()=>true){
    if(!navigator.locks?.request)throw Error("locking_unavailable");
    return navigator.locks.request(P.KEY,{mode:"exclusive"},()=>{
      if(!guard())throw Error("stale_timeline"); const raw=read();if(expected!==undefined&&raw!==expected)throw Error("profile_changed");
      if(command.type==="reset"){localStorage.removeItem(P.KEY);return}
      const next=P.reduce(P.load(raw),command);
      const encoded=JSON.stringify(next);if(encoded!==raw)localStorage.setItem(P.KEY,encoded);
    });
  }
  function refresh(){button.textContent=t("Timing hiển thị cá nhân","Personal display timing");button.hidden=!available()}
  async function open(){
    if(!available()||document.querySelector(".personal-profile"))return;
    const initial=context();
    initial.pause?.();
    let raw,profile,summary,comparison=null,proposal=null,copy=null,stale=false,busy=false;
    let verified=initial.saved?.status==="missing"&&initial.result===initial.original;
    const d=node("dialog",undefined,"personal-profile");d.setAttribute("aria-labelledby","personalTitle");
    const title=node("h2",t("Timing hiển thị cá nhân","Personal display timing"));title.id="personalTitle";d.append(title);
    d.append(node("p",t("Tùy chọn chỉ trên trình duyệt. Các ví dụ cá nhân không phải nhãn âm học hay độ tin cậy AI; không góp dữ liệu, không cập nhật model.","Browser-only option. Personal examples are not acoustic labels or AI confidence; no contribution or model update.")));
    const status=node("p");status.setAttribute("role","status");status.setAttribute("aria-live","polite");d.append(status);
    const main=node("div");d.append(main);
    const controls=node("div",undefined,"personal-actions");d.append(controls);
    const close=action("Đóng","Close",()=>d.close());controls.append(close);
    document.body.append(d);d.showModal();close.focus();
    let media=null,url="",timer=0;
    const stop=()=>{clearInterval(timer);timer=0;media?.pause()};
    if(initial.file){media=node("audio");media.hidden=true;media.preload="metadata";url=URL.createObjectURL(new Blob([initial.file],{type:"application/octet-stream"}));media.src=url;d.append(media)}
    const play=(a,b)=>{stop();if(!media||!Number.isFinite(media.duration)||a/100>=Math.min(media.duration,b/100))return;
      const end=Math.min(media.duration,b/100);media.currentTime=a/100;media.play().catch(stop);
      timer=setInterval(()=>{if(!media.seeking&&(media.currentTime>=end||media.ended)){stop();media.currentTime=end}},25)};
    function invalidate(){
      stale=true;copy=null;stop();status.textContent=t("Dữ liệu đã đổi. Đóng rồi mở lại.","Data changed. Close and reopen.");
      main.querySelectorAll("button,input,select").forEach(e=>e.disabled=true);
    }
    function current(){
      try{if(!same(initial,context())||read()!==raw){invalidate();return false}return true}catch{invalidate();return false}
    }
    const onStorage=e=>{if(e.key===null||e.key===P.KEY||e.key===initial.saved?.key||e.key==="studio.manual.timeline.v1:"+initial.job.id)invalidate()};
    window.addEventListener("storage",onStorage);
    d.addEventListener("close",()=>{stop();if(url)URL.revokeObjectURL(url);window.removeEventListener("storage",onStorage);d.remove();button.focus()},{once:true});
    d.addEventListener("keydown",e=>e.stopPropagation());
    function render(){
      if(!d.open||stale)return;
      main.replaceChildren();
      try{raw=read();profile=P.load(raw);summary=P.summarize(profile)}
      catch{
        status.textContent=t("Không đọc được hồ sơ cá nhân; lưu/xuất bình thường không bị ảnh hưởng.","Profile unavailable; ordinary Save/export unaffected.");
        main.append(action("Xóa dữ liệu hồ sơ lỗi","Clear invalid profile",async()=>{if(!navigator.locks?.request)return;
          try{await change({type:"reset"});render()}catch{status.textContent=t("Không xóa được dữ liệu.","Could not clear data.")}}));return;
      }
      status.textContent=t("Ví dụ / dự án: ","Examples / projects: ")+summary.support+" / "+summary.groups+" · "+
        (summary.ready?t("Mốc đầu/cuối: ","Start/end offsets: ")+summary.start_cs*10+" / "+summary.end_cs*10+" ms":
          t("Trung tính; cần ít nhất 5 ví dụ từ 2 dự án.","Neutral; need at least 5 examples from 2 projects."));
      const switchLabel=node("label",undefined,"personal-switch"),sw=node("input");sw.type="checkbox";sw.checked=profile.enabled;sw.id="personalEnable";
      switchLabel.append(sw,node("span",t("Bật hồ sơ cá nhân; chỉ lưu ví dụ tôi xác nhận","Enable profile; save only examples I confirm")));main.append(switchLabel);
      const changeAndRender=async command=>{
        if(busy||!current())return;busy=true;try{await change(command,raw,()=>!stale&&same(initial,context()));copy=null;proposal=null;stop();render()}
        catch{status.textContent=t("Không cập nhật được hồ sơ. Kiểm tra bộ nhớ hoặc mở lại.","Could not update profile. Check storage or reopen.")}
        finally{busy=false}
      };
      sw.onchange=()=>changeAndRender({type:"enable",enabled:sw.checked});
      const manage=node("details");manage.append(node("summary",t("Quản lý ví dụ đã xác nhận ","Manage confirmed examples ")+profile.examples.length));
      for(const [i,e] of profile.examples.entries()){
        const row=node("div",undefined,"personal-example");row.append(node("span","#"+(i+1)+" · "+e.start_cs*10+" / "+e.end_cs*10+" ms"),action("Rút lại","Withdraw",()=>changeAndRender({type:"withdraw",key:e.key})));manage.append(row);
      }
      const reset=action("Xóa tất cả và đặt lại","Delete all and reset",()=>{
        const ask=node("p",t("Xóa toàn bộ ví dụ và tắt hồ sơ?","Delete every example and disable the profile?"));
        ask.append(action("Xác nhận xóa","Confirm deletion",()=>changeAndRender({type:"reset"})),action("Hủy","Cancel",()=>ask.remove()));manage.append(ask);reset.disabled=true;
      });manage.append(reset);main.append(manage);
      const capture=node("section",undefined,"personal-section");capture.append(node("h3",t("Ví dụ phong cách cá nhân","Personal style examples")));
      capture.append(node("p",t("Chỉ chọn thay đổi mốc đầu/cuối theo sở thích, không phải sửa lỗi nhận diện hay timing âm.","Select only deliberate display-edge preferences, not recognition or syllable timing corrections.")));
      const choose=node("div");capture.append(choose);main.append(capture);
      if(!profile.enabled)choose.append(node("p",t("Bật hồ sơ trước khi xác nhận.","Enable the profile before confirming.")));
      else if(!comparison)choose.append(node("p",t("Chưa có bản sửa lưu hoặc đang đọc.","No saved corrections or still inspecting.")));
      else{
        const selections=[];
        for(const item of comparison.items){
          const label=node("label",undefined,"personal-example"),input=node("input");input.type="checkbox";input.checked=false;
          label.append(input,node("span",t("Dòng ","Line ")+(item.row+1)+" · "+initial.rows[item.row].text+" · "+item.example.start_cs*10+" / "+item.example.end_cs*10+" ms"));
          choose.append(label);selections.push({input,item});
        }
        choose.append(node("p",t("Bỏ qua quan hệ không phù hợp: ","Ineligible relations skipped: ")+comparison.skipped));
        const confirm=action("Xác nhận ví dụ cá nhân đã chọn","Confirm selected personal examples",async()=>{
          const selected=selections.filter(x=>x.input.checked).map(x=>x.item.example);
          if(!selected.length||!consent.checked||!current()||busy)return;
          await changeAndRender({type:"confirm",examples:selected});
        });confirm.disabled=true;
        const consentLabel=node("label",undefined,"personal-switch"),consent=node("input");consent.type="checkbox";consentLabel.append(consent,node("span",t("Tôi xác nhận đây chỉ là sở thích hiển thị của mình.","I confirm these are my display preferences only.")));
        const check=()=>confirm.disabled=!consent.checked||!selections.some(x=>x.input.checked);
        for(const x of selections)x.input.onchange=check;consent.onchange=check;choose.append(consentLabel,confirm);
      }
      const preview=node("section",undefined,"personal-section");preview.append(node("h3",t("Xem trước A/B và bản sao","A/B preview and copy")));
      preview.append(node("p",t("Bản A: timeline đã lưu (hoặc AI nếu chưa lưu). Bản B: đề xuất hiển thị. Không đổi timeline đang dùng.","A: saved timeline (or AI if not yet saved). B: proposed display copy. Current timeline is never changed.")));
      if(!verified){preview.append(node("p",t("Chưa xác minh timeline đã lưu.","Saved timeline not yet verified.")));main.append(preview);return}
      try{proposal=P.propose({kind:"saved_timeline",rows:initial.rows},summary,initial.mediaEnd)}
      catch{preview.append(node("p",t("Không có timeline/thời lượng phù hợp.","No supported timeline/media duration.")));main.append(preview);return}
      preview.append(node("p",t("Thay đổi / giữ nguyên: ","Changed / unchanged: ")+proposal.changed+" / "+proposal.skipped));
      const reasons={neutral:t("trung tính","neutral"),check:"CHECK",outside_media:t("ngoài media","outside media"),overlap:t("chồng dòng","overlap"),
        inverted:t("đảo mốc","inverted"),locked:t("mốc bị khóa","locked"),unsupported:t("không hỗ trợ","unsupported"),clamped:t("giới hạn","clamped"),applied:t("áp dụng","applied")};
      const table=node("div",undefined,"personal-ab");
      let page=0;const pageSize=30,details=proposal.details;
      const draw=()=>{
        table.replaceChildren();
        for(const item of details.slice(page*pageSize,(page+1)*pageSize)){
          const row=node("article",undefined,"personal-ab-row"),text=node("strong","#"+(item.index+1)+" · "+initial.rows[item.index].text);text.dir="auto";row.append(text);
          const a=node("div","A · "+stamp(item.before_start)+" – "+stamp(item.before_end)),b=node("div","B · "+stamp(item.after_start)+" – "+stamp(item.after_end)+" · "+reasons[item.reason]);
          if(media){a.append(action("Nghe A","Listen A",()=>play(item.before_start,item.before_end)));b.append(action("Nghe B","Listen B",()=>play(item.after_start,item.after_end)))}
          row.append(a,b);table.append(row);
        }
        prev.disabled=page===0;next.disabled=(page+1)*pageSize>=details.length;
      };
      const prev=action("Trang trước","Previous",()=>{page--;draw()}),next=action("Trang sau","Next",()=>{page++;draw()});preview.append(table,prev,next);draw();
      const apply=action("Áp dụng vào bản sao","Apply to copy",()=>{
        if(!current())return;copy=proposal;status.textContent=t("Đã áp dụng bản sao trong bộ nhớ, chưa lưu timeline.","Applied to an in-memory copy; timeline not saved.");renderCopy();
      });apply.disabled=!summary.ready||proposal.changed===0;
      const undo=action("Hoàn tác bản sao","Undo copy",()=>{copy=null;stop();status.textContent=t("Đã khôi phục bản A.","Restored A.");renderCopy()});
      const mode=node("select");mode.setAttribute("aria-label",t("Kiểu xuất ASS","ASS export mode"));for(const x of ["kf","k","plain"]){const o=node("option",x);o.value=x;mode.append(o)}
      const download=action("Xuất ASS bản sao","Export ASS copy",()=>{
        if(!copy||!current())return;
        try{const a=node("a");a.href=URL.createObjectURL(new Blob([P.markASS(renderASS(copy.rows,mode.value))],{type:"text/plain;charset=utf-8"}));
          a.download="personal-display-copy.ass";d.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
        catch{status.textContent=t("Không xuất được bản sao; timeline giữ nguyên.","Copy could not export; timeline unchanged.")}
      });
      function renderCopy(){undo.disabled=!copy;download.disabled=!copy;mode.disabled=!copy;apply.disabled=!!copy||!summary.ready||!proposal.changed}
      preview.append(apply,undo,mode,download);renderCopy();main.append(preview);
    }
    render();
    if(initial.saved?.status==="ready"){
      try{
        const snap=await root.StudioFeedbackSnapshot.createSnapshot({job:initial.job,original:initial.original,saved:initial.saved});
        // Verify the browser's currently loaded revision against persisted bytes.
        const actual=root.StudioFeedbackSnapshot.projectRows(initial.result);
        if(root.StudioFeedbackContract.canonicalJson(actual.payload)!==root.StudioFeedbackContract.canonicalJson(snap.edited)||
          root.StudioFeedbackContract.canonicalJson(actual.statuses.map(x=>x.status))!==root.StudioFeedbackContract.canonicalJson(snap.edited_status.map(x=>x.status)))throw Error("stale_saved");
        comparison=await P.candidates(snap);if(d.open&&current()){verified=true;render()}
      }catch{if(d.open&&!stale)status.textContent=t("Không xác minh được bản sửa đã lưu; không lấy ví dụ.","Saved revision could not be verified; no examples captured.")}
    }
  }
  button.onclick=open;refresh();return Object.freeze({refresh});
}
root.StudioPersonalProfileUI=Object.freeze({install});
})(globalThis);