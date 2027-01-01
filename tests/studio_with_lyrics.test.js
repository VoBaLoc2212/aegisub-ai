"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const read = name => fs.readFileSync(path.join(__dirname, "../frontend", name), "utf8");
const js = read("studio.js");
const submitSource = js.slice(js.indexOf("async function submit("), js.indexOf("async function openJob("));

async function generate(lyrics, format, fusion=true) {
  const uploads = [], alerts = [], fields = {};
  const $ = id => fields[id] ??= {};
  $("lyrics").value = lyrics;
  $("lyrics").focus = () => { fields.focused = "lyrics"; };
  $("lyricsFormat").value = format;
  $("track").value = "1";
  $("timingModel").value = "timing-default";
  $("device").value = "cpu";
  $("manualFusion").checked = fusion;
  const noop = () => {};
  const submit = vm.runInNewContext(submitSource + "\nsubmit", {
    $, FormData, state: {ready:true, key:"demo", file:new Blob(), files:new Map()},
    clearJob:noop, setStep:noop, notice:noop, tx:id=>id, notify:id=>alerts.push(id),
    upload:async form=>{uploads.push(form);return {id:"sample"};},
    openJob:noop, refreshJobs:noop
  });
  await submit({preventDefault:noop});
  return {uploads, alerts, fields};
}

test("Studio rejects blank lyrics before media upload", async () => {
  const {uploads, alerts, fields} = await generate(" \n ");
  assert.equal(uploads.length, 0);
  assert.deepEqual(alerts, ["error.enter_lyrics"]);
  assert.equal(fields.focused, "lyrics");
});

test("New Studio jobs always align supplied lyrics with timing controls", async () => {
  assert.doesNotMatch(read("index.html"), /data-mode="auto_romaji"|id="autoSettings"|id="lyricsModel"/);
  for (const [format,text] of [["romaji","ka|na\nmi|ra|i"],["japanese","かな"],["auto","かな"]]) {
    const {uploads, alerts} = await generate(text,format);
    assert.deepEqual(alerts, []);
    assert.equal(uploads.length,1);
    const form = uploads[0];
    assert.equal(form.get("mode"),"align_romaji");
    assert.equal(form.get("lyrics"),text);
    assert.equal(form.get("lyrics_format"),format);
    assert.equal(form.get("manual_fusion"),"true");
    assert.equal(form.get("timing_model"),"timing-default");
    for (const key of ["size","lyrics_model","refine","phrase_end","calibrate","recover"])
      assert.equal(form.has(key),false);
  }
});

test("TXT decoding retains supplied exact units; submission trims only outer whitespace", async () => {
  const fields = {lyrics:{value:""}}, alerts=[];
  const readSource = js.slice(js.indexOf("async function readLyrics("), js.indexOf("function jobMode("));
  const readLyrics = vm.runInNewContext(readSource + "\nreadLyrics", {
    $:id=>fields[id]??={}, TextDecoder, extension:name=>name.split(".").pop(),
    updateLyrics:()=>{}, notify:id=>alerts.push(id), tx:id=>id
  });
  const body = "\uFEFF  ka|na\n\nmi|ra|i  ";
  await readLyrics({name:"fixture.txt",size:Buffer.byteLength(body),arrayBuffer:async()=>Buffer.from(body)});
  assert.equal(fields.lyrics.value,"  ka|na\n\nmi|ra|i  ");
  assert.deepEqual(alerts,["notice.lyrics_loaded"]);
  const loaded = await generate(fields.lyrics.value,"romaji",false);
  assert.equal(loaded.uploads[0].get("lyrics"),"ka|na\n\nmi|ra|i");
  assert.equal(loaded.uploads[0].get("manual_fusion"),"false");
  assert.equal(loaded.uploads[0].get("track"),"1");
});

test("legacy recognition job reopens through saved artifact without uploading or rerunning ASR", async () => {
  const fields={}, calls=[], state={seq:7,files:new Map()};
  const openSource = js.slice(js.indexOf("async function openJob("), js.indexOf("function renderJob("));
  const loadResult = async (id,seq)=>calls.push([id,seq,"result"]);
  const openJob = vm.runInNewContext(openSource + "\nopenJob", {
    state,$:id=>fields[id]??={},stopPoll:()=>{},clearResult:()=>{},showFile:()=>{},
    upsertJob:()=>{},renderJob:()=>{},loadResult,terminal:new Set(["succeeded"]),tx:id=>id,
    notify:id=>calls.push(id),
  });
  for (const mode of ["auto_romaji","multilingual"]) {
    const job={id:mode,status:"succeeded",kind:"subtitles",params:{mode}};
    await openJob(job.id,job);
    assert.equal(state.job,job);
  }
  assert.deepEqual(calls,[["auto_romaji",7,"result"],["multilingual",7,"result"]]);
});
