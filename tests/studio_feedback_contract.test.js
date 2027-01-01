"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {webcrypto}=require("node:crypto");
const f=require("../frontend/feedback_contract.js");
const vector=require("../examples/feedback/v1-canonical.json");
test("canonical feedback vector agrees with Python SHA-256",async()=>{
  assert.equal(await f.canonicalDigest(vector,webcrypto.subtle),
    "04436d903a8a20f2df308508d9069aa84d1aa919f5037c46872d76010935968e");
  assert.equal(f.canonicalJson({"2":"two","10":"ten"}),'{"10":"ten","2":"two"}');
});
test("canonical feedback rejects nondeterministic or unsupported values",()=>{
  for(const value of [NaN,Infinity,1.5,2**53,undefined,{"非":1},{"z":"\uD800"},new Date(),[,,1]])
    assert.throws(()=>f.canonicalJson(value));
});
