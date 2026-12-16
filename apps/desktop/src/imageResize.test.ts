import {test,expect} from "vitest";
import {resizeDimensions,inspectResizeSource,resizeInputMaxBytes} from "./imageResize";
function jpeg(w:number,h:number,marker=192){return Uint8Array.from([255,216,255,marker,0,11,8,h>>8,h&255,w>>8,w&255,1,1,17,0,255,218,0,8,1,1,0,0,63,0,255,217]);}
function png(w:number,h:number,extra:number[]=[]){
 const chunk=(tag:number[],data:number[])=>[0,0,0,data.length,...tag,...data,0,0,0,0];
 return Uint8Array.from([137,80,78,71,13,10,26,10,...chunk([73,72,68,82],[0,0,w>>8,w&255,0,0,h>>8,h&255,8,2,0,0,0]),...extra,...chunk([73,68,65,84],[1]),...chunk([73,69,78,68],[])]);
}
test("preserves aspect ratio and never enlarges",()=>{expect(resizeDimensions(4096,2048)).toStrictEqual({width:2048,height:1024});expect(resizeDimensions(100,200)).toStrictEqual({width:100,height:200});expect(resizeDimensions(1,8192)).toStrictEqual({width:1,height:2048});});
test("rejects invalid source bounds",()=>{for(const [w,h] of [[8193,1],[4097,4097],[0,1],[1.5,100]])expect(()=>resizeDimensions(w,h)).toThrow();expect(()=>resizeDimensions(100,100,2049)).toThrow();});
test("bounded JPEG headers",()=>{expect(inspectResizeSource(jpeg(4096,2048),"jpeg")).toStrictEqual({width:4096,height:2048});expect(()=>inspectResizeSource(jpeg(4097,4097),"jpeg")).toThrow();expect(()=>inspectResizeSource(jpeg(100,100,195),"jpeg")).toThrow();expect(()=>inspectResizeSource(jpeg(100,100).slice(0,-2),"jpeg")).toThrow();});
test("bounded PNG headers",()=>{expect(inspectResizeSource(png(4096,2048),"png")).toStrictEqual({width:4096,height:2048});expect(()=>inspectResizeSource(png(8193,1),"png")).toThrow();expect(()=>inspectResizeSource(png(100,100).slice(0,-1),"png")).toThrow();});
test("rejects APNG and compressed PNG metadata",()=>{for(const tag of [[97,99,84,76],[105,67,67,80],[122,84,88,116],[105,84,88,116]])expect(()=>inspectResizeSource(png(100,100,[0,0,0,0,...tag,0,0,0,0]),"png")).toThrow();});
test("rejects wrong format and excessive input size",()=>{expect(()=>inspectResizeSource(png(100,100),"jpeg")).toThrow();expect(()=>inspectResizeSource(new Uint8Array(resizeInputMaxBytes+1),"png")).toThrow();});
