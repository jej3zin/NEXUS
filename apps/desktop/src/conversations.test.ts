import {describe,it,expect} from "vitest";
import {addConversation,branchConversation,patchConversation,switchConversation,developerRecordIds,linkDeveloperRecord,type Conversation,type ConversationStore} from "./conversations";
const session=(id:string):Conversation=>({id,title:id,turns:[],draft:"",scroll:0,pinned:false,archived:false,updated:1});
describe("conversation isolation",()=>{
 it("preserves the original while another conversation is open",()=>{
  const a={...session("a"),draft:"original"};
  const b=session("b");
  const store:ConversationStore={active:a.id,sessions:[a]};
  const next=addConversation(store,b);
  const completed=patchConversation(next,a.id,s=>({...s,turns:[{id:1,user:"q",assistant:"a"}]}));
  expect(completed.active).toBe("b");
  expect(completed.sessions[0].draft).toBe("original");
  expect(completed.sessions[0].turns).toHaveLength(1);
  expect(completed.sessions[1].turns).toEqual([]);
 });
 it("links receipt IDs to the origin and does not inherit them on forks",()=>{
  const id="12345678-1234-1234-1234-123456789abc";
  const a={...session("a"),turns:[{id:1,user:"q",assistant:"a"}]};
  const store={active:"b",sessions:[a,session("b")]};
  const next=linkDeveloperRecord(store,"a",id);
  expect(next.sessions[0].developerRecordIds).toEqual([id]);
  expect(next.sessions[1].developerRecordIds).toBeUndefined();
  expect(linkDeveloperRecord(next,"a","../invalid")).toBe(next);
  expect(developerRecordIds([id,id,null,"bad"])).toEqual([id]);
  expect(branchConversation(next,"a",1,"edit").sessions[2].developerRecordIds).toBeUndefined();
  expect(developerRecordIds(Array.from({length:12},(_,i)=>id.slice(0,-2)+String(i).padStart(2,"0")))).toHaveLength(10);
 });
 it("never switches into an archived or absent conversation",()=>{
  const store={active:"a",sessions:[session("a"),{...session("b"),archived:true}]};
  expect(switchConversation(store,"b")).toBe(store);
  expect(switchConversation(store,"missing")).toBe(store);
 });
 it("preserves originals when branching",()=>{
  const a={...session("a"),turns:[{id:1,user:"q1",assistant:"a1"},{id:2,user:"q2",assistant:"a2"}]};
  const store={active:"a",sessions:[a]};
  const fork=branchConversation(store,"a",2,"q2 edited");
  expect(fork.sessions[0]).toEqual(a);
  expect(fork.sessions[1].turns).toEqual(a.turns.slice(0,1));
  expect(fork.sessions[1].draft).toBe("q2 edited");
  expect(fork.sessions[1].parent).toBe("a");
 });
});
