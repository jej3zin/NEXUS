export type ImageKind = "png"|"jpeg";
export type Dimensions = {width:number;height:number};
export const resizeInputMaxBytes=16*1024*1024;
export const resizeOutputMaxBytes=8*1024*1024;
const maxPixels=16_777_216;
const maxSide=8192;
const outputSide=2048;
const invalid=()=>new Error("Imagem inválida, animada ou não suportada para otimização.");
function checkedDimensions(width:number,height:number):Dimensions {
 if(!Number.isSafeInteger(width)||!Number.isSafeInteger(height)||width<1||height<1||width>maxSide||height>maxSide||width*height>maxPixels)throw invalid();
 return {width,height};
}
export function resizeDimensions(width:number,height:number,limit=outputSide):Dimensions {
 checkedDimensions(width,height);
 if(!Number.isSafeInteger(limit)||limit<1||limit>outputSide)throw invalid();
 const scale=Math.min(1,limit/Math.max(width,height));
 return {width:Math.max(1,Math.floor(width*scale)),height:Math.max(1,Math.floor(height*scale))};
}
export function inspectResizeSource(bytes:Uint8Array,kind:ImageKind,maxChunks=8192):Dimensions {
 if(bytes.length<24||bytes.length>resizeInputMaxBytes)throw invalid();
 const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
 if(kind==="png"){
  if(![137,80,78,71,13,10,26,10].every((v,i)=>bytes[i]===v))throw invalid();
  let offset=8,dimensions:Dimensions|undefined,pixels=false;
  for(let i=0;i<maxChunks;i++){
   if(offset+12>bytes.length)break;
   const length=view.getUint32(offset),tag=view.getUint32(offset+4),end=offset+12+length;
   if(end>bytes.length)break;
   if(i===0){
    if(tag!==0x49484452||length!==13)break;
    dimensions=checkedDimensions(view.getUint32(offset+8),view.getUint32(offset+12));
   }else if(tag===0x49484452||[0x6163544c,0x6663544c,0x66644154,0x69434350,0x7a545874,0x69545874].includes(tag))throw invalid();
   if(tag===0x49444154&&length>0)pixels=true;
   if(tag===0x49454e44&&length===0&&end===bytes.length&&dimensions&&pixels)return dimensions;
   offset=end;
  }
 }else if(kind==="jpeg"){
  if(bytes[0]!==255||bytes[1]!==216||bytes[bytes.length-2]!==255||bytes[bytes.length-1]!==217)throw invalid();
  let offset=2,dimensions:Dimensions|undefined;
  const headerLimit=Math.min(bytes.length,1024*1024);
  for(let i=0;i<1024;i++){
   if(offset+4>headerLimit||bytes[offset]!==255)break;
   while(offset<headerLimit&&bytes[offset]===255)offset++;
   if(offset+3>headerLimit)break;
   const marker=bytes[offset],length=view.getUint16(offset+1),end=offset+1+length;
   if(length<2||end>headerLimit)break;
   if([192,193,194].includes(marker)){
    if(length<8||dimensions)break;
    dimensions=checkedDimensions(view.getUint16(offset+6),view.getUint16(offset+4));
   }else if(marker===218&&dimensions)return dimensions;
   else if(marker>=192&&marker<=207&&![196,204].includes(marker))throw invalid();
   offset=end;
  }
 }
 throw invalid();
}
export async function optimizeImage(file:File,kind:ImageKind):Promise<{file:File;original:Dimensions;optimized:Dimensions}> {
 if(!Number.isSafeInteger(file.size)||file.size<1||file.size>resizeInputMaxBytes)throw invalid();
 const mime=kind==="png"?"image/png":"image/jpeg";
 const bytes=new Uint8Array(await file.arrayBuffer());
 if(bytes.length!==file.size)throw invalid();
 const original=inspectResizeSource(bytes,kind);
 if(typeof createImageBitmap!=="function")throw new Error("Otimização indisponível neste navegador local.");
 const bitmap=await createImageBitmap(new Blob([bytes],{type:mime}),{imageOrientation:"from-image"});
 const canvas=document.createElement("canvas");
 try{
  const {width,height}=checkedDimensions(bitmap.width,bitmap.height);
  if(!((width===original.width&&height===original.height)||(width===original.height&&height===original.width)))throw invalid();
  for(const limit of [2048,1536,1024,768]){
   const optimized=resizeDimensions(width,height,limit);
   canvas.width=optimized.width;canvas.height=optimized.height;
   const ctx=canvas.getContext("2d",{alpha:kind==="png"});
   if(!ctx)throw invalid();
   ctx.drawImage(bitmap,0,0,optimized.width,optimized.height);
   const blob=await new Promise<Blob>((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(invalid()),mime,0.88));
   if(blob.type!==mime||blob.size<1)throw invalid();
   if(blob.size>resizeOutputMaxBytes)continue;
   // Chromium can encode many small IDAT chunks; the backend accepts at most 1024.
   let output:Dimensions;
   try{output=inspectResizeSource(new Uint8Array(await blob.arrayBuffer()),kind,1024);}catch{continue;}
   if(output.width!==optimized.width||output.height!==optimized.height)throw invalid();
   const name=file.name.replace(/\.[^.]*$/,"").slice(0,120)+"-otimizada."+(kind==="png"?"png":"jpg");
   return {file:new File([blob],name,{type:mime}),original,optimized};
  }
  throw new Error("Não foi possível gerar uma cópia dentro do limite de 8 MiB.");
 }finally{bitmap.close();canvas.width=0;canvas.height=0;}
}
