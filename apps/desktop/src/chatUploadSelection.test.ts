import {test} from "vitest";
import assert from "node:assert/strict";
import {snapshotUploadSelection,matchesUploadSelection,availabilityFor,uploadSendAllowed} from "./chatUploadSelection";
const first={kind:"txt",file:new Blob(["a"])};
const second={kind:"txt",file:new Blob(["b"])};
const selected=snapshotUploadSelection("chat-a",[first,second]);
const available={selection:selected,available:true};
test("same file identities in same conversation retain selection",()=>{
 assert.ok(matchesUploadSelection(selected,"chat-a",[{...first},{...second}]));
 assert.ok(uploadSendAllowed(selected,available,"chat-a",[first,second]));
});
test("replacement, removal, addition, order or kind change require new selection",()=>{
 for(const items of [[{kind:"txt",file:new Blob(["a"])},second],[first],[first,second,first],[second,first],[{...first,kind:"pdf"},second],[]]){
  assert.equal(matchesUploadSelection(selected,"chat-a",items),false);
  assert.equal(uploadSendAllowed(selected,available,"chat-a",items),false);
 }
});
test("late capability observation from another chat cannot enable transfer",()=>{
 assert.equal(availabilityFor(available,"chat-b",[first,second]),null);
 assert.equal(uploadSendAllowed(snapshotUploadSelection("chat-b",[first,second]),available,"chat-b",[first,second]),false);
});
test("late observation from another file selection is ignored",()=>{
 assert.equal(availabilityFor(available,"chat-a",[first]),null);
 assert.equal(uploadSendAllowed(snapshotUploadSelection("chat-a",[first]),available,"chat-a",[first]),false);
});
test("unknown or unavailable service blocks selected transfer without fallback",()=>{
 assert.equal(uploadSendAllowed(selected,null,"chat-a",[first,second]),false);
 assert.equal(uploadSendAllowed(selected,{...available,available:false},"chat-a",[first,second]),false);
 assert.equal(uploadSendAllowed(null,null,"chat-a",[first,second]),true);
});
test("snapshot protects the selection against mutation of input metadata",()=>{
 const item={...first};const list=[item];const snap=snapshotUploadSelection("chat-a",list);
 item.kind="pdf";list.push(second);
 assert.equal(matchesUploadSelection(snap,"chat-a",[first]),true);
 assert.equal(matchesUploadSelection(snap,"chat-a",list),false);
});
