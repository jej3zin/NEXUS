import { describe, expect, it } from "vitest";
import { archiveText, decodeArchivePage } from "./importedAgendaContract";

describe("legacy Agenda archive", () => {
  it("accepts empty archive and bounded pages", () => {
    expect(decodeArchivePage({items: [], next: null})).toEqual({items: [], next: null});
    const items = Array.from({length:50}, (_, i) => ({id: String(i), title:"Reminder"}));
    expect(decodeArchivePage({items, next:"49"}).items).toHaveLength(50);
  });
  it.each([null, {}, {items:[],next:"x"}, {items:[{id:"x"},{id:"x"}],next:null},
    {items:[{id:""}],next:null}, {items:Array.from({length:51},(_,i)=>({id:String(i)})),next:null}])("rejects malformed page %j", value => {
    expect(() => decodeArchivePage(value)).toThrow();
  });
  it("rejects a repeated cursor", () => {
    expect(() => decodeArchivePage({items:[{id:"a"}],next:null},"a")).toThrow();
  });
  it("renders primitive legacy values safely", () => {
    expect(archiveText({unexpected:"object"})).toBe("—");
    expect(archiveText(3)).toBe("3");
    expect(archiveText("<script>")).toBe("<script>");
  });
});
