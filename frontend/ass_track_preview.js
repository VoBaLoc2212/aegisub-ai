/* CL05 preview dialog; all user-derived strings are textContent, never HTML. */
(function(root){
  "use strict";
  const reasonLabels={
    comment:["Bình luận","Comment"],unsupported_event:["Loại sự kiện không hỗ trợ","Unsupported event"],
    invalid_line_time:["Mốc dòng không hợp lệ","Invalid line time"],event_effect:["Hiệu ứng sự kiện","Event effect"],
    drawing:["Hình vẽ ASS","ASS drawing"],mixed_or_malformed_tags:["Thẻ hỗn hợp hoặc lỗi","Mixed or malformed tags"],
    unsupported_override:["Thẻ định dạng không hỗ trợ","Unsupported override"],unit_budget:["Quá số âm cho phép","Unit budget"],
    invalid_karaoke_duration:["Thời lượng karaoke không hợp lệ","Invalid karaoke duration"],empty_text:["Không có lời","Empty text"],
    translation_hint:["Có thể là bản dịch","Translation hint"],effect_hint:["Có thể là hiệu ứng","Effect hint"],
    lyrics_candidate:["Có thể là lời hát","Lyric candidate"],ko_rendering_loss:["Không giữ hiệu ứng ko","ko rendering not preserved"],
    mixed_karaoke_modes:["Không giữ các kiểu karaoke hỗn hợp","Mixed karaoke modes not preserved"]
  };
  function pairingNotice(context,t){
    const prefix=t("Chưa ghép cặp âm thanh: ","Unpaired recording: ");
    if(!context.sourceJob)return {reason:"standalone",text:prefix+t("ASS độc lập không có kết quả Generate để xác minh.","Standalone ASS has no Generate source to verify.")};
    const track=context.audioTrack,known=Number.isInteger(track)&&track>=0&&track<=255;
    const trackNote=known&&track>0?
      t("Generate dùng audio ordinal ","Generate selected audio ordinal ")+track+
      t(" (từ 0); sóng local đọc ordinal 0 và trình duyệt có thể phát track mặc định khác."," (zero-based); local waveform decodes ordinal 0 and browser playback may use another default track."):
      !known?t("Chưa biết audio ordinal đã Generate.","The Generate audio ordinal is unknown."):
      t("Sóng local và nghe preview không tự xác minh đúng bản ghi hoặc track.","Local waveform and browser audition do not independently verify the recording or track.");
    const sourceNote=context.hasMedia?t("Chọn lại media không đủ để chứng minh cùng bản ghi.","Reselecting media alone does not prove recording identity."):
      t("Thiếu bằng chứng media gốc.","Original media evidence is missing.");
    return {reason:known&&track>0?"non_default_track_unverified":!context.hasMedia?"source_media_unverified":"independent_association_missing",
      text:prefix+sourceNote+" "+trackNote+" "+t("Tên file, độ dài và mốc gần nhau không phải bằng chứng ghép cặp. Vẫn chỉnh sửa và xuất ASS được.","File name, duration and nearby times are not pairing evidence. Editing and ASS export remain available.")};
  }
  function preview(report,t,stamp,context={}){
    return new Promise(resolve=>{
      const make=(tag,text)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node};
      const label=k=>reasonLabels[k]?t(...reasonLabels[k]):k;
      const dlg=make("dialog");dlg.className="ass-track-preview";dlg.setAttribute("aria-labelledby","assTrackTitle");
      const title=make("h2",t("Xem trước track ASS","Preview ASS tracks"));title.id="assTrackTitle";dlg.append(title);
      dlg.append(make("p",t("Chỉ nhập lời và timing (centisecond). Kiểu, layer, metadata và hiệu ứng gốc không được giữ khi xuất.","Import text and timing (centiseconds) only. Original styles, layers, metadata and effects are not preserved on export.")));
      dlg.append(make("p",t("Chỉ thay thế timeline có thể chỉnh sửa sau khi xác nhận; không đổi bản AI gốc hoặc media. Chỉ Save mới lưu vào dự án. Không xác minh audio hoặc cấp quyền học.","Only the editable timeline will be replaced after confirmation; the AI original and media stay intact. Save alone persists to a project. No audio verification or learning permission.")));
      const pairing=pairingNotice(context,t),pairingNode=make("p",pairing.text);
      pairingNode.className="ass-pairing-note";pairingNode.dataset.pairingStatus="unpaired";pairingNode.dataset.reason=pairing.reason;dlg.append(pairingNode);
      dlg.append(make("p",t("Số sự kiện: ","Events: ")+report.total+" · "+t("hỗ trợ: ","supported: ")+report.valid+" · "+t("loại trừ: ","excluded: ")+report.excluded.length));
      if(report.ambiguous)dlg.append(make("p",t("Chọn track rõ ràng; tên kiểu và ngôn ngữ chỉ là gợi ý.","Choose a track explicitly; style and script hints are not verified languages.")));
      const list=make("fieldset"),legend=make("legend",t("Track cần nhập","Track to import"));list.append(legend);
      let selected=report.defaultId;
      const status=make("p");status.setAttribute("role","status");status.setAttribute("aria-live","polite");const extent=make("p");extent.className="ass-replacement-summary";
      const apply=make("button",t("Nhập track đã chọn","Import selected track"));apply.type="button";apply.className="primary";
      function update(){
        const track=report.tracks.find(x=>x.id===selected);apply.disabled=!track;
        status.textContent=track?
          t("Số dòng được nhập: ","Rows to import: ")+track.rows.length+" · "+t("bỏ các track khác: ","other track rows omitted: ")+(report.valid-track.rows.length)+" · "+t("không hỗ trợ: ","unsupported: ")+report.excluded.length:
          t("Chưa chọn track.","No track selected.");
        if(!track){extent.textContent="";return}
        const info=root.StudioAssTracks.replacementSummary(report,selected,context.rows,context.mediaDuration);
        const range=x=>x.count?stamp(x.start)+" – "+stamp(x.end)+" ("+stamp(x.span)+")":"—";
        const delta=x=>x===null?"—":(x>=0?"+":"−")+Math.abs(x)*10+" ms";
        extent.textContent=t("Thay ","Replace ")+info.previous.count+" → "+info.next.count+t(" dòng; mốc hiện tại: "," rows; current range: ")+range(info.previous)+
          "; "+t("mốc mới: ","new range: ")+range(info.next)+"; "+t("chênh đầu/cuối (chỉ gợi ý): ","start/end difference (hint only): ")+
          delta(info.startDelta)+" / "+delta(info.endDelta)+". "+t("Không tự dịch timing.","No automatic time shift.")+
          (context.unsaved?" "+t("Có chỉnh sửa chưa lưu; hoàn tác sẽ khôi phục.","Unsaved changes exist; undo can restore them."):"")+
          (info.outOfMedia?" "+t("Track vượt thời lượng media; cần sửa trước khi Save/Export.","Track exceeds media duration; correct it before Save/Export."):"");
      }
      for(const track of report.tracks){
        const box=make("div");box.className="ass-track-option";
        const id="ass-"+track.id,radio=make("input");radio.name="assTrack";radio.type="radio";radio.id=id;radio.value=track.id;radio.checked=track.id===selected;
        const desc=make("label",track.style+" · "+t("Lớp ","Layer ")+track.layer+" · "+(track.karaoke?"Karaoke":t("Thường","Plain"))+" · "+track.rows.length+" · "+label(track.category));desc.htmlFor=id;box.append(radio,desc);
        box.append(make("p",stamp(track.start)+" – "+stamp(track.end)+" · "+track.language+" ("+t("gợi ý","hint")+")"));
        if(Object.keys(track.warnings).length)box.append(make("p",Object.entries(track.warnings).map(([key,count])=>label(key)+": "+count).join(" · ")));
        const samples=make("ul");for(const row of track.samples){const item=make("li","#"+row.number+" · "+stamp(row.start)+" – "+stamp(row.end)+" · "+row.text);item.dir="auto";samples.append(item)}
        box.append(samples);radio.onchange=()=>{selected=track.id;update()};list.append(box);
      }
      dlg.append(list);
      const excluded=make("details");excluded.append(make("summary",t("Lý do loại trừ","Exclusion reasons")+" ("+report.excluded.length+")"));
      for(const [reason,count] of Object.entries(report.excludedCounts))excluded.append(make("p",label(reason)+": "+count));
      // Show per-event evidence without rendering 10,000 DOM nodes at once.
      const table=make("ol");const chunk=100;let shown=0;
      const more=make("button",t("Xem thêm","Show more"));more.type="button";
      function next(){
        for(const r of report.excluded.slice(shown,shown+chunk))table.append(make("li","#"+r.number+" · "+label(r.reason)+(r.style?" · "+r.style:"")));
        shown+=chunk;more.hidden=shown>=report.excluded.length;
      }
      more.onclick=next;next();excluded.append(table,more);dlg.append(excluded,status,extent);
      const buttons=make("div");buttons.className="ass-track-actions";
      const cancel=make("button",t("Hủy","Cancel"));cancel.type="button";buttons.append(cancel,apply);dlg.append(buttons);
      let result=null;cancel.onclick=()=>dlg.close();apply.onclick=()=>{if(!apply.disabled){result=selected;dlg.close()}};
      dlg.addEventListener("keydown",e=>e.stopPropagation());
      dlg.addEventListener("close",()=>{dlg.remove();resolve(result)},{once:true});
      document.body.append(dlg);update();dlg.showModal();cancel.focus();
    });
  }
  root.StudioAssTrackPreview=Object.freeze({preview,pairingNotice});
})(globalThis);