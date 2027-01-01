/* CL07 synthetic-only adapter to the existing #99 alignment engine. */
"use strict";
const fs=require("node:fs");
const diff=require("../../frontend/feedback_diff.js");
try{
  const input=JSON.parse(fs.readFileSync(0,"utf8"));
  const result=diff.compare(input.snapshot);
  const projections=(input.selections||[]).map(s=>({id:s.id,fragment:diff.projectRelation(result,s.id,s.scopes,s.decision)}));
  process.stdout.write(JSON.stringify({result,projections}));
}catch(e){process.stderr.write("alignment_unavailable");process.exitCode=1}
