import {test,expect} from "vitest";
import {jpegDimensions,jpegHeaderLimit} from "./jpegMetadata";

function header(width:number,height:number,marker=192){
 return Uint8Array.from([255,216,255,marker,0,11,8,height>>8,height&255,width>>8,width&255,1,1,17,0,255,218,0,8,1,1,0,0,63,0]);
}
test("baseline and progressive dimensions",()=>{
 expect(jpegDimensions(header(2048,1024))).toStrictEqual({width:2048,height:1024});
 expect(jpegDimensions(header(640,480,194))).toStrictEqual({width:640,height:480});
});
test("reject excessive or zero dimensions",()=>{for(const [w,h] of [[2049,1],[1,2049],[0,1],[1,0]])expect(()=>jpegDimensions(header(w,h))).toThrow();});
test("reject invalid or truncated headers",()=>{for(const value of [new Uint8Array(0),header(1,1).slice(0,12),header(1,1).slice(0,15),header(1,1,195),new Uint8Array(jpegHeaderLimit+1)])expect(()=>jpegDimensions(value)).toThrow();});
