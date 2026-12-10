import {Fragment,memo,type ReactNode} from "react";

// Deliberately local, bounded Markdown subset. React escapes all text. No raw
// HTML, remote image loading, URL navigation, scripts or executable code.
// Some model responses contain numeric HTML entities for ordinary spaces.
// Normalize only that single character in prose, after Markdown tokenization.
// Do not decode HTML, URLs, nested entities or any content inside code.
function prose(text:string):string{
 return text.replace(/&#(?:0*32|[xX]0*20);/g," ");
}

function inline(text:string):ReactNode[]{
 const parts:ReactNode[]=[];
 const pattern=/(\x60[^\x60\n]+\x60|\*\*[^*\n]+\*\*|__[^_\n]+__|~~[^~\n]+~~|\*[^*\n]+\*|_[^_\n]+_)/g;
 let last=0;
 for(const match of text.matchAll(pattern)){
  const i=match.index!,v=match[0];parts.push(prose(text.slice(last,i)));
  if(v.startsWith("\x60"))parts.push(<code key={i}>{v.slice(1,-1)}</code>);
  else if(v.startsWith("**")||v.startsWith("__"))parts.push(<strong key={i}>{prose(v.slice(2,-2))}</strong>);
  else if(v.startsWith("~~"))parts.push(<del key={i}>{prose(v.slice(2,-2))}</del>);
  else parts.push(<em key={i}>{prose(v.slice(1,-1))}</em>);
  last=i+v.length;
 }
 parts.push(prose(text.slice(last)));return parts;
}
const fence=/^\s*(\x60{3,}|~{3,})(.*)$/;
const heading=/^(#{1,6})\s+(.+)$/;
const item=/^\s*([-+*]|\d+[.)])\s+(.+)$/;
const quote=/^\s*>\s?(.*)$/;
const divider=/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/;
const cells=(s:string)=>s.trim().replace(/^\|/,"").replace(/\|$/,"").split("|").map(x=>x.trim());
const tableRule=(s:string)=>s.includes("|")&&cells(s).every(x=>/^:?-{3,}:?$/.test(x));
export const ChatMarkdown=memo(function ChatMarkdown({text}:{text:string}){
 const lines=text.replace(/\r\n?/g,"\n").split("\n"),blocks:ReactNode[]=[];
 const tableAt=(i:number)=>i+1<lines.length&&lines[i].includes("|")&&tableRule(lines[i+1])&&cells(lines[i]).length===cells(lines[i+1]).length;
 let i=0;
 while(i<lines.length){
  const line=lines[i],key=i;
  if(!line.trim()){i++;continue;}
  const code=line.match(fence);
  if(code){
   const body:string[]=[];i++;
   while(i<lines.length){
    const end=lines[i].match(fence);
    if(end&&end[1][0]===code[1][0]&&end[1].length>=code[1].length&&!end[2].trim()){i++;break;}
    body.push(lines[i++]);
   }
   blocks.push(<pre key={key}><code>{body.join("\n")}</code></pre>);continue;
  }
  const h=line.match(heading);
  if(h){const H=(["h1","h2","h3","h4","h5","h6"] as const)[h[1].length-1];blocks.push(<H key={key}>{inline(h[2])}</H>);i++;continue;}
  if(divider.test(line)){blocks.push(<hr key={key}/>);i++;continue;}
  if(tableAt(i)){
   const head=cells(line),rows:string[][]=[];i+=2;
   while(i<lines.length&&lines[i].includes("|")&&cells(lines[i]).length===head.length)rows.push(cells(lines[i++]));
   blocks.push(<div key={key} className="markdown-table"><table><thead><tr>{head.map((v,n)=><th key={n}>{inline(v)}</th>)}</tr></thead><tbody>{rows.map((row,n)=><tr key={n}>{row.map((v,j)=><td key={j}>{inline(v)}</td>)}</tr>)}</tbody></table></div>);continue;
  }
  const first=line.match(item);
  if(first){
   const ordered=/^\d/.test(first[1]),items:ReactNode[]=[];
   while(i<lines.length){
    const next=lines[i].match(item);
    if(!next||/^\d/.test(next[1])!==ordered)break;
    items.push(<li key={i}>{inline(next[2])}</li>);i++;
   }
   blocks.push(ordered?<ol key={key} start={Math.min(999999,Number.parseInt(first[1],10))}>{items}</ol>:<ul key={key}>{items}</ul>);continue;
  }
  if(quote.test(line)){
   const body:string[]=[];while(i<lines.length&&quote.test(lines[i]))body.push(lines[i++].match(quote)![1]);
   blocks.push(<blockquote key={key}>{inline(body.join("\n"))}</blockquote>);continue;
  }
  const body=[line];i++;
  while(i<lines.length&&lines[i].trim()&&!fence.test(lines[i])&&!heading.test(lines[i])&&!item.test(lines[i])&&!quote.test(lines[i])&&!divider.test(lines[i])&&!tableAt(i))body.push(lines[i++]);
  blocks.push(<p key={key}>{inline(body.join("\n"))}</p>);
 }
 return <div className="chat-markdown">{blocks.map((block,n)=><Fragment key={n}>{block}</Fragment>)}</div>;
});
