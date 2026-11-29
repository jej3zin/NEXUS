import {describe, expect, it} from "vitest";
import {parseMaintenanceReport as parse} from "./maintenanceReport";

const proposal = {id:"example",state:"pending",digest:"a".repeat(64),payload:{objective:"Example",rationale:"Manual",risk:"low",base_sha:"b".repeat(40),candidate_sha:"c".repeat(40),provenance:"fixture",paths:["example.py"]}};
const evidence = {proposal_digest:"a".repeat(64),candidate_sha:"c".repeat(40),checks:Object.fromEntries(["unit","regression","security","review"].map(k=>[k,{digest_matches:true,declared_passed:false}]))};
const catalog = {total_bytes:1,skipped_entries:0,keep_latest:5,archives:[{archive_id:"a".repeat(64),bytes:1,recommendation:"keep"}]};
const report = (value: unknown) => parse(JSON.stringify(value));

describe("read-only maintenance reports", () => {
 it("parses proposal",()=>expect(report(proposal).kind).toBe("Proposta"));
 it("displays declared failing evidence",()=>expect(report(evidence).rows.at(-1)?.[1]).toBe("Não"));
 it("parses catalog",()=>expect(report(catalog).rows.at(-1)?.[1]).toBe("1 bytes — Preservar"));
 it("rejects malformed JSON",()=>expect(()=>parse("{")).toThrow());
 it("rejects oversized input",()=>expect(()=>parse(" ".repeat(1048577))).toThrow());
 it("rejects invalid state",()=>expect(()=>report({...proposal,state:"approved"})).toThrow());
 it("rejects invalid hash",()=>expect(()=>report({...proposal,digest:"bad"})).toThrow());
 it("rejects invalid flag",()=>expect(()=>report({...evidence,checks:{...evidence.checks,unit:{digest_matches:1,declared_passed:true}}})).toThrow());
 it("rejects negative counts",()=>expect(()=>report({...catalog,total_bytes:-1})).toThrow());
 it("rejects destructive recommendation",()=>expect(()=>report({...catalog,archives:[{...catalog.archives[0],recommendation:"delete"}]})).toThrow());
 it("rejects misleading control characters",()=>expect(()=>report({...proposal,payload:{...proposal.payload,objective:"bad\u202e"}})).toThrow());
 it("rejects unknown types",()=>expect(()=>report({action:"execute"})).toThrow());
 it("enforces UTF-8 byte limit",()=>expect(()=>parse("á".repeat(600000))).toThrow(/UTF-8/));
 it("rejects ambiguous reports",()=>expect(()=>report({...proposal,...evidence})).toThrow());
 it("accepts multiline rationale",()=>expect(report({...proposal,payload:{...proposal.payload,rationale:"Line 1\nLine 2"}}).kind).toBe("Proposta"));
 it("rejects path traversal",()=>expect(()=>report({...proposal,payload:{...proposal.payload,paths:["../a.py"]}})).toThrow());
 it("rejects duplicate paths",()=>expect(()=>report({...proposal,payload:{...proposal.payload,paths:["a.py","a.py"]}})).toThrow());
 it("rejects identical commits",()=>expect(()=>report({...proposal,payload:{...proposal.payload,candidate_sha:proposal.payload.base_sha}})).toThrow());
 it("rejects mixed commit hash lengths",()=>expect(()=>report({...proposal,payload:{...proposal.payload,candidate_sha:"a".repeat(64)}})).toThrow());
 it("rejects inconsistent byte total",()=>expect(()=>report({...catalog,total_bytes:2})).toThrow());
 it("rejects duplicate archive IDs",()=>expect(()=>report({...catalog,total_bytes:2,archives:[catalog.archives[0],catalog.archives[0]]})).toThrow());
 it("rejects zero retention",()=>expect(()=>report({...catalog,keep_latest:0})).toThrow());
 it("rejects zero-byte archive",()=>expect(()=>report({...catalog,total_bytes:0,archives:[{...catalog.archives[0],bytes:0}]})).toThrow());
 it("rejects oversized archive",()=>expect(()=>report({...catalog,total_bytes:16777217,archives:[{...catalog.archives[0],bytes:16777217}]})).toThrow());
});
