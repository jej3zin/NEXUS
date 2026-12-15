import {test} from "vitest";
import assert from "node:assert/strict";
import {checkBundle,transferChat,chatChunkLimit,TransferCanceled,type FileSpec,type ChatUploadCall} from "./chatTransfer";
const id="00000000-0000-0000-0000-000000000001";
const file=(kind:string,size:number)=>({kind,file:new Blob([new Uint8Array(size)])});
function fake(){
 let specs:FileSpec[]=[],received:number[]=[],calls=0;
 const status=()=>({request_id:id,chunk_bytes:chatChunkLimit,session_only:true,complete:specs.every((f,i)=>f.size===received[i]),files:specs.map((f,i)=>({...f,received:received[i]}))});
 const call:ChatUploadCall=async(action,args)=>{calls++;assert.equal(args.requestId,id);if(action==="begin"){specs=args.files as FileSpec[];received=specs.map(()=>0);}else if(action==="chunk"){const i=args.index as number;assert.equal(args.offset,received[i]);const data=args.data as number[];assert.ok(data.length<=chatChunkLimit);received[i]+=data.length;}else throw Error("Unexpected action");return status();};
 return {call,status,calls:()=>calls};
}
test("uploads three MiB image in bounded blocks with exact progress",async()=>{const f=fake(),size=3*1024*1024;let last=0;await transferChat(id,[file("png",size)],f.call,()=>false,(n,t)=>{assert.equal(t,size);assert.ok(n>=last);last=n;});assert.equal(last,size);assert.equal(f.calls(),13);assert.equal(f.status().complete,true);});
test("preserves ordered multiple files",async()=>{const f=fake();await transferChat(id,[file("txt",5),file("pdf",8)],f.call,()=>false,()=>{});assert.deepEqual(f.status().files.map(x=>x.received),[5,8]);assert.equal(f.status().files[0].digest,"8855508aade16ec573d21e6a485dfd0a7624085c1a14b5ecdd6485de0c6839a4");});
test("cancel before declaring or after first block",async()=>{const f=fake();await assert.rejects(transferChat(id,[file("txt",1)],f.call,()=>true,()=>{}),TransferCanceled);assert.equal(f.calls(),0);let cancel=false;await assert.rejects(transferChat(id,[file("png",chatChunkLimit+1)],f.call,()=>cancel,n=>{if(n>0)cancel=true;}),TransferCanceled);assert.equal(f.calls(),2);});
test("reject invalid aggregate or media count before reading",async()=>{const f=fake();for(const items of [[],[file("png",3*1024*1024),file("txt",1)],[file("wav",1),file("mp4",1)],[file("exe",1)]])await assert.rejects(transferChat(id,items,f.call,()=>false,()=>{}));assert.equal(f.calls(),0);});
test("rejects wrong request, hash or progress",()=>{const spec={kind:"txt",size:2,digest:"a".repeat(64)};const s={request_id:id,chunk_bytes:1,session_only:true,complete:false,files:[{...spec,received:0}]};assert.equal(checkBundle(s,id,[spec]).complete,false);for(const patch of [{request_id:"other"},{complete:true},{chunk_bytes:chatChunkLimit+1},{files:[{...spec,digest:"b".repeat(64),received:0}]},{files:[{...spec,received:3}]}])assert.throws(()=>checkBundle({...s,...patch},id,[spec]));});
test("rejects unexpected advancement of other files",async()=>{const f=fake();await assert.rejects(transferChat(id,[file("txt",1),file("pdf",1)],async(a,p)=>{const s=await f.call(a,p) as ReturnType<typeof f.status>;return a==="chunk"?{...s,files:s.files.map((x,i)=>({...x,received:i===1?1:x.received})),complete:true}:s;},()=>false,()=>{}));});
test("lost response does not retry or claim completion",async()=>{const f=fake();await assert.rejects(transferChat(id,[file("txt",1)],async(a,p)=>{const r=await f.call(a,p);if(a==="chunk")throw Error("lost");return r;},()=>false,()=>{}));assert.equal(f.calls(),2);});
