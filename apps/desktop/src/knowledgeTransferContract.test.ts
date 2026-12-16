import {test} from "vitest";
import assert from "node:assert/strict";
import {transferKnowledge,type UploadIdentity,type UploadStatus,type TransferCall} from "./knowledgeTransfer";
const file=new Blob(["abcdef"]);
const identity:UploadIdentity={kind:"txt",size:6,file_digest:"b".repeat(64)};
const status=(received:number,chunk_bytes=3):UploadStatus=>({...identity,upload_id:"a".repeat(32),received,complete:received===6,session_only:true,chunk_bytes});
test("new upload must start at zero",async()=>{
 await assert.rejects(transferKnowledge(file,identity,async()=>status(6),null,()=>{},()=>false),/transferência/i);
});
test("resume cannot lose confirmed bytes",async()=>{
 await assert.rejects(transferKnowledge(file,identity,async()=>status(0),status(3),()=>{},()=>true),/transferência/i);
});
test("resume cannot change chunk size",async()=>{
 await assert.rejects(transferKnowledge(file,identity,async()=>status(3,2),status(3),()=>{},()=>true),/transferência/i);
});
test("chunk acknowledgement cannot renegotiate chunk size",async()=>{
 const progress:number[]=[];
 const call:TransferCall=async(action)=>action==="begin"?status(0):status(3,2);
 await assert.rejects(transferKnowledge(file,identity,call,null,s=>progress.push(s.received),()=>false),/Confirmação/);
 assert.deepEqual(progress,[0]);
});
test("reject invalid prior receipt before invoking IPC",async()=>{
 let calls=0;
 await assert.rejects(transferKnowledge(file,identity,async()=>{calls++;return status(0);},{...status(0),size:7},()=>{},()=>true));
 assert.equal(calls,0);
});
test("resume may advance after a lost acknowledgement",async()=>{
 const receipt=await transferKnowledge(file,identity,async()=>status(6),status(3),()=>{},()=>false);
 assert.equal(receipt.complete,true);
});
