"use strict";
// Synthetic labels only: 85 source rows, six merges, one split, 80 selected.
const sourceRows=Array.from({length:85},(_,i)=>{
  const start=40+i*120,end=start+100,a="A"+String(i).padStart(2,"0"),b="B"+String(i).padStart(2,"0");
  return {start,end,text:a+" "+b,words:[{start,end:start+40,text:a},
    {start:start+40,end:start+60,text:" ",rest:true},{start:start+60,end,text:b}],review:i%7===0};
});
const selected=[];
for(let i=0;i<12;i+=2){
  const a=sourceRows[i],b=sourceRows[i+1];
  selected.push({start:a.start,end:b.end,text:a.text+" "+b.text,
    words:[...a.words,{start:a.end,end:b.start,text:" ",rest:true},...b.words],review:false});
}
const split=sourceRows[12],cut=split.words[1].end;
selected.push({start:split.start,end:cut,text:split.words.slice(0,2).map(w=>w.text).join(""),words:split.words.slice(0,2),review:false},
  {start:cut,end:split.end,text:split.words[2].text,words:split.words.slice(2),review:false});
selected.push(...sourceRows.slice(13).map(row=>({...row,review:false})));
const expectedRows=selected.map((row,i)=>({...row,start:row.start+10,end:row.end+10,review:i%11===0,
  words:row.words.map(w=>({...w,start:w.start+10,end:w.end+10}))}));
const stamp=cs=>Math.floor(cs/360000)+":"+String(Math.floor(cs/6000)%60).padStart(2,"0")+":"+
  String(Math.floor(cs/100)%60).padStart(2,"0")+"."+String(cs%100).padStart(2,"0");
const dialogue=(row,style,layer,text,name="")=>"Dialogue: "+[layer,stamp(row.start),stamp(row.end),style,name,0,0,0,"",text].join(",");
const fmt="Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text";
const ass="\uFEFF[Script Info]\nTitle: Synthetic complete track replacement\n[Events]\nFormat: "+fmt+"\n"+
  expectedRows.flatMap((row,i)=>[
    dialogue(row,"Romaji",0,row.words.map(w=>"{\\kf"+(w.end-w.start)+"}"+w.text).join(""),row.review?"CHECK":""),
    dialogue(row,"Japanese",0,"{\\k"+(row.end-row.start)+"}かな"+i),
    dialogue(row,"Translation",1,"reference "+i)
  ]).join("\n")+"\nComment: synthetic excluded\nDialogue: 2,0:00:00.00,0:00:01.00,Drawing,,0,0,0,,{\\p1}m 0 0\n";
module.exports={sourceRows,expectedRows,ass,stamp};
