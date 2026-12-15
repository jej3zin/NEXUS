export const legacyLimit = 8 * 1024 * 1024;
export const pagedLimit = 64 * 1024 * 1024;
export function canPage(kind:string):boolean { return kind === "txt" || kind === "jsonl"; }
export function uploadLimit(kind:string,paged:boolean):number {
 if(paged&&!canPage(kind))throw new Error("Paginação disponível somente para TXT e JSONL.");
 return paged ? pagedLimit : legacyLimit;
}
export function pageSource(kind:string,digest:string,page:number):string {
 if(!canPage(kind)||!/^[0-9a-f]{64}$/.test(digest)||!Number.isInteger(page)||page<0||page>99)throw new Error("Identidade de página inválida.");
 return "knowledge-import:v1:"+kind+":"+digest+":p"+String(page).padStart(2,"0");
}
export type PageInfo = {page:number;total_records:number;page_records:100;next_page:number|null;source:string};
export function checkPage(value:unknown,kind:string,digest:string,page:number):PageInfo {
 const p=value as (Partial<PageInfo>&{kind?:unknown;file_digest?:unknown;count?:number;records?:{ordinal?:number}[]})|null;
 const source=pageSource(kind,digest,page);
 if(!p||p.kind!==kind||p.file_digest!==digest||p.page!==page||p.source!==source||p.page_records!==100||
 !Number.isSafeInteger(p.total_records)||p.total_records!<1||p.total_records!>10000||p.total_records!<=page*100)throw new Error("Prévia paginada inválida.");
 const count=Math.min(100,p.total_records!-page*100);
 const next=p.total_records!>(page+1)*100?page+1:null;
 if(p.count!==count||p.next_page!==next||!Array.isArray(p.records)||p.records.length!==count||
 p.records.some((r,i)=>r?.ordinal!==page*100+i+1))throw new Error("Limites da página inválidos.");
 return {page,total_records:p.total_records!,page_records:100,next_page:next,source};
}
