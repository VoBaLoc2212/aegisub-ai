"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const lib=require("../frontend/i18n.js");
const {LOCALES,EN,VI,STORAGE_KEY,normalizeLocale,validateCatalog,format,isolate,createI18n}=lib;
const localeDir=path.join(__dirname,"../frontend/locales");
const catalog=id=>JSON.parse(fs.readFileSync(path.join(localeDir,id+".json"),"utf8"));
class FakeNode{
  constructor(attrs={},text=""){this.attrs=new Map(Object.entries(attrs));this.textContent=text}
  getAttribute(k){return this.attrs.get(k)??null}
  setAttribute(k,v){this.attrs.set(k,String(v))}
  removeAttribute(k){this.attrs.delete(k)}
  matches(){return [...this.attrs.keys()].some(k=>k.startsWith("data-i18n"))}
}
const fakeDoc=nodes=>({documentElement:{},querySelectorAll:()=>nodes.filter(n=>n.matches())});
const memoryStorage=initial=>{const values=new Map(Object.entries(initial||{}));return {getItem:k=>values.get(k)??null,setItem:(k,v)=>values.set(k,v)}};
const syntheticCatalog=prefix=>Object.fromEntries(Object.entries(EN).map(([key,value])=>[key,prefix+value]));
const response=data=>({ok:true,json:async()=>data});

test("locale IDs exactly match upstream development set; only Arabic and Persian use RTL",()=>{
  assert.equal(LOCALES.length,35);
  assert.equal(new Set(LOCALES.map(x=>x.id)).size,35);
  assert.deepEqual(LOCALES.filter(x=>x.dir==="rtl").map(x=>x.id),["ar","fa"]);
  for(const id of ["fr-FR","pt-BR","pt-PT","sr-Latn-RS","sr-Cyrl-RS","sv","uk-UA","zh-CN","zh-TW"])
    assert.equal(normalizeLocale(id),id);
  for(const invalid of ["../en","en.json","ar/../en","en-US","unknown",null,12])
    assert.equal(normalizeLocale(invalid),null);
});
test("built-in catalogs match authored English and Vietnamese JSON files exactly",()=>{
  assert.deepEqual({...EN},catalog("en"));assert.deepEqual({...VI},catalog("vi"));
  assert.equal(Object.keys(EN).length,291);
  assert.deepEqual({...validateCatalog(VI)},{...VI});
});
test("catalog validator rejects key mismatch, blanks and differing interpolation markers",()=>{
  const missing={...EN};delete missing["table.line"];
  assert.throws(()=>validateCatalog(missing),/key mismatch/);
  assert.throws(()=>validateCatalog({...EN,evil:"text"}),/key mismatch/);
  assert.throws(()=>validateCatalog({...EN,"table.line":"  "}),/Invalid locale message/);
  assert.throws(()=>validateCatalog({...EN,"table.line":"Line"}),/placeholder mismatch/);
  assert.throws(()=>validateCatalog({...EN,"table.line":"Line {index} {index}"}),/placeholder mismatch/);
  assert.doesNotThrow(()=>validateCatalog({...EN,"table.line_detail":"{end} – {start} · {index}"}));
});
test("interpolation is non-recursive and text values preserve untrusted media literally",()=>{
  assert.equal(format("{filename}",{filename:"<img src=x> {other}"}),"<img src=x> {other}");
  assert.equal(format("{n} / {missing}",{n:0}),"0 / {missing}");
  assert.equal(isolate("mixed.mp4"),"\u2068mixed.mp4\u2069");
});
test("language switching updates static and bound nodes, attributes and document direction without translating raw content",async()=>{
  const button=new FakeNode({"data-i18n":"project.new","data-i18n-title":"project.history.refresh"}),count=new FakeNode(),name=new FakeNode(),details=new FakeNode();
  const doc=fakeDoc([button,count,name,details]),storage=memoryStorage();
  const changes=[];
  const i18n=createI18n({document:doc,storage,fetcher:async url=>{assert.equal(url,"/studio/assets/locales/ar.json");return response(syntheticCatalog("RTL: "))}});
  i18n.onChange((locale,dir)=>changes.push([locale,dir]));
  assert.equal(await i18n.init(),true);
  assert.equal(doc.documentElement.lang,"vi");
  assert.equal(button.textContent,VI["project.new"]);
  i18n.setText(count,"lyrics.count",{lines:5,characters:17});
  i18n.setText(name,"workspace.title");i18n.rawText(name,"мой проект <test>.mp4");
  i18n.setAttr(details,"aria-label","notice.exported",{filename:"<clip>.ass"});
  assert.equal(await i18n.setLocale("en"),true);
  assert.equal(count.textContent,"5 lines · 17 characters");
  assert.equal(name.textContent,"мой проект <test>.mp4");
  assert.equal(details.getAttribute("aria-label"),"Exported <clip>.ass");
  assert.equal(button.getAttribute("title"),EN["project.history.refresh"]);
  assert.equal(await i18n.setLocale("ar"),true);
  assert.equal(doc.documentElement.dir,"rtl");assert.equal(doc.documentElement.lang,"ar");
  assert.equal(count.textContent,"RTL: 5 lines · 17 characters");
  assert.equal(storage.getItem(STORAGE_KEY),"ar");
  assert.deepEqual(changes,[["en","ltr"],["ar","rtl"]]);
  i18n.rawAttr(details,"aria-label","raw");assert.equal(await i18n.setLocale("vi"),true);
  assert.equal(details.getAttribute("aria-label"),"raw");
});
test("invalid selection, failed request and blocked localStorage keep last valid language",async()=>{
  let requests=0;
  const i18n=createI18n({storage:()=>{throw Error("blocked")},fetcher:async()=>{requests++;return {ok:false}}});
  assert.equal(await i18n.init(),true);
  assert.equal(i18n.getLocale(),"vi");
  assert.equal(await i18n.setLocale("../en"),false);assert.equal(requests,0);
  assert.equal(await i18n.setLocale("ja"),false);assert.equal(requests,1);
  assert.equal(i18n.getLocale(),"vi");
  assert.equal(await i18n.setLocale("en"),true);assert.equal(i18n.getLocale(),"en");
  assert.equal(i18n.t("unknown",{},"safe fallback"),"safe fallback");
});
test("last selection wins an in-flight local catalog request and loaded catalog is cached",async()=>{
  let finish,requests=0;
  const i18n=createI18n({fetcher:()=>{requests++;return new Promise(resolve=>finish=resolve)}});
  const earlier=i18n.setLocale("ja");assert.equal(await i18n.setLocale("en"),true);
  finish(response(syntheticCatalog("JA: ")));
  assert.equal(await earlier,false);assert.equal(i18n.getLocale(),"en");
  assert.equal(await i18n.setLocale("ja"),true);assert.equal(requests,1);
  assert.equal(i18n.t("project.new"),"JA: New project");
});
test("saved choice is restored without requiring storage allocation or a network request for en/vi",async()=>{
  const storage=memoryStorage({[STORAGE_KEY]:"en"});
  const doc=fakeDoc([]);
  const i18n=createI18n({document:doc,storage,fetcher:()=>{throw Error("must not fetch")}});
  assert.equal(await i18n.init(),true);assert.equal(i18n.getLocale(),"en");
  assert.equal(doc.documentElement.dir,"ltr");
});
test("every shipped locale file validates against the full message key inventory",()=>{
  const names=fs.readdirSync(localeDir).filter(n=>n.endsWith(".json"));
  for(const name of names){const id=name.slice(0,-5);assert.ok(normalizeLocale(id),"Unexpected locale file: "+name);validateCatalog(catalog(id))}
  assert.deepEqual(names.sort(),LOCALES.map(x=>x.id+".json").sort());
});
