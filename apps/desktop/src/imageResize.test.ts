import {test} from "vitest";
import assert from "node:assert/strict";
import {resizeDimensions,inspectResizeSource,resizeInputMaxBytes} from "./imageResize";
function jpeg(w:number,h:number,marker=192){return Uint8Array.from([255,216,255,marker,0,11,8,h>>8,h&255,w>>8,w&255,1,1,17,0,255,218,0,8,1,1,0,0,63,0,255,217]);}
function png(w:number,h:number,extra:number[]=[]){
 const chunk=(tag:number[],data:number[])=>[0,0,0,data.length,...tag,...data,0,0,0,0];
 return Uint8Array.from([137,80,78,71,13,10,26,10,...chunk([73,72,68,82],[0,0,w>>8,w&255,0,0,h>>8,h&255,8,2,0,0,0]),...extra,...chunk([73,68,65,84],[1]),...chunk([73,69,78,68],[])]);
}
test("preserves aspect ratio and never enlarges",()=>{assert.deepEqual(resizeDimensions(4096,2048),{width:2048,height:1024});assert.deepEqual(resizeDimensions(100,200),{width:100,height:200});assert.deepEqual(resizeDimensions(1,8192),{width:1,height:2048});});
test("rejects invalid source bounds",()=>{for(const [w,h] of [[8193,1],[4097,4097],[0,1],[1.5,100]])assert.throws(()=>resizeDimensions(w,h));assert.throws(()=>resizeDimensions(100,100,2049));});
test("bounded JPEG headers",()=>{assert.deepEqual(inspectResizeSource(jpeg(4096,2048),"jpeg"),{width:4096,height:2048});assert.throws(()=>inspectResizeSource(jpeg(4097,4097),"jpeg"));assert.throws(()=>inspectResizeSource(jpeg(100,100,195),"jpeg"));assert.throws(()=>inspectResizeSource(jpeg(100,100).slice(0,-2),"jpeg"));});
test("bounded PNG headers",()=>{assert.deepEqual(inspectResizeSource(png(4096,2048),"png"),{width:4096,height:2048});assert.throws(()=>inspectResizeSource(png(8193,1),"png"));assert.throws(()=>inspectResizeSource(png(100,100).slice(0,-1),"png"));});
test("rejects APNG and compressed PNG metadata",()=>{for(const tag of [[97,99,84,76],[105,67,67,80],[122,84,88,116],[105,84,88,116]])assert.throws(()=>inspectResizeSource(png(100,100,[0,0,0,0,...tag,0,0,0,0]),"png"));});
test("rejects wrong format and excessive input size",()=>{assert.throws(()=>inspectResizeSource(png(100,100),"jpeg"));assert.throws(()=>inspectResizeSource(new Uint8Array(resizeInputMaxBytes+1),"png"));});
