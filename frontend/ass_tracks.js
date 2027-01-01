/* CL05: local-only, bounded ASS track discovery; no embedded content executes. */
(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  else root.StudioAssTracks=api;
})(typeof globalThis!=="undefined"?globalThis:this,function(){
  "use strict";
  const LIMITS=Object.freeze({bytes:5*1024*1024,events:10000,lineChars:65536,tracks:512,units:4096});
  const required=["layer","start","end","style","text"];
  const fail=code=>{throw Object.assign(new Error(code),{code})};
  function time(value){
    const m=/^(\d{1,2}):([0-5]\d):([0-5]\d)\.(\d\d)$/.exec(value.trim());
    if(!m)return NaN;
    const cs=((Number(m[1])*60+Number(m[2]))*60+Number(m[3]))*100+Number(m[4]);
    return cs<=3599999?cs:NaN;
  }
  function fields(raw,format){
    const textIndex=format.indexOf("text"),out=[];
    let lo=0,hi=raw.length;
    for(let i=0;i<textIndex;i++){
      const comma=raw.indexOf(",",lo);if(comma<0)return null;
      out[i]=raw.slice(lo,comma).trim();lo=comma+1;
    }
    for(let i=format.length-1;i>textIndex;i--){
      const comma=raw.lastIndexOf(",",hi-1);if(comma<lo)return null;
      out[i]=raw.slice(comma+1,hi).trim();hi=comma;
    }
    out[textIndex]=raw.slice(lo,hi);
    return Object.fromEntries(format.map((key,i)=>[key,out[i]]));
  }
  const hasDrawing=s=>/\{[^{}]*\\p(?:[1-9]\d*)\b/i.test(s);
  const hasKaraoke=s=>/\{[^{}]*\\(?:kf|ko|k|K)\d/.test(s);
  function parseCaption(raw,start,end){
    const words=[],tags=new Set();
    if(hasDrawing(raw))return {reason:"drawing"};
    if(!/[{}\\]/.test(raw)){
      return raw.trim()?{text:raw,words,tags:[],warnings:[]}:{reason:"empty_text"};
    }
    // The editor supports exact text/times, not ASS styling or escape semantics.
    // Refuse a whole event rather than silently remove individual overrides.
    const re=/\{\\(kf|ko|k|K)(\d+)\}([^{}\\]*)/gy;
    let pos=start,text="",offset=0,units=0;
    while(offset<raw.length){
      re.lastIndex=offset;const m=re.exec(raw);
      if(!m)return {reason:hasKaraoke(raw)?"mixed_or_malformed_tags":"unsupported_override"};
      if(++units>LIMITS.units)return {reason:"unit_budget"};
      const n=Number(m[2]),next=pos+n;
      if(!Number.isSafeInteger(n)||n<0||next>end||m[3]&&n===0)return {reason:"invalid_karaoke_duration"};
      tags.add(m[1]);
      if(m[3]){
        const w={start:pos,end:next,text:m[3]};
        if(!w.text.trim())w.rest=true;
        words.push(w);text+=w.text;
      }
      // Empty tagged rests become gaps, exactly as Studio's exporter encodes them.
      pos=next;offset=re.lastIndex;
    }
    if(!text.trim())return {reason:"empty_text"};
    const warnings=[...(tags.has("ko")?["ko_rendering_loss"]:[]),...(tags.size>1?["mixed_karaoke_modes"]:[])];
    return {text,words,tags:[...tags],warnings};
  }
  function hint(text){
    if(/[\u3040-\u30ff]/u.test(text))return "Japanese script";
    if(/[\uac00-\ud7af]/u.test(text))return "Hangul script";
    if(/[\u3400-\u9fff]/u.test(text))return "Han script";
    if(/[\u0400-\u04ff]/u.test(text))return "Cyrillic script";
    if(/[\u0600-\u06ff]/u.test(text))return "Arabic script";
    return /[A-Za-z]/.test(text)?"Latin script (language unknown)":"Undetermined";
  }
  function category(style){
    style=style.replace(/([a-z0-9])([A-Z])/g,"$1 $2");
    if(/(?:^|[\s_.-])(?:translation|translated|english|eng|viet|vietnamese|trans|sub|subtitles?)(?:$|[\s_.-])/i.test(style))return "translation_hint";
    if(/(?:^|[\s_.-])(?:fx|effect[s]?|sign[s]?|typeset|credits?|logo|title|overlay)(?:$|[\s_.-])/i.test(style))return "effect_hint";
    return "lyrics_candidate";
  }
  function parse(source){
    if(typeof source!=="string"||source.includes("\0"))fail("invalid_encoding");
    if(source.length>LIMITS.bytes||new TextEncoder().encode(source).length>LIMITS.bytes)fail("file_budget");
    const tracks=[],byKey=new Map(),excluded=[],totals={},allWarnings={};let section="",format=null,sawEvents=false,total=0,valid=0;
    function exclude(number,reason,style="",layer=null){
      excluded.push({number,reason,style,layer});totals[reason]=(totals[reason]||0)+1;
    }
    for(const [i,line] of source.replace(/^\uFEFF/,"").split(/\r\n|\n|\r/).entries()){
      if(line.length>LIMITS.lineChars)fail("line_budget");
      const trim=line.trim();
      if(!trim||trim.startsWith(";"))continue;
      const header=/^\[([^\]]+)\]$/.exec(trim);
      if(header){section=header[1].toLowerCase();if(section==="events"){sawEvents=true;format=null}continue}
      if(section!=="events")continue;
      const decl=/^Format\s*:\s*(.*)$/i.exec(trim);
      if(decl){
        format=decl[1].split(",").map(k=>k.trim().toLowerCase());
        if(format.length>32||new Set(format).size!==format.length||format.some(k=>!k)||required.some(k=>!format.includes(k)))fail("invalid_events_format");
        continue;
      }
      const event=/^\s*([A-Za-z]+)\s*:(.*)$/.exec(line);
      if(!event)fail("malformed_event");
      if(++total>LIMITS.events)fail("event_budget");
      if(!format)fail("missing_events_format");
      const kind=event[1].toLowerCase(),number=i+1;
      if(kind==="comment"){exclude(number,"comment");continue}
      if(kind!=="dialogue"){exclude(number,"unsupported_event");continue}
      const f=fields(format[0]==="text"?event[2].replace(/^ /,""):event[2],format);
      if(!f)fail("malformed_event_fields");
      const layer=Number(f.layer),start=time(f.start),end=time(f.end);
      if(!/^\d+$/.test(f.layer)||!Number.isSafeInteger(layer)||layer>2147483647||!f.style||f.style.length>256)fail("malformed_event_fields");
      if(!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start>=end){exclude(number,"invalid_line_time",f.style,layer);continue}
      if(f.effect){exclude(number,"event_effect",f.style,layer);continue}
      const cap=parseCaption(f.text,start,end);
      if(cap.reason){exclude(number,cap.reason,f.style,layer);continue}
      const karaoke=cap.words.length>0,key=JSON.stringify([f.style,layer,karaoke]);
      let track=byKey.get(key);
      if(!track){
        if(tracks.length>=LIMITS.tracks)fail("track_budget");
        const kind=category(f.style);
        track={id:"track-"+(tracks.length+1),style:f.style,layer,karaoke,category:kind,rows:[],start,end,warnings:{},language:"Undetermined",samples:[],sourceLines:[]};
        tracks.push(track);byKey.set(key,track);
      }
      const row={start,end,text:cap.text,words:cap.words,review:f.name==="CHECK"};
      if(f.name==="EDITED")row.edited=true;
      track.rows.push(row);track.sourceLines.push(number);track.start=Math.min(track.start,start);track.end=Math.max(track.end,end);
      if(track.samples.length<3)track.samples.push({number,start,end,text:cap.text.slice(0,200)});
      const h=hint(cap.text);if(track.language==="Undetermined")track.language=h;else if(h!=="Undetermined"&&h!==track.language)track.language="Mixed scripts";
      for(const warning of cap.warnings){track.warnings[warning]=(track.warnings[warning]||0)+1;allWarnings[warning]=(allWarnings[warning]||0)+1}
      valid++;
    }
    if(!sawEvents||!total)fail("empty_events");
    const candidates=tracks.filter(t=>t.karaoke&&t.category==="lyrics_candidate");
    return {tracks,excluded,excludedCounts:totals,warnings:allWarnings,total,valid,defaultId:candidates.length===1?candidates[0].id:null,ambiguous:candidates.length!==1};
  }
  function selection(report,id){
    const selected=report.tracks.find(t=>t.id===id);
    if(!selected||!selected.rows.length)fail("choose_track");
    return {rows:structuredClone(selected.rows),selected: selected.rows.length,other:report.valid-selected.rows.length,excluded:report.excluded.length};
  }
  function extent(rows){
    let start=Infinity,end=-Infinity,count=0;
    for(const row of rows||[]){
      if(!Number.isSafeInteger(row.start)||!Number.isSafeInteger(row.end)||row.start<0||row.end<=row.start)continue;
      count++;start=Math.min(start,row.start);end=Math.max(end,row.end);
    }
    return count?{count,start,end,span:end-start}:{count:0,start:null,end:null,span:0};
  }
  function replacementSummary(report,id,previousRows=[],mediaDuration=0){
    const track=report.tracks.find(t=>t.id===id);
    if(!track||!track.rows.length)fail("choose_track");
    const previous=extent(previousRows),next=extent(track.rows);
    return {previous,next,other:report.valid-track.rows.length,excluded:report.excluded.length,
      startDelta:previous.count?next.start-previous.start:null,endDelta:previous.count?next.end-previous.end:null,
      outOfMedia:Number.isSafeInteger(mediaDuration)&&mediaDuration>0&&next.end>mediaDuration};
  }
  return Object.freeze({LIMITS,parse,selection,replacementSummary});
});