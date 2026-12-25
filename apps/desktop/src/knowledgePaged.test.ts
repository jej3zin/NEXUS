import {describe,it,expect} from "vitest";
import {uploadLimit,canPage,pageSource,checkPage,legacyLimit,pagedLimit} from "./knowledgePaged";
const digest="a".repeat(64);
const source=pageSource("jsonl",digest,1);
const preview={kind:"jsonl",file_digest:digest,page:1,total_records:105,page_records:100,next_page:null,source,count:5,records:Array.from({length:5},(_,i)=>({ordinal:101+i}))};
describe("paged knowledge contract",()=>{
 it("allows only text modes",()=>{expect(canPage("txt")).toBe(true);expect(canPage("jsonl")).toBe(true);expect(uploadLimit("jsonl",true)).toBe(pagedLimit);expect(uploadLimit("sqlite",false)).toBe(legacyLimit);expect(()=>uploadLimit("sqlite",true)).toThrow();});
 it("binds source and page",()=>{expect(source).toBe("knowledge-import:v1:jsonl:"+digest+":p01");expect(pageSource("txt",digest,99)).toContain(":p99");for(const page of [-1,100,1.5])expect(()=>pageSource("txt",digest,page)).toThrow();});
 it("rejects invalid kind and hash",()=>{expect(()=>pageSource("json",digest,1)).toThrow();expect(()=>pageSource("txt","x",1)).toThrow();});
 it("checks the final page",()=>expect(checkPage(preview,"jsonl",digest,1)).toEqual({page:1,total_records:105,page_records:100,next_page:null,source}));
 it("checks a full first page",()=>{const p={...preview,page:0,source:pageSource("jsonl",digest,0),count:100,next_page:1,records:Array.from({length:100},(_,i)=>({ordinal:i+1}))};expect(checkPage(p,"jsonl",digest,0).next_page).toBe(1);});
 it("rejects mismatched metadata",()=>{for(const patch of [{page:0},{source:"other"},{file_digest:"b".repeat(64)},{kind:"txt"},{total_records:100},{total_records:10001},{page_records:99},{count:4},{next_page:2}])expect(()=>checkPage({...preview,...patch},"jsonl",digest,1)).toThrow();});
 it("rejects missing or reordered records",()=>{for(const records of [[],[...preview.records].reverse(),[null,...preview.records.slice(1)]])expect(()=>checkPage({...preview,records},"jsonl",digest,1)).toThrow();});
});
