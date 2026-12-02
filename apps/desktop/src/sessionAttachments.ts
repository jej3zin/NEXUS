import {attachmentMaxBytes,type Attachment} from "./attachment";
export type SessionAttachments=Record<string,Attachment[]>;
export const maxSessionFiles=4;
export const maxTotalBytes=16*1024*1024;
export function attachmentBytes(files:readonly Attachment[]) {
 return files.reduce((total,a)=>total+a.file.size,0);
}
export function replaceSessionAttachments(store:SessionAttachments,id:string,change:Attachment[]|((old:Attachment[])=>Attachment[])):SessionAttachments {
 const previous=store[id]??[];
 const next=typeof change==="function"?change(previous):change;
 if(next===previous)return store;
 if(next.length>maxSessionFiles||attachmentBytes(next)>attachmentMaxBytes)return store;
 const others=Object.entries(store).reduce((total,[key,files])=>total+(key===id?0:attachmentBytes(files)),0);
 if(others+attachmentBytes(next)>maxTotalBytes)return store;
 if(!next.length){if(!Object.hasOwn(store,id))return store;const result={...store};delete result[id];return result;}
 return {...store,[id]:next};
}
export function removeSessionAttachments(store:SessionAttachments,id:string){return replaceSessionAttachments(store,id,[]);}
