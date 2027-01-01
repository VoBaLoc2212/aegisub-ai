"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const root=path.resolve(__dirname,"..");
const source=fs.readFileSync(path.join(root,"frontend","studio.js"),"utf8");
function fixture(saved,{denyRead=false,denyWrite=false}={}){
  let stored=saved, writes=0, redraws=0, listener;
  const selector={value:"light",addEventListener(event,fn){assert.equal(event,"change");listener=fn}};
  const document={documentElement:{dataset:{theme:"light"}},getElementById:id=>id==="themeSelect"?selector:null,querySelector:()=>null};
  const window={localStorage:{
    getItem(key){assert.equal(key,"aegisub-studio-theme");if(denyRead)throw new Error("blocked");return stored},
    setItem(key,value){assert.equal(key,"aegisub-studio-theme");if(denyWrite)throw new Error("blocked");stored=value;writes++}
  }};
  const context=vm.createContext({document,window,onRedraw(){redraws++}});
  vm.runInContext(source.slice(0,source.lastIndexOf("\nwire();"))+"\ndrawTimeline=onRedraw;",context);
  return {context,selector,document,read:()=>stored,writes:()=>writes,redraws:()=>redraws,change(value){selector.value=value;listener()}};
}
test("theme defaults to classic light for invalid or empty stored values",()=>{
  for(const saved of [null,"auto","LIGHT","","dark<script>"]){
    const f=fixture(saved);f.context.initTheme();
    assert.equal(f.document.documentElement.dataset.theme,"light");
    assert.equal(f.selector.value,"light");assert.equal(f.writes(),0);assert.equal(f.redraws(),1)
  }
});
test("persisted dark initializes the selector and switching redraws without a job",()=>{
  const f=fixture("dark");f.context.initTheme();
  assert.equal(f.document.documentElement.dataset.theme,"dark");
  assert.equal(f.selector.value,"dark");assert.equal(f.writes(),0);
  f.change("light");assert.equal(f.read(),"light");assert.equal(f.redraws(),2);
  f.change("dark");assert.equal(f.read(),"dark");assert.equal(f.redraws(),3);
  const reloaded=fixture(f.read());reloaded.context.initTheme();
  assert.equal(reloaded.document.documentElement.dataset.theme,"dark")
});
test("blocked storage never prevents selecting an in-page theme",()=>{
  const f=fixture("dark",{denyRead:true,denyWrite:true});f.context.initTheme();
  assert.equal(f.document.documentElement.dataset.theme,"light");
  assert.doesNotThrow(()=>f.change("dark"));
  assert.equal(f.document.documentElement.dataset.theme,"dark");
  assert.equal(f.redraws(),2)
});
test("timeline palette switches between distinct colors matching both legends",()=>{
  const f=fixture("light"),l=f.context.timelinePalette("light"),d=f.context.timelinePalette("dark");
  assert.notEqual(l.background,d.background);assert.notEqual(l.normal,d.normal);
  assert.notEqual(l.recovered,d.recovered);assert.equal(l.normal,"#76b4e8");assert.equal(d.normal,"#7299f5");
  assert.equal(l.review,"#e6ae3d");assert.equal(d.review,"#e0a965")
});
test("default page has an accessible two-option selector; classic overrides are scoped",()=>{
  const html=fs.readFileSync(path.join(root,"frontend","index.html"),"utf8");
  assert.match(html,/<html[^>]*data-theme="light"/);
  assert.match(html,/<label[^>]*for="themeSelect"[^>]*>.*<select id="themeSelect">.*<option value="light"[^>]*>.*<option value="dark"[^>]*>/);
  const css=fs.readFileSync(path.join(root,"frontend","studio.css"),"utf8");
  const light=css.split("/* Classic desktop-inspired palette.")[1].split("/* The selector")[0];
  for(const line of light.split("\n")){
    if(!line.includes("{"))continue;
    for(const selector of line.split("{")[0].split(","))assert.match(selector.trim(),/^:root:not\(\[data-theme="dark"\]\)/)
  }
});
