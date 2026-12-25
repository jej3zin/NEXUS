import {test,expect} from "vitest";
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
  expect(action).toBe("chunk");expect(args.uploadId).toBe(id);expect(args.offset).toBe(offset);
  const bytes=args.data as number[];
  expect(bytes).toStrictEqual(Array.from(new Uint8Array(await file.slice(offset,offset+bytes.length).arrayBuffer())));
  offset+=bytes.length;
  if(fail){fail=false;throw new Error("lost response");}
  return status(offset);
 };
 return {call,calls,loseNext:()=>{fail=true;}};
}
test("SHA-256 matches selected bytes",async()=>{
 expect(await identifyFile(file,"txt")).toStrictEqual({kind:"txt",size:6,file_digest:"bef57ec7f53a6d40beb640a780a639c83bc29ac8a9816f1fc6c5c6dcd93c4721"});
});
test("transfer uses confirmed blocks",async()=>{
 const m=mock(),progress:number[]=[];
 expect((await transferKnowledge(file,identity,m.call,null,s=>progress.push(s.received),()=>false)).complete).toBe(true);
 expect(progress).toStrictEqual([0,3,6]);expect(m.calls).toStrictEqual(["begin","chunk","chunk"]);
});
test("pause then resume from server offset",async()=>{
 const m=mock();let receipt:UploadStatus|null=null,stop=false;
 await transferKnowledge(file,identity,m.call,null,s=>{receipt=s;stop=s.received===3;},()=>stop);
 expect((receipt as UploadStatus|null)?.received).toBe(3);
 stop=false;await transferKnowledge(file,identity,m.call,receipt,s=>{receipt=s;},()=>stop);
 expect((receipt as UploadStatus|null)?.received).toBe(6);expect(m.calls).toStrictEqual(["begin","chunk","status","chunk"]);
});
test("lost acknowledgement resumes without retransmitting",async()=>{
 const m=mock();let receipt:UploadStatus|null=null;m.loseNext();
 await expect(transferKnowledge(file,identity,m.call,null,s=>{receipt=s;},()=>false)).rejects.toThrow();
 expect((receipt as UploadStatus|null)?.received).toBe(0);
 expect((await transferKnowledge(file,identity,m.call,receipt,()=>{},()=>false)).received).toBe(6);
 expect(m.calls).toStrictEqual(["begin","chunk","status","chunk"]);
});
test("pause before first block",async()=>{
 const m=mock();expect((await transferKnowledge(file,identity,m.call,null,()=>{},()=>true)).received).toBe(0);expect(m.calls).toStrictEqual(["begin"]);
});
test("reject malformed server status",()=>{
 for(const invalid of [{received:-1},{received:7},{received:1.5},{complete:true},{chunk_bytes:262145},{chunk_bytes:0},{size:7},{file_digest:"c".repeat(64)},{upload_id:"../"},{session_only:false}])expect(()=>checkedUpload({...status(0),...invalid},identity)).toThrow();
 expect(()=>checkedUpload(status(0),identity,"c".repeat(32))).toThrow();
});
test("reject nonadvancing acknowledgement",async()=>{
 await expect(transferKnowledge(file,identity,async()=>status(0),null,()=>{},()=>false)).rejects.toThrow(/Confirmação/);
});
test("reject inconsistent file size",async()=>{
 const m=mock();await expect(transferKnowledge(new Blob(["x"]),identity,m.call,null,()=>{},()=>false)).rejects.toThrow();expect(m.calls.length).toBe(0);
});
