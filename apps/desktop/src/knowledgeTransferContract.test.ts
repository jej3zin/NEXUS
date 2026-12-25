import {test,expect} from "vitest";
import {transferKnowledge,type UploadIdentity,type UploadStatus,type TransferCall} from "./knowledgeTransfer";
const file=new Blob(["abcdef"]);
const identity:UploadIdentity={kind:"txt",size:6,file_digest:"b".repeat(64)};
const status=(received:number,chunk_bytes=3):UploadStatus=>({...identity,upload_id:"a".repeat(32),received,complete:received===6,session_only:true,chunk_bytes});
test("new upload must start at zero",async()=>{
 await expect(transferKnowledge(file,identity,async()=>status(6),null,()=>{},()=>false)).rejects.toThrow(/transferência/i);
});
test("resume cannot lose confirmed bytes",async()=>{
 await expect(transferKnowledge(file,identity,async()=>status(0),status(3),()=>{},()=>true)).rejects.toThrow(/transferência/i);
});
test("resume cannot change chunk size",async()=>{
 await expect(transferKnowledge(file,identity,async()=>status(3,2),status(3),()=>{},()=>true)).rejects.toThrow(/transferência/i);
});
test("chunk acknowledgement cannot renegotiate chunk size",async()=>{
 const progress:number[]=[];
 const call:TransferCall=async(action)=>action==="begin"?status(0):status(3,2);
 await expect(transferKnowledge(file,identity,call,null,s=>progress.push(s.received),()=>false)).rejects.toThrow(/Confirmação/);
 expect(progress).toStrictEqual([0]);
});
test("reject invalid prior receipt before invoking IPC",async()=>{
 let calls=0;
 await expect(transferKnowledge(file,identity,async()=>{calls++;return status(0);},{...status(0),size:7},()=>{},()=>true)).rejects.toThrow();
 expect(calls).toBe(0);
});
test("resume may advance after a lost acknowledgement",async()=>{
 const receipt=await transferKnowledge(file,identity,async()=>status(6),status(3),()=>{},()=>false);
 expect(receipt.complete).toBe(true);
});
