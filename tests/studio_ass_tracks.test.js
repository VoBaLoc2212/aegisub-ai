"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
const A=require("../frontend/ass_tracks.js");
const fmt="Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text";
const event=(raw,start="0:00:01.00",end="0:00:02.00",style="Romaji",layer=0,name="",effect="")=>
  "Dialogue: "+[layer,start,end,style,name,0,0,0,effect,raw].join(",");
const file=(...rows)=>"\uFEFF[Script Info]\nTitle: synthetic\n[V4+ Styles]\n[Events]\nFormat: "+fmt+"\n"+rows.join("\n");
test("explicit selected karaoke track preserves exact cs, commas, rests and tag variants",()=>{
  const report=A.parse(file(
    event("{\\k10}{\\K20}Hi,{\\ko15} {\\kf25}ru{\\k30}"),
    event("{\\k30}Ta{\\k70}ka","0:00:00.00","0:00:01.00","Romaji",0,"CHECK"),
    event("Translated example","0:00:01.00","0:00:02.00","English translation"),
    event("{\\k100}echo","0:00:01.00","0:00:02.00","Effect",1),
    "Comment: ignored",
    event("{\\p1}m 0 0","0:00:01.00","0:00:02.00","Shape",2),
    event("{\\k50\\b1}not stripped"),
    event("unsupported\\Nbreak"),
    event("{\\k200}overflow"),
    event("bad clock","0:61:00.00"),
    event("scroll","0:00:01.00","0:00:02.00","Romaji",0,"","scroll up")
  ));
  assert.equal(report.total,11);assert.equal(report.valid,4);assert.equal(report.excluded.length,7);
  assert.equal(report.ambiguous,false);assert.equal(report.defaultId,"track-1");
  assert.deepEqual(report.excludedCounts,{comment:1,drawing:1,mixed_or_malformed_tags:1,unsupported_override:1,invalid_karaoke_duration:1,invalid_line_time:1,event_effect:1});
  const picked=A.selection(report,report.defaultId);
  assert.equal(picked.selected,2);assert.equal(picked.other,2);assert.equal(picked.excluded,7);
  assert.deepEqual(picked.rows,[{start:100,end:200,text:"Hi, ru",words:[
    {start:110,end:130,text:"Hi,"},{start:130,end:145,text:" ",rest:true},{start:145,end:170,text:"ru"}],review:false},
    {start:0,end:100,text:"Taka",words:[{start:0,end:30,text:"Ta"},{start:30,end:100,text:"ka"}],review:true}]);
  assert.deepEqual(report.tracks[0].warnings,{ko_rendering_loss:1,mixed_karaoke_modes:1});
  picked.rows[0].text="changed";assert.equal(report.tracks[0].rows[0].text,"Hi, ru");
});
test("parallel bilingual karaoke and same style different layers need explicit track choice",()=>{
  const report=A.parse(file(event("{\\k100}Kana"),event("{\\k100}かな","0:00:01.00","0:00:02.00","Japanese"),
    event("{\\k100}Kana echo","0:00:01.00","0:00:02.00","Romaji",2),event("translation","0:00:01.00","0:00:02.00","English")));
  assert.equal(report.tracks.length,4);assert.equal(report.defaultId,null);assert.equal(report.ambiguous,true);
  assert.throws(()=>A.selection(report,null),/choose_track/);
  assert.match(report.tracks[1].language,/Japanese/);
  assert.equal(A.selection(report,"track-4").rows[0].text,"translation");
  assert.equal(report.tracks[3].category,"translation_hint");
  assert.deepEqual(report.tracks.map(x=>x.layer),[0,0,2,0]);
});
test("reordered Events Format, repeated declarations, commas in non-final Text, name and BOM",()=>{
  const report=A.parse("\uFEFF[Script Info]\r\nTitle: demo\r\n[Events]\r\nFormat: Style, Text, End, Start, Layer, Name\r\n"+
    "Dialogue: Lyrics,{\\k20}A,B{\\k30} C,0:00:02.50,0:00:02.00,7,EDITED\r\n"+
    "Format: Layer,End,Start,Style,Text\r\nDialogue: 7,0:00:04.00,0:00:03.00,Lyrics,{\\k100}D,E\r\n");
  const t=report.tracks[0];assert.deepEqual(t.sourceLines,[5,7]);
  assert.deepEqual(A.selection(report,t.id).rows,[{start:200,end:250,text:"A,B C",words:[
    {start:200,end:220,text:"A,B"},{start:220,end:250,text:" C"}],review:false,edited:true},
    {start:300,end:400,text:"D,E",words:[{start:300,end:400,text:"D,E"}],review:false}]);
});
test("plain tracks and effect/translation hints are never chosen automatically",()=>{
  for(const style of ["Translation","English","FX","Signs","Overlay","KaraokeFX","EnglishTranslation"]){
    const p=A.parse(file(event("{\\k100}sample","0:00:01.00","0:00:02.00",style)));
    assert.equal(p.defaultId,null);assert.equal(p.ambiguous,true);
    assert.equal(A.selection(p,p.tracks[0].id).rows[0].text,"sample");
  }
  const p=A.parse(file(event("Plain, exact text")));
  assert.equal(p.defaultId,null);assert.equal(A.selection(p,p.tracks[0].id).rows[0].text,"Plain, exact text");
});
test("rejects invalid encoding, missing or duplicate Events fields, malformed structure and byte/line budgets",()=>{
  for(const [source,code] of [
    ["[Events]\nDialogue: x","missing_events_format"],["[Events]\nFormat: Layer, Layer, Text, Start, End, Style","invalid_events_format"],
    ["[Events]\nFormat: Text, Start, End, Style","invalid_events_format"],["[Script Info]\nDialogue: x","empty_events"],
    [file("bad structure"),"malformed_event"],[file("Dialogue: 0,bad"),"malformed_event_fields"],
    [file(event("a\0b")),"invalid_encoding"],["日".repeat(Math.ceil(A.LIMITS.bytes/3)),"file_budget"],
    [file(event("x".repeat(A.LIMITS.lineChars))),"line_budget"]]){
    assert.throws(()=>A.parse(source),e=>e.code===code,code);
  }
});
test("event, track and karaoke unit budgets fail closed or exclude oversized event",()=>{
  const row=event("{\\k100}synthetic");
  assert.throws(()=>A.parse(file(...Array(A.LIMITS.events+1).fill(row))),e=>e.code==="event_budget");
  assert.throws(()=>A.parse(file(...Array.from({length:A.LIMITS.tracks+1},(_,i)=>event("x","0:00:01.00","0:00:02.00","S"+i)))),e=>e.code==="track_budget");
  const p=A.parse(file(event("{\\k0}".repeat(A.LIMITS.units)+"{\\k1}x")));
  assert.equal(p.excludedCounts.unit_budget,1);assert.equal(p.valid,0);
});
test("unsupported drawings, karaoke overrun, zero-length text units and overrides remain visible",()=>{
  const p=A.parse(file(event("{\\p1}m 0 0"),event("{\\k101}x"),event("{\\k0}x"),event("{\\k50}{\\k50} "),
    event("{\\k20}A{\\pos(1,2)}B"),event("unsafe{\\t(0,1,\\fs20)}"),event("{\\k100}<script>")));
  assert.deepEqual(p.excludedCounts,{drawing:1,invalid_karaoke_duration:2,empty_text:1,mixed_or_malformed_tags:1,unsupported_override:1});
  assert.equal(p.valid,1);assert.equal(A.selection(p,p.defaultId).rows[0].text,"<script>");
});

test("Text-first format treats optional event separator as syntax, not lyric text",()=>{
  const p=A.parse("[Events]\nFormat: Text, Style, Start, End, Layer\nDialogue: {\\k100}X,Y,Lyrics,0:00:01.00,0:00:02.00,0");
  const row=A.selection(p,p.defaultId).rows[0];
  assert.deepEqual(row.words,[{start:100,end:200,text:"X,Y"}]);
});
test("85-to-80 replacement selects exactly one complete track and reports range deltas",()=>{
  const {sourceRows,expectedRows,ass}=require("./ass_replacement_fixture.cjs"),p=A.parse(ass);
  assert.equal(sourceRows.length,85);assert.equal(expectedRows.length,80);
  assert.equal(p.total,242);assert.equal(p.valid,240);assert.equal(p.excluded.length,2);
  assert.equal(p.ambiguous,true);assert.equal(p.defaultId,null);
  const t=p.tracks.find(t=>t.style==="Romaji"),s=A.selection(p,t.id);
  assert.deepEqual(s.rows,expectedRows);assert.equal(s.selected,80);assert.equal(s.other,160);assert.equal(s.excluded,2);
  const summary=A.replacementSummary(p,t.id,sourceRows,sourceRows.at(-1).end);
  assert.equal(summary.previous.count,85);assert.equal(summary.next.count,80);
  assert.equal(summary.startDelta,10);assert.equal(summary.endDelta,10);assert.equal(summary.outOfMedia,true);
  assert.equal(A.replacementSummary(p,t.id,[],0).startDelta,null);
  assert.throws(()=>A.replacementSummary(p,null,sourceRows),/choose_track/);
  assert.equal(s.rows[0].words.filter(w=>w.rest).length,3);
  assert.equal(s.rows[6].words.at(-1).text," ");
});

test("ASS pairing notice is always unpaired and explicitly distinguishes selected versus default audio ordinal",()=>{
  const fs=require("node:fs"),vm=require("node:vm"),path=require("node:path"),ctx={};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,"../frontend/ass_track_preview.js"),"utf8"),ctx);
  const notice=ctx.StudioAssTrackPreview.pairingNotice,en=(vi,en)=>en,vi=(vi,en)=>vi;
  const selected=notice({sourceJob:true,audioTrack:1,hasMedia:true},en);
  assert.equal(selected.reason,"non_default_track_unverified");
  assert.match(selected.text,/ordinal 1 .*ordinal 0/);
  assert.match(selected.text,/not pairing evidence/);
  assert.match(selected.text,/Editing and ASS export remain available/);
  assert.match(notice({sourceJob:true,audioTrack:1,hasMedia:false},vi).text,/Chưa ghép cặp.*ordinal 1/);
  assert.equal(notice({sourceJob:false},en).reason,"standalone");
  assert.equal(notice({sourceJob:true,audioTrack:0,hasMedia:false},en).reason,"source_media_unverified");
  assert.equal(notice({sourceJob:true,audioTrack:0,hasMedia:true},en).reason,"independent_association_missing");
  assert.match(notice({sourceJob:true,audioTrack:null,hasMedia:true},en).text,/ordinal is unknown/);
});

// WL04 project/event/unit accounting uses the same production parser.
require("./wl04_import_audit.test.cjs");
