/* Local pinned child process. Private to validate-glb.py; no direct use. */
let length=0;
const chunks=[];
for await(const chunk of process.stdin){
  length+=chunk.length;
  if(length>8*1024*1024)throw Error("Bounded GLB input required");
  chunks.push(chunk);
}
const input=Buffer.concat(chunks,length);
if(input.length<20)throw Error("Bounded GLB input required");
const {version,validateBytes}=await import("./package/module.mjs");
const report=await validateBytes(new Uint8Array(input),{
  format:"glb",uri:"local.glb",writeTimestamp:false,maxIssues:64
});
// No externalResourceFunction; no filesystem/network resource callback.
process.stdout.write(JSON.stringify({validatorVersion:version(),report})+"\n");
