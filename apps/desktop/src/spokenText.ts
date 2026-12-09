// Keep the rendered/stored Markdown unchanged. The speech path is plain text.
export function spokenText(input:string):string{
 const plain=input
  .replace(/^[ \t]*(?:`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^[ \t]*(?:`{3,}|~{3,})[^\n]*(?:\n|$)|$(?![\s\S]))/gm," Trecho de código disponível no chat. ")
  .replace(/!?\[([^\]\n]*)\]\([^\n)]*\)/g,"$1")
  .replace(/https?:\/\/[^\s<>]+/gi,"link")
  .replace(/^[ \t]*(?:#{1,6}\s+|>\s*|[-+*]\s+|\d+[.)]\s+)/gm,"")
  .replace(/[*_~`#|]+/g," ")
  .replace(/[()[\]{}<>]+/g," ")
  .replace(/[\p{Extended_Pictographic}\uFE0F\u200D]/gu," ")
  .replace(/\s+/g," ").replace(/\s+([,.!?;:])/g,"$1").trim();
 return Array.from(plain).slice(0,500).join("").trim();
}
