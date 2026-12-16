import {test,expect} from "vitest";
import {snapshotUploadSelection,matchesUploadSelection,availabilityFor,uploadSendAllowed} from "./chatUploadSelection";
const first={kind:"txt",file:new Blob(["a"])};
const second={kind:"txt",file:new Blob(["b"])};
const selected=snapshotUploadSelection("chat-a",[first,second]);
const available={selection:selected,available:true};
test("same file identities in same conversation retain selection",()=>{
 expect(matchesUploadSelection(selected,"chat-a",[{...first},{...second}])).toBeTruthy();
 expect(uploadSendAllowed(selected,available,"chat-a",[first,second])).toBeTruthy();
});
test("replacement, removal, addition, order or kind change require new selection",()=>{
 for(const items of [[{kind:"txt",file:new Blob(["a"])},second],[first],[first,second,first],[second,first],[{...first,kind:"pdf"},second],[]]){
  expect(matchesUploadSelection(selected,"chat-a",items)).toBe(false);
  expect(uploadSendAllowed(selected,available,"chat-a",items)).toBe(false);
 }
});
test("late capability observation from another chat cannot enable transfer",()=>{
 expect(availabilityFor(available,"chat-b",[first,second])).toBe(null);
 expect(uploadSendAllowed(snapshotUploadSelection("chat-b",[first,second]),available,"chat-b",[first,second])).toBe(false);
});
test("late observation from another file selection is ignored",()=>{
 expect(availabilityFor(available,"chat-a",[first])).toBe(null);
 expect(uploadSendAllowed(snapshotUploadSelection("chat-a",[first]),available,"chat-a",[first])).toBe(false);
});
test("unknown or unavailable service blocks selected transfer without fallback",()=>{
 expect(uploadSendAllowed(selected,null,"chat-a",[first,second])).toBe(false);
 expect(uploadSendAllowed(selected,{...available,available:false},"chat-a",[first,second])).toBe(false);
 expect(uploadSendAllowed(null,null,"chat-a",[first,second])).toBe(true);
});
test("snapshot protects the selection against mutation of input metadata",()=>{
 const item={...first};const list=[item];const snap=snapshotUploadSelection("chat-a",list);
 item.kind="pdf";list.push(second);
 expect(matchesUploadSelection(snap,"chat-a",[first])).toBe(true);
 expect(matchesUploadSelection(snap,"chat-a",list)).toBe(false);
});
