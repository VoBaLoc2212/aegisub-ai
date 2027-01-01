"use strict";
// Private local IPC entry point for a future synthetic controller. No server.
const V=require("./verify.cjs");
const {TextDecoder}=require("node:util");
const cap=2*1024*1024;
async function main(){
  const chunks=[];let size=0;
  for await(const chunk of process.stdin){size+=chunk.length;if(size>cap)throw Error("request_size");chunks.push(chunk)}
  const bytes=Buffer.concat(chunks);
  const r=JSON.parse(new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(bytes));
  if(!V.encode(r).equals(bytes)||!r||Object.getPrototypeOf(r)!==Object.prototype||
    Object.keys(r).sort().join(",")!=="compatibility,expected_channel,package_root,policy,version_registry,workspace_root")throw Error("request_schema");
  const receipt=V.verifyPackage(r.package_root,{workspaceRoot:r.workspace_root,compatibility:r.compatibility,
    expectedChannel:r.expected_channel,policy:r.policy,versionRegistry:r.version_registry});
  process.stdout.write(JSON.stringify(receipt)+"\n");
}
main().catch(e=>{
  const code=e?.name==="PackageVerificationError"?e.code:e?.message==="request_size"?"request_size":"request_schema";
  process.stdout.write(JSON.stringify({schema_version:1,scope:"synthetic_fixture",verification:"rejected",production_eligible:false,code})+"\n");
  process.exitCode=1;
});