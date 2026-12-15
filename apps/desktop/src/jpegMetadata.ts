export const jpegHeaderLimit = 1024 * 1024;

// Inspect a bounded prefix before allowing the webview to preview the image.
export function jpegDimensions(bytes:Uint8Array):{width:number;height:number} {
 if(bytes.length<4||bytes.length>jpegHeaderLimit||bytes[0]!==255||bytes[1]!==216)throw new Error("Cabeçalho JPEG inválido.");
 let offset=2;
 let dimensions:{width:number;height:number}|undefined;
 for(let i=0;i<1024;i++){
  if(offset+4>bytes.length||bytes[offset]!==255)break;
  while(offset<bytes.length&&bytes[offset]===255)offset++;
  if(offset+3>bytes.length)break;
  const marker=bytes[offset],length=bytes[offset+1]*256+bytes[offset+2],end=offset+1+length;
  if(length<2||end>bytes.length)break;
  if(marker===192||marker===193||marker===194){
   if(length<8||dimensions)break;
   const height=bytes[offset+4]*256+bytes[offset+5],width=bytes[offset+6]*256+bytes[offset+7];
   if(width<1||height<1||width>2048||height>2048)throw new Error("A imagem excede 2048 × 2048 px ou está inválida.");
   dimensions={width,height};
  }else if(marker===218&&dimensions)return dimensions;
  offset=end;
 }
 throw new Error("JPEG inválido ou cabeçalho excede 1 MiB.");
}
