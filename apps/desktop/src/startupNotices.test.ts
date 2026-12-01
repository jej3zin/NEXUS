import {describe,expect,it} from "vitest";
import {startupNotices} from "./startupNotices";
const now=Date.parse("2026-11-30T21:00:00Z");
const session="12345678-1234-4234-8234-123456789abc";
const row={session,revision:"a".repeat(40),state:"incomplete",started:new Date(now-1000).toISOString(),ended:new Date(now).toISOString(),checks:{integrity:"unavailable"}};
describe("startup notifications",()=>{
 it("never claims a partial check passed",()=>{const x=startupNotices([row],[],now);expect(x.notices[0]?.category).toBe("warning");expect(x.notices[0]?.message).toContain("0/6");expect(x.seen).toEqual([session]);});
 it("deduplicates durable session ids",()=>{expect(startupNotices([row,row],[],now).notices).toHaveLength(1);expect(startupNotices([row],[session],now).notices).toHaveLength(0);});
 it("rejects inconsistent results",()=>{expect(startupNotices([{...row,state:"passed"}],[],now).notices).toHaveLength(0);});
 it("reports failure and revision",()=>{const x=startupNotices([{...row,state:"failed",checks:{integrity:"failed"}}],[],now);expect(x.notices[0]?.category).toBe("error");expect(x.notices[0]?.message).toContain("1 falhas");});
 it("excludes future and expired records",()=>{expect(startupNotices([{...row,ended:new Date(now+1).toISOString()},{...row,started:new Date(now-9*86400000).toISOString(),ended:new Date(now-8*86400000).toISOString()}],[],now).notices).toHaveLength(0);});
 it("rejects unknown checks and oversized responses",()=>{expect(startupNotices([{...row,checks:{other:"passed"}}],[],now).notices).toHaveLength(0);expect(startupNotices(Array(21).fill(row),[],now).notices).toHaveLength(0);});
});
