"use strict";
// WL04: pure, caller-supplied oracle audit; never reads a project or mutates Studio.
// Oracle identities are source event numbers, not text matching or guessed time shifts.
const A=require("../frontend/ass_tracks.js");
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const unit=w=>[w.start,w.end,w.text,!!w.rest];
const canonical=r=>[r.start,r.end,r.text,r.words.map(unit)];
function attempt(source,oracle,choice){
  const expected=new Map();
  for(const row of oracle){
    if(!Number.isInteger(row.number)||expected.has(row.number))throw Error("invalid_oracle_event");
    expected.set(row.number,row);
  }
  const counts={referenceEvents:expected.size,referenceUnits:oracle.reduce((n,r)=>n+r.words.length,0),
    selectedEvents:0,selectedUnits:0,exactEvents:0,exactUnits:0,missingEvents:expected.size,
    extraEvents:0,missingUnits:oracle.reduce((n,r)=>n+r.words.length,0),extraUnits:0,
    totalEvents:null,validEvents:null,excludedEvents:null,unselectedEvents:null,reasons:{}};
  let report;
  try{report=A.parse(source)}catch(e){return {status:"rejected",reason:e.code||"parse_failure",...counts}}
  Object.assign(counts,{totalEvents:report.total,validEvents:report.valid,excludedEvents:report.excluded.length,
    reasons:{...report.excludedCounts}});
  const selected=choice===undefined?report.defaultId:report.tracks.find(t=>t.style===choice.style&&t.layer===choice.layer&&t.karaoke===choice.karaoke)?.id;
  if(!selected)return {status:report.valid===0?"rejected":choice===undefined?"ambiguous":"rejected",
    reason:report.valid===0?"no_supported_rows":choice===undefined?"explicit_selection_required":"selected_track_unavailable",...counts};
  const track=report.tracks.find(t=>t.id===selected),selection=A.selection(report,selected);
  counts.selectedEvents=selection.rows.length;counts.unselectedEvents=selection.other;
  for(let i=0;i<selection.rows.length;i++){
    const row=selection.rows[i],ref=expected.get(track.sourceLines[i]);
    counts.selectedUnits+=row.words.length;
    if(!ref){counts.extraEvents++;counts.extraUnits+=row.words.length;continue}
    if(eq(canonical(row),canonical(ref))){counts.exactEvents++;counts.missingEvents--}
    // Compare by declared ordinal within the same event only; an ordinal mismatch
    // never gains credit from duplicate words or shifted positions.
    for(let j=0;j<row.words.length;j++){
      if(ref.words[j]&&eq(unit(row.words[j]),unit(ref.words[j]))){counts.exactUnits++;counts.missingUnits--}
      else counts.extraUnits++;
    }
    if(!eq(canonical(row),canonical(ref)))counts.extraEvents++;
  }
  return {status:counts.missingEvents||counts.extraEvents||counts.missingUnits||counts.extraUnits?"partial":"exact",reason:null,...counts};
}
module.exports={attempt};
