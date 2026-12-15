export const attachmentMaxBytes = 2 * 1024 * 1024;
export const imageAttachmentMaxBytes = 8 * 1024 * 1024;
export const maxChatAttachments = 4;
export type SizedAttachment = {kind:string;file:{size:number}};
export const imageKind = (kind:string) => kind === "png" || kind === "jpeg";
export function attachmentLimit(kind:string):number {return imageKind(kind)?imageAttachmentMaxBytes:attachmentMaxBytes;}
export function validAttachmentSelection(items:readonly SizedAttachment[]):boolean {
 if(items.length>maxChatAttachments)return false;
 const limit=items.length>0&&items.every(a=>imageKind(a.kind))?imageAttachmentMaxBytes:attachmentMaxBytes;
 let total=0;
 for(const a of items){
  if(!Number.isSafeInteger(a.file.size)||a.file.size<1||a.file.size>attachmentLimit(a.kind))return false;
  total+=a.file.size;
  if(total>limit)return false;
 }
 return true;
}
export const attachmentLimitMessage="Até quatro arquivos: 8 MiB no total somente para imagens; 2 MiB para documentos, mídia ou seleção mista.";
