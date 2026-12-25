import {validAttachmentSelection} from "./chatAttachmentLimits";
export const chatChunkLimit=256*1024;
const kinds=new Set(["png","jpeg","txt","pdf","docx","wav","mp3","ogg","flac","mp4","webm"]);
const media=new Set(["wav","mp3","ogg","flac","mp4","webm"]);
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const hash=/^[0-9a-f]{64}$/;
export type UploadFile={kind:string;file:Blob};
export type FileSpec={kind:string;size:number;digest:string};
export type BundleStatus={request_id:string;chunk_bytes:number;session_only:true;complete:boolean;files:(FileSpec&{received:number})[]};
export type ChatUploadCall=(action:string,args:Record<string,unknown>)=>Promise<unknown>;
export class TransferCanceled extends Error {}
function checkCancel(canceled:()=>boolean){if(canceled())throw new TransferCanceled("Transferência interrompida.");}
export function checkBundle(raw:unknown,id:string,files:readonly FileSpec[]):BundleStatus {
 const p=raw as Partial<BundleStatus>|null;
 if(!uuid.test(id)||!p||p.request_id!==id||p.session_only!==true||!Number.isSafeInteger(p.chunk_bytes)||p.chunk_bytes!<1||p.chunk_bytes!>chatChunkLimit||!Array.isArray(p.files)||p.files.length!==files.length)throw new Error("Resposta de transferência inválida.");
 for(let i=0;i<files.length;i++){
  const r=p.files[i],f=files[i];
  if(!r||r.kind!==f.kind||r.size!==f.size||r.digest!==f.digest||!hash.test(r.digest)||!Number.isSafeInteger(r.received)||r.received<0||r.received>f.size)throw new Error("Identidade de anexo inválida.");
 }
 if(p.complete!==p.files.every(f=>f.received===f.size))throw new Error("Estado de transferência inválido.");
 return p as BundleStatus;
}
export async function transferChat(id:string,items:readonly UploadFile[],call:ChatUploadCall,canceled:()=>boolean,progress:(received:number,total:number)=>void):Promise<void>{
 if(!uuid.test(id)||!items.length||!validAttachmentSelection(items)||items.some(a=>!kinds.has(a.kind))||items.filter(a=>media.has(a.kind)).length>1)throw new Error("Anexos inválidos.");
 const specs:FileSpec[]=[];
 for(const item of items){
  checkCancel(canceled);
  if(!globalThis.crypto?.subtle)throw new Error("SHA-256 indisponível.");
  const data=await item.file.arrayBuffer();
  if(data.byteLength!==item.file.size)throw new Error("Leitura incompleta.");
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),b=>b.toString(16).padStart(2,"0")).join("");
  specs.push({kind:item.kind,size:item.file.size,digest});
 }
 checkCancel(canceled);
 const total=specs.reduce((sum,f)=>sum+f.size,0);
 let current=checkBundle(await call("begin",{requestId:id,files:specs}),id,specs);
 if(current.files.some(f=>f.received!==0))throw new Error("Solicitação de upload já utilizada.");
 const report=()=>progress(current.files.reduce((sum,f)=>sum+f.received,0),total);
 report();
 for(let index=0;index<items.length;index++){
  while(current.files[index].received<specs[index].size){
   checkCancel(canceled);
   const offset=current.files[index].received,end=Math.min(specs[index].size,offset+current.chunk_bytes);
   const bytes=new Uint8Array(await items[index].file.slice(offset,end).arrayBuffer());
   checkCancel(canceled);
   if(bytes.length!==end-offset)throw new Error("Bloco incompleto.");
   const next=checkBundle(await call("chunk",{requestId:id,index,offset,data:Array.from(bytes)}),id,specs);
   if(next.chunk_bytes!==current.chunk_bytes||next.files.some((f,i)=>f.received!==(i===index?end:current.files[i].received)))throw new Error("Confirmação de bloco inválida.");
   current=next;report();
  }
 }
 checkCancel(canceled);
 if(!current.complete)throw new Error("Transferência incompleta.");
}
