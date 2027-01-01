"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const read = name => fs.readFileSync(path.join(__dirname, "../frontend", name), "utf8");
const js = read("studio.js");
const submitSource = js.slice(js.indexOf("async function submit("), js.indexOf("async function openJob("));

async function generate(lyrics, format) {
  const uploads = [], alerts = [], fields = {};
  const $ = id => fields[id] ??= {};
  $("lyrics").value = lyrics;
  $("lyrics").focus = () => { fields.focused = "lyrics"; };
  $("lyricsFormat").value = format;
  $("track").value = "1";
  $("timingModel").value = "timing-default";
  $("device").value = "cpu";
  $("manualFusion").checked = true;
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
