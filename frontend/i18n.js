"use strict";
/*
 * Studio UI localization. Source locale set: Aegisub master po/LINGUAS
 * (34 translated catalogs plus English; stable v3.5.1 has 33 + English).
 * Built-in English/Vietnamese keep the UI usable if a local catalog request fails.
 * Other locale JSON files are fetched only from a fixed same-origin path.
 */
(function(root,factory){
  const exported=factory();
  if(typeof module==="object"&&module.exports)module.exports=exported;
  else root.StudioI18n=exported.createI18n({document:root.document,fetcher:root.fetch?.bind(root),storage:()=>root.localStorage});
})(typeof globalThis==="object"?globalThis:this,function(){
  const LOCALES=Object.freeze([
  {
    "id": "ar",
    "name": "العربية",
    "dir": "rtl"
  },
  {
    "id": "be",
    "name": "Беларуская",
    "dir": "ltr"
  },
  {
    "id": "bg",
    "name": "Български",
    "dir": "ltr"
  },
  {
    "id": "ca",
    "name": "Català",
    "dir": "ltr"
  },
  {
    "id": "cs",
    "name": "Čeština",
    "dir": "ltr"
  },
  {
    "id": "da",
    "name": "Dansk",
    "dir": "ltr"
  },
  {
    "id": "de",
    "name": "Deutsch",
    "dir": "ltr"
  },
  {
    "id": "el",
    "name": "Ελληνικά",
    "dir": "ltr"
  },
  {
    "id": "en",
    "name": "English",
    "dir": "ltr"
  },
  {
    "id": "es",
    "name": "Español",
    "dir": "ltr"
  },
  {
    "id": "eu",
    "name": "Euskara",
    "dir": "ltr"
  },
  {
    "id": "fa",
    "name": "فارسی",
    "dir": "rtl"
  },
  {
    "id": "fi",
    "name": "Suomi",
    "dir": "ltr"
  },
  {
    "id": "fr-FR",
    "name": "Français",
    "dir": "ltr"
  },
  {
    "id": "gl",
    "name": "Galego",
    "dir": "ltr"
  },
  {
    "id": "hu",
    "name": "Magyar",
    "dir": "ltr"
  },
  {
    "id": "id",
    "name": "Bahasa Indonesia",
    "dir": "ltr"
  },
  {
    "id": "it",
    "name": "Italiano",
    "dir": "ltr"
  },
  {
    "id": "ja",
    "name": "日本語",
    "dir": "ltr"
  },
  {
    "id": "ko",
    "name": "한국어",
    "dir": "ltr"
  },
  {
    "id": "lt",
    "name": "Lietuvių",
    "dir": "ltr"
  },
  {
    "id": "nl",
    "name": "Nederlands",
    "dir": "ltr"
  },
  {
    "id": "pl",
    "name": "Polski",
    "dir": "ltr"
  },
  {
    "id": "pt-BR",
    "name": "Português (Brasil)",
    "dir": "ltr"
  },
  {
    "id": "pt-PT",
    "name": "Português (Portugal)",
    "dir": "ltr"
  },
  {
    "id": "ru",
    "name": "Русский",
    "dir": "ltr"
  },
  {
    "id": "sr-Latn-RS",
    "name": "Srpski (latinica)",
    "dir": "ltr"
  },
  {
    "id": "sr-Cyrl-RS",
    "name": "Српски (ћирилица)",
    "dir": "ltr"
  },
  {
    "id": "sv",
    "name": "Svenska",
    "dir": "ltr"
  },
  {
    "id": "th",
    "name": "ไทย",
    "dir": "ltr"
  },
  {
    "id": "tr",
    "name": "Türkçe",
    "dir": "ltr"
  },
  {
    "id": "uk-UA",
    "name": "Українська",
    "dir": "ltr"
  },
  {
    "id": "vi",
    "name": "Tiếng Việt",
    "dir": "ltr"
  },
  {
    "id": "zh-CN",
    "name": "简体中文",
    "dir": "ltr"
  },
  {
    "id": "zh-TW",
    "name": "繁體中文",
    "dir": "ltr"
  }
].map(Object.freeze));
  const EN=Object.freeze({
  "app.title": "Auto Subtitle Timing Studio",
  "app.brand": "Auto Subtitle Timing",
  "app.subtitle": "STUDIO / LOCAL",
  "project.new": "New project",
  "project.history": "PROJECT HISTORY",
  "project.history.refresh": "Refresh history",
  "project.history.aria": "Project history",
  "project.history.loading": "Loading…",
  "project.history.more": "Load more projects",
  "project.history.empty": "No projects yet.",
  "privacy.local_first": "Local-first",
  "privacy.description": "Media and models are processed on your device.",
  "privacy.footer": "Media and project files remain on your device.",
  "workspace.eyebrow": "WORKSPACE / SUBTITLE GENERATOR",
  "workspace.title": "Create subtitles from audio",
  "workspace.subtitle": "Import media, align lyrics and export a timeline for Aegisub.",
  "connection.connecting": "Connecting",
  "connection.online": "Backend online",
  "connection.offline": "Backend offline",
  "connection.worker_not_ready": "Worker not ready",
  "connection.auth_key": "API key",
  "progress.aria": "Progress",
  "step.input": "Import",
  "step.input_detail": "Audio / video & lyrics",
  "step.align": "Align timing",
  "step.align_detail": "Local AI processing",
  "step.export": "Review & export",
  "step.export_detail": "ASS / karaoke",
  "input.eyebrow": "01 / INPUT",
  "input.title": "Media & lyrics",
  "input.required": "Media required",
  "input.drop": "Drop video/audio here",
  "input.choose": "or click to select a file · up to 2 GiB",
  "input.temp_video": "Studio automatically deletes uploaded video copies after a job finishes. History and results are retained. To retry CHECK, Studio uploads the original video again.",
  "input.replace": "Change file",
  "input.mode": "Lyric alignment mode",
  "input.manual": "With lyrics",
  "input.manual_detail": "Align supplied lyrics",
  "input.auto": "Auto recognition",
  "input.auto_detail": "Japanese → Romaji",
  "lyrics.label": "Lyrics",
  "lyrics.line_hint": "· one line per phrase",
  "lyrics.load": "Import TXT ↗",
  "lyrics.placeholder": "Paste Romaji or Japanese lyrics here…\n\nExample: ka|na\nmi|ra|i",
  "lyrics.count": "{lines} lines · {characters} characters",
  "lyrics.format": "Format",
  "option.auto": "Automatic",
  "option.on": "On",
  "option.off": "Off",
  "option.romaji": "Romaji",
  "option.japanese": "Japanese",
  "auto.title": "No lyrics required.",
  "auto.description": "AI recognizes Japanese, converts to Romaji and aligns timing with local models. Review CHECK lines after processing.",
  "advanced.title": "AI settings",
  "advanced.track": "Audio track",
  "advanced.track_hint": "(zero-based)",
  "advanced.timing_model": "Timing model",
  "advanced.timing_default": "Timing V2 · default",
  "advanced.device": "Device",
  "advanced.fusion": "Advanced timing (Onset + Duration)",
  "advanced.whisper": "Whisper",
  "advanced.whisper_small": "Small · recommended",
  "advanced.whisper_base": "Base · fast",
  "advanced.whisper_medium": "Medium · not installed locally",
  "advanced.whisper_large": "Large-v3 · not installed locally",
  "advanced.lyrics_model": "Lyrics model",
  "advanced.lyrics_default": "CTC · default",
  "advanced.recovery": "Lyric recovery",
  "advanced.refine": "Refine Romaji",
  "advanced.phrase_end": "Phrase-end timing",
  "advanced.confidence": "Confidence",
  "advanced.default_missing": "Default (not installed locally)",
  "generate.manual": "Start timing alignment",
  "generate.auto": "Recognize & align timing",
  "generate.note": "Plain ASS is the default. Karaoke can be enabled after completion without rerunning AI.",
  "preview.eyebrow": "02 / PREVIEW",
  "preview.title": "Preview",
  "preview.empty": "No media",
  "preview.choose": "Select audio/video for playback and preview.",
  "preview.audio_loaded": "Audio imported",
  "preview.karaoke": "Karaoke preview",
  "preview.karaoke_aria": "Karaoke preview mode",
  "preview.kf": "Karaoke · kf (progressive fill)",
  "preview.k": "Karaoke · k (instant color)",
  "preview.plain": "Plain subtitles",
  "preview.off": "Disable text preview",
  "preview.reattach": "Select media again to preview",
  "preview.formats": "The backend supports more formats than the browser. Timing generation is still available if preview is unsupported.",
  "preview.saved": "Saved projects can still export ASS. Select the matching media file again to preview.",
  "preview.reattached": "Preview media has been reattached without uploading or rerunning AI. Make sure it is the original file.",
  "preview.unsupported": "The browser cannot play this format. The backend can still process the media.",
  "preview.track_warning": "AI uses audio track {track} (zero-based). The browser may play a different default track; verify the audio before judging timing.",
  "preview.no_player": "Select media again to play the preview.",
  "preview.player_error": "The browser cannot play this media.",
  "preview.text_off": "Text preview is disabled.",
  "preview.play_hint": "Click a line or play media to preview timed text.",
  "preview.audition": "Auditioning the {kind} option (not applied).",
  "preview.line_only": "This line has line-level timing only, just like the exported ASS.",
  "preview.plain_status": "Showing line-level timing.",
  "preview.karaoke_status": "Color 1 (Primary) follows each unit’s timing; ASS export mode is selected separately.",
  "timeline.label": "Timeline",
  "timeline.pending": "Available after AI processing",
  "timeline.aria": "Subtitle timeline; click to seek",
  "timeline.empty": "No timeline yet",
  "timeline.count": "{count} aligned lines",
  "legend.timing": "Timing",
  "legend.recovered": "Recovered",
  "job.processing": "Processing",
  "job.cancel": "Cancel job",
  "job.details": "Processing details",
  "job.no_log": "No logs yet.",
  "job.refresh_log": "Refresh log",
  "job.id": "Job {id}",
  "preview.result_hint": "Once timing is available, click each line to seek and preview karaoke by unit. The model does not remove CHECK automatically.",
  "result.eyebrow": "03 / REVIEW & EXPORT",
  "result.title": "Timing results",
  "result.empty": "No results yet",
  "result.empty_title": "Your timeline will appear here",
  "result.empty_detail": "Select media and lyrics, then start timing alignment.",
  "result.ready": "Ready to export",
  "result.metric_lines": "LINES",
  "result.metric_units": "TIMING UNITS",
  "result.metric_review": "NEEDS REVIEW",
  "result.metric_recovered": "RECOVERED",
  "result.fusion_partial": "Timing+ partial",
  "result.fusion_fallback": "Timing+ fallback",
  "retry.title": "Regenerate CHECK",
  "retry.detail": "Run AI only on CHECK line regions; OK lines remain unchanged.",
  "retry.method": "Method",
  "retry.realign": "Keep lyrics · realign timing",
  "retry.recognize": "Recognize again · align timing",
  "retry.selected": "Regenerate selected line",
  "retry.all": "Regenerate all CHECK",
  "retry.eyebrow": "CHECK / COMPARE",
  "retry.result": "Regeneration results",
  "retry.compare_hint": "Listen and compare before choosing. Original lines are not overwritten; a new export is saved separately. Uncertain CHECK flags are retained.",
  "retry.back": "← Original results",
  "retry.select_all": "Select all options",
  "retry.apply": "Apply selected ({count})",
  "retry.comparing": "Comparing · not applied",
  "retry.no_errors": "OK · No detected timing errors",
  "retry.old_option": "ORIGINAL RESULT",
  "retry.new_option": "NEW OPTION",
  "retry.kind_old": "original",
  "retry.kind_new": "new",
  "retry.listen": "▶ Listen to {kind}",
  "retry.options_count": "{available}/{total} options",
  "retry.no_window": "No valid region",
  "retry.no_result": "no result",
  "retry.unavailable": "Could not create a new option ({reason}). Original result is retained.",
  "retry.confidence": "Confidence: {percent}%",
  "retry.confidence_missing": "Confidence: not calibrated",
  "search.placeholder": "Search lyrics…",
  "search.aria": "Search lyrics",
  "search.only_check": "Only CHECK",
  "search.count": "{shown}/{total} lines",
  "table.start": "Start",
  "table.end": "End",
  "table.lyrics": "Lyrics",
  "table.review": "Review",
  "table.confidence": "Confidence",
  "table.no_matches": "No matching lines.",
  "table.detail_hint": "Select a line to view timing units and CHECK reasons.",
  "table.line": "Line {index}",
  "table.line_detail": "Line {index} · {start} – {end}",
  "table.confidence_tooltip": "Estimated probability that at least 90% of units match lyrics and onsets within ±100 ms. Not an absolute accuracy measure.",
  "table.calibrated_confidence": "Calibrated confidence: {percent}%",
  "export.eyebrow": "OUTPUT",
  "export.title": "Export subtitles",
  "export.plain": "Plain ASS",
  "export.plain_desc": "Line-level timing",
  "export.k": "Karaoke · k",
  "export.k_desc": "Color changes per unit",
  "export.kf": "Karaoke · kf",
  "export.kf_desc": "Progressive color fill",
  "export.ass": "↓ Export .ass file",
  "export.lyrics": "↓ Lyrics .txt",
  "export.words": "↓ Words .json",
  "export.result": "↓ Result .json",
  "export.reuse": "Reuse these lyrics to realign ↻",
  "export.note": "All export modes use the same saved timeline. No need to rerun AI recognition.",
  "footer.backend": "Local backend",
  "auth.title": "Connect to backend",
  "auth.note": "Enter the local backend API key (not stored outside the browser).",
  "auth.close": "Close",
  "auth.connect": "Connect",
  "status.queued": "Queued",
  "status.running": "Processing",
  "status.succeeded": "Completed",
  "status.failed": "Failed",
  "status.cancelled": "Cancelled",
  "stage.queued": "Waiting for local worker",
  "stage.running": "Starting",
  "stage.starting": "Initializing",
  "stage.recognition_or_alignment": "Recognition / timing alignment",
  "stage.retrying_checks": "Regenerating CHECK lines",
  "stage.waiting_compute": "Waiting for AI compute resources",
  "stage.exporting": "Exporting ASS",
  "stage.complete": "Completed",
  "stage.succeeded": "Result saved",
  "stage.cancelled": "Cancelled",
  "stage.failed": "See log details",
  "reason.LOW_ONSET_STRENGTH": "Unclear onset",
  "reason.UNIT_DURATION": "Unusual unit duration",
  "reason.LOW_ASR_CONFIDENCE": "Uncertain lyric recognition",
  "reason.UNCERTAIN_READING": "Uncertain Japanese reading",
  "reason.TIMING_DRIFT": "Drift outside ASR region",
  "reason.RECOVERED_LYRICS": "Recovered lyrics; listen again",
  "reason.UNSPECIFIED_REVIEW": "Review needed",
  "reason.RETRY_CHANGED_LYRICS": "Recognized lyrics changed on retry",
  "reason.RETRY_UNCALIBRATED": "Retry segment confidence is not calibrated",
  "job.mode_retry": "Regenerate CHECK",
  "job.mode_applied": "CHECK revision",
  "job.mode_align": "Lyric alignment",
  "job.mode_multi": "Multilingual",
  "job.mode_auto": "Auto Romaji",
  "error.invalid_data": "Invalid data",
  "error.backend_key": "Backend API key required",
  "error.http": "HTTP {code}",
  "error.media_format": "Media format is not supported by the backend.",
  "error.media_size": "File must not be empty or exceed 2 GiB.",
  "error.lyrics_file": "Select a UTF-8 TXT file of up to 30,000 characters.",
  "error.lyrics_length": "Lyrics exceed 30,000 characters.",
  "notice.lyrics_loaded": "Imported lyrics from {filename}",
  "error.lyrics_read": "Could not read TXT: {detail}",
  "error.history_load": "Could not load history: {detail}",
  "error.models_load": "Could not load models: {detail}",
  "upload.copy": "Copying media to local backend",
  "error.backend_connection": "Could not connect to backend",
  "error.worker_not_ready": "Backend worker is not ready.",
  "error.select_media": "Select media first.",
  "error.enter_lyrics": "Paste lyrics or import a TXT file.",
  "error.track": "Invalid audio track.",
  "upload.importing": "Importing media",
  "upload.start": "Starting upload…",
  "error.invalid_job": "Backend returned an invalid job",
  "upload.failure": "Upload failed",
  "error.job_create": "Could not create job: {detail}",
  "error.job_open": "Could not open job: {detail}",
  "error.job_failed": "Backend could not process the job. See logs.",
  "notice.job_cancelled": "Job cancelled. No files were exported.",
  "error.connection_retry": "Connection temporarily lost: {detail}. Retrying…",
  "notice.cancel_requested": "Job cancellation requested.",
  "error.cancel": "Could not cancel: {detail}",
  "error.timeline_invalid": "No valid timeline",
  "notice.retry_done": "Regeneration complete. Compare and select options before applying.",
  "notice.retry_saved": "CHECK revision saved separately. The original is unchanged.",
  "notice.align_done": "Timing aligned and results saved.",
  "error.timeline_load": "Could not load timeline: {detail}",
  "error.retry_media": "Select the original video again to regenerate CHECK lines.",
  "error.retry": "Could not regenerate: {detail}",
  "error.audition_media": "Select the matching media again to audition options.",
  "error.apply_retry": "Could not apply: {detail}",
  "notice.exported": "Exported {filename}",
  "error.export": "File export failed: {detail}",
  "error.preview_media": "Invalid preview media.",
  "error.preview_name": "Media name does not match the imported file: {filename}",
  "error.preview_size": "Media size does not match the imported file.",
  "notice.preview_attached": "Media connected to timeline.",
  "notice.reuse_lyrics": "Lyrics transferred. Select the matching media version again.",
  "settings.language": "Language",
  "settings.theme": "Theme",
  "settings.light": "Light",
  "settings.dark": "Dark",
  "history.delete": "Delete project",
  "history.clear": "Clear history",
  "history.delete_confirm": "Delete this project and its generated files?",
  "history.clear_confirm": "Clear completed project history? Running jobs and original data will be retained.",
  "history.cancel": "Cancel",
  "history.deleted": "Project deleted.",
  "history.clear_result": "Deleted {deleted} projects; retained {skipped}.",
  "history.error": "Could not delete history: {detail}",
  "history.active": "Cannot delete running or queued jobs.",
  "history.privacy": "History privacy",
  "history.cleanup_pending": "Cleanup pending for {count} projects.",
  "preview.style_title": "Karaoke colors",
  "preview.primary_color": "Color 1 · Primary",
  "preview.secondary_color": "Color 2 · Secondary",
  "preview.primary_hint": "Sung text / main text",
  "preview.secondary_hint": "Not-yet-sung text",
  "preview.reset_colors": "Reset colors",
  "preview.color_note": "Preview only. ASS export keeps existing style colors.",
  "transport.play": "Play",
  "transport.pause": "Pause",
  "transport.back": "Back 5 seconds",
  "transport.forward": "Forward 5 seconds",
  "transport.seek": "Seek",
  "transport.mute": "Mute",
  "transport.unmute": "Unmute",
  "transport.volume": "Volume",
  "transport.fullscreen": "Fullscreen",
  "transport.exit_fullscreen": "Exit fullscreen"
});
  const VI=Object.freeze({
  "app.title": "Auto Subtitle Timing Studio",
  "app.brand": "Auto Subtitle Timing",
  "app.subtitle": "STUDIO / LOCAL",
  "project.new": "Dự án mới",
  "project.history": "LỊCH SỬ DỰ ÁN",
  "project.history.refresh": "Làm mới lịch sử",
  "project.history.aria": "Lịch sử công việc",
  "project.history.loading": "Đang tải…",
  "project.history.more": "Xem thêm dự án",
  "project.history.empty": "Chưa có dự án.",
  "privacy.local_first": "Local-first",
  "privacy.description": "Media và model xử lý trên máy của bạn.",
  "privacy.footer": "Media và file dự án được giữ trên máy của bạn.",
  "workspace.eyebrow": "WORKSPACE / SUBTITLE GENERATOR",
  "workspace.title": "Tạo phụ đề từ âm thanh",
  "workspace.subtitle": "Nhập media, căn lời và xuất timeline cho Aegisub.",
  "connection.connecting": "Đang kết nối",
  "connection.online": "Backend online",
  "connection.offline": "Backend offline",
  "connection.worker_not_ready": "Worker chưa sẵn sàng",
  "connection.auth_key": "API key",
  "progress.aria": "Tiến trình",
  "step.input": "Nhập dữ liệu",
  "step.input_detail": "Audio / video & lyrics",
  "step.align": "Căn timing",
  "step.align_detail": "AI xử lý local",
  "step.export": "Kiểm tra & xuất",
  "step.export_detail": "ASS / karaoke",
  "input.eyebrow": "01 / INPUT",
  "input.title": "Media & lyrics",
  "input.required": "Bắt buộc media",
  "input.drop": "Kéo video/audio vào đây",
  "input.choose": "hoặc bấm để chọn tệp · tối đa 2 GiB",
  "input.temp_video": "Studio tự xóa bản video tải lên khi tác vụ kết thúc. Lịch sử và kết quả vẫn được giữ. Khi chạy lại CHECK, Studio sẽ gửi lại video gốc.",
  "input.replace": "Đổi tệp",
  "input.mode": "Phương thức căn lời",
  "input.manual": "Có lyrics",
  "input.manual_detail": "Căn lời chính xác",
  "input.auto": "Tự nhận diện",
  "input.auto_detail": "Japanese → Romaji",
  "lyrics.label": "Lyrics",
  "lyrics.line_hint": "· mỗi câu một dòng",
  "lyrics.load": "Nhập TXT ↗",
  "lyrics.placeholder": "Dán lời Romaji hoặc Japanese tại đây…\n\nVí dụ: ka|na\nmi|ra|i",
  "lyrics.count": "{lines} câu · {characters} ký tự",
  "lyrics.format": "Định dạng",
  "option.auto": "Tự động",
  "option.on": "Bật",
  "option.off": "Tắt",
  "option.romaji": "Romaji",
  "option.japanese": "Japanese",
  "auto.title": "Không cần lyrics.",
  "auto.description": "AI nhận diện tiếng Nhật, chuyển Romaji và căn timing bằng model local. Kiểm tra lại các câu CHECK sau khi xử lý.",
  "advanced.title": "Cấu hình AI",
  "advanced.track": "Audio track",
  "advanced.track_hint": "(bắt đầu từ 0)",
  "advanced.timing_model": "Timing model",
  "advanced.timing_default": "Timing V2 · mặc định",
  "advanced.device": "Thiết bị",
  "advanced.fusion": "Timing nâng cao (Onset + Duration)",
  "advanced.whisper": "Whisper",
  "advanced.whisper_small": "Small · khuyến nghị",
  "advanced.whisper_base": "Base · nhanh",
  "advanced.whisper_medium": "Medium · chưa có local",
  "advanced.whisper_large": "Large-v3 · chưa có local",
  "advanced.lyrics_model": "Lyrics model",
  "advanced.lyrics_default": "CTC · mặc định",
  "advanced.recovery": "Phục hồi lời",
  "advanced.refine": "Fine-tune Romaji",
  "advanced.phrase_end": "Timing cuối câu",
  "advanced.confidence": "Confidence",
  "advanced.default_missing": "Mặc định (chưa có local)",
  "generate.manual": "Bắt đầu căn timing",
  "generate.auto": "Nhận diện & căn timing",
  "generate.note": "ASS thường là mặc định. Có thể bật karaoke sau khi hoàn tất, không cần chạy lại AI.",
  "preview.eyebrow": "02 / PREVIEW",
  "preview.title": "Xem trước",
  "preview.empty": "Chưa có media",
  "preview.choose": "Chọn audio/video để nghe và xem trước.",
  "preview.audio_loaded": "Audio đã nhập",
  "preview.karaoke": "Preview karaoke",
  "preview.karaoke_aria": "Chế độ preview karaoke",
  "preview.kf": "Karaoke · kf (quét màu)",
  "preview.k": "Karaoke · k (đổi màu)",
  "preview.plain": "Phụ đề thường",
  "preview.off": "Tắt preview chữ",
  "preview.reattach": "Chọn lại media để xem trước",
  "preview.formats": "Backend hỗ trợ các định dạng rộng hơn trình duyệt. Nếu bản xem trước không phát được, vẫn có thể tạo timing.",
  "preview.saved": "Dự án đã lưu vẫn xuất được ASS. Có thể chọn lại media đúng phiên bản để xem trước.",
  "preview.reattached": "Media xem trước đã được chọn lại; không upload hoặc chạy AI lại. Hãy chắc chắn đúng bản gốc.",
  "preview.unsupported": "Trình duyệt không phát được định dạng này. Backend vẫn có thể xử lý media.",
  "preview.track_warning": "AI dùng audio track {track} (chỉ số từ 0). Trình duyệt có thể phát track mặc định khác; hãy kiểm tra đúng audio trước khi đánh giá timing.",
  "preview.no_player": "Chọn lại media để phát preview.",
  "preview.player_error": "Trình duyệt không phát được media này.",
  "preview.text_off": "Preview chữ đang tắt.",
  "preview.play_hint": "Bấm một câu hoặc phát media để xem chữ theo timing.",
  "preview.audition": "Đang nghe phương án {kind} (chưa áp dụng).",
  "preview.line_only": "Câu này chỉ có timing cấp câu, giống ASS xuất ra.",
  "preview.plain_status": "Hiển thị timing cấp câu.",
  "preview.karaoke_status": "Màu 1 (Chính) chạy theo timing từng âm; kiểu xuất ASS vẫn chọn riêng.",
  "timeline.label": "Timeline",
  "timeline.pending": "Sẽ hiển thị sau khi AI hoàn tất",
  "timeline.aria": "Timeline phụ đề; bấm để tua",
  "timeline.empty": "Chưa có timeline",
  "timeline.count": "{count} câu đã căn",
  "legend.timing": "Timing",
  "legend.recovered": "Phục hồi",
  "job.processing": "Đang xử lý",
  "job.cancel": "Hủy tác vụ",
  "job.details": "Chi tiết xử lý",
  "job.no_log": "Chưa có log.",
  "job.refresh_log": "Làm mới log",
  "job.id": "Job {id}",
  "preview.result_hint": "Khi đã có timing, bấm từng câu để tua và xem karaoke theo từng âm. Model không xóa CHECK tự động.",
  "result.eyebrow": "03 / REVIEW & EXPORT",
  "result.title": "Kết quả timing",
  "result.empty": "Chưa có kết quả",
  "result.empty_title": "Timeline của bạn sẽ xuất hiện tại đây",
  "result.empty_detail": "Chọn media và lyrics, sau đó bắt đầu căn timing.",
  "result.ready": "Đã sẵn sàng xuất",
  "result.metric_lines": "SỐ CÂU",
  "result.metric_units": "ĐƠN VỊ TIMING",
  "result.metric_review": "CẦN REVIEW",
  "result.metric_recovered": "PHỤC HỒI",
  "result.fusion_partial": "Timing+ một phần",
  "result.fusion_fallback": "Timing+ fallback",
  "retry.title": "Regenerate CHECK",
  "retry.detail": "Chỉ chạy AI trên vùng câu CHECK; câu OK không thay đổi.",
  "retry.method": "Phương thức",
  "retry.realign": "Giữ lời · căn lại timing",
  "retry.recognize": "Nhận diện lại · căn timing",
  "retry.selected": "Generate lại câu đã chọn",
  "retry.all": "Generate lại tất cả CHECK",
  "retry.eyebrow": "CHECK / SO SÁNH",
  "retry.result": "Kết quả regenerate",
  "retry.compare_hint": "Nghe và so sánh trước khi chọn. Câu cũ không bị ghi đè; bản xuất mới được lưu riêng. CHECK chưa chắc chắn vẫn được giữ.",
  "retry.back": "← Kết quả gốc",
  "retry.select_all": "Chọn tất cả phương án",
  "retry.apply": "Áp dụng đã chọn ({count})",
  "retry.comparing": "Đang so sánh · chưa áp dụng",
  "retry.no_errors": "OK · Không có lỗi timing được phát hiện",
  "retry.old_option": "KẾT QUẢ CŨ",
  "retry.new_option": "PHƯƠNG ÁN MỚI",
  "retry.kind_old": "Cũ",
  "retry.kind_new": "Mới",
  "retry.listen": "▶ Nghe {kind}",
  "retry.options_count": "{available}/{total} phương án",
  "retry.no_window": "Không có vùng hợp lệ",
  "retry.no_result": "không có kết quả",
  "retry.unavailable": "Không tạo được phương án mới ({reason}). Giữ kết quả gốc.",
  "retry.confidence": "Confidence: {percent}%",
  "retry.confidence_missing": "Confidence: chưa hiệu chỉnh",
  "search.placeholder": "Tìm trong lyrics…",
  "search.aria": "Tìm lyrics",
  "search.only_check": "Chỉ CHECK",
  "search.count": "{shown}/{total} câu",
  "table.start": "Bắt đầu",
  "table.end": "Kết thúc",
  "table.lyrics": "Lời bài hát",
  "table.review": "Review",
  "table.confidence": "Confidence",
  "table.no_matches": "Không tìm thấy câu phù hợp.",
  "table.detail_hint": "Chọn một câu để xem các đơn vị timing và lý do CHECK.",
  "table.line": "Câu {index}",
  "table.line_detail": "Câu {index} · {start} – {end}",
  "table.confidence_tooltip": "Ước lượng xác suất ít nhất 90% đơn vị khớp lời và onset ±100 ms. Không phải độ đúng tuyệt đối.",
  "table.calibrated_confidence": "Confidence hiệu chỉnh: {percent}%",
  "export.eyebrow": "OUTPUT",
  "export.title": "Xuất phụ đề",
  "export.plain": "ASS thường",
  "export.plain_desc": "Timing theo câu",
  "export.k": "Karaoke · k",
  "export.k_desc": "Đổi màu từng âm",
  "export.kf": "Karaoke · kf",
  "export.kf_desc": "Quét màu theo thời gian",
  "export.ass": "↓ Xuất file .ass",
  "export.lyrics": "↓ Lyrics .txt",
  "export.words": "↓ Words .json",
  "export.result": "↓ Result .json",
  "export.reuse": "Dùng lời này để căn lại ↻",
  "export.note": "Mọi kiểu xuất sử dụng cùng timeline đã lưu. Không cần nhận diện lại AI.",
  "footer.backend": "Backend local",
  "auth.title": "Kết nối backend",
  "auth.note": "Nhập API key của backend local (không lưu ra ngoài trình duyệt).",
  "auth.close": "Đóng",
  "auth.connect": "Kết nối",
  "status.queued": "Đang chờ",
  "status.running": "Đang xử lý",
  "status.succeeded": "Hoàn tất",
  "status.failed": "Thất bại",
  "status.cancelled": "Đã hủy",
  "stage.queued": "Đang chờ worker local",
  "stage.running": "Đang bắt đầu",
  "stage.starting": "Khởi tạo",
  "stage.recognition_or_alignment": "Nhận diện / căn timing",
  "stage.retrying_checks": "Generate lại câu CHECK",
  "stage.waiting_compute": "Đang chờ tài nguyên AI",
  "stage.exporting": "Xuất file ASS",
  "stage.complete": "Hoàn tất",
  "stage.succeeded": "Đã lưu kết quả",
  "stage.cancelled": "Đã hủy",
  "stage.failed": "Xem chi tiết log",
  "reason.LOW_ONSET_STRENGTH": "Onset chưa đủ rõ",
  "reason.UNIT_DURATION": "Thời lượng âm bất thường",
  "reason.LOW_ASR_CONFIDENCE": "Nhận diện lời chưa chắc chắn",
  "reason.UNCERTAIN_READING": "Cách đọc Japanese chưa chắc chắn",
  "reason.TIMING_DRIFT": "Lệch khỏi vùng ASR",
  "reason.RECOVERED_LYRICS": "Lời phục hồi, cần nghe lại",
  "reason.UNSPECIFIED_REVIEW": "Cần kiểm tra",
  "reason.RETRY_CHANGED_LYRICS": "Lời nhận diện lại đã thay đổi",
  "reason.RETRY_UNCALIBRATED": "Chưa hiệu chỉnh confidence cho đoạn generate lại",
  "job.mode_retry": "Regenerate CHECK",
  "job.mode_applied": "Bản sửa CHECK",
  "job.mode_align": "Căn lyrics",
  "job.mode_multi": "Multilingual",
  "job.mode_auto": "Auto Romaji",
  "error.invalid_data": "Dữ liệu không hợp lệ",
  "error.backend_key": "Cần API key backend",
  "error.http": "HTTP {code}",
  "error.media_format": "Định dạng media không được backend hỗ trợ.",
  "error.media_size": "Tệp phải có dữ liệu và không vượt quá 2 GiB.",
  "error.lyrics_file": "Hãy chọn TXT UTF-8 tối đa 30.000 ký tự.",
  "error.lyrics_length": "Lyrics vượt quá 30.000 ký tự.",
  "notice.lyrics_loaded": "Đã nhập lyrics từ {filename}",
  "error.lyrics_read": "Không đọc được TXT: {detail}",
  "error.history_load": "Không tải được lịch sử: {detail}",
  "error.models_load": "Không tải được model: {detail}",
  "upload.copy": "Đang copy media vào backend local",
  "error.backend_connection": "Không kết nối được backend",
  "error.worker_not_ready": "Backend worker chưa sẵn sàng.",
  "error.select_media": "Hãy chọn media trước.",
  "error.enter_lyrics": "Hãy dán lời bài hát hoặc nhập tệp TXT.",
  "error.track": "Audio track không hợp lệ.",
  "upload.importing": "Đang nhập media",
  "upload.start": "Bắt đầu upload…",
  "error.invalid_job": "Backend trả về job không hợp lệ",
  "upload.failure": "Upload thất bại",
  "error.job_create": "Không thể tạo job: {detail}",
  "error.job_open": "Không mở được job: {detail}",
  "error.job_failed": "Backend không xử lý được job. Xem log.",
  "notice.job_cancelled": "Đã hủy job. Không có file được xuất.",
  "error.connection_retry": "Mất kết nối tạm thời: {detail}. Đang thử lại…",
  "notice.cancel_requested": "Đã gửi yêu cầu hủy job.",
  "error.cancel": "Không hủy được: {detail}",
  "error.timeline_invalid": "Không có timeline hợp lệ",
  "notice.retry_done": "Đã generate lại. Hãy so sánh và chọn phương án trước khi áp dụng.",
  "notice.retry_saved": "Đã lưu bản sửa CHECK riêng. Bản gốc vẫn nguyên vẹn.",
  "notice.align_done": "Đã căn timing và lưu kết quả.",
  "error.timeline_load": "Không tải được timeline: {detail}",
  "error.retry_media": "Hãy chọn lại video gốc để chạy lại câu CHECK.",
  "error.retry": "Không generate lại được: {detail}",
  "error.audition_media": "Hãy chọn lại đúng media để nghe phương án.",
  "error.apply_retry": "Không áp dụng được: {detail}",
  "notice.exported": "Đã xuất {filename}",
  "error.export": "Xuất file thất bại: {detail}",
  "error.preview_media": "Media xem trước không hợp lệ.",
  "error.preview_name": "Tên media không khớp bản đã nhập: {filename}",
  "error.preview_size": "Kích thước media không khớp bản đã nhập.",
  "notice.preview_attached": "Đã kết nối media với timeline.",
  "notice.reuse_lyrics": "Đã chuyển lyrics. Hãy chọn lại media đúng phiên bản.",
  "settings.language": "Ngôn ngữ",
  "settings.theme": "Chủ đề",
  "settings.light": "Sáng",
  "settings.dark": "Tối",
  "history.delete": "Xóa dự án",
  "history.clear": "Xóa lịch sử",
  "history.delete_confirm": "Xóa dự án này và các tệp được tạo riêng cho dự án?",
  "history.clear_confirm": "Xóa toàn bộ lịch sử dự án đã hoàn tất? Tác vụ đang chạy và dữ liệu gốc được giữ nguyên.",
  "history.cancel": "Hủy",
  "history.deleted": "Đã xóa dự án.",
  "history.clear_result": "Đã xóa {deleted} dự án; giữ lại {skipped}.",
  "history.error": "Không xóa được lịch sử: {detail}",
  "history.active": "Không thể xóa tác vụ đang chạy hoặc đang chờ.",
  "history.privacy": "Riêng tư lịch sử",
  "history.cleanup_pending": "Đang chờ dọn dẹp {count} dự án.",
  "preview.style_title": "Màu karaoke",
  "preview.primary_color": "Màu 1 · Chính",
  "preview.secondary_color": "Màu 2 · Phụ",
  "preview.primary_hint": "Chữ đã hát / chữ chính",
  "preview.secondary_hint": "Chữ chưa hát",
  "preview.reset_colors": "Đặt lại màu",
  "preview.color_note": "Chỉ áp dụng cho bản xem trước. Tệp ASS xuất ra giữ nguyên màu kiểu chữ.",
  "transport.play": "Phát",
  "transport.pause": "Tạm dừng",
  "transport.back": "Lùi 5 giây",
  "transport.forward": "Tiến 5 giây",
  "transport.seek": "Tua",
  "transport.mute": "Tắt tiếng",
  "transport.unmute": "Bật tiếng",
  "transport.volume": "Âm lượng",
  "transport.fullscreen": "Toàn màn hình",
  "transport.exit_fullscreen": "Thoát toàn màn hình"
});
  const STORAGE_KEY="studio.locale";
  const DEFAULT_LOCALE="vi";
  const LIST=new Map(LOCALES.map(l=>[l.id,l]));
  const ATTRIBUTES=["title","aria-label","placeholder"];
  const ATTR_SELECTOR=ATTRIBUTES.map(a=>"[data-i18n-"+a+"]").join(",");
  const SELECTOR="[data-i18n],"+ATTR_SELECTOR;
  const keyList=Object.keys(EN).sort();

  function markers(text){
    return [...String(text).matchAll(/\{([A-Za-z][A-Za-z0-9_]*)\}/g)].map(m=>m[1]).sort();
  }
  function validateCatalog(catalog,base=EN){
    if(!catalog||typeof catalog!=="object"||Array.isArray(catalog))throw new Error("Invalid locale catalog");
    const keys=Object.keys(catalog).sort(),expected=Object.keys(base).sort();
    if(keys.length!==expected.length||keys.some((k,i)=>k!==expected[i]))throw new Error("Locale catalog key mismatch");
    for(const k of keys){
      const value=catalog[k];
      if(typeof value!=="string"||!value.trim())throw new Error("Invalid locale message: "+k);
      if(JSON.stringify(markers(value))!==JSON.stringify(markers(base[k])))throw new Error("Locale placeholder mismatch: "+k);
    }
    return Object.freeze(Object.fromEntries(keys.map(k=>[k,catalog[k]])));
  }
  function normalizeLocale(value){
    if(typeof value!=="string")return null;
    // Accept only configured locales, not arbitrary path fragments or search strings.
    return LIST.has(value)?value:null;
  }
  function format(template,params={}){
    return String(template).replace(/\{([A-Za-z][A-Za-z0-9_]*)\}/g,(token,name)=>
      Object.prototype.hasOwnProperty.call(params,name)?String(params[name]??""):token);
  }
  // Unicode bidi isolation for untrusted/mixed-direction display values only.
  // Never use this for actual filename paths, lyrics content, exports or API payloads.
  function isolate(value){return "\u2068"+String(value??"")+"\u2069";}
  function createI18n({document:doc,fetcher,storage,defaultLocale=DEFAULT_LOCALE}={}){
    const fallbackLocale=normalizeLocale(defaultLocale)||DEFAULT_LOCALE;
    const cache=new Map([["en",EN],["vi",VI]]);
    // A non-builtin default starts in Vietnamese while its same-origin catalog loads.
    let active=cache.has(fallbackLocale)?fallbackLocale:DEFAULT_LOCALE;
    let request=0;
    const listeners=new Set(),bindings=new WeakMap(),pending=new Map();
    function storageObject(){try{return typeof storage==="function"?storage():storage}catch{return null}}
    function stored(){try{return normalizeLocale(storageObject()?.getItem(STORAGE_KEY))}catch{return null}}
    function persist(id){try{storageObject()?.setItem(STORAGE_KEY,id)}catch{/* blocked storage is nonfatal */}}
    function translate(key,params={},fallback){
      const template=cache.get(active)?.[key]??EN[key]??fallback??key;
      return format(template,params);
    }
    function direction(){return LIST.get(active).dir}
    function validAttribute(attribute){
      if(!ATTRIBUTES.includes(attribute))throw new Error("Unsupported translatable attribute");
    }
    function info(node){let found=bindings.get(node);if(!found){found={};bindings.set(node,found)}return found}
    function setText(node,key,params={}){
      if(!node)return "";
      info(node).text={key,params:{...params}};
      node.setAttribute("data-i18n",key);
      const result=translate(key,params);
      node.textContent=result;
      return result;
    }
    function setAttr(node,attribute,key,params={}){
      validAttribute(attribute);if(!node)return "";
      info(node)[attribute]={key,params:{...params}};
      node.setAttribute("data-i18n-"+attribute,key);
      const result=translate(key,params);node.setAttribute(attribute,result);return result;
    }
    function rawText(node,value){
      if(!node)return;
      const found=bindings.get(node);if(found)delete found.text;
      node.removeAttribute("data-i18n");node.textContent=String(value??"");
    }
    function rawAttr(node,attribute,value){
      validAttribute(attribute);if(!node)return;
      const found=bindings.get(node);if(found)delete found[attribute];
      node.removeAttribute("data-i18n-"+attribute);
      if(value===null||value===undefined)node.removeAttribute(attribute);else node.setAttribute(attribute,String(value));
    }
    function apply(rootNode=doc){
      if(!rootNode)return;
      const all=rootNode.querySelectorAll?.(SELECTOR)||[],nodes=[...all];
      if(rootNode.matches?.(SELECTOR))nodes.unshift(rootNode);
      for(const node of nodes){
        const found=bindings.get(node)||{},key=node.getAttribute("data-i18n");
        if(key&&Object.hasOwn(EN,key)){
          const params=found.text?.key===key?found.text.params:{};
          node.textContent=translate(key,params);
        }
        for(const attr of ATTRIBUTES){
          const k=node.getAttribute("data-i18n-"+attr);
          if(k&&Object.hasOwn(EN,k)){
            const params=found[attr]?.key===k?found[attr].params:{};
            node.setAttribute(attr,translate(k,params));
          }
        }
      }
    }
    function setDocumentLocale(){
      if(doc?.documentElement){
        doc.documentElement.lang=active;doc.documentElement.dir=direction();
      }
    }
    async function load(id){
      if(cache.has(id))return cache.get(id);
      if(pending.has(id))return pending.get(id);
      if(!fetcher)throw new Error("Local catalog loading unavailable");
      const promise=(async()=>{
        const response=await fetcher("/studio/assets/locales/"+id+".json",{cache:"no-store",credentials:"same-origin"});
        if(!response?.ok)throw new Error("Local catalog unavailable: "+id);
        const catalog=validateCatalog(await response.json());
        cache.set(id,catalog);return catalog;
      })();
      pending.set(id,promise);
      try{return await promise}finally{pending.delete(id)}
    }
    async function setLocale(value,{save=true}={}){
      const id=normalizeLocale(value);
      if(!id)return false;const seq=++request;
      try{await load(id)}catch{return false}
      if(seq!==request)return false;
      active=id;setDocumentLocale();apply();if(save)persist(id);
      for(const callback of [...listeners])callback(active,direction());
      return true;
    }
    async function init(){
      // Built-in default is usable even if the chosen catalog cannot be loaded.
      setDocumentLocale();apply();
      const preferred=stored()||fallbackLocale;
      if(preferred!==active)return setLocale(preferred,{save:false});
      return true;
    }
    function onChange(callback){
      if(typeof callback!=="function")throw new TypeError("Expected a locale change callback");
      listeners.add(callback);return()=>listeners.delete(callback);
    }
    return Object.freeze({locales:LOCALES,keys:Object.freeze([...keyList]),getLocale:()=>active,getDirection:direction,
      t:translate,setLocale,init,apply,setText,setAttr,rawText,rawAttr,onChange,isolate});
  }
  return Object.freeze({LOCALES,EN,VI,STORAGE_KEY,DEFAULT_LOCALE,markers,validateCatalog,normalizeLocale,format,isolate,createI18n});
});
