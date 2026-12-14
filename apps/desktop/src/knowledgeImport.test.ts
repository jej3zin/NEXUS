import {describe,it,expect} from "vitest";
import {knowledgeKind,knowledgeMaxBytes,validateKnowledgeFile,importSource,validatePreview} from "./knowledgeImport";

const digest="a".repeat(64), source=importSource("jsonl",digest);
const preview={digest,file_digest:digest,count:1,records:[{ordinal:0,content:"texto",digest}]};
const review={digest,source,count:1,records:[{id:"00000000-0000-0000-0000-000000000001",content:"texto",digest}]};
describe("bounded knowledge import",()=>{
 it("six formats and database aliases",()=>{for(const kind of ["txt","json","jsonl","csv","xml","sqlite"])expect(knowledgeKind("file."+kind.toUpperCase())).toBe(kind);expect(knowledgeKind("a.db")).toBe("sqlite");expect(knowledgeKind("a.sqlite3")).toBe("sqlite");});
 it("reject unsupported names",()=>{for(const name of ["txt","a.png","a.json.exe","a"])expect(knowledgeKind(name)).toBeUndefined();});
 it("file boundaries",()=>{expect(validateKnowledgeFile({name:"a.jsonl",size:knowledgeMaxBytes})).toBe("jsonl");for(const size of [0,-1,NaN,1.5,knowledgeMaxBytes+1])expect(()=>validateKnowledgeFile({name:"a.jsonl",size})).toThrow();});
 it("source binding",()=>{expect(source).toBe("knowledge-import:v1:jsonl:"+digest);expect(()=>importSource("bad" as never,digest)).toThrow();expect(()=>importSource("jsonl","x")).toThrow();});
 it("valid preview",()=>expect(validatePreview(preview)).toEqual(preview));
 it("valid review and empty pending",()=>{expect(validatePreview(review,source)).toEqual(review);expect(validatePreview({...review,count:0,records:[]},source).count).toBe(0);});
 it("reject wrong source, count, digest",()=>{expect(()=>validatePreview(review,"other")).toThrow();for(const p of [{...preview,count:2},{...preview,digest:"x"},{...preview,file_digest:"x"}])expect(()=>validatePreview(p)).toThrow();});
 it("reject malformed or oversized records",()=>{for(const record of [null,{content:"",digest,ordinal:0},{content:"x".repeat(24001),digest,ordinal:0},{content:"x",digest:"bad",ordinal:0},{content:"x",digest}])expect(()=>validatePreview({...preview,records:[record]})).toThrow();expect(()=>validatePreview({...preview,count:101,records:Array(101).fill(preview.records[0])})).toThrow();});
});
