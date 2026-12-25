import {validDigest, type KnowledgeKind} from "./knowledgeImport";
import {uploadLimit} from "./knowledgePaged";

export const chunkLimit = 256 * 1024;
export type UploadIdentity = {kind:KnowledgeKind;size:number;file_digest:string;paged?:boolean};
export type UploadStatus = UploadIdentity & {upload_id:string;received:number;complete:boolean;session_only:true;chunk_bytes:number};
export type TransferCall = (action:string, args:Record<string,unknown>)=>Promise<unknown>;

export function checkedUpload(value:unknown, identity:UploadIdentity, uploadId?:string):UploadStatus {
 const p = value as Partial<UploadStatus> | null;
 if (!p || typeof p !== "object" || typeof p.upload_id !== "string" || !/^[0-9a-f]{32}$/.test(p.upload_id) ||
     (uploadId !== undefined && p.upload_id !== uploadId) || p.kind !== identity.kind || p.size !== identity.size ||
     p.file_digest !== identity.file_digest || !validDigest(p.file_digest) || !Number.isSafeInteger(p.size) || p.size!<1 || p.size!>uploadLimit(identity.kind,identity.paged===true) || (p.paged??false)!==(identity.paged??false) ||
     !Number.isSafeInteger(p.received) || p.received!<0 || p.received!>p.size! || p.complete !== (p.received===p.size) || p.session_only!==true ||
     !Number.isSafeInteger(p.chunk_bytes) || p.chunk_bytes!<1 || p.chunk_bytes!>chunkLimit) throw new Error("Resposta de transferência inválida.");
 return p as UploadStatus;
}

export async function identifyFile(file:Blob,kind:KnowledgeKind,paged=false):Promise<UploadIdentity>{
 if (!Number.isSafeInteger(file.size)||file.size<1||file.size>uploadLimit(kind,paged)) throw new Error("Tamanho inválido.");
 if (!globalThis.crypto?.subtle) throw new Error("Verificação SHA-256 indisponível.");
 const buffer=await file.arrayBuffer();
 if(buffer.byteLength!==file.size)throw new Error("Arquivo alterado.");
 const hash=await globalThis.crypto.subtle.digest("SHA-256",buffer);
 return {kind,size:file.size,...(paged?{paged:true}:{}),file_digest:Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,"0")).join("")};
}

// Resume from the server's confirmed offset, not from local progress. A lost
// response is handled by the next status query, without duplicating bytes.
export async function transferKnowledge(file:Blob, identity:UploadIdentity, call:TransferCall,
 previous:UploadStatus|null, onProgress:(status:UploadStatus)=>void, paused:()=>boolean):Promise<UploadStatus>{
 if(file.size!==identity.size || !validDigest(identity.file_digest))throw new Error("Identidade de arquivo inválida.");
 if(previous)checkedUpload(previous,identity);
 let current=checkedUpload(previous
  ?await call("status",{uploadId:previous.upload_id})
  :await call("begin",{kind:identity.kind,size:identity.size,digest:identity.file_digest,...(identity.paged?{paged:true}:{})}),identity,previous?.upload_id);
 if(previous ? current.received<previous.received || current.chunk_bytes!==previous.chunk_bytes : current.received!==0)throw new Error("Estado da transferência incompatível.");
 onProgress(current);
 while(!current.complete && !paused()){
  const end=Math.min(current.size,current.received+current.chunk_bytes);
  const bytes=new Uint8Array(await file.slice(current.received,end).arrayBuffer());
  if(paused())break;
  if(bytes.length!==end-current.received)throw new Error("Leitura incompleta.");
  const next=checkedUpload(await call("chunk",{uploadId:current.upload_id,offset:current.received,data:Array.from(bytes)}),identity,current.upload_id);
  if(next.received!==end||next.chunk_bytes!==current.chunk_bytes)throw new Error("Confirmação de bloco inválida.");
  current=next;onProgress(current);
 }
 return current;
}
