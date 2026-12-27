import type {ChatTurn} from "./chatReactions";
export type Conversation={id:string;title:string;turns:ChatTurn[];draft:string;scroll:number;loadedTurns?:number;pinned:boolean;archived:boolean;updated:number;parent?:string;developerRecordIds?:string[]};
export type ConversationStore={active:string;sessions:Conversation[]};
export const storageKey="nexus.chat.conversations.v1";
export function newConversation(draft="",parent?:string,turns:ChatTurn[]=[]):Conversation {
 return {id:crypto.randomUUID(),title:"Nova conversa",turns,draft,scroll:0,pinned:false,archived:false,updated:Date.now(),parent};
}
export function readConversations():ConversationStore{
 try{
  const raw=JSON.parse(localStorage.getItem(storageKey)??"null");
  if(raw&&Array.isArray(raw.sessions)){
   const sessions:Conversation[]=raw.sessions.filter((s:Conversation)=>s&&typeof s.id==="string"&&typeof s.title==="string"&&typeof s.draft==="string"&&Array.isArray(s.turns)&&s.turns.every(t=>t&&Number.isSafeInteger(t.id)&&typeof t.user==="string"&&typeof t.assistant==="string")).map((s:Conversation)=>({...s,scroll:Number.isFinite(s.scroll)?Math.max(0,s.scroll):0,loadedTurns:typeof s.loadedTurns==="number"&&Number.isSafeInteger(s.loadedTurns)?Math.max(50,Math.min(s.loadedTurns,s.turns.length||50)):50,pinned:s.pinned===true,archived:s.archived===true,developerRecordIds:developerRecordIds(s.developerRecordIds)}));
   if(sessions.length){const active=sessions.find(s=>s.id===raw.active&&!s.archived)??sessions.find(s=>!s.archived);if(active)return {active:active.id,sessions};const fresh=newConversation();return {active:fresh.id,sessions:[...sessions,fresh]};}
  }
 }catch{/* invalid or inaccessible storage */}
 let draft="";try{draft=(localStorage.getItem("nexus.chat.draft.v1")??"").slice(0,16000);}catch{}
 const first=newConversation(draft);return {active:first.id,sessions:[first]};
}
export function patchConversation(store:ConversationStore,id:string,patch:(s:Conversation)=>Conversation):ConversationStore {
 const index=store.sessions.findIndex(s=>s.id===id);if(index<0)return store;
 const next=patch(store.sessions[index]);if(next===store.sessions[index])return store;
 const sessions=[...store.sessions];sessions[index]=next;return {...store,sessions};
}
export function switchConversation(store:ConversationStore,id:string):ConversationStore {
 return store.sessions.some(s=>s.id===id&&!s.archived)?{...store,active:id}:store;
}
export function addConversation(store:ConversationStore,session:Conversation):ConversationStore {
 return {active:session.id,sessions:[...store.sessions,session]};
}
export function branchConversation(store:ConversationStore,id:string,turnId:number,draft:string):ConversationStore {
 const source=store.sessions.find(s=>s.id===id);if(!source)return store;
 const index=source.turns.findIndex(t=>t.id===turnId);if(index<0)return store;
 return addConversation(store,{...newConversation(draft,id,source.turns.slice(0,index)),title:source.title+" — ramificação"});
}

/** Local receipt pointers, not capabilities. */
export function developerRecordIds(value:unknown):string[]{
 if(!Array.isArray(value))return [];
 const ids=value.filter((id):id is string=>typeof id==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(id));
 return Array.from(new Set(ids)).slice(0,10);
}
export function linkDeveloperRecord(store:ConversationStore,session:string,id:string):ConversationStore{
 if(!developerRecordIds([id]).length)return store;
 return patchConversation(store,session,s=>({...s,developerRecordIds:developerRecordIds([id,...developerRecordIds(s.developerRecordIds)])}));
}
