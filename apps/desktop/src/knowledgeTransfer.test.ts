import {test} from "vitest";
import assert from "node:assert/strict";
import {checkedUpload,identifyFile,transferKnowledge,type UploadIdentity,type UploadStatus,type TransferCall} from "./knowledgeTransfer";

const file=new Blob(["abcdef"]), id="a".repeat(32);
const identity:UploadIdentity={kind:"txt",size:6,file_digest:"b".repeat(64)};
const status=(received:number):UploadStatus=>({...identity,upload_id:id,received,complete:received===6,session_only:true,chunk_bytes:3});
function mock(){
 let offset=0, fail=false;
 const calls:string[]=[];
 const call:TransferCall=async(action,args)=>{
  calls.push(action);
  if(action==="begin"||action==="status")return status(offset);
  assert.equal(action,"chunk");assert.equal(args.uploadId,id);assert.equal(args.offset,offset);
  const bytes=args.data as number[];
  assert.deepEqual(bytes,Array.from(new Uint8Array(await file.slice(offset,offset+bytes.length).arrayBuffer())));
  offset+=bytes.length;
  if(fail){fail=false;throw new Error("lost response");}
  return status(offset);
 };
 return {call,calls,loseNext:()=>{fail=true;}};
}
test("SHA-256 matches selected bytes",async()=>{
 assert.deepEqual(await identifyFile(file,"txt"),{kind:"txt",size:6,file_digest:"bef57ec7f53a6d40beb640a780a639c83bc29ac8a9816f1fc6c5c6dcd93c4721"});
});
test("transfer uses confirmed blocks",async()=>{
 const m=mock(),progress:number[]=[];
 assert.equal((await transferKnowledge(file,identity,m.call,null,s=>progress.push(s.received),()=>false)).complete,true);
 assert.deepEqual(progress,[0,3,6]);assert.deepEqual(m.calls,["begin","chunk","chunk"]);
});
test("pause then resume from server offset",async()=>{
 const m=mock();let receipt:UploadStatus|null=null,stop=false;
 await transferKnowledge(file,identity,m.call,null,s=>{receipt=s;stop=s.received===3;},()=>stop);
 assert.equal((receipt as UploadStatus|null)?.received,3);
 stop=false;await transferKnowledge(file,identity,m.call,receipt,s=>{receipt=s;},()=>stop);
 assert.equal((receipt as UploadStatus|null)?.received,6);assert.deepEqual(m.calls,["begin","chunk","status","chunk"]);
});
test("lost acknowledgement resumes without retransmitting",async()=>{
 const m=mock();let receipt:UploadStatus|null=null;m.loseNext();
 await assert.rejects(transferKnowledge(file,identity,m.call,null,s=>{receipt=s;},()=>false));
 assert.equal((receipt as UploadStatus|null)?.received,0);
 assert.equal((await transferKnowledge(file,identity,m.call,receipt,()=>{},()=>false)).received,6);
 assert.deepEqual(m.calls,["begin","chunk","status","chunk"]);
});
test("pause before first block",async()=>{
 const m=mock();assert.equal((await transferKnowledge(file,identity,m.call,null,()=>{},()=>true)).received,0);assert.deepEqual(m.calls,["begin"]);
});
test("reject malformed server status",()=>{
 for(const invalid of [{received:-1},{received:7},{received:1.5},{complete:true},{chunk_bytes:262145},{chunk_bytes:0},{size:7},{file_digest:"c".repeat(64)},{upload_id:"../"},{session_only:false}])assert.throws(()=>checkedUpload({...status(0),...invalid},identity));
 assert.throws(()=>checkedUpload(status(0),identity,"c".repeat(32)));
});
test("reject nonadvancing acknowledgement",async()=>{
 await assert.rejects(transferKnowledge(file,identity,async()=>status(0),null,()=>{},()=>false),/Confirmação/);
});
test("reject inconsistent file size",async()=>{
 const m=mock();await assert.rejects(transferKnowledge(new Blob(["x"]),identity,m.call,null,()=>{},()=>false));assert.equal(m.calls.length,0);
});
